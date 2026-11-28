# Decide who to sell

The manager opens Sell: squad players ranked by the case for selling, each with his reasons in words, his value and
wage beside his fit, players the tactic has no slot for told apart from poor fits, and those with too few minutes
listed apart. Ticking players is a what-if: it adds their wages and the low end of their value to the budgets,
names the slot a best-eleven player leaves and who is next there, and lists targets it brings into range. He can
type his own budgets, which the page keeps.

## Sub-features

- `ranked` cases highest first, reasons in words, value and wage beside "fit N" or "No slot for his position".
- `apart` "Too few minutes to judge", unranked, with minutes.
- `whatif` nothing ticked: "Tick players to see what selling them would free up."; ticked: "Selling 2 players frees
  £1.15K a week and £3K to £50K in fees.", Transfer budget £4.5K (now £1.5K), Wage budget £2.15K a week.
- `hole` "George Alexander is the ST in your best eleven. Nobody else is scored there."
- `closer` up to five targets now in range, each "was out of reach" or "was a stretch", and "and N more".

## How to get to it (user POV)

- Sell in the rail; a name in Home's "Cases to sell" opens that player.

## Driving it with control.mjs

Preconditions: the `base` scene.

- **Drive.** Run `node .claude/skills/verify/scripts/control.mjs drive decide-who-to-sell`. Exit 0 and
  "Result: passed" in `.agents/studio/evidence/decide-who-to-sell/transcript.md`.
- **What-if.** Tick "What if you sold Mat Mackenzie" and "What if you sold George Alexander"; the first `aside
  .sheet` reads as above.

## Gotchas

- Ticks live in the open page only (it changes nothing in the game) and are lost on a reload, by design.
- The budget boxes start empty, with the game's figure as placeholder; a box left blank means "use the game's".
