using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using BepInEx;
using SI.Bindable;
using UnityEngine;
using UnityEngine.UIElements;
using Il2CppList = Il2CppSystem.Collections.Generic;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// On F8, saves a custom view called "Moneyball" for each table on screen, using the game's own
    /// custom view system. The view holds identity and cost columns plus per-90 and ratio stats,
    /// so one export carries everything the analysis needs.
    /// </summary>
    public static class ViewInstaller
    {
        public const string ViewName = "Moneyball";

        // Kept from the table's first built-in view so rows still show who the player is.
        static readonly HashSet<string> IdentityColumns = new HashSet<string>
        {
            "inf-team", "inf", "inf-recruitment", "portrait-name", "name",
        };

        // Columns a given table does not offer are skipped, so one list serves squad, search and shortlist tables.
        static readonly string[] Wanted =
        {
            // Who and how much
            "unique-id", "position", "secondary-position", "age", "nation", "club", "club-division",
            "height", "preferred-foot", "personality",
            "wage", "contract-expiry-date", "transfer-value",
            // What the scouts know
            "scouted-best-position", "scouted-best-role", "recommendation", "knowledge",
            "scouted-min-value", "scouted-max-value", "scouted-min-wage", "scouted-max-wage",
            "days-since-last-scouted",
            // Sample size
            "stats-minutes", "stats-overall-appearances", "stats-starting-appearances", "average-rating",
            // Shooting
            "stats-goals-per90", "non-penalty-expected-goals-per90", "expected-goals-per90",
            "expected-goals-overperformance", "chalkboard-stats-shots-per90",
            "chalkboard-stats-shots-on-target-ratio", "chalkboard-stats-expected-goals-per-shot",
            "chalkboard-stats-converstion-rate",
            // Creating
            "chalkboard-stats-assists-per90", "expected-assists-per90", "chalkboard-stats-key-passes-per90",
            "chalkboard-stats-open-play-key-passes-per90", "chalkboard-stats-chances-created-per90",
            "chalkboard-stats-clear-cut-chances-created",
            "chalkboard-stats-open-play-crosses-attempted-per90",
            "chalkboard-stats-open-play-crosses-completion-ratio",
            // Progression and retention
            "chalkboard-stats-passes-attempted-per90", "chalkboard-stats-pass-completion-ratio",
            "chalkboard-stats-progressive-passes-per90", "chalkboard-stats-dribbles-made-per90",
            "chalkboard-stats-possession-lost-per90",
            // Pressing and defending
            "chalkboard-stats-pressures-attempted-per90", "chalkboard-stats-pressures-completed-per90",
            "chalkboard-stats-possession-won-per90", "chalkboard-stats-tackles-completed-per90",
            "chalkboard-stats-tackle-completion-ratio", "chalkboard-stats-key-tackles-per90",
            "chalkboard-stats-interceptions-per90", "chalkboard-stats-blocks-per90",
            "chalkboard-stats-shots-blocked-defending-per90", "chalkboard-stats-clearances-per90",
            // Aerial
            "chalkboard-stats-headers-attempted-per90", "chalkboard-stats-headers-won-per90",
            "chalkboard-stats-headers-won-ratio", "chalkboard-stats-key-headers-per90",
            // Work rate
            "chalkboard-stats-distance-covered-per90", "chalkboard-stats-sprints-per90",
            // Discipline and errors
            "stats-fouls-made", "stats-fouls-against", "yellow-cards", "stats-red-cards",
            "chalkboard-stats-mistakes-leading-to-goal", "chalkboard-stats-offsides",
            // Goalkeeping
            "chalkboard-stats-save-ratio", "chalkboard-stats-expected-save-percentage",
            "chalkboard-stats-expected-goals-prevented-per90", "stats-total-saves-per90",
            "stats-conceded-per90", "stats-clean-sheets-per90",
            // Attributes: what a player can do, known before a ball is kicked
            "attribute-acceleration", "attribute-aerial-reach", "attribute-aggression", "attribute-agility",
            "attribute-anticipation", "attribute-balance", "attribute-bravery", "attribute-command-of-area",
            "attribute-communication", "attribute-composure", "attribute-concentration", "attribute-corners",
            "attribute-crossing", "attribute-decisions", "attribute-determination", "attribute-dribbling",
            "attribute-eccentricity", "attribute-finishing", "attribute-first-touch", "attribute-flair",
            "attribute-free-kicks", "attribute-handling", "attribute-heading", "attribute-jumping-reach",
            "attribute-kicking", "attribute-leadership", "attribute-long-shots", "attribute-long-throws",
            "attribute-marking", "attribute-movement", "attribute-natural-fitness", "attribute-one-on-ones",
            "attribute-pace", "attribute-passing", "attribute-penalty-taking", "attribute-positioning",
            "attribute-punching", "attribute-reflexes", "attribute-rushing-out", "attribute-stamina",
            "attribute-strength", "attribute-tackling", "attribute-teamwork", "attribute-technique",
            "attribute-throwing", "attribute-vision", "attribute-work-rate",
            // The staff's view of him, and how he is
            "assistant-opinion-current-ability", "assistant-opinion-potential-ability",
            "assistant-opinion-best-position", "assistant-opinion-best-role", "assistant-opinion-player-style",
            "scouted-strongest-area-of-game", "scouted-weakest-area-of-game",
            "left-foot", "right-foot",
            "morale", "happiness", "playing-time-happiness", "playing-time",
            "match-sharpness", "condition", "condition-icon", "fatigue-icon", "injury", "overall-injury-risk", "training-rating",
        };

        public static void Run()
        {
            var report = new StringBuilder();
            var done = new HashSet<string>();
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root != null) Walk(root, report, done);
            }

            if (done.Count == 0) report.AppendLine("No tables on screen.");
            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            File.WriteAllText(Path.Combine(dir, "view-install-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".txt"), report.ToString());
        }

        static void Walk(VisualElement ve, StringBuilder report, HashSet<string> done)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            string type;
            try { type = ve.GetIl2CppType().Name; } catch { type = "?"; }

            if (type == "StreamedTable")
            {
                var table = ve.TryCast<StreamedTable>();
                var collection = table?.m_streamedTableViewSettingsCollection;
                // Several tables can share one collection (the squad screen has two), and each needs switching.
                if (collection != null)
                {
                    done.Add(collection.name);
                    try { Install(table, collection, report); }
                    catch (Exception e)
                    {
                        report.AppendLine("FAILED " + collection.name + ": " + e);
                        Entry.L.LogError("Could not install the " + ViewName + " view for " + collection.name + ": " + e.Message);
                    }
                }
                return;
            }

            int n = ve.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve[i];
                if (child != null) Walk(child, report, done);
            }
        }

        static void Install(StreamedTable table, StreamedTableViewSettingsCollection collection, StringBuilder report)
        {
            report.AppendLine("== " + collection.name + " / table " + table.name + " in " + (table.parent == null ? "?" : table.parent.name));

            var available = new HashSet<string>();
            var menu = collection.m_contextMenuData;
            for (int i = 0; i < menu.Length; i++) CollectIds(menu[i], available);

            var builtIn = FirstView(collection);
            if (builtIn == null) throw new InvalidOperationException("no built-in view to start from");

            // Start from the identity columns of a built-in view, reusing its column objects.
            var start = new Il2CppList.List<StreamedTableView.ColumnConfiguration>();
            var desired = new List<string>();
            var source = builtIn.TableConfig;
            for (int i = 0; i < source.Count; i++)
            {
                var column = source[i];
                bool required = false;
                try { required = column.ColumnMetadata != null && column.ColumnMetadata.Required; } catch { }
                if ((required || IdentityColumns.Contains(column.ColumnID)) && !desired.Contains(column.ColumnID))
                {
                    start.Add(column);
                    desired.Add(column.ColumnID);
                }
            }
            int identityCount = desired.Count;

            var skipped = new List<string>();
            foreach (string id in Wanted)
            {
                if (desired.Contains(id)) continue;
                if (available.Contains(id)) desired.Add(id);
                else skipped.Add(id);
            }

            // Reuse a saved view with the same columns: the table may be showing it right now.
            StreamedTableView view = null;
            var custom = collection.m_customViews;
            if (custom != null)
            {
                for (int i = custom.Count - 1; i >= 0; i--)
                {
                    if (custom[i].SerialisedName != ViewName) continue;
                    if (view == null && SameColumns(custom[i], desired)) { view = custom[i]; continue; }
                    report.AppendLine("removing outdated view");
                    collection.DeleteCustomView(custom[i]);
                }
            }

            if (view == null)
            {
                view = collection.CreateCustomViewFromTableConfig(ViewName, start);
                if (view == null) throw new InvalidOperationException("the game returned no view");
                for (int i = identityCount; i < desired.Count; i++) view.AddColumn(desired[i], -1);
                collection.SaveCustomView(view);
                report.AppendLine("created view");
            }
            else report.AppendLine("view already saved");

            string file = collection.CreateCustomViewFilePath(view.SerialisedName);
            report.AppendLine("saved as: " + view.SerialisedName + " (" + view.TableConfig.Count + " columns)");
            report.AppendLine("file: " + file + " exists=" + File.Exists(file));
            report.AppendLine("not offered by this table: " + string.Join(" ", skipped));

            // Switch the table on screen to the view the way the view dropdown does: by its index in the collection.
            bool applied = false;
            try
            {
                int index = IndexOf(collection, view);
                if (index < 0)
                {
                    collection.RebuildLookup();
                    index = IndexOf(collection, view);
                }
                report.AppendLine("view index in collection: " + index + " of " + collection.m_propertyLookup.Count
                    + ", table columns before: " + table.m_columnIDs.Count + ", view before: " + CurrentViewName(table));
                if (index >= 0)
                {
                    table.CreateColumnsFromTableViewCollection(collection, index);
                    applied = true;
                    report.AppendLine("table columns after: " + table.m_columnIDs.Count + ", view after: " + CurrentViewName(table));
                }
            }
            catch (Exception e) { report.AppendLine("could not apply: " + e.GetType().Name + ": " + e.Message); }

            Entry.L.LogInfo("Moneyball view for " + collection.name + ": " + view.TableConfig.Count + " columns, "
                + skipped.Count + " not offered by this table, file written: " + File.Exists(file) + ", applied: " + applied);
        }

        static string CurrentViewName(StreamedTable table)
        {
            try
            {
                var view = table.m_streamedTableView;
                if (view == null) return "(none)";
                return view.IsCustomView ? "custom:" + view.SerialisedName : "built-in:" + view.ViewName.TranslatedString;
            }
            catch (Exception e) { return "unreadable (" + e.GetType().Name + ")"; }
        }

        static int IndexOf(StreamedTableViewSettingsCollection collection, StreamedTableView view)
        {
            var lookup = collection.m_propertyLookup;
            if (lookup == null) return -1;
            for (int i = 0; i < lookup.Count; i++)
            {
                var candidate = lookup[i];
                if (candidate != null && candidate.Pointer == view.Pointer) return i;
            }
            return -1;
        }

        static bool SameColumns(StreamedTableView view, List<string> desired)
        {
            var config = view.TableConfig;
            if (config == null || config.Count != desired.Count) return false;
            for (int i = 0; i < desired.Count; i++)
                if (config[i].ColumnID != desired[i]) return false;
            return true;
        }

        static StreamedTableView FirstView(StreamedTableViewSettingsCollection collection)
        {
            var views = collection.m_tableViewSettings;
            for (int i = 0; i < views.Count; i++)
            {
                var found = FirstView(views[i]);
                if (found != null) return found;
            }
            return null;
        }

        static StreamedTableView FirstView(SIDropdownElement<StreamedTableViewSettings> node)
        {
            if (node == null) return null;
            var settings = node.PropertyValue;
            if (settings != null && settings.TableView != null) return settings.TableView;
            var children = node.ChildList;
            if (children == null) return null;
            for (int i = 0; i < children.Count; i++)
            {
                var found = FirstView(children[i]);
                if (found != null) return found;
            }
            return null;
        }

        static void CollectIds(SIDropdownElement<string> node, HashSet<string> ids)
        {
            if (node == null) return;
            var children = node.ChildList;
            bool hasChildren = children != null && children.Count > 0;
            if (!hasChildren && !string.IsNullOrEmpty(node.PropertyValue)) ids.Add(node.PropertyValue);
            if (!hasChildren) return;
            for (int i = 0; i < children.Count; i++) CollectIds(children[i], ids);
        }
    }
}
