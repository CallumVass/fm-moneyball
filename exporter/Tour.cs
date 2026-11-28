using System.Linq;
using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.Text.Json;
using BepInEx;
using UnityEngine;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// One-button data collection, by walking the game's own menus: each label is clicked with the
    /// real mouse and the screen left to settle before the view is applied and the data exported.
    /// F10 collects what changes week to week (squad, player database, finances). F11 collects the
    /// tactic, which takes longer and changes less often.
    /// </summary>
    public class Tour
    {
        const int VK_ESCAPE = 0x1B, VK_F6 = 0x75, VK_F9 = 0x78, VK_F10 = 0x79, VK_F11 = 0x7A;
        const uint MOUSE_MOVE = 0x0001, MOUSE_LEFTDOWN = 0x0002, MOUSE_LEFTUP = 0x0004;
        const int SettleMinFrames = 40;       // a screen change is never trusted sooner than this
        const int SettleStableChecks = 4;     // unchanged readings in a row before a screen counts as loaded
        const int SettleCheckEvery = 10;
        const int SettleMaxFrames = 900;

        [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vKey);
        [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr window, ref POINT point);
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);
        [DllImport("user32.dll")] static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr extra);

        [StructLayout(LayoutKind.Sequential)]
        struct POINT { public int X; public int Y; }

        public class Step
        {
            // "nav" a menu label, "element" a named control, "roles" every role on the pitch (expands
            // into "role" steps), "view", "export" (the whole screen) or "tactic" (the tactic only).
            public string Kind { get; set; }
            public bool Database { get; set; }                // part of the long player database read, skipped when it is recent
            public string Bar { get; set; }                   // nav: the menu bar to look in
            public List<string> Texts { get; set; }           // nav: labels to look for, first match wins
            public string Name { get; set; }                  // element: the control's name
            public string Type { get; set; }                  // element: its type, when the name alone is ambiguous
            public string Within { get; set; }                // element: name of something it must sit inside
            public string Slot { get; set; }                  // role: pitch slot, such as DCR
            public string Phase { get; set; }                 // role: "IP" or "OOP"
            public string RoleKey { get; set; }               // tactic: the role whose description should be on screen
            public bool Optional { get; set; }                // carry on if it is not there
            public string Value { get; set; }                 // set: what to put in the first box of Type on screen
            public string SkipIfPanel { get; set; }           // skip the step when this panel is already showing
            public int SkipTo { get; set; }                   // exists: the step to jump to when Name is already on screen
            public float Dx { get; set; }                     // nav: click this far from the label's left edge, for a tick box beside it
            public string OnlyIfDisabled { get; set; }        // element: click only while this named part is greyed out
        }

        const string PrimaryBar = "PrimaryNavigationBar", SecondaryBar = "SecondaryNavigationBar";
        const string Anywhere = "";   // a nav step that may find its label in any layer
        const int NavTimeoutFrames = 240;

        static Step Nav(string bar, bool optional, params string[] texts) =>
            new Step { Kind = "nav", Bar = bar, Optional = optional, Texts = new List<string>(texts) };

        static Step Element(string name, string type = null, bool optional = false, string within = null) =>
            new Step { Kind = "element", Name = name, Type = type, Optional = optional, Within = within };

        static Step Database(Step step) { step.Database = true; return step; }

        /// <summary>F10: the data that moves week to week. Labels are matched without regard to case.</summary>
        static List<Step> DataRoute() => new List<Step>
        {
            Nav(PrimaryBar, false, "Squad"),
            Nav(SecondaryBar, true, "Overview", "Squad", "Players"),
            new Step { Kind = "view" }, new Step { Kind = "export" },
            new Step { Kind = "newsave" },   // another club or an earlier date: set the old save's files aside now

            Nav(PrimaryBar, false, "Recruitment"),
            Database(Nav(SecondaryBar, true, "Player Database", "Players", "Player Search", "Search")),
            Database(new Step { Kind = "view" }), Database(new Step { Kind = "export" }),

            // Transfer history is a report opened from the Transfers tab's dropdown menu.
            Nav(SecondaryBar, true, "Transfers"),
            Nav(Anywhere, true, "Transfer History"),
            new Step { Kind = "export" },

            Nav(PrimaryBar, false, "Club"),
            Nav(SecondaryBar, true, "Finances", "Finance"),
            new Step { Kind = "export" },
            Nav(Anywhere, true, "Close Dropdown"),   // Finances is a dropdown; do not leave its menu open
        };

        /// <summary>F11: the tactic, with its team instructions and role descriptions.</summary>
        static List<Step> TacticRoute() => new List<Step>
        {
            Nav(PrimaryBar, false, "Tactics"),
            Nav(SecondaryBar, true, "Overview"),
            // Team instructions are listed per phase, and only while that phase is showing.
            Element("team-instructions", "SIButton"),
            Element("IP", "SIButton"), new Step { Kind = "tactic" },
            Element("OOP", "SIButton"), new Step { Kind = "tactic" },
            // Back to the pitch with both roles on each marker, then open every role not yet read.
            Element("team-shape", "SIButton"),
            // The pitch in its shape without the ball, to learn where each player defends from.
            Element("OOP", "SIButton", optional: true), new Step { Kind = "tactic" },
            Element("overview", "SIButton", optional: true),
            new Step { Kind = "roles" },
            new Step { Kind = "export" },
        };

        public class FocusStat { public string Group { get; set; } public string Stat { get; set; } }
        public class Focus
        {
            public string Slot { get; set; }
            public string Name { get; set; }
            public string InPossession { get; set; }
            public string OutOfPossession { get; set; }
            public string OutOfPossessionSlot { get; set; }   // where that slot's player sits without the ball
            public List<FocusStat> Stats { get; set; } = new List<FocusStat>();
            public long? MaxValue { get; set; }
        }
        public class FocusPlan { public string Made { get; set; } public List<Focus> Focuses { get; set; } = new List<Focus>(); }

        static string FocusFile => System.IO.Path.Combine(Paths.BepInExRootPath, "fm-moneyball", "focuses.json");
        const int MaxFocusesPerRun = 3;

        /// <summary>
        /// F9: creates the recruitment focuses the report asks for, one per weak slot, by filling in
        /// the game's own form. It only ever adds focuses; it never edits or deletes one.
        /// </summary>
        static List<Step> FocusRoute(out string problem)
        {
            problem = null;
            FocusPlan plan = null;
            try { plan = System.Text.Json.JsonSerializer.Deserialize<FocusPlan>(System.IO.File.ReadAllText(FocusFile)); }
            catch (Exception e) { Entry.L.LogWarning("Focus plan not read: " + e.Message); }
            if (plan == null) { problem = "No focus plan yet. Open the report page first."; return null; }
            if (plan.Focuses.Count == 0) { problem = "No weak slots, so no focus is needed."; return null; }

            var dump = new Step { Kind = "dump" };
            var steps = new List<Step>();
            const string Tool = "RecruitmentFocusTool";
            foreach (var focus in plan.Focuses.Take(MaxFocusesPerRun))
            {
                // The list of focuses is under the Scouting tab's menu. Once it is showing, as it is after
                // a focus has been skipped or created, there is no need to walk there again.
                var section = Nav(PrimaryBar, false, "Recruitment");
                var scouting = Nav(SecondaryBar, false, "Scouting");
                var list = Nav(Anywhere, true, "Recruitment Focus", "Recruitment Focuses", "Focuses");
                section.SkipIfPanel = scouting.SkipIfPanel = list.SkipIfPanel = Tool;
                steps.Add(section);
                steps.Add(scouting);
                steps.Add(list);
                // A focus with this one's name in the list means it exists already: skip the whole focus.
                var exists = new Step { Kind = "exists", Name = focus.Name };
                steps.Add(exists);
                steps.Add(Nav(Anywhere, false, "Create New Focus"));
                // "Any Position" starts ticked, which greys the pitch out. Untick it first.
                steps.Add(new Step { Kind = "element", Name = "CheckboxDefault", Type = "SICheckBox", Within = "any-position-tactic-selector", OnlyIfDisabled = "pitch-panel" });
                // The pitch has a tab for each phase. A phase's role can only be chosen once a position
                // has been picked on that phase's tab.
                foreach (var (tab, frame, role, spot) in new[] {
                    ("ip-tab-button", "ip-role-selection", focus.InPossession, focus.Slot),
                    ("oop-tab-button", "oop-role-selection", focus.OutOfPossession, focus.OutOfPossessionSlot ?? focus.Slot) })
                {
                    if (string.IsNullOrEmpty(role) && tab != "ip-tab-button") continue;
                    steps.Add(Element(tab, "SIButton"));
                    // The focus list underneath has a pitch of its own, so look only inside the form's.
                    steps.Add(Element(spot, "FMPitchIndicator", within: "pitch-panel"));
                    if (string.IsNullOrEmpty(role)) continue;
                    steps.Add(Element("dropdown-base-regular-row-template-trailing-icon", "SIDropdown", within: frame));
                    // The list only offers roles that exist at that position. If ours is not among them,
                    // choosing "Any" closes the list; left open, it would swallow the click on Next.
                    steps.Add(Nav(Anywhere, true, role, "Any"));
                }
                steps.Add(dump);
                steps.Add(Nav(Anywhere, false, "Next"));
                steps.Add(Nav(Anywhere, false, "Further Details"));
                steps.Add(Nav(Anywhere, false, "Objectives and Stats"));
                foreach (var stat in focus.Stats)
                {
                    steps.Add(Nav(Anywhere, false, "Add"));
                    steps.Add(Nav(Anywhere, false, "Analysis and Stats"));
                    steps.Add(Nav(Anywhere, false, stat.Group));
                    steps.Add(Nav(Anywhere, true, stat.Stat));
                    steps.Add(Nav(Anywhere, true, "Close Dropdown"));   // only still there if the stat was not listed
                }
                if (focus.MaxValue.HasValue)
                {
                    steps.Add(Nav(Anywhere, false, "Conditions"));
                    steps.Add(Nav(Anywhere, false, "Add Condition"));
                    steps.Add(Nav(Anywhere, false, "Transfer Value"));
                    // Putting the number straight into the box changes the text but not the condition, so it
                    // is typed instead: click the box, replace what is there, press Enter.
                    // The first click on a new condition's box opens a list of amounts. Once that is
                    // dismissed, by clicking the row's label, the next click lets the figure be typed.
                    steps.Add(Element("combobox", "FMCombobox"));
                    steps.Add(Nav(Anywhere, false, "Transfer Value"));
                    steps.Add(Element("combobox", "FMCombobox"));
                    steps.Add(new Step { Kind = "keys", Value = focus.MaxValue.Value.ToString() });
                }
                steps.Add(dump);
                steps.Add(Nav(Anywhere, false, "Confirm"));
                steps.Add(dump);
                exists.SkipTo = steps.Count;
            }
            return steps;
        }

        /// <summary>
        /// F6: the Data Hub, the team's figures against the league. Pressed every few weeks, like F11
        /// after a change of tactic, since a team's numbers move slowly.
        /// </summary>
        static List<Step> DataHubRoute()
        {
            const string Hub = "Data Hub", Card = "OnThePitchSpiderGraphCard";
            Step Capture(string panel, string label) => new Step { Kind = "capture", Name = panel, Value = label };
            var steps = new List<Step>
            {
                // Results first: how the team is doing lately, which the season's averages hide.
                Nav(PrimaryBar, false, "Portal"), Nav(SecondaryBar, false, "Calendar"),
                new Step { Kind = "nav", Bar = "CalendarTool", Texts = new List<string> { "Fixtures" } },
                Capture("CalendarTool", "Fixtures"),
                // The dressing room: morale and cohesion, which no tactical figure shows.
                Nav(PrimaryBar, false, "Squad"), Nav(SecondaryBar, false, "Dynamics"),
                Element("EndTutorialButton", optional: true),   // the game explains this screen the first time
                Capture("SquadAtmosphereCard", "Dynamics"),
                Nav(PrimaryBar, false, "Tactics"), Nav(SecondaryBar, false, "Data Hub"),
                Nav(Anywhere, false, "Key Findings"), Capture(Hub, "KeyFindings"),
            };
            // Each card opens to show the league average beside every figure.
            foreach (string card in new[] { "GeneralPerformance", "TeamAttacking ", "TeamDefending" })
            {
                steps.Add(Element(card));
                steps.Add(Capture(Card, card.Trim()));
                steps.Add(Element("close-button", within: Card));
            }
            // Before the season starts the Data Hub has no goals to analyse, so these are read only if they are there.
            steps.Add(Nav(Anywhere, true, "Goal Analysis"));
            foreach (string tab in new[] { "Goals", "Assists", "Positions" })
            {
                steps.Add(Nav(Anywhere, true, tab));
                var read = Capture(Hub, tab);
                read.Optional = true;
                steps.Add(read);
            }
            steps.Add(Nav(Anywhere, false, "Key Findings"));
            return steps;
        }

        const string Floating = "FloatingElement", HubPage = "Data Hub";

        static Step TickBox(string label) =>
            new Step { Kind = "nav", Bar = Floating, Texts = new List<string> { label }, Dx = -12 };

        /// <summary>F6 after the figures: every Team Analytics chart, opened full size and read.</summary>
        static List<Step> ChartsRoute() => new List<Step>
        {
            Nav(PrimaryBar, false, "Tactics"), Nav(SecondaryBar, false, "Data Hub"),
            Nav(HubPage, false, "Team Analytics"), Nav(HubPage, false, "Choose Visuals"),
            new Step { Kind = "chartplan" },
        };

        static void CollectByType(VisualElement ve, string type, List<VisualElement> found)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            if (Ui.TypeName(ve) == type) found.Add(ve);
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) CollectByType(child, type, found);
            }
        }

        static List<VisualElement> FloatingLayers()
        {
            var layers = new List<VisualElement>();
            foreach (var root in PanelRoots()) Ui.CollectByName(root, Floating, layers);
            return layers;
        }

        static string FirstText(VisualElement ve)
        {
            var labels = new List<VisualElement>();
            CollectTextElements(ve, labels);
            return labels.Count == 0 ? "" : Ui.Clean(labels[0].TryCast<TextElement>().text);
        }

        /// <summary>The headings in the open list of charts.</summary>
        static List<string> ChartGroups()
        {
            var names = new List<string>();
            foreach (var layer in FloatingLayers())
            {
                var groups = new List<VisualElement>();
                CollectByType(layer, "SICheckBoxGroup", groups);
                foreach (var group in groups)
                {
                    string name = FirstText(group);
                    if (name.Length > 0 && !names.Contains(name)) names.Add(name);
                }
            }
            return names;
        }

        /// <summary>The titles of the chart tiles the page is showing.</summary>
        static List<string> ChartTiles()
        {
            var titles = new List<string>();
            foreach (var root in PanelRoots())
            {
                var pages = new List<VisualElement>();
                Ui.CollectByName(root, HubPage, pages);
                foreach (var page in pages)
                {
                    var labels = new List<VisualElement>();
                    CollectTextElements(page, labels);
                    foreach (var label in labels)
                    {
                        if (label.name != "title-text") continue;
                        string title = Ui.Clean(label.TryCast<TextElement>().text);
                        if (title.Length > 0 && !titles.Contains(title)) titles.Add(title);
                    }
                }
            }
            return titles;
        }

        int _tries;
        string _tilesBefore = "";

        enum Mode { Idle, Playing }
        enum Phase { Find, Press, Release, Settle }

        const string TacticsPanel = "TacticalPlannerTool", RolePickerPanel = "PlayerInstructionRoleEditCard";
        const int OptionalTimeoutFrames = 90;

        static string SeenFile => System.IO.Path.Combine(Paths.BepInExRootPath, "fm-moneyball", "roles-seen.json");
        HashSet<string> _seenRoles;

        Mode _mode = Mode.Idle;
        string _doneMessage;           // what to say at the end, when it is not a data run
        bool _missed;                  // the last optional menu item was not there, so the read after it is skipped
        bool _dataRun;                 // F10, not F11: only a data run tidies older exports
        bool _fullRun;                 // Shift was held with F10: read the player database however recent it is
        string _gameDate;
        HashSet<string> _filesBefore;
        List<Step> _steps = new List<Step>();
        readonly Dictionary<int, bool> _keys = new Dictionary<int, bool>();
        Label _banner;

        int _index;
        Phase _phase;
        int _frames;
        int _stable;
        long _lastSignature;
        Vector2 _clickAt;

        public bool Playing => _mode == Mode.Playing;

        bool Pressed(int key)
        {
            bool down = Application.isFocused && (GetAsyncKeyState(key) & 0x8000) != 0;
            _keys.TryGetValue(key, out bool was);
            _keys[key] = down;
            return down && !was;
        }

        // ---- The debug link. F7 turns it on and off. While it is on, steps written to a request file
        // are played like any other route and the outcome is written back, so screens can be walked
        // and recorded from outside the game without anyone pressing keys. Nothing listens while it is off.
        public class RemoteRequest { public string Id { get; set; } public List<Step> Steps { get; set; } = new List<Step>(); }
        static string RemoteDir => System.IO.Path.Combine(Paths.BepInExRootPath, "fm-moneyball", "remote");
        static string RemoteOnFile => System.IO.Path.Combine(RemoteDir, "on");
        static string RemoteRequestFile => System.IO.Path.Combine(RemoteDir, "request.json");
        static string RemoteResponseFile => System.IO.Path.Combine(RemoteDir, "response.json");
        string _remoteId;
        int _remotePoll;

        public bool RemoteOn => System.IO.File.Exists(RemoteOnFile);   // a file, so a hot reload keeps it on

        public void ToggleRemote()
        {
            System.IO.Directory.CreateDirectory(RemoteDir);
            if (RemoteOn)
            {
                System.IO.File.Delete(RemoteOnFile);
                Banner("Debug link off.", 240);
            }
            else
            {
                System.IO.File.WriteAllText(RemoteOnFile, DateTime.Now.ToString("s"));
                Banner("Debug link on: the screens can now be walked from outside. F7 turns it off.", 600);
            }
            Entry.L.LogInfo("Debug link " + (RemoteOn ? "on" : "off") + ".");
        }

        void PollRemote()
        {
            if (++_remotePoll % 20 != 0 || !Application.isFocused || !RemoteOn || !System.IO.File.Exists(RemoteRequestFile)) return;
            RemoteRequest request = null;
            try
            {
                request = System.Text.Json.JsonSerializer.Deserialize<RemoteRequest>(System.IO.File.ReadAllText(RemoteRequestFile),
                    new System.Text.Json.JsonSerializerOptions { PropertyNameCaseInsensitive = true });
            }
            catch (Exception e) { Entry.L.LogWarning("Debug link: request not read: " + e.Message); }
            try { System.IO.File.Delete(RemoteRequestFile); } catch { }
            if (request == null || request.Steps.Count == 0) return;
            foreach (var step in request.Steps) step.Texts ??= new List<string>();
            // A whole route can be asked for by name, to run it as its key would.
            if (request.Steps[0].Kind == "route")
                request.Steps = request.Steps[0].Value == "charts" ? ChartsRoute() : DataHubRoute();
            StartPlaying(true);
            _steps = request.Steps;
            _remoteId = request.Id;
            _doneMessage = "Debug link: done.";
            Begin();
        }

        void AnswerRemote(string message)
        {
            var answer = new Dictionary<string, object>
            {
                ["Id"] = _remoteId, ["Message"] = message, ["Completed"] = _index >= _steps.Count,
                ["Step"] = _index + 1, ["Steps"] = _steps.Count,
            };
            _remoteId = null;
            try { System.IO.File.WriteAllText(RemoteResponseFile, System.Text.Json.JsonSerializer.Serialize(answer)); }
            catch (Exception e) { Entry.L.LogWarning("Debug link: answer not written: " + e.Message); }
        }

        public void Update(TableExporter exporter)
        {
            bool data = Pressed(VK_F10), tactic = Pressed(VK_F11), escape = Pressed(VK_ESCAPE);
            if (_mode == Mode.Idle) PollRemote();

            bool probe = Pressed(VK_F9), hub = Pressed(VK_F6);
            if (_mode == Mode.Idle)
            {
                if (data || tactic)
                {
                    StartPlaying(tactic);
                    // The Data Hub's figures take about fifteen seconds, so every data run ends with them.
                    if (!tactic) _steps.AddRange(DataHubRoute());
                }
                else if (hub)
                {
                    StartPlaying(true);
                    _steps = DataHubRoute();
                    _steps.AddRange(ChartsRoute());
                    _doneMessage = "Data Hub collected. The report page will update by itself.";
                    Begin();
                }
                else if (probe)
                {
                    var route = FocusRoute(out string problem);
                    if (route == null) { Banner(problem, 360); Entry.L.LogInfo(problem); return; }
                    StartPlaying(true);
                    _steps = route;
                    _doneMessage = "Recruitment focuses are up to date.";
                    Begin();
                }
                return;
            }
            if (data || tactic || escape || !Application.isFocused)
            {
                exporter.Cancel();   // a table being read stops too, and is put back where it was
                Stop("Stopped at step " + (_index + 1) + " of " + _steps.Count + ".");
                return;
            }
            try { Play(exporter); }
            catch (Exception e) { Entry.L.LogError("Tour failed: " + e); Stop("Data collection failed, see the log."); }
        }

        void StartPlaying(bool tacticOnly)
        {
            _steps = tacticOnly ? TacticRoute() : DataRoute();
            _dataRun = !tacticOnly;
            _fullRun = (GetAsyncKeyState(0x10) & 0x8000) != 0;
            _gameDate = GameDate();
            _filesBefore = Tidy.Snapshot();
            _mode = Mode.Playing;
            _index = 0;
            Begin();
            Entry.L.LogInfo("Tour started: " + _steps.Count + " steps.");
        }

        void Begin()
        {
            _frames = 0;
            _stable = 0;
            _lastSignature = -1;
            _phase = Phase.Find;
            var step = _steps[_index];
            _tries = 0;
            if (step.Dx != 0) _tilesBefore = string.Join("|", ChartTiles());
            Banner("Collecting data, step " + (_index + 1) + " of " + _steps.Count + ": " +
                   (step.Kind == "nav" ? "open " + step.Texts[0]
                    : step.Kind == "element" ? "select " + step.Name
                    : step.Kind == "role" ? "read the " + step.Slot + " " + step.Phase + " role"
                    : step.Kind == "roles" ? "check roles" : step.Kind) + ". Esc to stop.");
        }

        void Next()
        {
            _index++;
            if (_index >= _steps.Count)
            {
                if (_dataRun)
                {
                    try { Tidy.AfterDataRun(_gameDate, _filesBefore); }
                    catch (Exception e) { Entry.L.LogError("Tidy failed: " + e); }
                }
                try { Tidy.DataHub(); } catch (Exception e) { Entry.L.LogError("Tidy failed: " + e); }
                Stop(_doneMessage ?? "Data collected. The report page will update by itself.");
                _doneMessage = null;
            }
            else Begin();
        }

        /// <summary>The in-game date from the top bar, e.g. "8/8/2026"; empty when it cannot be read.</summary>
        string GameDate()
        {
            foreach (var root in PanelRoots())
            {
                var hits = new List<VisualElement>();
                Ui.CollectByName(root, "Month", hits);
                foreach (var hit in hits)
                {
                    string text = Ui.Clean(hit.TryCast<TextElement>()?.text ?? "");
                    if (text.Split('/').Length == 3) return text;
                }
            }
            return "";
        }

        void Stop(string message)
        {
            _mode = Mode.Idle;
            Entry.L.LogInfo(message);
            Banner(message, 360);
            if (_remoteId != null) AnswerRemote(message);
        }

        void Play(TableExporter exporter)
        {
            var step = _steps[_index];
            _frames++;

            if (step.Kind == "newsave")
            {
                try { Tidy.NewSave(_gameDate, _filesBefore); } catch (Exception e) { Entry.L.LogError("Tidy failed: " + e); }
                // Thousands of players take minutes to read and change little in a week, so the
                // database is read about once a month. Holding Shift with F10 reads it regardless.
                bool forced = (GetAsyncKeyState(0x10) & 0x8000) != 0 || _fullRun;
                try
                {
                    if (!forced && !Tidy.DatabaseDue(_gameDate))
                    {
                        _steps.RemoveAll(other => other.Database);
                        Entry.L.LogInfo("Player database read within the last four weeks: skipped. Hold Shift with F10 to read it now.");
                    }
                }
                catch (Exception e) { Entry.L.LogError("Database check failed: " + e); }
                Next();
                return;
            }
            if (step.Kind == "view")
            {
                if (_frames == 1) ViewInstaller.Run();
                if (Settled()) Next();
                return;
            }
            if (step.Kind == "capture")
            {
                // A card can take a moment to open, so look a few times before giving up.
                if (step.Optional && _missed) { _missed = false; Next(); return; }   // the page it reads never opened
                if (_frames % 10 != 1) return;
                if (PanelCapture.Write(step.Name, step.Value)) { _phase = Phase.Settle; _frames = 0; Next(); }
                else if (_frames > 120)
                {
                    if (step.Optional) Next();
                    else Stop("Could not read " + step.Value + ". Stopped.");
                }
                return;
            }
            if (step.Kind == "chartplan")
            {
                if (_frames < 20) return;   // let the list of charts open
                var groups = ChartGroups();
                if (groups.Count == 0) { Stop("Could not read the list of charts. Stopped."); return; }
                // With nothing ticked the page shows its usual few charts; ticking a heading shows that
                // heading's charts instead. So each heading is ticked, its charts read, and unticked again.
                var more = new List<Step>();
                foreach (string group in groups)
                {
                    more.Add(TickBox(group));
                    more.Add(Nav(HubPage, false, "Team Analytics"));   // a click outside shuts the list
                    more.Add(new Step { Kind = "chartqueue", Value = group });
                    more.Add(Nav(HubPage, false, "Choose Visuals"));
                    more.Add(TickBox(group));
                }
                more.Add(Nav(HubPage, false, "Team Analytics"));
                _steps.InsertRange(_index + 1, more);
                Next();
                return;
            }
            if (step.Kind == "chartqueue")
            {
                if (_frames < 30) return;   // let the page redraw its tiles
                var more = new List<Step>();
                foreach (string title in ChartTiles())
                {
                    if (title == "TEAM ANALYTICS") continue;   // a tile of links, not a chart
                    more.Add(new Step { Kind = "nav", Bar = HubPage, Texts = new List<string> { title }, Name = "title-text", Optional = true });
                    more.Add(new Step { Kind = "capture", Name = "ScatterGraphCard|OnThePitchSpiderGraphCard", Value = "Chart-" + step.Value + "-" + title, Optional = true });
                    more.Add(Element("close-button", optional: true));
                }
                Entry.L.LogInfo("Charts under " + step.Value + ": " + more.Count / 3);
                _steps.InsertRange(_index + 1, more);
                Next();
                return;
            }
            if (step.Kind == "dump")
            {
                // Dumps are named to the second, so each one waits long enough to get a name of its own.
                if (_frames == 1) ScreenProbe.Run();
                if (_frames > 90) Next();
                return;
            }
            if (step.SkipIfPanel != null && _phase == Phase.Find && _frames == 1 && PanelShowing(step.SkipIfPanel))
            {
                Next();
                return;
            }
            if (step.Kind == "exists")
            {
                if (_frames < 20) return;   // let the list of focuses fill in
                if (TextShowing(step.Name))
                {
                    Entry.L.LogInfo("Focus " + step.Name + " exists already; skipped.");
                    _index = step.SkipTo - 1;
                }
                Next();
                return;
            }
            if (step.Kind == "keys")
            {
                // One key every few frames: select all, the digits, then Enter.
                const int Gap = 4, VK_CONTROL = 0x11, VK_A = 0x41, VK_RETURN = 0x0D;
                int at = _frames / Gap, last = step.Value.Length + 1;
                if (_frames % Gap != 0 || at < 1) return;
                if (at == 1) { keybd_event(VK_CONTROL, 0, 0, UIntPtr.Zero); Tap(VK_A); keybd_event(VK_CONTROL, 0, 2, UIntPtr.Zero); }
                else if (at <= last) Tap((byte)step.Value[at - 2]);   // '0'..'9' are their own key codes
                else if (at == last + 1) Tap(VK_RETURN);
                else if (at > last + 8) Next();
                return;
            }
            if (step.Kind == "set")
            {
                // The box can take a moment to appear after the click before it, so keep looking for a while.
                if (_phase == Phase.Find)
                {
                    if (_frames % 10 != 1) return;
                    if (TrySetField(step)) { _phase = Phase.Settle; _frames = 0; }
                    else if (_frames > OptionalTimeoutFrames)
                    {
                        Entry.L.LogWarning("Tour: no " + step.Type + " on screen to set to " + step.Value + ".");
                        Next();
                    }
                    return;
                }
                if (_frames > 30) Next();
                return;
            }
            if (step.Kind == "roles")
            {
                ExpandRoles();
                Next();
                return;
            }
            if (step.Kind == "tactic")
            {
                if (_frames == 1)
                {
                    TacticExporter.TryExport(DateTime.Now.ToString("yyyyMMdd-HHmmss-fff"));
                    if (step.RoleKey != null) MarkRoleSeen(step);
                }
                if (_frames > 5) Next();
                return;
            }
            if (step.Kind == "export")
            {
                if (_frames == 1) { exporter.StartExport(); return; }
                if (!exporter.Busy && _frames > 20) Next();
                return;
            }

            if (step.OnlyIfDisabled != null && _phase == Phase.Find && _frames == 1 && !IsDisabled(step.OnlyIfDisabled))
            {
                Next();
                return;
            }

            switch (_phase)
            {
                case Phase.Find:
                    if (_frames % 10 != 1) return;
                    if (step.Kind == "nav")
                    {
                        if (TryLocateNav(step, out _clickAt, out bool alreadyOpen))
                        {
                            _missed = false;
                            if (alreadyOpen) { Next(); return; }
                            MoveCursor(_clickAt);
                            _phase = Phase.Press;
                            _frames = 0;
                        }
                        else if (_frames > NavTimeoutFrames)
                        {
                            string seen = string.Join(", ", BarTexts(step.Bar));
                            Entry.L.LogWarning("Tour: none of [" + string.Join(", ", step.Texts) + "] found in " + step.Bar + ". It shows: " + seen);
                            if (step.Optional) { _missed = true; Next(); }
                            else
                            {
                                try { ScreenProbe.Run(); } catch { }   // what was on screen instead, for the next fix
                                Stop("Could not find " + step.Texts[0] + " in the menu. Tour stopped.");
                            }
                        }
                        return;
                    }
                    if (step.Kind == "element" || step.Kind == "role")
                    {
                        bool located = step.Kind == "role" ? TryLocateRole(step, out _clickAt) : TryLocateElement(step, out _clickAt);
                        if (located)
                        {
                            MoveCursor(_clickAt);
                            _phase = Phase.Press;
                            _frames = 0;
                        }
                        else if (_frames > (step.Optional ? OptionalTimeoutFrames : NavTimeoutFrames))
                        {
                            string what = step.Kind == "role" ? step.Slot + " " + step.Phase + " role" : step.Name;
                            Entry.L.LogWarning("Tour: could not find " + what + " on screen.");
                            if (step.Optional) Next();
                            else Stop("Could not find " + what + ". Tour stopped.");
                        }
                        return;
                    }
                    break;
                case Phase.Press:
                    if (_frames < 4) return;
                    mouse_event(MOUSE_LEFTDOWN, 0, 0, 0, UIntPtr.Zero);
                    _phase = Phase.Release;
                    _frames = 0;
                    break;
                case Phase.Release:
                    if (_frames < 3) return;
                    mouse_event(MOUSE_LEFTUP, 0, 0, 0, UIntPtr.Zero);
                    _phase = Phase.Settle;
                    _frames = 0;
                    break;
                case Phase.Settle:
                    if (!Settled()) break;
                    // A tick box does not always take the first click. The page's tiles change when it does.
                    if (step.Dx != 0 && _tries++ < 3 && string.Join("|", ChartTiles()) == _tilesBefore)
                    {
                        _phase = Phase.Find;
                        _frames = 0;
                        break;
                    }
                    Next();
                    break;
            }
        }

        /// <summary>True once the text on screen has stopped changing, so the next step sees a loaded screen.</summary>
        bool Settled()
        {
            if (_frames > SettleMaxFrames) return true;
            if (_frames % SettleCheckEvery != 0) return false;
            long signature = 17;
            foreach (var root in PanelRoots()) Sign(root, ref signature);
            _stable = signature == _lastSignature ? _stable + 1 : 0;
            _lastSignature = signature;
            return _frames >= SettleMinFrames && _stable >= SettleStableChecks;
        }

        void Sign(VisualElement ve, ref long signature)
        {
            if (ve == _banner || !ve.areAncestorsAndSelfDisplayed) return;
            var text = ve.TryCast<TextElement>();
            if (text != null && text.text != null) signature = signature * 31 + text.text.GetHashCode();
            int n = ve.hierarchy.childCount;
            signature = signature * 31 + n;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) Sign(child, ref signature);
            }
        }

        // ---------------------------------------------------------------- tactics screen

        /// <summary>Queues a visit to each role on the pitch whose description has not been read before.</summary>
        void ExpandRoles()
        {
            if (_seenRoles == null)
            {
                _seenRoles = new HashSet<string>();
                try { if (File.Exists(SeenFile)) _seenRoles = JsonSerializer.Deserialize<HashSet<string>>(File.ReadAllText(SeenFile)); }
                catch { }
            }

            var added = new List<Step>();
            foreach (var root in PanelRoots())
            {
                var panels = new List<VisualElement>();
                Ui.CollectByName(root, TacticsPanel, panels);
                if (panels.Count == 0) continue;
                var indicators = new List<VisualElement>();
                Ui.CollectByType(panels[0], "FMPitchIndicator", indicators);
                foreach (var indicator in indicators)
                {
                    var positions = new List<VisualElement>();
                    Ui.CollectByType(indicator, "FMPitchPosition", positions);
                    if (positions.Count == 0) continue;
                    foreach (string phase in new[] { "IP", "OOP" })
                    {
                        string role = Ui.FirstText(Ui.FindByName(positions[0], phase));
                        string key = indicator.name + "|" + phase + "|" + role;
                        if (string.IsNullOrEmpty(role) || _seenRoles.Contains(key)) continue;
                        added.Add(new Step { Kind = "role", Slot = indicator.name, Phase = phase, Optional = true });
                        added.Add(new Step { Kind = "tactic", RoleKey = key });
                        added.Add(Element("close-button", optional: true, within: RolePickerPanel));
                    }
                }
                break;
            }
            _steps.InsertRange(_index + 1, added);
            Entry.L.LogInfo("Tour: " + (added.Count / 3) + " role description(s) to read.");
        }

        /// <summary>Remembers a role as read, but only if its description really was on screen.</summary>
        void MarkRoleSeen(Step step)
        {
            bool open = false;
            foreach (var root in PanelRoots())
            {
                var hits = new List<VisualElement>();
                Ui.CollectByName(root, "TacticsRoleDetails", hits);
                if (hits.Count > 0) { open = true; break; }
            }
            if (!open)
            {
                Entry.L.LogWarning("Tour: the role description did not open for " + step.RoleKey + ".");
                return;
            }
            _seenRoles.Add(step.RoleKey);
            File.WriteAllText(SeenFile, JsonSerializer.Serialize(_seenRoles));
        }

        bool TryLocateRole(Step step, out Vector2 pixel)
        {
            pixel = default;
            foreach (var root in PanelRoots())
            {
                var indicators = new List<VisualElement>();
                Ui.CollectByName(root, step.Slot, indicators);
                foreach (var indicator in indicators)
                {
                    if (Ui.TypeName(indicator) != "FMPitchIndicator") continue;
                    var label = Ui.FindByName(indicator, step.Phase);
                    if (label == null || !label.areAncestorsAndSelfDisplayed) continue;
                    Rect bound = label.worldBound;
                    if (bound.width < 1f || bound.height < 1f) continue;
                    pixel = bound.center * Scale(root);
                    return true;
                }
            }
            return false;
        }

        /// <summary>Puts a value straight into a text or number box, as if it had been typed and confirmed.</summary>
        static bool TrySetField(Step step)
        {
            foreach (var root in PanelRoots())
            {
                var hits = new List<VisualElement>();
                Ui.CollectByType(root, step.Type, hits);
                foreach (var hit in hits)
                {
                    if (!hit.areAncestorsAndSelfDisplayed) continue;
                    var number = hit.TryCast<LongField>();
                    if (number != null) { number.value = long.Parse(step.Value); return true; }
                    var text = hit.TryCast<TextField>();
                    if (text != null) { text.value = step.Value; return true; }
                }
            }
            return false;
        }

        static bool PanelShowing(string name)
        {
            foreach (var root in PanelRoots())
            {
                var hits = new List<VisualElement>();
                Ui.CollectByName(root, name, hits);
                foreach (var hit in hits)
                    if (hit.ClassListContains("panel--visible")) return true;
            }
            return false;
        }

        static bool TextShowing(string wanted)
        {
            foreach (var root in PanelRoots())
            {
                var labels = new List<VisualElement>();
                CollectTextElements(root, labels);
                foreach (var label in labels)
                    if (label.areAncestorsAndSelfDisplayed && string.Equals(Ui.Clean(label.TryCast<TextElement>().text), wanted, StringComparison.OrdinalIgnoreCase)) return true;
            }
            return false;
        }

        static void Tap(byte key)
        {
            keybd_event(key, 0, 0, UIntPtr.Zero);
            keybd_event(key, 0, 2, UIntPtr.Zero);
        }

        static bool IsDisabled(string name)
        {
            foreach (var root in PanelRoots())
            {
                var hits = new List<VisualElement>();
                Ui.CollectByName(root, name, hits);
                foreach (var hit in hits)
                    if (hit.ClassListContains("unity-disabled")) return true;
            }
            return false;
        }

        bool TryLocateElement(Step step, out Vector2 pixel)
        {
            pixel = default;
            foreach (var root in PanelRoots())
            {
                var scopes = new List<VisualElement>();
                if (string.IsNullOrEmpty(step.Within)) scopes.Add(root);
                else Ui.CollectByName(root, step.Within, scopes);
                foreach (var scope in scopes)
                {
                    var hits = new List<VisualElement>();
                    Ui.CollectByName(scope, step.Name, hits);
                    foreach (var hit in hits)
                    {
                        if (!string.IsNullOrEmpty(step.Type) && Ui.TypeName(hit) != step.Type) continue;
                        if (!hit.areAncestorsAndSelfDisplayed) continue;   // the same name can exist on a hidden tab
                        Rect bound = hit.worldBound;
                        if (bound.width < 1f || bound.height < 1f) continue;
                        pixel = bound.center * Scale(root);
                        return true;
                    }
                }
            }
            return false;
        }

        /// <summary>Finds a menu label in the named bar. alreadyOpen is set when that tab is the active one.</summary>
        bool TryLocateNav(Step step, out Vector2 pixel, out bool alreadyOpen)
        {
            pixel = default;
            alreadyOpen = false;
            foreach (var root in PanelRoots())
            {
                var bars = new List<VisualElement>();
                if (step.Bar == Anywhere) bars.Add(root);   // a dropdown's menu opens in a layer of its own
                else Ui.CollectByName(root, step.Bar, bars);
                foreach (var bar in bars)
                {
                    var labels = new List<VisualElement>();
                    CollectTextElements(bar, labels);
                    foreach (string wanted in step.Texts)
                    {
                        bool found = false;
                        foreach (var label in labels)
                        {
                            if (!string.Equals(Ui.Clean(label.TryCast<TextElement>().text), wanted, StringComparison.OrdinalIgnoreCase)) continue;
                            if (label.name == "MainTabText") continue;   // the section title beside the tabs, not a tab
                            if (!string.IsNullOrEmpty(step.Name) && label.name != step.Name) continue;
                            if (!label.areAncestorsAndSelfDisplayed) continue;   // a screen left behind can keep its labels
                            Rect bound = label.worldBound;
                            if (bound.width < 1f || bound.height < 1f) continue;
                            float scale = Scale(root);
                            pixel = new Vector2((step.Dx != 0 ? bound.xMin + step.Dx : bound.center.x) * scale, bound.center.y * scale);
                            alreadyOpen = step.Bar == SecondaryBar && IsActiveTab(label);
                            found = true;
                            // In a named bar the first match is the tab. Anywhere, the same words can sit on
                            // the screen underneath as well as in an open menu; the menu is drawn later.
                            if (step.Bar != Anywhere) return true;
                        }
                        if (found) return true;
                    }
                }
            }
            return false;
        }

        /// <summary>The game marks the open secondary tab with an "active-true" style class a few levels up.</summary>
        static bool IsActiveTab(VisualElement label)
        {
            var look = label.parent;
            for (int up = 0; up < 5 && look != null; up++, look = look.parent)
            {
                try
                {
                    var classes = look.GetClassesForIteration();
                    for (int i = 0; i < classes.Count; i++)
                        if (classes[i].EndsWith("active-true")) return true;
                }
                catch { }
            }
            return false;
        }

        List<string> BarTexts(string barName)
        {
            var texts = new List<string>();
            if (barName == Anywhere) return texts;
            foreach (var root in PanelRoots())
            {
                var bars = new List<VisualElement>();
                Ui.CollectByName(root, barName, bars);
                foreach (var bar in bars) texts.AddRange(Ui.Texts(bar));
            }
            return texts;
        }

        static void CollectTextElements(VisualElement ve, List<VisualElement> found)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            if (ve.TryCast<TextElement>() != null) found.Add(ve);
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) CollectTextElements(child, found);
            }
        }

        // ---------------------------------------------------------------- screen and mouse

        /// <summary>The root of each separate UI panel currently showing something.</summary>
        static List<VisualElement> PanelRoots()
        {
            var roots = new List<VisualElement>();
            var seen = new HashSet<IntPtr>();
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root == null || root.childCount == 0 || root.panel == null) continue;
                VisualElement tree = root.panel.visualTree;
                if (tree != null && seen.Add(tree.Pointer)) roots.Add(tree);
            }
            return roots;
        }

        /// <summary>Window pixels per UI unit: the game scales its UI to the window.</summary>
        static float Scale(VisualElement root)
        {
            float width = root.worldBound.width;
            return width > 1f ? Screen.width / width : 1f;
        }

        static void MoveCursor(Vector2 windowPixel)
        {
            var point = new POINT { X = Mathf.RoundToInt(windowPixel.x), Y = Mathf.RoundToInt(windowPixel.y) };
            ClientToScreen(GetForegroundWindow(), ref point);
            SetCursorPos(point.X, point.Y);
            mouse_event(MOUSE_MOVE, 0, 0, 0, UIntPtr.Zero);   // a zero move makes the game notice the new position
        }

        // ---------------------------------------------------------------- on-screen message

        int _bannerFrames = -1;

        /// <summary>Shows a line at the top of the screen; with frames set it clears itself.</summary>
        void Banner(string message, int frames = -1)
        {
            try
            {
                if (_banner == null || _banner.panel == null)
                {
                    var roots = PanelRoots();
                    if (roots.Count == 0) return;
                    _banner = new Label();
                    _banner.pickingMode = PickingMode.Ignore;
                    _banner.style.position = Position.Absolute;
                    _banner.style.top = 6f;
                    _banner.style.left = 6f;
                    _banner.style.paddingLeft = 12f; _banner.style.paddingRight = 12f;
                    _banner.style.paddingTop = 6f; _banner.style.paddingBottom = 6f;
                    _banner.style.fontSize = 16f;
                    _banner.style.color = new StyleColor(Color.white);
                    _banner.style.backgroundColor = new StyleColor(new Color(0.07f, 0.25f, 0.45f, 0.95f));
                    roots[roots.Count - 1].Add(_banner);
                }
                _banner.text = message;
                _banner.style.display = DisplayStyle.Flex;
                _banner.BringToFront();
                _bannerFrames = frames;
            }
            catch (Exception e) { Entry.L.LogWarning("Could not show the tour message: " + e.Message); }
        }

        public void TickBanner()
        {
            if (_bannerFrames < 0 || _banner == null) return;
            if (--_bannerFrames == 0) try { _banner.style.display = DisplayStyle.None; } catch { }
        }

        public void Dispose()
        {
            try { _banner?.RemoveFromHierarchy(); } catch { }
        }
    }
}
