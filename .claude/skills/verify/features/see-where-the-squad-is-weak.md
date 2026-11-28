# See where the squad is weak

After pressing F10 in the game, the manager opens Home and sees the tactic's eleven slots as magnets on a board, each
with the best-eleven player and his fit; the weak and empty slots carry a red ring; the club's budgets and bank
balance are in the header; and the short lists show the biggest gaps, cases to sell and contracts ending first. When
the game exports again, the open page shows the new numbers without a reload.

## Sub-features

- `board` eleven magnets, each player once, with his fit; "Nobody plays here" where no squad player can play.
- `rings` a red ring on every slot under 50 and every slot nobody can play, and on no other.
- `money` transfer budget left, wage budget left a week, bank balance, as read from the game.
- `lists` Biggest gaps (4), Cases to sell (4), Contracts ending first (4, with "17 of 24 end on 30 May 2027").
- `phase` "With the ball" / "Without the ball" swaps the role under each magnet.
- `minutes` the Minimum minutes select re-scores everything; players short of minutes read "Not scored yet", unringed.
- `live` a newer export changes the money and "Last export" in place, with no reload.

## How to get to it (user POV)

- Open the page (`/` or `#home`); Home is also the first link in the rail.

## Driving it with control.mjs

Preconditions: the `live` scene (base data; the drive writes into its exports folder).

- **Drive.** Run `node .claude/skills/verify/scripts/control.mjs drive see-where-the-squad-is-weak`. Exit 0 and
  "Result: passed" in `.agents/studio/evidence/see-where-the-squad-is-weak/transcript.md`.
- **Board.** `.pitch a.mk` count is 11; aria-labels like "DM, Defensive Midfielder: Jack Spong, fit 48".
- **Rings.** Ringed figures are 45, 46, ?, 48, 44 (GK, DC, WBR, DML, ST).
- **Live.** The drive writes `exports/20261118-101504-GameVersion-Text.json` with "£40K / £1.5K p/w"; the header
  changes to £40K, £1.5K a week, £310.5K and the rail to "Last export 18 Nov, 10:15", while
  `window.__notReloaded` set before the write is still there.

## Gotchas

- At 450 minutes nobody in this fixture is scored (it is early in the season): all eleven read "Not scored yet",
  WBR alone keeps its ring.
- The finance figures come from the newest `*-Text.json` that has "Transfer/Wage Budget"; a new file without it
  changes only "Last export".
