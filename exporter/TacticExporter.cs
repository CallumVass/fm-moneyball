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
    /// Exports whatever the tactics screen is showing: the tactic's name, style and mentality,
    /// both roles for each slot on the pitch, the team instructions panel and the role picker.
    /// Each part is only on screen some of the time, so one press captures what is visible and
    /// the analysis merges the snapshots.
    /// </summary>
    public static class TacticExporter
    {
        const string TacticsPanel = "TacticalPlannerTool";

        /// <summary>Returns true when a tactics screen was found and written.</summary>
        public static bool TryExport(string batch)
        {
            VisualElement panel = null;
            var documentRoots = new List<VisualElement>();
            foreach (var doc in Resources.FindObjectsOfTypeAll<UIDocument>())
            {
                VisualElement root = null;
                try { root = doc.rootVisualElement; } catch { }
                if (root == null) continue;
                documentRoots.Add(root);
                if (panel == null)
                {
                    var hits = new List<VisualElement>();
                    Ui.CollectByName(root, TacticsPanel, hits);
                    if (hits.Count > 0) panel = hits[0];
                }
            }
            if (panel == null) return false;

            var slots = ReadSlots(panel);
            var instructions = ReadInstructions(panel);
            var rolePicker = ReadRolePicker(documentRoots);

            var payload = new Dictionary<string, object>
            {
                ["exportedAt"] = DateTime.Now.ToString("s"),
                ["name"] = ReadName(panel),
                ["settings"] = ReadSettings(panel),
                ["pitchView"] = PitchView(panel),
                ["slots"] = slots,
                ["instructions"] = instructions,
                ["rolePicker"] = rolePicker,
            };

            string dir = Path.Combine(Paths.BepInExRootPath, "fm-export");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, batch + "-Tactic.json");
            File.WriteAllText(file, JsonSerializer.Serialize(payload, new JsonSerializerOptions { WriteIndented = true }));
            Entry.L.LogInfo("Exported tactic: " + slots.Count + " slots, " + instructions.Count + " instructions, role picker "
                + (rolePicker == null ? "closed" : "open") + ", to " + file);
            return true;
        }

        static string ReadName(VisualElement panel)
        {
            // The picker holds the tactic's number and its name; the name is the longer text.
            string name = null;
            foreach (string text in Ui.Texts(Ui.FindByName(panel, "tactics-picker")))
                if (name == null || text.Length > name.Length) name = text;
            return name;
        }

        /// <summary>Header buttons such as Style and Mentality: a value with its label underneath.</summary>
        static Dictionary<string, string> ReadSettings(VisualElement panel)
        {
            var settings = new Dictionary<string, string>();
            var labels = new List<VisualElement>();
            Ui.CollectByName(panel, "secondary-text", labels);
            foreach (var label in labels)
            {
                string key = Ui.FirstText(label);
                if (string.IsNullOrEmpty(key)) continue;

                // The value sits beside the label, under the same button.
                VisualElement button = label.parent;
                for (int up = 0; up < 4 && button != null && Ui.FindByName(button, "primary-text") == null; up++) button = button.parent;
                string value = button == null ? null : Ui.FirstText(Ui.FindByName(button, "primary-text"));
                if (!string.IsNullOrEmpty(value)) settings[key] = value;
            }
            return settings;
        }

        /// <summary>Which shape the pitch is showing: "overview", "IP" or "OOP". The markers sit in that shape's positions.</summary>
        static string PitchView(VisualElement panel)
        {
            foreach (string name in new[] { "OOP", "IP", "overview" })
            {
                var buttons = new List<VisualElement>();
                Ui.CollectByName(panel, name, buttons);
                foreach (var button in buttons)
                    if (Ui.TypeName(button) == "SIButton" && button.ClassListContains("buttongroup__button--active")) return name;
            }
            return null;
        }

        static List<Dictionary<string, string>> ReadSlots(VisualElement panel)
        {
            var slots = new List<Dictionary<string, string>>();
            var indicators = new List<VisualElement>();
            Ui.CollectByType(panel, "FMPitchIndicator", indicators);
            foreach (var indicator in indicators)
            {
                var positions = new List<VisualElement>();
                Ui.CollectByType(indicator, "FMPitchPosition", positions);
                if (positions.Count == 0) continue; // a part of the pitch the formation does not use

                var position = positions[0];
                slots.Add(new Dictionary<string, string>
                {
                    ["slot"] = indicator.name,
                    ["inPossessionRole"] = Ui.FirstText(Ui.FindByName(position, "IP")),
                    ["outOfPossessionRole"] = Ui.FirstText(Ui.FindByName(position, "OOP")),
                    ["player"] = Ui.FirstText(Ui.FindByName(indicator, "fm-tactics-shirt-name")),
                    // The shirt number ties a player's spot with the ball to his spot without it.
                    ["number"] = Ui.FirstText(Ui.FindByName(indicator, "fm-tactics-shirt-number")),
                });
            }
            return slots;
        }

        static List<Dictionary<string, string>> ReadInstructions(VisualElement panel)
        {
            var instructions = new List<Dictionary<string, string>>();
            var lists = new List<VisualElement>();
            Ui.CollectByName(panel, "TeamInstructionCells", lists);
            foreach (var list in lists)
            {
                // The phase heading is a sibling of the list, a level or two up.
                string phase = null;
                VisualElement scope = list.parent;
                for (int up = 0; up < 3 && scope != null && phase == null; up++, scope = scope.parent)
                    phase = Ui.FirstText(Ui.FindByName(scope, "PhaseText"));

                var cells = new List<VisualElement>();
                Ui.CollectByName(list, "CellButton", cells);
                foreach (var cell in cells)
                {
                    var texts = Ui.Texts(cell);
                    if (texts.Count == 0) continue;
                    instructions.Add(new Dictionary<string, string>
                    {
                        ["phase"] = phase,
                        ["instruction"] = texts[0],
                        ["value"] = texts.Count > 1 ? texts[1] : null,
                    });
                }
            }
            return instructions;
        }

        /// <summary>The role picker, when open: the selected role's details and the roles on offer for that slot.</summary>
        static Dictionary<string, object> ReadRolePicker(List<VisualElement> documentRoots)
        {
            VisualElement details = null;
            foreach (var root in documentRoots)
            {
                var hits = new List<VisualElement>();
                Ui.CollectByName(root, "TacticsRoleDetails", hits);
                if (hits.Count > 0) { details = hits[0]; break; }
            }
            if (details == null) return null;

            // The picker is its own panel; take everything it shows so nothing is lost to a wrong guess about layout.
            VisualElement picker = details;
            while (picker.parent != null && Ui.TypeName(picker) != "Panel") picker = picker.parent;

            var keyAttributes = new List<string>();
            var attributeElements = new List<VisualElement>();
            Ui.CollectByName(details, "AttributeName", attributeElements);
            foreach (var element in attributeElements)
            {
                string text = Ui.FirstText(element);
                if (!string.IsNullOrEmpty(text)) keyAttributes.Add(text);
            }

            var options = new List<Dictionary<string, object>>();
            var roleElements = new List<VisualElement>();
            Ui.CollectByName(picker, "TacticalRole", roleElements);
            foreach (var roleElement in roleElements)
            {
                VisualElement container = roleElement.parent;
                for (int up = 0; up < 4 && container != null && container.name != "Container"; up++) container = container.parent;

                var traits = new List<string>();
                if (container != null)
                {
                    var traitElements = new List<VisualElement>();
                    Ui.CollectByName(container, "RoleText", traitElements);
                    foreach (var element in traitElements)
                    {
                        string text = Ui.FirstText(element);
                        if (!string.IsNullOrEmpty(text)) traits.Add(text);
                    }
                }
                options.Add(new Dictionary<string, object> { ["role"] = Ui.FirstText(roleElement), ["traits"] = traits });
            }

            return new Dictionary<string, object>
            {
                ["detailTexts"] = Ui.Texts(details),
                ["keyAttributes"] = keyAttributes,
                ["options"] = options,
                ["allTexts"] = Ui.Texts(picker),
            };
        }
    }
}
