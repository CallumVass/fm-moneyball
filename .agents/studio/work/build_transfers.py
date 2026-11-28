"""Draws the Transfers screen mockup from the app's live data and the app's own stylesheet."""
import html
import json
from pathlib import Path

ROOT = Path(__file__).parents[3]
D = json.loads((Path(__file__).parent / "data-transfers.json").read_text())
SQUAD = {p["id"]: p for p in D["squad"]}
E = html.escape

EXTRA = '''
.tr-panes{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:var(--s-6);align-items:start}
.tr-heads,.tr-row{display:grid;gap:var(--s-3);align-items:center}
.tr-in .tr-heads,.tr-in .tr-row{grid-template-columns:minmax(0,1.3fr) 48px 52px minmax(0,1.2fr) 72px}
.tr-out .tr-heads,.tr-out .tr-row{grid-template-columns:minmax(0,1fr) 72px}
.tr-row{padding:7px 0;border-bottom:1px solid var(--line)}
.tr-who{display:flex;flex-direction:column;min-width:0} .tr-apps,.tr-rating{text-align:right;font-size:var(--fs-1)}
.tr-fit{display:grid;grid-template-columns:44px minmax(0,1fr) 24px;gap:8px;align-items:center} .tr-fit .num{text-align:right}
.tr-fee{text-align:right;font-family:var(--figures);font-weight:var(--figures-weight);font-size:var(--fs-3)} .tr-fee.is-words{font:400 var(--fs-1) var(--text);color:var(--ink-2)}
.tr-heads>:nth-child(2),.tr-heads>:nth-child(3){text-align:right}
@media (max-width:1200px){.tr-panes{grid-template-columns:minmax(0,1fr)}}
@media (max-width:760px){
  .tr-heads{display:none}
  .tr-in .tr-row{grid-template-columns:minmax(0,1fr) 72px;grid-template-areas:"who fee" "fit fit"}
  .tr-in .tr-who{grid-area:who} .tr-in .tr-fee{grid-area:fee} .tr-in .tr-fit{grid-area:fit} .tr-apps,.tr-rating{display:none}
}
'''


def money(n):
    return "£" + (f"{n / 1e6:.2f}".rstrip("0").rstrip(".") + "M" if n >= 1e6 else f"{n / 1e3:.{2 if n < 1e4 else 1}f}".rstrip("0").rstrip(".") + "K" if n >= 1e3 else f"{n:.0f}")


def fee(row):
    words = row["fee"] in (None, 0)
    return f'<span class="tr-fee{" is-words" if words else ""}">{E(row["feeText"])}</span>'


def page():
    season = D["transfers"][0]
    ins = ""
    for row in season["in"]:
        p = SQUAD.get(row["id"])
        name = f'<a href="#"><b>{E(row["name"])}</b></a>' if p else f'<b>{E(row["name"])}</b>'
        if p and p.get("bestScore") is not None:
            slot = p.get("elevenSlot") or p["bestSlot"]
            score = p["fits"][slot]["score"]
            fit = (f'<span class="tr-fit"><span class="slot">{slot}</span><span class="track"><span class="fill" style="width:{score}%"></span></span>'
                   f'<span class="num">{round(score)}</span></span>')
        elif p:
            fit = '<span class="sub">Not scored yet</span>'
        else:
            fit = '<span class="sub">Not in your first-team squad</span>'
        rating = f'{row["rating"]:.2f}' if row["rating"] is not None else ""
        ins += (f'<li class="tr-row"><span class="tr-who">{name}<span class="sub">{E(row["date"])}, {"a free agent" if row["club"] == "Free Agent" else "from " + E(row["club"])}</span></span>'
                f'<span class="tr-apps">{E(row["apps"])}</span><span class="tr-rating">{rating}</span>{fit}{fee(row)}</li>')
    outs = "".join(
        f'<li class="tr-row"><span class="tr-who"><b>{E(row["name"])}</b><span class="sub">{E(row["date"])}, {"released" if row["club"] == "Free Agent" else "to " + E(row["club"])}</span></span>{fee(row)}</li>'
        for row in season["out"])
    net = season["net"]
    net_text = ("−" if net < 0 else "+" if net > 0 else "") + money(abs(net))
    undisclosed = f' {season["undisclosed"]} fee is undisclosed and not counted.' if season["undisclosed"] else ""
    links = "".join(f'<a href="#"{" aria-current=\"page\"" if n == "Transfers" else ""}>{n}</a>' for n in ("Home", "Slots", "Targets", "Sell", "Transfers", "Tactic"))
    css = (ROOT / "analysis" / "page.css").read_text() + EXTRA
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moneyball, Transfers</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700&family=Barlow:wght@400;500;600&display=swap">
<style>{css}</style>
</head>
<body>
<div class="app">
<nav class="rail" aria-label="Main">
  <div class="brand"><span class="brand-name">Moneyball</span><span class="brand-club">{E(D["clubName"])}</span></div>
  <div class="links">{links}</div>
  <p class="stamp-time">Last export {E(D["lastExport"])}</p>
</nav>
<main class="main transfers">
  <header class="top">
    <div class="title"><h1>Transfers</h1>
      <p class="summary">Done deals, as the game's Transfer History lists them.{undisclosed}</p></div>
    <dl class="money"><div><dt>Spent</dt><dd>{money(season["spent"])}</dd></div><div><dt>Received</dt><dd>{money(season["received"])}</dd></div>
      <div><dt>Net</dt><dd>{net_text}</dd></div></dl>
  </header>
  <div class="seg" role="group" aria-label="Season" style="align-self:flex-start"><button aria-pressed="true">Season {season["season"]}</button></div>
  <div class="tr-panes">
    <section class="sheet tr-in"><h2>In ({len(season["in"])})</h2>
      <div class="heads tr-heads"><span>Player</span><span>Apps</span><span>Rating</span><span>Fit now, in his best slot</span><span>Fee</span></div>
      <ol>{ins}</ol></section>
    <section class="sheet tr-out"><h2>Out ({len(season["out"])})</h2>
      <div class="heads tr-heads"><span>Player</span><span>Fee</span></div>
      <ol>{outs}</ol></section>
  </div>
</main>
</div>
</body>
</html>
'''


if __name__ == "__main__":
    (ROOT / ".agents/studio/design/screens/transfers.html").write_text(page(), encoding="utf-8")
