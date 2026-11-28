---
name: verify
description: >-
  Drive the Moneyball web page (python3 -m analysis serve, one hash-routed HTML page beside Football Manager) the way
  the manager uses it, in Chromium, against seeded copies of the game's exports, and keep the evidence. Use to prove
  a journey (see where the squad is weak, find an upgrade for a slot, decide who to sell) or any change to a screen,
  in the running app rather than in tests.
---

# Verify Moneyball in the running app

The surface is one web page served by Python's standard library. The manager reads it in a desktop browser beside
the game; the game's mod writes JSON exports into a folder, and the open page redraws within a few seconds of a new
one. There is no sign-in and no database: the state is the export folder and `profiles.json` in a data
folder.

Run everything from the project folder, `/home/callu/dev/fm-moneyball`.

## Launch

```sh
node .claude/skills/verify/scripts/control.mjs launch base      # prints {"scene","pid","url"}
```

`launch` rebuilds the scene from `fixtures/base` with `.agents/studio/work/seed.mjs`, starts
`python3 -m analysis --exports <scene>/exports --data <scene>/data serve --port <free port> --min-minutes 45`
in its own process group, and returns once `/data.json?min=45` answers with the scored data (or, for `empty`, the
nothing-collected state). Ready means that answer, not just an open port.

Scenes (in `.agents/studio/work/scenes/<scene>/`):

| Scene | What it holds | Shows |
| --- | --- | --- |
| `base` | The game's export run of 18 Nov 2026 09:39 to 09:40 and its drafted profiles: the mockups' data | every screen; `#slot-WBR` is the "nobody plays here" state |
| `live` | The same, for a drive that adds a newer export file while the page is open | live update |
| `empty` | No exports, no profiles | "Nothing collected yet" |
| `changed` | DML's role with the ball changed to Deep-Lying Playmaker after its profile was drafted | "Your tactic changed." |

Never point a drive at the game's own export folder
(`/mnt/c/Program Files (x86)/Steam/steamapps/common/Football Manager 27/BepInEx/fm-export`): it is the user's live
data and is read-only to us. Never drive the user's own server on port 8765.

## Doctor

```sh
node .claude/skills/verify/scripts/control.mjs doctor base
```

Read-only. `ok: true` means the process this skill launched is alive, a python process with that scene's export
folder on its command line serves the recorded port, and the data answers (it prints the tactic, squad size and
last export time). Run it first whenever anything looks off.

## Drive

Each journey has a drive script in `drives/<journey>.mjs`, named as its file in `.agents/studio/journeys/`, and a
feature file in `features/<journey>.md` saying what it proves. To drive one start to done:

```sh
node .claude/skills/verify/scripts/control.mjs drive see-where-the-squad-is-weak
node .claude/skills/verify/scripts/control.mjs drive find-an-upgrade-for-a-slot
node .claude/skills/verify/scripts/control.mjs drive decide-who-to-sell
```

`drive` launches the journey's scene fresh, opens Chromium at 1440 by 900 (en-GB, Europe/London) with Playwright from
`~/.agents/skills/ui-lead/scripts/node_modules`, runs the steps, stops the server, and exits 1 if any check failed.
A drive script exports `scene` and a default `async (ctx)`; `ctx` has `page`, `url`, `scene` (the scene folder),
`step(text)`, `saw(text)`, `shot(name)` and `expect(ok, what)`.

Handles to drive by (stable, from the page itself):

- Routes: `#home`, `#slot-<code>` (e.g. `#slot-DML`), `#targets`, `#sell`, `#player-<id>`, `#tactic`.
- Rail: `getByRole("navigation", { name: "Main" })` with links Home, Slots, Targets, Sell, Tactic.
- Home: the select `getByRole("combobox", { name: "Minimum minutes" })`; buttons "With the ball" / "Without the
  ball"; magnets `.pitch a.mk[href='#slot-DML']` whose `aria-label` reads "DM, Defensive Midfielder: Jack Spong, fit
  48"; a red ring is `.mk .ring`; header money `header .money`; sheets by heading "Biggest gaps", "Cases to sell",
  "Contracts ending first".
- Slot: tabs `getByRole("navigation", { name: "Slots" })`; checkbox `getByRole("checkbox", { name: /Hide out of
  reach/ })`; depth rows `ol.d-rows > li.d-row`; a target row is picked for Compare by clicking it (not its name) or
  by focusing `li.d-row[data-pick]` and pressing Enter; Compare is `section.compare`.
- Targets: chips are buttons named "All slots", "GK", "DML"…; checkboxes "Only upgrades", "Hide out of reach";
  the sort button is named "Gain, sorted highest first".
- Sell: checkboxes named "What if you sold <name>"; the what-if is the `aside .sheet`. Nothing on
  the page is typed: every figure comes from the game.

A new export from the game is imitated by writing a newer, valid export file into the scene's `exports/` folder
(see the live step in `drives/see-where-the-squad-is-weak.mjs`). The page polls `/stamp` every 3 seconds.

## Evidence

Each drive writes `.agents/studio/evidence/<journey>/`: `transcript.md` (every step, what was seen, each check as ok
or FAILED, and the result), numbered screenshots, `recording.webm` (the whole drive), and `failure.png` when it
failed. Proof standards: go through the page as the manager does (clicks, ticks, typing; never by setting state in
the page), capture the action and the state after it, and check side effects where there is one (a live update is checked to have happened without a reload).

## Cleanup

```sh
node .claude/skills/verify/scripts/control.mjs stop            # every scene this skill launched
node .claude/skills/verify/scripts/control.mjs stop base       # one
```

`stop` kills only the process groups `launch` recorded in `.agents/studio/work/verify/`, never by name (`pkill -f`
and `killall` would also kill the shell running them here). It leaves `.agents/studio/evidence/` alone. `drive`
stops its own server.

## Shots of the screens against the mockups

Not part of a drive, but the same scenes: `node <studio>/skills/build/scripts/shoot-app.mjs
.agents/studio/work/shots.mjs [screen ...]` shoots each approved screen and state at 1440, 1024 and 390.
