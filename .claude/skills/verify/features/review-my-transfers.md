# Review my transfers

Journey: `.agents/studio/journeys/review-my-transfers.md`. Screen: `#transfers`.

## What it does

- `totals` Spent, Received and Net for the season in the header, summed from the listed fees; "1 fee is undisclosed
  and not counted." when the game left a fee blank.
- `seasons` one button per season the exports hold, newest first; the game's own season label decides.
- `in` each signing: date, where from ("a free agent"), apps, rating, fee, and his fit in his best-eleven slot (or
  best slot), "Not scored yet", or "Not in your first-team squad". A signing in the squad links to his player page.
- `out` each player who left: date, where to ("released"), fee or "Undisclosed".
- A deal that is in many exports is listed once.

## How to get to it (user POV)

- Transfers in the rail.

## Driving it with control.mjs

Preconditions: the `live` scene (the drive copies the history export to a newer batch, as a second F10 would).

- **Drive.** Run `node .claude/skills/verify/scripts/control.mjs drive review-my-transfers`. Exit 0 and
  "Result: passed" in `.agents/studio/evidence/review-my-transfers/transcript.md`.

## Gotchas

- Rows are `.tr-in .tr-row` and `.tr-out .tr-row`; the season buttons are in `.tr-seasons`.
- The net uses a true minus sign (U+2212).
