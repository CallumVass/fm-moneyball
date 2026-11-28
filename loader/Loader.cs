using System;
using System.IO;
using System.Reflection;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using UnityEngine;

namespace FmMoneyball.Loader
{
    /// <summary>
    /// The only part the game locks. It loads the exporter from BepInEx/fm-moneyball into memory
    /// and reloads it whenever that file changes, so the exporter can be rebuilt while FM is running.
    /// </summary>
    [BepInPlugin("fmmoneyball.loader", "FM Moneyball", "1.0.0")]
    public class Plugin : BasePlugin
    {
        internal static ManualLogSource L;

        public override void Load()
        {
            L = Log;
            AddComponent<Host>();
        }
    }

    public class Host : MonoBehaviour
    {
        const string LogicFile = "FmMoneyball.Exporter.dll";
        const string EntryType = "FmMoneyball.Exporter.Entry";
        const float PollSeconds = 0.5f;

        public Host(IntPtr ptr) : base(ptr) { }

        string _path;
        DateTime _loadedStamp;
        DateTime _pendingStamp;
        float _nextPoll;
        Action _tick;
        Action _stop;
        int _generation;

        void Awake()
        {
            _path = Path.Combine(Paths.BepInExRootPath, "fm-moneyball", LogicFile);
        }

        void Update()
        {
            if (Time.unscaledTime >= _nextPoll)
            {
                _nextPoll = Time.unscaledTime + PollSeconds;
                CheckForChange();
            }

            if (_tick == null) return;
            try { _tick(); }
            catch (Exception e)
            {
                Plugin.L.LogError("Exporter crashed and was unloaded until the next rebuild: " + e);
                _tick = null;
                _stop = null;
            }
        }

        void CheckForChange()
        {
            if (!File.Exists(_path)) return;
            DateTime stamp = File.GetLastWriteTimeUtc(_path);
            if (stamp == _loadedStamp) return;

            // Wait until the timestamp holds still for one poll, so a copy in progress is not read half-written.
            if (stamp != _pendingStamp) { _pendingStamp = stamp; return; }

            try
            {
                Reload(stamp);
            }
            catch (Exception e)
            {
                // Mark it as seen so a broken build is reported once, not twice a second.
                _loadedStamp = stamp;
                Plugin.L.LogError("Could not load " + LogicFile + ": " + e);
            }
        }

        void Reload(DateTime stamp)
        {
            // Loading from bytes leaves the file unlocked and lets the same assembly name load again.
            Assembly assembly = Assembly.Load(File.ReadAllBytes(_path));
            Type entry = assembly.GetType(EntryType, true);
            var start = (Action<ManualLogSource>)Delegate.CreateDelegate(typeof(Action<ManualLogSource>), entry.GetMethod("Start"));
            var tick = (Action)Delegate.CreateDelegate(typeof(Action), entry.GetMethod("Tick"));
            var stop = (Action)Delegate.CreateDelegate(typeof(Action), entry.GetMethod("Stop"));

            if (_stop != null)
            {
                try { _stop(); } catch (Exception e) { Plugin.L.LogWarning("Old exporter did not stop cleanly: " + e.Message); }
            }

            start(Plugin.L);
            _tick = tick;
            _stop = stop;
            _loadedStamp = stamp;
            _generation++;
            Plugin.L.LogInfo((_generation == 1 ? "Loaded" : "Reloaded") + " exporter, build " + stamp.ToLocalTime().ToString("HH:mm:ss"));
        }
    }
}
