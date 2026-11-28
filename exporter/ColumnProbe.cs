using System;
using System.IO;
using System.Text;
using BepInEx;
using SI.Bindable;
using UnityEngine;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// On F7, writes what each table on screen could show: the columns in its current view,
    /// every built-in view, and the full "add column" menu. Output goes to BepInEx/fm-export.
    /// </summary>
    public static class ColumnProbe
    {
        public static void Run()
        {
            var sb = new StringBuilder();
            int tables = 0;
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root != null) Walk(root, "", sb, ref tables);
            }

            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, "columns-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".txt");
            File.WriteAllText(file, sb.ToString());
            Entry.L.LogInfo("Column probe: " + tables + " table(s) written to " + file);
        }

        static void Walk(VisualElement ve, string screen, StringBuilder sb, ref int tables)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            string type;
            try { type = ve.GetIl2CppType().Name; } catch { type = "?"; }
            if (type == "Panel" && !string.IsNullOrEmpty(ve.name)) screen = ve.name;

            if (type == "StreamedTable")
            {
                var table = ve.TryCast<StreamedTable>();
                if (table != null) { tables++; Describe(table, screen, sb); }
                return;
            }

            int n = ve.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve[i];
                if (child != null) Walk(child, screen, sb, ref tables);
            }
        }

        static void Describe(StreamedTable table, string screen, StringBuilder sb)
        {
            sb.AppendLine("######## TABLE on " + screen);
            Try(sb, "current view", () =>
            {
                var view = table.m_streamedTableView;
                sb.AppendLine("current view: " + ViewLine(view));
            });

            StreamedTableViewSettingsCollection collection = null;
            Try(sb, "collection", () =>
            {
                collection = table.m_streamedTableViewSettingsCollection;
                sb.AppendLine("collection: " + (collection == null ? "null" : collection.name));
            });
            if (collection == null) return;

            Try(sb, "custom view path", () => sb.AppendLine("custom view file for 'example': " + collection.CreateCustomViewFilePath("example")));

            Try(sb, "built-in views", () =>
            {
                sb.AppendLine("== built-in views");
                var views = collection.m_tableViewSettings;
                for (int i = 0; i < views.Count; i++) DescribeViewNode(views[i], 1, sb);
            });

            Try(sb, "custom views", () =>
            {
                var custom = collection.m_customViews;
                sb.AppendLine("== custom views: " + (custom == null ? 0 : custom.Count));
                if (custom == null) return;
                for (int i = 0; i < custom.Count; i++)
                {
                    sb.AppendLine("  " + ViewLine(custom[i]));
                    int index = i;
                    Try(sb, "export json", () => sb.AppendLine("  json: " + collection.CreateExportDataFromCustomView(custom[index])));
                }
            });

            Try(sb, "column menu", () =>
            {
                sb.AppendLine("== add-column menu");
                var menu = collection.m_contextMenuData;
                for (int i = 0; i < menu.Length; i++) DescribeMenuNode(menu[i], 1, sb);
            });
            sb.AppendLine();
        }

        static void DescribeViewNode(SIDropdownElement<StreamedTableViewSettings> node, int depth, StringBuilder sb)
        {
            if (node == null) return;
            sb.Append(' ', depth * 2).Append(Label(node.DisplayValue));
            var settings = node.PropertyValue;
            if (settings != null)
                sb.Append("  [asset ").Append(settings.name).Append("] ").Append(ViewLine(settings.TableView));
            sb.AppendLine();

            var children = node.ChildList;
            if (children == null) return;
            for (int i = 0; i < children.Count; i++) DescribeViewNode(children[i], depth + 1, sb);
        }

        static void DescribeMenuNode(SIDropdownElement<string> node, int depth, StringBuilder sb)
        {
            if (node == null) return;
            sb.Append(' ', depth * 2).Append(Label(node.DisplayValue));
            if (!string.IsNullOrEmpty(node.PropertyValue)) sb.Append("  =  ").Append(node.PropertyValue);
            sb.AppendLine();

            var children = node.ChildList;
            if (children == null) return;
            for (int i = 0; i < children.Count; i++) DescribeMenuNode(children[i], depth + 1, sb);
        }

        static string ViewLine(StreamedTableView view)
        {
            if (view == null) return "(none)";
            var sb = new StringBuilder();
            try { sb.Append('"').Append(Label(view.ViewName)).Append("\" "); } catch { }
            try { sb.Append("serialised=").Append(view.SerialisedName).Append(' '); } catch { }
            try { sb.Append("custom=").Append(view.IsCustomView).Append(' '); } catch { }
            try
            {
                var config = view.TableConfig;
                sb.Append("columns(").Append(config.Count).Append("):");
                for (int i = 0; i < config.Count; i++) sb.Append(' ').Append(config[i].ColumnID);
            }
            catch (Exception e) { sb.Append("columns unreadable: ").Append(e.GetType().Name); }
            return sb.ToString();
        }

        static string Label(SI.Translation.TranslationID id)
        {
            try
            {
                string text = id.TranslatedString;
                if (!string.IsNullOrEmpty(text)) return text;
            }
            catch { }
            try { return "<" + id.Text + ">"; } catch { return "<?>"; }
        }

        static void Try(StringBuilder sb, string what, Action action)
        {
            try { action(); }
            catch (Exception e) { sb.AppendLine("!! " + what + " failed: " + e.GetType().Name + ": " + e.Message); }
        }
    }
}
