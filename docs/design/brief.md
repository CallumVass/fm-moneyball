# Design brief

## 1. Who and where

One person: the manager who owns this Football Manager 27 save. They play at home in long sessions, with the game
full screen on one monitor and this app in a browser on a second screen, or alt-tabbed. The main width is a desktop
browser, 1440. It must also work in half a screen (1024) and on a phone on the sofa (390).

They come after most matches and often in transfer windows. What must feel effortless: seeing where the team is
weak, and who would fix it that the club can afford, without reading a table first.

There are no public pages, sign-in or accounts.

## 2. How it's organised

A rail of five places. Data arrives by itself: F10 in the game sends squad, player database and finances; F11 sends
the tactic. The open page updates within a few seconds, with no reload.

| Screen | Route | What it is for |
| --- | --- | --- |
| Home | `#home` | Where the team is weak, what the club can spend, and the first moves to consider |
| Slot | `#slot-<code>` | What one slot needs, everyone who can play it ranked on one scale, and a head-to-head |
| Targets | `#targets` | Every scored target in one sortable table, for whichever slot |
| Sell | `#sell` | The case for selling each squad player, and what ticked sales would free up |
| Player | `#player-<id>` | One player: his fit in each slot he can play and the stats behind it |
| Tactic | `#tactic` | The tactic as read from the game: both roles per slot and the team instructions |

Flows:

- **See where the squad is weak.** Home. The board shows the best eleven; ringed magnets are the weak slots.
- **Find an upgrade.** Home, pick a ringed magnet or a row in Biggest gaps, which opens that Slot. Pick a target in
  the depth chart to compare him with your best. Pick his name to open Player.
- **Decide who to sell.** Sell. Tick players to see the wages and fees freed and the targets that brings into range.

"Slots" in the rail opens the slot last looked at, or the biggest gap the first time.

## 3. How the key tasks work

- **Picking, not typing.** Everything is a click on a magnet, a tab or a row. The only typed fields are the two
  budget overrides, kept from the current app, on Sell beside the freed-up figures.
- **One scale.** Every fit is 0 to 100 and drawn as the same bar. On a slot's depth chart a vertical line marks
  your best player there, so a target is better when his bar passes the line.
- **Budget is a filter you can lift.** Out-of-reach targets are hidden by default with a count ("4 hidden"). One
  tick shows them, marked in red.
- **Compare in place.** On Slot, the row you pick fills the Compare pane beside the chart. No page change.
- **Sell is a what-if.** Ticking a player changes nothing in the game. It adds his wage and the low end of his value
  to the budgets on that screen and lists the targets now in range.
- **Minimum minutes** is one select in the header of Home. It applies everywhere.

## 4. The direction

Tactics board, in `DESIGN.md`. There is one density: calm and dense, using the whole width. The board is the only
framed thing. Lists are ruled sheets, not cards. Red means "this is the problem" and nothing else.

## 5. What to build it with

One hand-written HTML page with plain CSS and JavaScript, served by `analysis/server.py` (Python standard library),
as now. No framework, no build step, no component library (parts list: none). Fonts from Google Fonts. The page
fetches `data.json` and redraws; screens are hash routes. The analysis step works out every number, so the page
only draws.

New data the screens need from the analysis step: the best eleven (below), the gaps list, contracts by date, and
the what-if sums on Sell.

## Rules the sample data follows

- **Best eleven.** Each squad player is used once. The eleven is the assignment with the highest total fit. A slot
  nobody can play, or nobody is scored for, is left empty.
- **Fit states.** Strong 65 and over, fine 50 to 64, weak under 50.
- **Biggest gaps.** One row per slot where a target in range beats your best-eleven player, biggest gain first. A
  slot with nobody in it comes first and says "No cover". In range means within budget or a stretch.
- **Budget marks.** Within budget: the whole value range and wage fit. A stretch: only the low end fits. Out of
  reach: none of it fits. The worse of fee and wage counts.
- **Depth chart.** Squad and targets together, highest fit first. Players who can play the slot but have too few
  minutes come last, unranked, with their minutes.
- **Cases to sell.** Highest case first. Players with too few minutes to judge are listed apart, unranked.
- **Contracts ending first.** Best-eleven players, soonest end date first, then highest fit.
- **Your best.** Everywhere a target is measured against "your best", that is the best-eleven player in that slot.
- **Targets.** Each target in the slot he fits best, sorted by gain over your best there, biggest first, a slot with
  no cover before all. Ties keep the higher fit first. "Only upgrades" (on by default) hides gains of 0 or less.
- **Small pools.** When fewer than 5 players can play a slot, the depth chart says the score says little.
- **Selling a best-eleven player.** The what-if names the slot he leaves and the next scored squad player there.
- **What-if on Sell.** Wages freed is the sum of the ticked wages. Fees are shown as a range, and only the low end
  is added to the transfer budget.

## Messages the app composes

| Where | State | Text |
| --- | --- | --- |
| Home header | minimum under 450 | "Under 450 minutes, scores are first impressions." |
| Home header | 450 or more | nothing |
| Home | nothing collected yet | "Nothing collected yet" and the two keys to press |
| Gap row | nobody plays the slot | "Nobody plays here" and "No cover" |
| Gap row | no target in range beats yours | the row is left out |
| Biggest gaps | no rows at all | "No target in range beats your best eleven." |
| Depth chart | hidden rows | "4 hidden" beside the tick; nothing when none are hidden |
| Depth chart row | too few minutes | "Not scored, 13 of 45 minutes" |
| Compare verdict | a stretch | "A stretch. Only the low end of his value fits." |
| Compare verdict | within budget | "Within budget." |
| Compare verdict | out of reach | "Out of reach. His value and wage are above what you have." |
| Depth chart | fewer than 5 in the pool | "With so few, the score says little." |
| Sell what-if | a ticked player is in the best eleven | "George Alexander is the ST in your best eleven. Nobody else is scored there." or "… Darryl Sanders is next there." |
| Sell what-if | nobody ticked | "Tick players to see what selling them would free up." |
| Sell what-if | one or more ticked | "Selling 2 players frees £1.15K a week and £3K to £50K in fees." |
| Any screen | tactic changed since profiles were drafted | "Your tactic changed. Scores for DML still describe the old role, until its profile is redrafted." |

## Could add (not designed)

- A money view: wage against fit for the whole squad, and the club's income and spending.
- Trends: fit and form over time, one point per export.
- Scout knowledge and recommendation beside each target.
