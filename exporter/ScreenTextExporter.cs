using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using BepInEx;
using UnityEngine;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>
    /// During an export, saves the visible text of any screen that mentions a budget (the finances and
    /// transfer screens), in reading order, so the analysis step can pick the club's budgets out.
    /// </summary>
    public static class ScreenTextExporter
    {
        const int MaxTexts = 6000;

        public static void TryExport(string batch)
        {
            var texts = new List<string>();
            string screen = "screen";
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root != null) Collect(root, texts, ref screen);
            }

            bool mentionsBudget = false;
            foreach (string text in texts)
                if (text.IndexOf("budget", StringComparison.OrdinalIgnoreCase) >= 0) { mentionsBudget = true; break; }
            if (!mentionsBudget) return;

            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, batch + "-" + Ui.SafeName(screen) + "-Text.json");
            var payload = new { screen, exportedAt = DateTime.Now.ToString("s"), texts };
            File.WriteAllText(file, JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }));
            Entry.L.LogInfo("Budget text found on " + screen + ": " + texts.Count + " texts written to " + file);
        }

        static void Collect(VisualElement ve, List<string> texts, ref string screen)
        {
            if (texts.Count >= MaxTexts || !ve.areAncestorsAndSelfDisplayed) return;
            if (!string.IsNullOrEmpty(ve.name) && Ui.TypeName(ve) == "Panel") screen = ve.name;

            var textElement = ve.TryCast<TextElement>();
            if (textElement != null)
            {
                string text = Ui.Clean(textElement.text);
                if (text.Length > 0) texts.Add(text);
            }

            int n = ve.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve[i];
                if (child != null) Collect(child, texts, ref screen);
            }
        }
    }
}
