using System.Collections.Generic;
using System.IO;
using System.Text.RegularExpressions;
using UnityEngine.UIElements;

namespace FmMoneyball.Exporter
{
    /// <summary>Helpers for reading the game's UI Toolkit tree.</summary>
    public static class Ui
    {
        static readonly Regex RichText = new Regex("<[^>]+>", RegexOptions.Compiled);

        /// <summary>Finds matching elements in tree order without descending into a match.</summary>
        public static void CollectByClass(VisualElement ve, string cls, List<VisualElement> found)
        {
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child == null) continue;
                if (child.ClassListContains(cls)) found.Add(child);
                else CollectByClass(child, cls, found);
            }
        }

        public static void CollectTexts(VisualElement ve, List<string> texts, bool displayedOnly)
        {
            if (displayedOnly && !ve.areAncestorsAndSelfDisplayed) return;

            var textElement = ve.TryCast<TextElement>();
            if (textElement != null)
            {
                string text = Clean(textElement.text);
                if (text.Length > 0) texts.Add(text);
            }

            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) CollectTexts(child, texts, displayedOnly);
            }
        }

        public static VisualElement FindByName(VisualElement ve, string name)
        {
            if (ve.name == name) return ve;
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child == null) continue;
                var hit = FindByName(child, name);
                if (hit != null) return hit;
            }
            return null;
        }

        public static string Classes(VisualElement ve)
        {
            var sb = new System.Text.StringBuilder();
            try
            {
                var classes = ve.GetClassesForIteration();
                for (int i = 0; i < classes.Count; i++) sb.Append('.').Append(classes[i]);
            }
            catch { }
            return sb.ToString();
        }

        public static string Clean(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            return RichText.Replace(text, "").Replace('\n', ' ').Trim();
        }

        public static string SafeName(string name)
        {
            foreach (char c in Path.GetInvalidFileNameChars()) name = name.Replace(c, '_');
            return name;
        }

        public static string TypeName(VisualElement ve)
        {
            try { return ve.GetIl2CppType().Name; }
            catch { return "?"; }
        }

        /// <summary>Finds every displayed element with the given name, in tree order.</summary>
        public static void CollectByName(VisualElement ve, string name, List<VisualElement> found)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            if (ve.name == name) found.Add(ve);
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) CollectByName(child, name, found);
            }
        }

        /// <summary>Finds every displayed element of the given IL2CPP type name, in tree order.</summary>
        public static void CollectByType(VisualElement ve, string typeName, List<VisualElement> found)
        {
            if (!ve.areAncestorsAndSelfDisplayed) return;
            if (TypeName(ve) == typeName) found.Add(ve);
            int n = ve.hierarchy.childCount;
            for (int i = 0; i < n; i++)
            {
                var child = ve.hierarchy[i];
                if (child != null) CollectByType(child, typeName, found);
            }
        }

        /// <summary>The displayed text under an element, in tree order.</summary>
        public static List<string> Texts(VisualElement ve)
        {
            var texts = new List<string>();
            if (ve != null) CollectTexts(ve, texts, true);
            return texts;
        }

        public static string FirstText(VisualElement ve)
        {
            var texts = Texts(ve);
            return texts.Count > 0 ? texts[0] : null;
        }
    }
}
