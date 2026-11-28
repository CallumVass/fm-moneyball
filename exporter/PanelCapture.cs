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
    /// Saves what one panel shows: every piece of text with where it is drawn, and every club badge.
    /// The Data Hub is cards and charts, not tables, so it is read this way: figures by their
    /// labels, and a chart's points by their place against the numbers along its axes.
    /// </summary>
    public static class PanelCapture
    {
        const int MaxItems = 6000;

        public static bool Write(string panelName, string label)
        {
            VisualElement panel = null;
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root == null) continue;
                var hits = new List<VisualElement>();
                foreach (string name in panelName.Split('|')) Ui.CollectByName(root, name, hits);
                foreach (var hit in hits)
                    if (hit.areAncestorsAndSelfDisplayed) { panel = hit; break; }
                if (panel != null) break;
            }
            if (panel == null)
            {
                Entry.L.LogWarning("Capture: no panel called " + panelName + " for " + label + ".");
                return false;
            }

            var items = new List<Dictionary<string, object>>();
            Collect(panel, items);
            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, DateTime.Now.ToString("yyyyMMdd-HHmmss-fff") + "-DataHub-" + Ui.SafeName(label) + ".json");
            var payload = new Dictionary<string, object>
            {
                ["exportedAt"] = DateTime.Now.ToString("s"), ["panel"] = panel.name, ["label"] = label, ["items"] = items,
            };
            File.WriteAllText(file, JsonSerializer.Serialize(payload));
            Entry.L.LogInfo("Captured " + label + ": " + items.Count + " items to " + file);
            return true;
        }

        static void Collect(VisualElement ve, List<Dictionary<string, object>> items)
        {
            if (items.Count >= MaxItems || !ve.areAncestorsAndSelfDisplayed) return;

            string text = null, image = null;
            var textElement = ve.TryCast<TextElement>();
            if (textElement != null) text = Ui.Clean(textElement.text);
            if (ve.name == "ClubImage") image = ImageName(ve);

            if (!string.IsNullOrEmpty(text) || image != null)
            {
                Rect at = ve.worldBound;
                var item = new Dictionary<string, object>
                {
                    ["name"] = ve.name ?? "", ["x"] = Math.Round(at.x, 1), ["y"] = Math.Round(at.y, 1),
                    ["w"] = Math.Round(at.width, 1), ["h"] = Math.Round(at.height, 1),
                };
                if (!string.IsNullOrEmpty(text)) item["text"] = text;
                if (image != null) item["image"] = image;
                items.Add(item);
            }

            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) Collect(child, items);
            }
        }

        /// <summary>Something that is the same wherever one club's badge is drawn, and different for another club's.</summary>
        static string ImageName(VisualElement ve)
        {
            try
            {
                var image = ve.TryCast<Image>();
                if (image == null) return "";
                if (image.sprite != null) return "sprite:" + image.sprite.name + "#" + image.sprite.GetInstanceID();
                if (image.image != null) return "texture:" + image.image.name + "#" + image.image.GetInstanceID();
                if (image.vectorImage != null) return "vector:" + image.vectorImage.name + "#" + image.vectorImage.GetInstanceID();
                var background = ve.resolvedStyle.backgroundImage;
                if (background.texture != null) return "background:" + background.texture.name + "#" + background.texture.GetInstanceID();
                if (background.sprite != null) return "background:" + background.sprite.name + "#" + background.sprite.GetInstanceID();
            }
            catch { }
            return "";
        }
    }
}
