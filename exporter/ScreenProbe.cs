using System;
using System.IO;
using System.Text;
using BepInEx;
using UnityEngine;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// On F7, writes the whole visible UI tree (element types, names, classes and text) to
    /// BepInEx/fm-export. Used to learn how a screen is built before writing an exporter for it.
    /// </summary>
    public static class ScreenProbe
    {
        const int MaxNodes = 40000;

        public static void Run()
        {
            var sb = new StringBuilder();
            int budget = MaxNodes;
            string screen = "screen";
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root == null || root.childCount == 0) continue;
                sb.AppendLine("######## document " + doc.name);
                Dump(root, 0, sb, ref budget, ref screen);
            }
            if (budget <= 0) sb.AppendLine("... truncated at " + MaxNodes + " nodes");

            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, "screen-" + screen + "-" + DateTime.Now.ToString("yyyyMMdd-HHmmss") + ".txt");
            File.WriteAllText(file, sb.ToString());
            Entry.L.LogInfo("Screen probe: " + (MaxNodes - Math.Max(budget, 0)) + " elements written to " + file);
        }

        static void Dump(VisualElement ve, int depth, StringBuilder sb, ref int budget, ref string screen)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            if (budget-- <= 0) return;

            string type;
            try { type = ve.GetIl2CppType().Name; } catch { type = "?"; }
            if (type == "Panel" && !string.IsNullOrEmpty(ve.name)) screen = ve.name;

            sb.Append(' ', depth).Append(type);
            if (!string.IsNullOrEmpty(ve.name)) sb.Append('#').Append(ve.name);
            try
            {
                var classes = ve.GetClassesForIteration();
                for (int i = 0; i < classes.Count; i++) sb.Append('.').Append(classes[i]);
            }
            catch { }
            try
            {
                var text = ve.TryCast<TextElement>();
                if (text != null && !string.IsNullOrEmpty(text.text))
                    sb.Append(" \"").Append(text.text.Replace("\n", "\\n")).Append('"');
            }
            catch { }
            // Where it is drawn. A chart's points carry no numbers, only a place on the grid.
            try
            {
                var at = ve.worldBound;
                if (at.width >= 1f && at.height >= 1f)
                    sb.Append(" @").Append((int)at.x).Append(',').Append((int)at.y).Append(',').Append((int)at.width).Append(',').Append((int)at.height);
            }
            catch { }
            sb.AppendLine();

            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) Dump(child, depth + 1, sb, ref budget, ref screen);
            }
        }
    }
}
