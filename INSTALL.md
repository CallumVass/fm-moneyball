# Installing FM Moneyball

This guide assumes **Football Manager 27 on Windows**, installed through Steam, and the game set to **English**. The mod follows the game's English menu labels; another language will make it miss screens.

There are two things to install: **BepInEx**, which lets the mod load, and **FM Moneyball** itself. The web app is run from the project folder with Python.

- [1. Find the game folder](#1-find-the-game-folder)
- [2. Install BepInEx](#2-install-bepinex)
- [3. Install FM Moneyball](#3-install-fm-moneyball)
- [4. Check that it loaded](#4-check-that-it-loaded)
- [5. Collect data in the game](#5-collect-data-in-the-game)
- [6. Run the web app](#6-run-the-web-app)
- [Where every file goes](#where-every-file-goes)
- [Building the mod from source](#building-the-mod-from-source)
- [Updating, uninstalling and troubleshooting](#updating-uninstalling-and-troubleshooting)

## 1. Find the game folder

In Steam, right-click **Football Manager 27** → **Manage** → **Browse local files**. A File Explorer window opens on the folder that contains `fm.exe`.

The default is:

```text
C:\Program Files (x86)\Steam\steamapps\common\Football Manager 27
```

Everywhere below, "the game folder" means that folder. Close FM before installing BepInEx. Back up your save first, as you would before installing any mod.

## 2. Install BepInEx

FM27 is an IL2CPP Unity 6 game, so it needs **BepInEx 6 bleeding edge for IL2CPP, 64-bit** — not the old BepInEx 5, and not the Mono build.

1. Open <https://builds.bepinex.dev/projects/bepinex_be>.
2. Download the latest **`BepInEx-Unity.IL2CPP-win-x64-6.0.0-be.*.zip`**. This project was built and tested with `6.0.0-be.793`, but a newer bleeding-edge build should work.
3. Extract the **contents** of the zip into the game folder. Do not extract into a subfolder. You should end up with this beside `fm.exe`:

   ```text
   Football Manager 27\
   ├─ fm.exe
   ├─ winhttp.dll                  ← from BepInEx
   ├─ doorstop_config.ini          ← from BepInEx
   ├─ .doorstop_version            ← from BepInEx
   └─ BepInEx\
      └─ core\
   ```

4. Start FM once, then quit it. The first launch takes longer while BepInEx reads the game and generates `BepInEx\interop`. This is also where the mod gets the game's assemblies when you build it.
5. Open `BepInEx\LogOutput.log`. It should contain a line like:

   ```text
   [Info   :   BepInEx] Running under Unity 6000.3.18f1
   [Message:   BepInEx] Chainloader startup complete
   ```

   If there is no log, or it reports errors, fix BepInEx before installing the mod. `BepInEx\ErrorLog.log` and the [BepInEx troubleshooting guide](https://docs.bepinex.dev/articles/user_guide/troubleshooting.html) are the place to start.

> Some antivirus products quarantine `winhttp.dll`. If BepInEx does not start, check the antivirus quarantine and allow the file for the game folder.

## 3. Install FM Moneyball

### From the release download

1. Open the [latest release](../../releases/latest) and download the `FM-Moneyball-*.zip`.
2. Extract it into the **game folder** (the one with `fm.exe`). The zip already contains the `BepInEx` folder structure, so it merges into the BepInEx you just installed.
3. Check that these two files exist:

   ```text
   Football Manager 27\BepInEx\plugins\FmMoneyball\FmMoneyball.Loader.dll
   Football Manager 27\BepInEx\fm-moneyball\FmMoneyball.Exporter.dll
   ```

The two DLLs do different jobs:

- **`FmMoneyball.Loader.dll`** is the BepInEx plugin the game loads once at startup. It lives in `BepInEx\plugins`.
- **`FmMoneyball.Exporter.dll`** is the code that reads the screens. It lives in `BepInEx\fm-moneyball` and is loaded and hot-reloaded by the loader. **Do not put the exporter in `plugins`** — it is not a standalone plugin.

### From source

If you prefer to build it yourself, see [Building the mod from source](#building-the-mod-from-source).

## 4. Check that it loaded

Start FM normally through Steam. Open `BepInEx\LogOutput.log` again. You should see:

```text
[Info   :   BepInEx] Loading [FM Moneyball 1.0.0]
[Info   :FM Moneyball] Exporter ready. F6 reads the Data Hub charts. F10 collects squad, player database and finances. F11 collects the tactic. F8 applies the Moneyball view to the current screen. F7 records the screen and turns the debug link on or off. F9 creates recruitment focuses.
```

If the line is there, the mod is loaded. If it is not, see [Troubleshooting](#troubleshooting).

## 5. Collect data in the game

Load a save. The mod does not change your save; it only reads screens and writes JSON files. You can press the keys from any screen — the mod walks to the right one itself.

1. **Press F11.** This reads your tactic. Wait for the banner at the top of the game to finish. It opens the Tactics screen, records both roles in every slot, the team instructions and the role descriptions. This is the most important export; do it first, and again after changing tactics.
2. **Press F10.** This reads the squad, the player database, transfer history and finances. It takes a few minutes, because it scrolls through the whole player database and reads every row. Hold **Shift** while pressing F10 to force a full database read if one was already done in the last four weeks.
3. **Press F6.** This reads the Data Hub: the team's figures against the league, goals, assists, positions, key findings and charts. It takes about fifteen seconds. Do it every few weeks, not after every match.
4. Leave the game in front and do not touch the mouse or keyboard while a run is in progress — the mod is clicking the game's own menus. **Esc** stops a run.
5. The exports appear in `BepInEx\fm-export`. If the mod notices a different club or save, it moves the previous exports into `BepInEx\fm-export\previous-<club>-<timestamp>` instead of mixing them.

You can start the web app before or after this step. It updates by itself when a new export lands.

### Optional: F8 and F9

- **F8** applies a saved custom view called **Moneyball** to the table on the screen you are looking at. Use it on the Squad screen or the Player Search results. The mod saves the view through the game's own view editor, so it is there for you in the game too.
- **F9** creates up to three recruitment focuses in the game for the weak slots in the report. **Open the web page once first** — it writes the focus plan to `BepInEx\fm-moneyball\focuses.json`. F9 then goes to Recruitment → Scouting → Recruitment Focus and fills in the form. It only adds focuses; it never edits or deletes one.

## 6. Run the web app

You need Python 3.11 or newer. Open a terminal in the project folder (the folder with this README) and run:

```sh
# Windows PowerShell / Command Prompt
py -m analysis serve

# macOS / Linux / WSL
python3 -m analysis serve
```

Then open <http://localhost:8765>.

The app reads the game's export folder automatically:

- on Windows, `%ProgramFiles(x86)%\Steam\steamapps\common\Football Manager 27\BepInEx\fm-export`;
- under WSL, `/mnt/c/Program Files (x86)/Steam/steamapps/common/Football Manager 27/BepInEx/fm-export`.

If your game is in a different Steam library, set the folder explicitly:

```powershell
$env:FM_EXPORT_DIR = "D:\SteamLibrary\steamapps\common\Football Manager 27\BepInEx\fm-export"
py -m analysis serve
```

```sh
FM_EXPORT_DIR="/mnt/d/SteamLibrary/steamapps/common/Football Manager 27/BepInEx/fm-export" ./serve.sh
```

The open page checks for new exports and redraws within a few seconds of each F10/F11/F6, without a reload.

### First run and stat profiles

The first time the app sees a tactic, it needs a **statistical profile for each slot**: which match statistics matter for that role combination and how much. It drafts them with **Claude Code** (`claude` on your `PATH`, signed in) and saves the result to `data/profiles.json`. The same happens whenever you change tactic, and the app also drafts the team, style and tactic-review commentary when there are enough matches.

If Claude Code is not installed, the page will say the profiles could not be drafted. You can either [install Claude Code](https://docs.anthropic.com/en/docs/claude-code), or run without automatic drafts:

```sh
python3 -m analysis serve --no-redraft
```

and write `data/profiles.json` yourself. It is plain JSON: one entry per slot, each with 8–12 stat IDs and a weight from 1 to 10. `fixtures/base/data/profiles.json` is a complete example, and `analysis/stats.py` lists the stat IDs. `--no-redraft` also stops the team, style and review commentary from being requested, so they stay as they are.

### Other commands

```sh
python3 -m analysis tactic      # merge the tactic exports into data/tactic.json
python3 -m analysis report      # write a self-contained data/report.html
python3 -m analysis profiles    # draft data/profiles.json on its own
```

`report` produces a single HTML file you can open from disk; `serve` is the live version.

## Where every file goes

In the game folder:

```text
Football Manager 27\
├─ fm.exe
├─ winhttp.dll                         BepInEx
├─ doorstop_config.ini                 BepInEx
├─ .doorstop_version                   BepInEx
├─ dotnet\                             BepInEx IL2CPP runtime
├─ BepInEx\
│  ├─ core\                            BepInEx
│  ├─ interop\                         generated by BepInEx on its first run
│  ├─ unity-libs\                      BepInEx
│  ├─ plugins\
│  │  └─ FmMoneyball\
│  │     └─ FmMoneyball.Loader.dll     ← FM Moneyball
│  ├─ fm-moneyball\
│  │  ├─ FmMoneyball.Exporter.dll      ← FM Moneyball
│  │  ├─ focuses.json                  written by the web app, read by F9
│  │  └─ remote\                       debug link only (F7)
│  ├─ fm-export\                       the JSON exports
│  └─ LogOutput.log                    check this first
```

In the project folder:

```text
fm-moneyball\
├─ analysis\                           Python app and the HTML/CSS/JS page
├─ data\                               profiles.json, tactic.json, report.html (your save)
├─ docs\                               screenshots
├─ exporter\                           the mod's screen reader and exporters
├─ fixtures\                           recorded exports for the tests
├─ loader\                             the BepInEx plugin entry point
├─ tools\fm.py                         debug-link helper for developers
├─ deploy.ps1 / deploy.sh              build and copy the mod into the game
├─ serve.sh                            start the web app from a shell
└─ README.md / INSTALL.md
```

Only `FmMoneyball.Loader.dll` and `FmMoneyball.Exporter.dll` go into the game. Everything else stays in the project folder.

## Building the mod from source

You need the **.NET 6 SDK or newer** and the BepInEx install from step 2. The build reads `BepInEx\core` and the `BepInEx\interop` assemblies BepInEx generated on its first run, which is why **FM must have been started once with BepInEx** before you build.

```powershell
git clone https://github.com/CallumVass/fm-moneyball.git
cd fm-moneyball
.\deploy.ps1 -GameDir "C:\Program Files (x86)\Steam\steamapps\common\Football Manager 27"
```

Or in WSL/Git Bash:

```sh
git clone https://github.com/CallumVass/fm-moneyball.git
cd fm-moneyball
GAME_DIR="/mnt/c/Program Files (x86)/Steam/steamapps/common/Football Manager 27" ./deploy.sh
```

The script builds both projects, copies the exporter to `BepInEx\fm-moneyball` and the loader to `BepInEx\plugins\FmMoneyball`. The exporter hot-reloads, so you can run the script again while FM is open; a loader change needs FM restarted.

If the build says `BepInEx.Core.dll` is missing, the `GameDir`/`GAME_DIR` is wrong. If it says the interop assemblies are missing, start FM once with BepInEx, quit it, and build again.

## Updating, uninstalling and troubleshooting

### Updating

- **A new FM Moneyball release:** replace the two DLLs. The exporter can be replaced while FM is open; the loader takes effect on the next start.
- **A new FM27 patch:** BepInEx may need to regenerate its interop assemblies, and the mod may need a rebuild. Start FM once, quit, then run `deploy.ps1`/`deploy.sh`. If F10/F11 stops finding a screen, the game's UI has changed; check `LogOutput.log` for the step it stopped at.

### Uninstalling

Delete these two folders:

```text
BepInEx\plugins\FmMoneyball
BepInEx\fm-moneyball
```

Your exports in `BepInEx\fm-export` are not touched. To remove BepInEx as well, follow the BepInEx uninstall instructions (delete `winhttp.dll`, `doorstop_config.ini`, `.doorstop_version` and the `BepInEx` folder); do not delete `GameAssembly.dll`, `UnityPlayer.dll` or anything else that came with the game.

### Troubleshooting

| What you see | What to check |
| --- | --- |
| No `FM Moneyball` line in `LogOutput.log` | BepInEx is not loading, the loader is in the wrong folder, or FM was not restarted after copying the loader. The loader goes in `BepInEx\plugins\FmMoneyball\`. |
| `Could not load FmMoneyball.Exporter.dll` | The exporter is missing from `BepInEx\fm-moneyball`, or the build did not match the game's interop assemblies. Rebuild after starting FM once. |
| The mod loads but no key does anything | FM must be the focused window. Click the game, then press the key once. Some keyboard software or overlays can swallow F-keys. |
| A collection stops partway | Press Esc to clear it, close any open menus/popups, and try again. The log names the step it was on. A game update or a non-English UI is the usual cause. |
| F10 takes forever | The player database is large; this is normal. Do not move the mouse. Hold Shift with F10 only when you need a full database read. |
| F9 says "No focus plan yet" | Open the web page once so it can write `BepInEx\fm-moneyball\focuses.json`, then press F9 again. |
| The page says "Nothing collected yet" | Press F11 (tactic) and F10 (squad) in the game first. Check `FM_EXPORT_DIR` points at the folder that contains the JSON exports. |
| The page stays on "Reading your tactic" | The profile draft is running. It needs `claude` on the `PATH` and signed in; check the terminal running the app. Use `--no-redraft` to turn automatic drafts off. |
| The page says "The new profiles could not be drafted" | Claude Code is missing, not signed in, or the call failed. The error is shown in the app and in the terminal. It retries every five minutes; `--no-redraft` avoids it. |
| Team figures are missing | Press F6 in the game. Before the season starts the Data Hub has little to show, which is expected. |
| The game will not start after installing BepInEx | Check the BepInEx install and `BepInEx\ErrorLog.log`. Temporarily rename `winhttp.dll` to disable BepInEx and confirm the game starts without it. |

The log is the first place to look for anything the mod does: `BepInEx\LogOutput.log`.

### What leaves my machine?

- The mod writes JSON files into `BepInEx\fm-export` and reads them nowhere else. It does not phone home.
- The web app serves only `localhost` and reads the export folder.
- If you leave automatic drafting on, the app runs the `claude` CLI. The fit-profile draft sends the tactic, roles, instructions and role descriptions. The later team/style/review drafts also send a summary of your squad and results, including player names, minutes, ratings and match figures. Those calls go to Anthropic through your own Claude Code account. Nothing is stored outside `data\` by this app.
- Run `serve --no-redraft` or edit `data/profiles.json` by hand if you want no network calls at all.

### FAQ

**Does it work with FM26 or FM24?** No. The exporter is written for FM27's screens and element names. The analysis side is game-agnostic, but the mod is not.

**Does it work with a custom skin?** It was built against the default FM27 UI. A skin that changes the UI Toolkit element names or layout can break the tours. Try it with the default skin first.

**Can I use it on a laptop / windowed mode?** Yes, as long as FM is the focused window while a key runs. The mod uses the game's own UI layout, not fixed screen coordinates.

**Do I need to press the keys on the right screen?** No. The mod walks to the screen it needs. Start from anywhere safe, ideally the Home or Squad screen.
