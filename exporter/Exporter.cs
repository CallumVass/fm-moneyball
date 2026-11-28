using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using BepInEx;
using BepInEx.Logging;
using SI.Bindable;
using UnityEngine;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// Entry points the loader calls by reflection. Keeping every type in this assembly a plain
    /// C# class (nothing registered with IL2CPP) is what lets the loader swap it while the game runs.
    /// </summary>
    public static class Entry
    {
        internal static ManualLogSource L;
        static TableExporter _exporter;

        public static void Start(ManualLogSource log)
        {
            L = log;
            _exporter = new TableExporter();
            log.LogInfo("Exporter ready. F6 reads the Data Hub charts. F10 collects squad, player database and finances. F11 collects the tactic. F8 applies the Moneyball view to the current screen. F7 records the screen and turns the debug link on or off. F9 creates recruitment focuses.");
        }

        public static void Tick() => _exporter?.Update();

        public static void Stop()
        {
            _exporter?.Dispose();
            _exporter = null;
        }
    }

    /// <summary>
    /// Exports every table on screen to BepInEx/fm-export as JSON.
    /// Tables only build the rows that are visible, so the exporter scrolls each
    /// table from top to bottom over several frames and collects rows as they appear.
    /// </summary>
    public class TableExporter
    {
        const int VK_F8 = 0x77;
        const int VK_F7 = 0x76;
        const string RowClass = "streamed-table__row";
        const string CellClass = "streamed-table__cell";
        const int MinSettleFrames = 3;
        const int MaxSettleFrames = 120;
        const int MaxPages = 600;

        // Polled through Win32 so it does not depend on which Unity input system the game enables.
        [DllImport("user32.dll")]
        static extern short GetAsyncKeyState(int vKey);

        class Column
        {
            public string Id { get; set; }
            public string Label { get; set; }
            public string Hint { get; set; }
        }

        class Job
        {
            public VisualElement Element;
            public StreamedTable Table;
            public ScrollView Scroll;
            public Vector2 OriginalOffset;
            public string Screen;
            public List<Column> Columns = new List<Column>();
            public List<string[]> Rows = new List<string[]>();
            public int ItemCount = -1;
            public int Frames;
            public int StableFrames;
            public int Pages;
            public string LastSignature;
            public bool Started;
            public string StopReason;
            public int TotalFrames;
            public DateTime Began;
            public bool Stretched;
            public StyleLength OldHeight, OldMinHeight;
            public StyleFloat OldShrink;
        }

        readonly Queue<Job> _jobs = new Queue<Job>();
        Job _current;
        bool _wasInstallDown;
        bool _wasScreenDown;
        string _batch;
        readonly HashSet<string> _written = new HashSet<string>();
        readonly Tour _tour = new Tour();

        public bool Busy => _current != null || _jobs.Count > 0;

        public void Dispose() => _tour.Dispose();

        /// <summary>Abandons whatever table is being read, leaving it scrolled where it started.</summary>
        public void Cancel()
        {
            if (_current != null && _current.Scroll != null)
            {
                try { _current.Scroll.scrollOffset = _current.OriginalOffset; } catch { }
            }
            if (_current != null) Unstretch(_current);
            _current = null;
            _jobs.Clear();
        }

        /// <summary>Starts exporting every table on screen, along with the tactic and any budget figures.</summary>
        public void StartExport()
        {
            if (Busy) return;
            try { QueueTables(); }
            catch (Exception e) { Entry.L.LogError("Could not find tables: " + e); }
        }

        public void Update()
        {
            try { _tour.Update(this); _tour.TickBanner(); }
            catch (Exception e) { Entry.L.LogError("Tour error: " + e); }

            bool installDown = Application.isFocused && (GetAsyncKeyState(VK_F8) & 0x8000) != 0;
            if (installDown && !_wasInstallDown)
            {
                try { ViewInstaller.Run(); }
                catch (Exception e) { Entry.L.LogError("View install failed: " + e); }
            }
            _wasInstallDown = installDown;

            bool screenDown = Application.isFocused && (GetAsyncKeyState(VK_F7) & 0x8000) != 0;
            if (screenDown && !_wasScreenDown)
            {
                try { ScreenProbe.Run(); }
                catch (Exception e) { Entry.L.LogError("Screen probe failed: " + e); }
                try { ColumnProbe.Run(); }
                catch (Exception e) { Entry.L.LogError("Column probe failed: " + e); }
                try { _tour.ToggleRemote(); }
                catch (Exception e) { Entry.L.LogError("Debug link failed: " + e); }
            }
            _wasScreenDown = screenDown;

            if (_current == null && _jobs.Count > 0) _current = _jobs.Dequeue();
            if (_current == null) return;

            try
            {
                if (Step(_current))
                {
                    Finish(_current);
                    _current = null;
                }
            }
            catch (Exception e)
            {
                Entry.L.LogError("Export failed on " + _current.Screen + ": " + e);
                _current = null;
            }
        }

        void QueueTables()
        {
            _batch = DateTime.Now.ToString("yyyyMMdd-HHmmss");
            _written.Clear();
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root != null) FindTables(root, "");
            }
            Entry.L.LogInfo("Export started: " + _jobs.Count + " table(s) on screen.");

            try { TacticExporter.TryExport(_batch); }
            catch (Exception e) { Entry.L.LogError("Tactic export failed: " + e); }

            try { ScreenTextExporter.TryExport(_batch); }
            catch (Exception e) { Entry.L.LogError("Budget text export failed: " + e); }
        }

        void FindTables(VisualElement ve, string screen)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;

            string type = Ui.TypeName(ve);
            if (type == "Panel" && !string.IsNullOrEmpty(ve.name)) screen = ve.name;

            if (type == "StreamedTable")
            {
                var table = ve.TryCast<StreamedTable>();
                if (table != null)
                    _jobs.Enqueue(new Job { Element = ve, Table = table, Screen = string.IsNullOrEmpty(screen) ? "unknown" : screen });
                return;
            }

            int n = ve.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve[i];
                if (child != null) FindTables(child, screen);
            }
        }

        /// <summary>Advances one frame of the export. Returns true when the table is finished.</summary>
        bool Step(Job job)
        {
            if (!job.Started)
            {
                job.Started = true;
                job.Began = DateTime.Now;
                ReadColumns(job);
                try { job.ItemCount = job.Table.ItemCount; } catch { }
                try { job.Scroll = job.Table.ScrollViewToScroll; } catch { }
                Stretch(job);
                if (job.Scroll != null)
                {
                    job.OriginalOffset = job.Scroll.scrollOffset;
                    job.Scroll.scrollOffset = new Vector2(job.OriginalOffset.x, 0f);
                }
                return false;
            }

            // Wait for the rows on screen to stop changing before reading them: cell values
            // arrive from the game core a few frames after a row scrolls into view.
            job.Frames++;
            job.TotalFrames++;
            if (job.Frames < MinSettleFrames) return false;

            // Reading every cell of a wide table is slow, so only the first and last rows are
            // watched while waiting: the last row to scroll in is the last to get its values.
            string signature = EdgeSignature(job.Element);
            job.StableFrames = signature == job.LastSignature ? job.StableFrames + 1 : 0;
            job.LastSignature = signature;
            if (job.StableFrames < 2 && job.Frames < MaxSettleFrames) return false;

            var visible = ScrapeRows(job.Element);
            Merge(job.Rows, visible);

            if (job.Scroll == null) { job.StopReason = "no scroll view"; return true; }
            if (job.ItemCount > 0 && job.Rows.Count >= job.ItemCount) { job.StopReason = "all rows collected"; return true; }
            if (++job.Pages >= MaxPages) { job.StopReason = "page limit"; return true; }

            float before = job.Scroll.scrollOffset.y;
            float page = job.Scroll.contentViewport.layout.height;
            if (page < 40f) page = 400f;
            job.Scroll.scrollOffset = new Vector2(job.OriginalOffset.x, before + page * 0.9f);
            if (Mathf.Abs(job.Scroll.scrollOffset.y - before) < 1f) { job.StopReason = "reached bottom"; return true; }

            job.Frames = 0;
            job.StableFrames = 0;
            job.LastSignature = null;
            return false;
        }

        /// <summary>
        /// Appends a newly scrolled page to the rows collected so far. Pages overlap, so the rows
        /// the two share are found by matching the end of one against the start of the other.
        /// Matching by position keeps rows that happen to have identical values, such as two
        /// unfilled slots, which matching by content alone would merge.
        /// </summary>
        static void Merge(List<string[]> collected, List<string[]> page)
        {
            int overlap = 0;
            for (int size = Math.Min(collected.Count, page.Count); size > 0 && overlap == 0; size--)
            {
                bool same = true;
                for (int i = 0; i < size && same; i++)
                    same = SameRow(collected[collected.Count - size + i], page[i]);
                if (same) overlap = size;
            }
            for (int i = overlap; i < page.Count; i++) collected.Add(page[i]);
        }

        static bool SameRow(string[] a, string[] b)
        {
            if (a.Length != b.Length) return false;
            for (int i = 0; i < a.Length; i++)
                if (a[i] != b[i]) return false;
            return true;
        }

        static string TallFile => Path.Combine(Paths.BepInExRootPath, "fm-moneyball", "tall.txt");

        /// <summary>
        /// A table only builds the rows that fit its height, so a long one is made much taller while
        /// it is read: each scroll then brings in hundreds of rows rather than twenty.
        /// </summary>
        static void Stretch(Job job)
        {
            try
            {
                if (job.ItemCount < 100 || !File.Exists(TallFile)) return;
                if (!float.TryParse(File.ReadAllText(TallFile).Trim(), out float tall) || tall < 500f) return;
                job.OldHeight = job.Element.style.height;
                job.OldMinHeight = job.Element.style.minHeight;
                job.OldShrink = job.Element.style.flexShrink;
                job.Element.style.height = tall;
                job.Element.style.minHeight = tall;
                job.Element.style.flexShrink = 0f;
                job.Stretched = true;
            }
            catch (Exception e) { Entry.L.LogWarning("Could not make the table taller: " + e.Message); }
        }

        static void Unstretch(Job job)
        {
            if (!job.Stretched) return;
            job.Stretched = false;
            try
            {
                job.Element.style.height = job.OldHeight;
                job.Element.style.minHeight = job.OldMinHeight;
                job.Element.style.flexShrink = job.OldShrink;
            }
            catch (Exception e) { Entry.L.LogWarning("Could not put the table's height back: " + e.Message); }
        }

        void Finish(Job job)
        {
            Unstretch(job);
            if (job.Scroll != null)
            {
                try { job.Scroll.scrollOffset = job.OriginalOffset; } catch { }
            }

            // Some screens hold the same table twice (the squad screen does); write it once.
            var fingerprint = new StringBuilder();
            foreach (var column in job.Columns) fingerprint.Append(column.Id).Append('\u001f');
            fingerprint.Append('\u001e').Append(Signature(job.Rows));
            if (!_written.Add(fingerprint.ToString()))
            {
                Entry.L.LogInfo("Skipped a duplicate of a table already exported (" + job.Screen + ").");
                return;
            }

            var payload = new Dictionary<string, object>
            {
                ["screen"] = job.Screen,
                ["exportedAt"] = DateTime.Now.ToString("s"),
                ["itemCount"] = job.ItemCount,
                ["rowCount"] = job.Rows.Count,
                ["stopReason"] = job.StopReason,
                ["columns"] = job.Columns,
                ["rows"] = job.Rows,
            };

            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, _batch + "-" + Ui.SafeName(job.Screen) + ".json");
            for (int i = 2; File.Exists(file); i++)
                file = Path.Combine(dir, _batch + "-" + Ui.SafeName(job.Screen) + "-" + i + ".json");

            File.WriteAllText(file, JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }));
            Entry.L.LogInfo("Exported " + job.Rows.Count + " of " + job.ItemCount + " rows, " + job.Columns.Count
                + " columns (" + job.StopReason + ") to " + file);
            Entry.L.LogInfo("Table timing: " + job.Pages + " pages, viewport " + (job.Scroll == null ? 0 : (int)job.Scroll.contentViewport.layout.height) + " px, " + job.TotalFrames + " frames, "
                + (DateTime.Now - job.Began).TotalSeconds.ToString("0.0") + " s.");
        }

        static void ReadColumns(Job job)
        {
            var ids = new List<string>();
            try
            {
                var list = job.Table.m_columnIDs;
                if (list != null)
                    for (int i = 0; i < list.Count; i++) ids.Add(list[i]);
            }
            catch { }

            // Each header pane holds the short label first and the tooltip (long name) second.
            var labels = new List<List<string>>();
            var headers = Ui.FindByName(job.Element, "column-headers");
            if (headers != null)
            {
                int n = headers.childCount;
                for (int i = 0; i < n; i++)
                {
                    var texts = new List<string>();
                    Ui.CollectTexts(headers[i], texts, false);
                    labels.Add(texts);
                }
            }

            int count = Math.Max(ids.Count, labels.Count);
            for (int i = 0; i < count; i++)
            {
                var texts = i < labels.Count ? labels[i] : new List<string>();
                job.Columns.Add(new Column
                {
                    Id = i < ids.Count ? ids[i] : null,
                    Label = texts.Count > 0 ? texts[0] : "",
                    Hint = texts.Count > 1 ? texts[texts.Count - 1] : "",
                });
            }
        }

        static string EdgeSignature(VisualElement table)
        {
            var rowElements = new List<VisualElement>();
            Ui.CollectByClass(table, RowClass, rowElements);
            if (rowElements.Count == 0) return "";
            var edges = new List<string[]> { ReadRow(rowElements[0]), ReadRow(rowElements[rowElements.Count - 1]) };
            return rowElements.Count + "\u001d" + Signature(edges);
        }

        static string[] ReadRow(VisualElement rowElement)
        {
            var cells = new List<VisualElement>();
            Ui.CollectByClass(rowElement, CellClass, cells);
            var values = new string[cells.Count];
            for (int i = 0; i < cells.Count; i++)
            {
                var texts = new List<string>();
                Ui.CollectTexts(cells[i], texts, true);
                values[i] = string.Join(" | ", texts);
            }
            return values;
        }

        static List<string[]> ScrapeRows(VisualElement table)
        {
            var rowElements = new List<VisualElement>();
            Ui.CollectByClass(table, RowClass, rowElements);

            var rows = new List<string[]>(rowElements.Count);
            foreach (var rowElement in rowElements)
            {
                var cells = new List<VisualElement>();
                Ui.CollectByClass(rowElement, CellClass, cells);
                var values = new string[cells.Count];
                for (int i = 0; i < cells.Count; i++)
                {
                    var texts = new List<string>();
                    Ui.CollectTexts(cells[i], texts, true);
                    values[i] = string.Join(" | ", texts);
                }
                rows.Add(values);
            }
            return rows;
        }

        static string Signature(List<string[]> rows)
        {
            var sb = new StringBuilder();
            foreach (var row in rows) sb.Append(string.Join("\u001f", row)).Append('\u001e');
            return sb.ToString();
        }
    }
}
