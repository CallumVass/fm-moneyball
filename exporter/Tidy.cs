using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using BepInEx;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// Clears out superseded exports after a data collection, so the export folder holds one run per
    /// in-game date (for trends over time), the tactic snapshots, and recent diagnostics only.
    /// </summary>
    public static class Tidy
    {
        public class Run
        {
            public string Date { get; set; }
            public string Club { get; set; }
            public List<string> Files { get; set; }
            public string DatabaseDate { get; set; }   // the in-game date its player database was read, when carried from an earlier run
        }

        static string ExportDir => Path.Combine(Paths.BepInExRootPath, "fm-export");
        static string RunsFile => Path.Combine(Paths.BepInExRootPath, "fm-moneyball", "runs.json");

        /// <summary>Role descriptions are read from the game once, so tactic snapshots are never superseded.</summary>
        // Tactic and Data Hub files are collected on their own keys, not on F10, so a data run never removes them.
        static bool IsTactic(string name) => name.EndsWith("-Tactic.json") || name.Contains("TacticalPlannerTool") || name.Contains("-DataHub-");

        /// <summary>Keeps the newest Data Hub capture of each part; an older one of the same part is superseded.</summary>
        public static void DataHub()
        {
            if (!Directory.Exists(ExportDir)) return;
            var newest = new HashSet<string>();
            foreach (string path in Directory.GetFiles(ExportDir, "*-DataHub-*.json").OrderByDescending(Path.GetFileName))
            {
                string name = Path.GetFileName(path);
                string part = name.Substring(name.IndexOf("-DataHub-", StringComparison.Ordinal));
                if (newest.Add(part)) continue;
                try { File.Delete(path); } catch (Exception e) { Entry.L.LogWarning("Tidy: " + name + ": " + e.Message); }
            }
        }

        /// <summary>
        /// A different club, or a date that has gone backwards, is another save: what was collected
        /// before belongs to the old one, so it is set aside in a folder of its own, tactic included.
        /// Called as soon as the squad has been read, so it holds even if a later screen stops the run.
        /// </summary>
        public static bool NewSave(string gameDate, HashSet<string> before)
        {
            var runs = new List<Run>();
            try { if (File.Exists(RunsFile)) runs = JsonSerializer.Deserialize<List<Run>>(File.ReadAllText(RunsFile)) ?? runs; }
            catch (Exception e) { Entry.L.LogWarning("Tidy: could not read " + RunsFile + ": " + e.Message); return false; }
            var last = runs.LastOrDefault();
            if (last == null) return false;
            string club = ClubOf(Snapshot().Where(n => !before.Contains(n)).FirstOrDefault(n => n.Contains("SquadScreen")));
            string lastClub = last.Club ?? ClubOf((last.Files ?? new List<string>()).FirstOrDefault(n => n.Contains("SquadScreen")));
            bool moved = club != "" && lastClub != "" && club != lastClub;
            bool restarted = When(gameDate) is DateTime now && When(last.Date) is DateTime then && now < then;
            if (!moved && !restarted) return false;
            Archive(lastClub, before);
            File.WriteAllText(RunsFile, "[]");
            Entry.L.LogInfo("Tidy: a new save or club (" + (lastClub == "" ? "?" : lastClub) + " to " + (club == "" ? "?" : club)
                + "). Earlier exports were set aside. Press F11 on the Tactics screen to read this club's tactic.");
            return true;
        }

        const int DatabaseEveryDays = 28;
        static string _carried;   // the earlier database export this run relies on, kept through the tidy

        /// <summary>Whether the player database should be read on this run: there is none for this save, or it is four weeks old.</summary>
        public static bool DatabaseDue(string gameDate)
        {
            _carried = null;
            var runs = new List<Run>();
            if (File.Exists(RunsFile)) runs = JsonSerializer.Deserialize<List<Run>>(File.ReadAllText(RunsFile)) ?? runs;
            if (!(When(gameDate) is DateTime now)) return true;
            foreach (var run in Enumerable.Reverse(runs))
            {
                string file = (run.Files ?? new List<string>()).FirstOrDefault(n => n.Contains("PlayerSearchReport"));
                if (file == null || !File.Exists(Path.Combine(ExportDir, file))) continue;
                // A run that carried an older file forward is as old as that file, which its name dates.
                DateTime read = When(run.DatabaseDate ?? run.Date) ?? DateTime.MinValue;
                if ((now - read).TotalDays >= DatabaseEveryDays || now < read) return true;
                _carried = file;
                _carriedDate = run.DatabaseDate ?? run.Date;
                return false;
            }
            return true;
        }
        static string _carriedDate;

        static DateTime? When(string gameDate)
        {
            var parts = (gameDate ?? "").Split('/');
            if (parts.Length == 3 && int.TryParse(parts[0], out int day) && int.TryParse(parts[1], out int month) && int.TryParse(parts[2], out int year))
            {
                try { return new DateTime(year, month, day); } catch (ArgumentOutOfRangeException) { }
            }
            return null;
        }

        /// <summary>The club most of the squad export's players belong to; empty when it cannot be read.</summary>
        static string ClubOf(string squadFile)
        {
            try
            {
                if (string.IsNullOrEmpty(squadFile)) return "";
                string path = Path.Combine(ExportDir, squadFile);
                if (!File.Exists(path)) return "";
                using var doc = JsonDocument.Parse(File.ReadAllText(path));
                int column = -1, index = 0;
                foreach (var entry in doc.RootElement.GetProperty("columns").EnumerateArray())
                {
                    if (entry.TryGetProperty("Id", out var id) && id.GetString() == "club") column = index;
                    index++;
                }
                if (column < 0) return "";
                var counts = new Dictionary<string, int>();
                foreach (var row in doc.RootElement.GetProperty("rows").EnumerateArray())
                {
                    if (row.GetArrayLength() <= column) continue;
                    string name = row[column].ValueKind == JsonValueKind.String ? row[column].GetString() : "";
                    if (string.IsNullOrEmpty(name) || name == "-") continue;
                    counts[name] = counts.TryGetValue(name, out int n) ? n + 1 : 1;
                }
                return counts.Count == 0 ? "" : counts.OrderByDescending(pair => pair.Value).First().Key;
            }
            catch (Exception e) { Entry.L.LogWarning("Tidy: could not read the club from " + squadFile + ": " + e.Message); return ""; }
        }

        /// <summary>Moves everything that was in the export folder before this run into a folder named for the old club.</summary>
        static void Archive(string club, HashSet<string> before)
        {
            string safe = new string((club == "" ? "earlier" : club).Where(c => char.IsLetterOrDigit(c) || c == ' ' || c == '-').ToArray()).Trim();
            string folder = Path.Combine(ExportDir, "previous-" + safe + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss"));
            Directory.CreateDirectory(folder);
            // The role descriptions went with the old save's files, so they must all be read again.
            try { File.Delete(Path.Combine(BepInEx.Paths.BepInExRootPath, "fm-moneyball", "roles-seen.json")); } catch { }
            int moved = 0;
            foreach (string path in Directory.GetFiles(ExportDir))
            {
                string name = Path.GetFileName(path);
                bool old = name.EndsWith(".json") ? before.Contains(name) : true;   // notes and screen dumps go too
                if (!old) continue;
                try { File.Move(path, Path.Combine(folder, name)); moved++; } catch (Exception e) { Entry.L.LogWarning("Tidy: " + name + ": " + e.Message); }
            }
            Entry.L.LogInfo("Tidy: " + moved + " earlier file(s) moved to " + folder);
        }

        public static HashSet<string> Snapshot() =>
            Directory.Exists(ExportDir)
                ? new HashSet<string>(Directory.GetFiles(ExportDir, "*.json").Select(Path.GetFileName))
                : new HashSet<string>();

        /// <param name="gameDate">The in-game date the run was made on, as the game shows it.</param>
        /// <param name="before">The export folder's files when the run began.</param>
        public static void AfterDataRun(string gameDate, HashSet<string> before)
        {
            var made = Snapshot().Where(name => !before.Contains(name) && !IsTactic(name)).ToList();
            bool carried = _carried != null && !made.Any(n => n.Contains("PlayerSearchReport")) && File.Exists(Path.Combine(ExportDir, _carried));
            if (carried) made.Add(_carried);
            if (!made.Any(n => n.Contains("SquadScreen")) || !made.Any(n => n.Contains("PlayerSearchReport")))
            {
                Entry.L.LogWarning("Tidy skipped: this run has no squad or no player database export, so older ones are kept.");
                return;
            }

            var runs = new List<Run>();
            try { if (File.Exists(RunsFile)) runs = JsonSerializer.Deserialize<List<Run>>(File.ReadAllText(RunsFile)) ?? runs; }
            catch (Exception e) { Entry.L.LogWarning("Tidy: could not read " + RunsFile + ": " + e.Message); }

            string club = ClubOf(made.FirstOrDefault(n => n.Contains("SquadScreen")));
            if (NewSave(gameDate, before)) runs.Clear();

            runs.RemoveAll(run => run.Date == gameDate);   // an earlier run on the same in-game date is superseded
            runs.Add(new Run { Date = gameDate, Club = club, Files = made, DatabaseDate = carried ? _carriedDate : null });
            var keep = new HashSet<string>(runs.SelectMany(run => run.Files));

            int removed = 0;
            foreach (string path in Directory.GetFiles(ExportDir, "*.json"))
            {
                string name = Path.GetFileName(path);
                if (IsTactic(name) || keep.Contains(name)) continue;
                try { File.Delete(path); removed++; } catch (Exception e) { Entry.L.LogWarning("Tidy: " + name + ": " + e.Message); }
            }
            // Diagnostics (F7 and the view installer's notes) are only read straight after they are written.
            foreach (string path in Directory.GetFiles(ExportDir, "*.txt"))
            {
                bool stale = Path.GetFileName(path).StartsWith("view-install-") || File.GetLastWriteTime(path) < DateTime.Now.AddDays(-1);
                if (!stale) continue;
                try { File.Delete(path); removed++; } catch (Exception e) { Entry.L.LogWarning("Tidy: " + e.Message); }
            }

            Directory.CreateDirectory(Path.GetDirectoryName(RunsFile));
            File.WriteAllText(RunsFile, JsonSerializer.Serialize(runs, new JsonSerializerOptions { WriteIndented = true }));
            Entry.L.LogInfo("Tidy: removed " + removed + " superseded file(s); " + runs.Count + " run(s) kept, one per in-game date.");
        }
    }
}
