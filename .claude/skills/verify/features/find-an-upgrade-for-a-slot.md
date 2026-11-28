# Find an upgrade for a slot

From a weak slot on Home, the manager opens that slot: what it needs (both roles, the weighted stats), a depth chart
ranking squad players and targets together on one 0 to 100 scale with a line at his best-eleven player, each target
marked within budget, a stretch or out of reach (out of reach hidden until he unticks the filter), and a Compare
pane he fills by picking a row. A name opens that player. Targets lists every scored target for whichever slot.

## Sub-features

- `open` a ringed magnet or a Biggest gaps row opens `#slot-<code>`; "Slots" in the rail opens the last slot looked at.
- `needs` with-the-ball and without-the-ball roles with traits; stats by weight, "lower is better" where it is.
- `depth` one ranking, highest fit first; `+N` against your best; "Not scored, 13 of 45 minutes" for the short of minutes.
- `budget` "Within budget", "A stretch", "Out of reach" (red); "4 hidden" beside the tick; unticking shows them.
- `compare` picking a target row (click or Enter) fills Compare in place: seven stats' percentiles, cost, a verdict.
- `player` the name opens `#player-<id>`: fit by slot and every stat against your best there.
- `nobody` `#slot-WBR`: "Nobody plays here", "With so few, the score says little."
- `targets` 14 upgrades in range, "No cover" first; slot chips; Only upgrades; Gain sort.

## How to get to it (user POV)

- Home: a magnet on the board, or a row in Biggest gaps.
- The rail's Slots link; the slot tabs on any slot page; a slot code on Tactic or Player.

## Driving it with control.mjs

Preconditions: the `base` scene.

- **Drive.** Run `node .claude/skills/verify/scripts/control.mjs drive find-an-upgrade-for-a-slot`. Exit 0 and
  "Result: passed" in `.agents/studio/evidence/find-an-upgrade-for-a-slot/transcript.md`.
- **Depth chart.** On `#slot-DML`: Junior Gyamfi 77 +28, Charlie Rowan 62 +14, … Jack Spong 48 (Squad); the lede
  ends "The line marks your best, 48."
- **Compare.** Clicking Charlie Rowan's row (not his name) puts "Charlie Rowan" beside "Jack Spong" and leaves the
  URL at `#slot-DML`.

## Gotchas

- Clicking a target's name navigates to his page; click the bar or meta of the row to pick him for Compare.
- Squad rows are not pickable: Compare always measures a target against your best-eleven player.
