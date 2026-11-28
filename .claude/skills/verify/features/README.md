# Moneyball verification map

The maintained source for proving the page does what its journeys say. One file per journey, named as its file in
`.agents/studio/journeys/`, each with a drive script of the same name in `../drives/`.

## Baseline preconditions

- Launch with `node .claude/skills/verify/scripts/control.mjs launch <scene>`; `drive` does it for you.
- `control.mjs doctor <scene>` reports `ok: true` with "Cautious 5-2-3 DM Wide - Direct Counter-Attack, 24 squad,
  last export 18 Nov, 09:40" (or "nothing collected" for `empty`).
- Never drive the user's server on port 8765 or write to the game's export folder.

## Driving conventions

- Every drive starts from a freshly seeded scene, so it can run twice and in any order.
- Prefer roles and accessible names; the routes and `aria-label`s listed in `SKILL.md` are stable.
- A new export is a newer file written into the scene's `exports/` folder; the page picks it up within 3 seconds.

## Proof and skip reporting

- The transcript records each step, what was seen and each check; screenshots and `recording.webm` sit beside it.
- A precondition the scene lacks is a failure with the reason, never a weakened check.

## Features

- [See where the squad is weak](./see-where-the-squad-is-weak.md): Home's board, rings, money, short lists,
  minimum minutes, and the live update after a new export.
- [Find an upgrade for a slot](./find-an-upgrade-for-a-slot.md): Slot's needs, depth chart, budget filter,
  Compare, Player, and Targets.
- [Decide who to sell](./decide-who-to-sell.md): Sell's ranked cases, the what-if, and typed budgets.
