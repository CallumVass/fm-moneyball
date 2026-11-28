# Design: Tactics board

The look of the Moneyball web app. Chosen by the manager on 18 Nov 2026 from three directions.

## Grammar

**Reference.** The magnetic tactics board on a dressing-room wall: a green printed pitch in an aluminium frame,
round magnets, white name strips, and a dry-wipe marker.

The screens are made of six things, and nothing else:

| Noun | What it holds | How it looks |
| --- | --- | --- |
| The board | The eleven slots of the tactic | Green pitch, white lines, an 8px frame-grey border. The only framed thing on any screen. |
| A magnet | One player in one slot, with his fit score | A 46px disc. Its fill says how well he fits (states below). |
| A name strip | The player's name under his magnet | White strip, navy text, 3px radius, hard 1px shadow. |
| The ring | What is wrong | A red marker ring, drawn by hand, round a weak or empty magnet. |
| A sheet | A ruled list or table beside the board | No box. A heading, a thin rule under the column heads, a thin rule between rows. |
| A diagram | A linked chart or plot (scatter, radar, trendline, diverging lollipop, goal pitch map) | Crisp inline SVG straight on the whiteboard, thin rules in `--line`, navy for your squad/actual, slate for targets/overlays, pitch green for strengths, marker red for concerns and thresholds. Linked by hover and click to its sheet. |

Verbs: **pick** a magnet, dot or row (opens or selects that slot, player or overlay), **wipe** (hide what is out of reach), **tick** (mark a
player as sold on the sheet or scatter plot, to see what it frees).

A screen that needs a new noun or verb adds it here first, with why.

## Colour as state

Fit, used the same way on a magnet, a slot tab and a legend key:

| State | Score | Magnet |
| --- | --- | --- |
| Strong | 65 and over | Solid navy, white figure |
| Fine | 50 to 64 | White, navy rim, navy figure |
| Weak | under 50 | White, red figure, inside the red ring |
| Not scored | too few minutes, or nobody plays there | Dashed white outline, a question mark, inside the red ring when nobody plays there |

Two series on a bar: navy is your squad, slate is a target. Every bar row also carries the word "Squad" or "Target".

**The accent is marker red, and it means "this is the problem".** It marks a weak slot, the gain you are missing,
and a target that is out of reach. It is never on a button, a link or a heading.

## Palette

| Token | Hex | Use |
| --- | --- | --- |
| `--ground` | #F3F5F2 | Page: the whiteboard |
| `--surface` | #FFFFFF | Rail, name strips, controls, the open row |
| `--line` | #D5DAD6 | Rules between rows |
| `--ink` | #17233C | Text, strong magnets, squad bars, the current nav item |
| `--ink-2` | #55607A | Secondary text |
| `--accent` | #C92A1A | Marker red: the problem |
| `--pitch` | #2F7A4F | The board |
| `--frame` | #AEB6BD | The board's frame |
| `--bar-2` | #7F8CA8 | Target bars |
| `--track` | #E3E7E4 | Bar tracks |

## Type

- **Barlow Condensed 700** for headings, slot codes and every score: the printed strip on a coaching board and
  squad-number lettering. Sentence case.
- **Barlow 400, 500, 600** for text, labels and tables. Tabular figures everywhere.
- Scale: 13 (secondary), 15 (text), 18, 24 (section headings, money figures), 38 (page heading). Nothing under 12.

## Layout

Desktop first, beside the game. A 200px rail, then the screen. Home at 1440:

```text
+--------+-----------------------------------------------------------+
| Money- | Cautious 5-2-3 DM Wide          Transfer | Wage  | Bank   |
| ball   | Minimum minutes [45]             £1.5K   | £1K/w | £299K  |
|        +----------------------+------------------------------------+
| Home   | Best eleven          | Biggest gaps                       |
| Slots  | +------------------+ | slot | your best | target | gain   |
| Targets| |   the board      | | ...4 rows                          |
| Sell   | |   11 magnets     | +-----------------+------------------+
| Tactic | |                  | | Cases to sell   | Contracts ending |
|        | +------------------+ | ...4 rows       | ...4 rows        |
| export | legend               |                 |                  |
+--------+----------------------+-----------------+------------------+
```

Under 1200 the rail becomes a bar across the top. Under 760 everything stacks, the board first.
An app screen uses the whole width: no narrow centred column, no boxed cards.

## Signature

The board with the red ring round the weak slots. It is the first thing on Home.

## Imagery and motion

No pictures: the board is the picture. No animation. When new data arrives the numbers change in place.

## Spacing and shape

Spacing steps 6, 12, 16, 24, 32. Radius 6px on controls and tabs, 4px on bars, 3px on name strips, full on magnets.
Shadows are hard and one pixel, as on a magnet: never soft or blurred.
