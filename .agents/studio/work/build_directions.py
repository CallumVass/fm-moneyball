"""Draws the three directions (home and a slot's depth chart) from the app's live data.

Run from the project folder:  python3 .agents/studio/work/build_directions.py
Each output file is self-contained HTML in .agents/studio/design/directions/.
"""
import html
import json
from pathlib import Path

WORK = Path(__file__).parent
OUT = WORK.parent / "design" / "directions"
D = json.loads((WORK / "data.json").read_text())
P = {p["id"]: p for p in D["squad"] + D["targets"]}
SLOTS = {s["slot"]: s for s in D["slots"]}
E = html.escape

# x across, y up the pitch, as percentages. Wide slots are pulled in so their names stay on the pitch.
SPOT = {"GK": (50, 13), "DCR": (76, 34), "DC": (50, 31), "DCL": (24, 34), "WBR": (86, 53), "WBL": (14, 53),
        "DMR": (62, 52), "DML": (38, 52), "AMR": (77, 73), "AML": (23, 73), "ST": (50, 90)}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FOCUS = "DML"  # the slot the dense screen shows


def state(score):
    return "none" if score is None else "strong" if score >= 65 else "fine" if score >= 50 else "weak"


def grade(score):
    return "" if score is None else "A" if score >= 70 else "B" if score >= 60 else "C" if score >= 50 else "D" if score >= 40 else "E"


def money(n, week=False):
    if n is None:
        return "Unknown"
    text = f"£{n / 1e6:.2f}".rstrip("0").rstrip(".") + "M" if n >= 1e6 else f"£{n / 1e3:.{2 if n < 1e4 else 1}f}".rstrip("0").rstrip(".") + "K" if n >= 1e3 else f"£{n:.0f}"
    return text + (" a week" if week else "")


def date(text):
    if not text or text.count("/") != 2:
        return text if text and text not in ("-", "N/A") else "No contract"
    day, month, year = text.split("/")
    return f"{int(day)} {MONTHS[int(month) - 1]} {year}"


def value(p):
    return p["value"].replace(" - ", " to ") if p["value"] and p["value"] != "N/A" else "Unknown"


def wage(p):
    return p["wage"].replace(" - ", " to ").replace(" p/w", " a week") if p["wage"] and p["wage"] != "N/A" else "No wage"


def afford(p):
    order = {"yes": 0, "stretch": 1, "no": 2}
    marks = [a for a in (p["affordFee"], p["affordWage"]) if a]
    return max(marks, key=lambda a: order[a]) if marks else None


AFFORD = {"yes": "Within budget", "stretch": "A stretch", "no": "Out of reach", None: "Budget unknown"}


def role(slot):
    a, b = slot["inPossession"]["role"], slot["outOfPossession"]["role"]
    return a if a == b else f"{a} / {b}"


def best_eleven():
    """Each player once, chosen to give the highest total fit."""
    order = [s["slot"] for s in D["slots"]]
    options = {code: [(r["id"], r["score"]) for r in SLOTS[code]["ranked"] if P[r["id"]]["source"] == "squad"] for code in order}
    best = (-1.0, {})

    def walk(index, used, total, picked):
        nonlocal best
        if index == len(order):
            if total > best[0]:
                best = (total, dict(picked))
            return
        code = order[index]
        for pid, score in options[code]:
            if pid not in used:
                picked[code] = (pid, score)
                walk(index + 1, used | {pid}, total + score, picked)
                del picked[code]
        walk(index + 1, used, total, picked)

    walk(0, frozenset(), 0.0, {})
    return best[1]


XI = best_eleven()


def gaps():
    rows = []
    for slot in D["slots"]:
        mine = XI.get(slot["slot"])
        mine_score = mine[1] if mine else None
        target = next((r for r in slot["ranked"] if P[r["id"]]["source"] == "target" and afford(P[r["id"]]) != "no"
                       and (mine_score is None or r["score"] > mine_score)), None)
        if target is None and mine is not None:
            continue
        gain = None if mine is None or target is None else target["score"] - mine_score
        rows.append({"slot": slot, "mine": mine, "target": target, "gain": gain,
                     "sort": 200 if mine is None else gain})
    return sorted(rows, key=lambda r: -r["sort"])


# ---------------------------------------------------------------- shared markup

def rail(theme, current):
    links = "".join(f'<a href="#"{" aria-current=\"page\"" if name == current else ""}>{name}</a>'
                    for name in ("Home", "Slots", "Targets", "Sell", "Money"))
    return f'''<nav class="rail" aria-label="Main">
  <div class="brand"><span class="brand-name">Moneyball</span><span class="brand-club">Farnham</span></div>
  <div class="links">{links}</div>
  <p class="stamp-time">Last export 18 Nov, 09:40</p>
</nav>'''


def marker(theme, slot, phase="inPossession"):
    code = slot["slot"]
    x, y = SPOT[code]
    mine = XI.get(code)
    score = mine[1] if mine else None
    name = P[mine[0]]["name"] if mine else "Nobody plays here"
    kind = state(score)
    figure = "" if score is None else str(round(score))
    extra = ""
    if theme["id"] == "tactics-board" and kind in ("weak", "none"):
        extra = ('<svg class="ring" viewBox="0 0 100 100" aria-hidden="true"><path d="M52 6c26 1 43 20 42 44-1 26-21 44-46 43'
                 'C22 92 5 73 7 48 9 24 27 7 50 6c5 0 9 1 13 3"/></svg>')
    if theme["id"] == "scouts-report":
        badge = f'<span class="mk-badge">{grade(score) or "?"}</span>'
    else:
        badge = f'<span class="mk-badge">{figure or "?"}</span>'
    label = f"{slot['position']}, {slot[phase]['role']}: {name}" + (f", fit {figure}" if figure else "")
    typed = f' <span class="mk-fig">{figure}</span>' if theme["id"] == "scouts-report" and figure else ""
    return (f'<a class="mk is-{kind}" href="#" style="left:{x}%;top:{100 - y}%" aria-label="{E(label)}">{extra}{badge}'
            f'<span class="mk-name">{E(name)}</span><span class="mk-role">{E(slot[phase]["abbreviation"])}{typed}</span></a>')


PITCH_LINES = '''<svg class="lines" viewBox="0 0 68 88" preserveAspectRatio="none" aria-hidden="true"><g fill="none">
<rect x="2" y="2" width="64" height="84"/><line x1="2" y1="44" x2="66" y2="44"/><circle cx="34" cy="44" r="8"/>
<rect x="15" y="2" width="38" height="13"/><rect x="25" y="2" width="18" height="5"/>
<rect x="15" y="73" width="38" height="13"/><rect x="25" y="81" width="18" height="5"/></g></svg>'''


def legend(theme):
    if theme["id"] == "scouts-report":
        items = [("strong", "A or B, 60 and over"), ("fine", "C, 50 to 59"), ("weak", "D or E, under 50"), ("none", "Not scored")]
    else:
        items = [("strong", "Strong, 65 and over"), ("fine", "Fine, 50 to 64"), ("weak", "Weak, under 50"), ("none", "Not scored")]
    return '<ul class="legend">' + "".join(f'<li><span class="key is-{k}"></span>{t}</li>' for k, t in items) + "</ul>"


def money_strip():
    club = D["club"]
    return f'''<dl class="money">
  <div><dt>Transfer budget left</dt><dd>{money(club["transferBudget"])}</dd></div>
  <div><dt>Wage budget left</dt><dd>{money(club["maxWage"], True)}</dd></div>
  <div><dt>Bank balance</dt><dd>{money(club["balance"])}</dd></div>
</dl>'''


def home(theme):
    gap_rows = ""
    for index, row in enumerate(gaps()[:4]):
        slot, mine, target = row["slot"], row["mine"], row["target"]
        mine_text = f'<b>{E(P[mine[0]]["name"])}</b><span class="num">{round(mine[1])}</span>' if mine else "<b>Nobody plays here</b>"
        if target:
            t = P[target["id"]]
            fix = (f'<span class="pick{" is-top" if index == 0 else ""}"><b>{E(t["name"])}</b><span class="num">{round(target["score"])}</span></span>'
                   f'<span class="sub">{E(t["club"])}, {value(t)}</span>')
        else:
            fix = '<span class="sub">No scored target in range</span>'
        gain = '<span class="gain is-words">No cover</span>' if row["gain"] is None else f'<span class="gain">+{round(row["gain"])}</span>'
        gap_rows += (f'<li class="row row-gap"><span class="slot">{slot["slot"]}</span>'
                     f'<span class="cell"><span class="sub">{E(role(slot))}</span><span class="who">{mine_text}</span></span>'
                     f'<span class="cell">{fix}</span>{gain}</li>')

    sell_rows = ""
    for case in [c for c in D["sell"] if c["case"] is not None][:4]:
        p = P[case["id"]]
        sell_rows += (f'<li class="row row-sell"><span class="cell"><b>{E(p["name"])}</b><span class="sub">{value(p)}, {wage(p)}</span></span>'
                      f'<span class="meter"><span class="track"><span class="fill" style="width:{case["case"]}%"></span></span><span class="num">{case["case"]}</span></span>'
                      f'<span class="why">{E(case["reasons"][0]) if case["reasons"] else ""}</span></li>')

    eleven = sorted((P[pid] | {"fit": score, "slot": code} for code, (pid, score) in XI.items()),
                    key=lambda p: (p["expires"][-4:], -p["fit"]))
    ending = [p for p in D["squad"] if p["expires"] == "30/5/2027"]
    contract_rows = "".join(
        f'<li class="row row-contract"><span class="cell"><b>{E(p["name"])}</b><span class="sub">{p["slot"]}, fit {round(p["fit"])}</span></span>'
        f'<span class="cell fig"><span>{date(p["expires"])}</span><span class="sub">{wage(p)}</span></span></li>'
        for p in eleven[:4])

    markers = "".join(marker(theme, slot) for slot in D["slots"])
    return f'''<div class="app">
{rail(theme, "Home")}
<main class="main home">
  <header class="top">
    <div class="title">
      <h1>{E(D["tactic"]["name"].split(" - ")[0])}</h1>
      <p class="caution"><label>Minimum minutes <select aria-label="Minimum minutes"><option>45</option><option>90</option><option>180</option><option>270</option><option>450</option><option>900</option></select></label> Under 450 minutes, scores are first impressions.</p>
    </div>
    {money_strip()}
  </header>
  <div class="body">
    <section class="board" aria-label="Best eleven">
      <div class="board-head"><h2>Best eleven</h2>
        <div class="seg" role="group" aria-label="Roles shown"><button aria-pressed="true">With the ball</button><button aria-pressed="false">Without the ball</button></div></div>
      <div class="pitch">{PITCH_LINES}{markers}</div>
      {legend(theme)}
    </section>
    <div class="sheets">
      <section class="sheet wide"><h2>Biggest gaps</h2>
        <div class="heads heads-gap"><span>Slot</span><span>Your best</span><span>Best target in range</span><span>Gain</span></div>
        <ol class="rows">{gap_rows}</ol></section>
      <section class="sheet"><h2>Cases to sell</h2>
        <div class="heads heads-sell"><span>Player</span><span>Case</span></div>
        <ol class="rows">{sell_rows}</ol></section>
      <section class="sheet"><h2>Contracts ending first</h2>
        <div class="heads heads-contract"><span>{len(ending)} of {len(D["squad"])} end on 30 May 2027</span><span>Ends</span></div>
        <ol class="rows">{contract_rows}</ol></section>
    </div>
  </div>
</main>
</div>'''


def dense(theme):
    slot = SLOTS[FOCUS]
    mine = XI.get(FOCUS)
    best = slot["squadBest"]

    tabs = ""
    for s in D["slots"]:
        m = XI.get(s["slot"])
        k = state(m[1] if m else None)
        tabs += (f'<a href="#" class="tab is-{k}"{" aria-current=\"page\"" if s["slot"] == FOCUS else ""}>'
                 f'<span class="tab-code">{s["slot"]}</span><span class="tab-num">{round(m[1]) if m else "none"}</span></a>')

    def role_block(title, r):
        traits = [t for t in r.get("traits", []) if t not in ("Role Ability", "Excellent", "Good", "Fairly Good", "Impressive", "Decent", "Poor")]
        return (f'<div class="role"><span class="sub">{title}</span><b>{E(r["role"])}</b>'
                + (f'<span class="traits">{E(", ".join(traits))}</span>' if traits else "") + "</div>")

    weights = "".join(
        f'<li><span class="w-name">{E(w["label"])}{"<span class=\"low\">lower is better</span>" if w["low"] else ""}</span>'
        f'<span class="track"><span class="fill" style="width:{w["weight"] * 10}%"></span></span><span class="num">{w["weight"]}</span></li>'
        for w in slot["weights"])

    rows, hidden = "", 0
    rank = 0
    for r in slot["ranked"]:
        p = P[r["id"]]
        a = afford(p) if p["source"] == "target" else None
        if a == "no":
            hidden += 1
            continue
        rank += 1
        squad = p["source"] == "squad"
        delta = "" if squad or best is None else f'{"+" if r["score"] > best else "−" if r["score"] < best else ""}{abs(round(r["score"] - best))}'
        top = rank == 1 and not squad
        tags = '<span class="tag">Squad</span>' if squad else f'<span class="tag">Target</span><span class="tag a-{a or "unknown"}">{AFFORD[a]}</span>'
        rows += (f'<li class="d-row{" is-squad" if squad else ""}{" is-top" if top else ""}">'
                 f'<span class="d-rank num">{rank}</span>'
                 f'<span class="d-who"><b>{E(p["name"])}</b>{tags}</span>'
                 f'<span class="d-bar"><span class="track"><span class="fill" style="width:{r["score"]}%"></span><span class="tick" style="left:{best}%"></span></span><span class="num">{round(r["score"])}</span></span>'
                 f'<span class="d-delta num{" up" if delta.startswith("+") else ""}">{delta}</span>'
                 f'<span class="d-meta">{round(p["age"])}, {E(p["club"])}, {round(p["minutes"])} min</span>'
                 f'<span class="d-cost">{value(p)}, {wage(p)}</span></li>')
    for p in D["squad"]:
        if FOCUS in p["eligible"] and FOCUS not in p["fits"]:
            rows += (f'<li class="d-row is-squad is-unscored"><span class="d-rank num"></span>'
                     f'<span class="d-who"><b>{E(p["name"])}</b><span class="tag">Squad</span></span>'
                     f'<span class="d-bar"><span class="unscored">Not scored, {round(p["minutes"])} of {D["minMinutes"]} minutes</span></span>'
                     f'<span class="d-delta"></span><span class="d-meta">{round(p["age"])}, {E(p["club"])}</span>'
                     f'<span class="d-cost">{value(p)}, {wage(p)}</span></li>')

    target = P[next(r["id"] for r in slot["ranked"] if P[r["id"]]["source"] == "target" and afford(P[r["id"]]) != "no")]
    yours = P[mine[0]]
    theirs = {s["label"]: s for s in target["fits"][FOCUS]["stats"]}
    ours = {s["label"]: s for s in yours["fits"][FOCUS]["stats"]}
    pairs = ""
    for w in slot["weights"][:7]:
        a, b = theirs.get(w["label"]), ours.get(w["label"])
        if not a or not b:
            continue
        pairs += (f'<li><span class="c-name">{E(w["label"])}</span>'
                  f'<span class="c-pair"><span class="track"><span class="fill is-target" style="width:{a["percentile"]}%"></span></span><span class="num">{a["percentile"]}</span></span>'
                  f'<span class="c-pair"><span class="track"><span class="fill" style="width:{b["percentile"]}%"></span></span><span class="num">{b["percentile"]}</span></span></li>')
    club = D["club"]
    return f'''<div class="app">
{rail(theme, "Slots")}
<main class="main slotpage">
  <header class="top">
    <div class="title"><h1>{E(role(slot))}</h1><p class="summary">{E(slot["summary"])}</p></div>
    {money_strip()}
  </header>
  <nav class="tabs" aria-label="Slots">{tabs}</nav>
  <div class="panes">
    <section class="sheet needs"><h2>What the slot needs</h2>
      <div class="roles">{role_block("With the ball", slot["inPossession"])}{role_block("Without the ball", slot["outOfPossession"])}</div>
      <h3>Stats that count, by weight</h3>
      <ol class="weights">{weights}</ol>
    </section>
    <section class="sheet depth"><div class="depth-head"><h2>Depth chart</h2>
        <label class="check"><input type="checkbox" checked> Hide out of reach <span class="sub">{hidden} hidden</span></label></div>
      <p class="lede">Fit from 0 to 100 against the {slot["pool"]} players who can play here. The line marks your best, {round(best)}.</p>
      <ol class="d-rows">{rows}</ol>
    </section>
    <section class="sheet compare"><h2>Compare</h2>
      <div class="c-head"><div><span class="tag">Target</span><b>{E(target["name"])}</b><span class="sub">{round(target["age"])}, {E(target["club"])}</span><span class="c-fit num">{round(target["fits"][FOCUS]["score"])}</span></div>
        <div><span class="tag">Squad</span><b>{E(yours["name"])}</b><span class="sub">{round(yours["age"])}, {E(yours["club"])}</span><span class="c-fit num">{round(mine[1])}</span></div></div>
      <p class="sub c-note">Percentile for each stat, most important first.</p>
      <ol class="c-rows">{pairs}</ol>
      <dl class="c-cost"><div><dt>Value</dt><dd>{value(target)}</dd><dd>{value(yours)}</dd></div>
        <div><dt>Wage</dt><dd>{wage(target)}</dd><dd>{wage(yours)}</dd></div>
        <div><dt>Contract ends</dt><dd>{date(target["expires"])}</dd><dd>{date(yours["expires"])}</dd></div></dl>
      <p class="verdict"><span class="pick is-top">{AFFORD[afford(target)]}</span> You have {money(club["transferBudget"])} to spend and {money(club["maxWage"], True)} in wages. Only the low end of his value fits.</p>
    </section>
  </div>
</main>
</div>'''


# ---------------------------------------------------------------- layout shared by every direction

BASE = '''
*{box-sizing:border-box} html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--ground);color:var(--ink);font:var(--fs-2)/1.45 var(--text);font-variant-numeric:tabular-nums}
h1,h2,h3,p,ol,ul,dl,dd{margin:0;padding:0} ol,ul{list-style:none} a{color:inherit;text-decoration:none}
b{font-weight:600} button,select,input{font:inherit;color:inherit}
::selection{background:var(--accent);color:var(--accent-ink)}
:focus-visible{outline:2px solid var(--focus);outline-offset:2px}
h1{font:var(--display-weight) var(--fs-5)/1.05 var(--display);letter-spacing:var(--display-track)}
h2{font:var(--display-weight) var(--fs-4)/1.1 var(--display);letter-spacing:var(--display-track)}
h3{font:600 var(--fs-2)/1.3 var(--text)}
.num,.mk-badge,.money dd,.gain,.tab-num,.c-fit{font-family:var(--figures);font-weight:var(--figures-weight)}
.sub,.lede,.caution,.stamp-time,.legend,.heads,.d-meta,.d-cost,.traits,.low{color:var(--ink-2);font-size:var(--fs-1)}
.app{display:grid;grid-template-columns:200px minmax(0,1fr);min-height:100vh}
.rail{display:flex;flex-direction:column;gap:var(--s-5);padding:var(--s-5) var(--s-4);background:var(--rail);border-right:1px solid var(--line)}
.brand{display:flex;flex-direction:column;gap:2px}
.brand-name{font:var(--display-weight) var(--fs-4)/1 var(--display);letter-spacing:var(--display-track)}
.brand-club{color:var(--ink-2);font-size:var(--fs-1)}
.links{display:flex;flex-direction:column;gap:2px}
.links a{padding:8px 10px;border-radius:var(--radius);color:var(--ink-2);font-weight:500}
.links a[aria-current]{background:var(--current);color:var(--current-ink)}
.stamp-time{margin-top:auto}
.main{padding:var(--s-5) var(--s-6) var(--s-6);display:flex;flex-direction:column;gap:var(--s-5);min-width:0}
.top{display:flex;justify-content:space-between;align-items:flex-end;gap:var(--s-5);flex-wrap:wrap}
.title{display:flex;flex-direction:column;gap:var(--s-2);min-width:0}
.caution select{background:var(--surface);border:1px solid var(--line);border-radius:var(--radius);padding:2px 6px;color:var(--ink);margin:0 6px 0 4px}
.summary{max-width:60ch;color:var(--ink-2)}
.money{display:flex;gap:var(--s-5)}
.money div{display:flex;flex-direction:column;gap:2px;padding-left:var(--s-4);border-left:1px solid var(--line)}
.money dt{color:var(--ink-2);font-size:var(--fs-1)} .money dd{font-size:var(--fs-4);line-height:1}
.body{display:grid;grid-template-columns:minmax(0,440px) minmax(0,1fr);gap:var(--s-5);align-items:start}
.board{display:flex;flex-direction:column;gap:var(--s-3);min-width:0}
.board-head,.depth-head{display:flex;justify-content:space-between;align-items:center;gap:var(--s-3);flex-wrap:wrap}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden;background:var(--surface)}
.seg button{border:0;background:none;padding:5px 10px;font-size:var(--fs-1);color:var(--ink-2);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--current);color:var(--current-ink)}
.pitch{position:relative;aspect-ratio:68/84;max-width:100%;background:var(--pitch);border-radius:var(--pitch-radius);overflow:hidden}
.lines{position:absolute;inset:0;width:100%;height:100%;stroke:var(--pitch-line);stroke-width:.35}
.mk{position:absolute;transform:translate(-50%,-23px);display:flex;flex-direction:column;align-items:center;gap:3px;width:108px;text-align:center}
.mk-badge{position:relative;display:grid;place-items:center;width:46px;height:46px;font-size:var(--fs-4);line-height:1}
.mk-name{font-size:var(--fs-1);line-height:1.15;font-weight:600;padding:2px 6px;max-width:100%;text-wrap:balance}
.mk-role{font-size:12px;line-height:1;color:var(--pitch-ink)}
.ring{position:absolute;left:50%;top:-9px;width:66px;height:64px;transform:translateX(-50%) rotate(-8deg);fill:none;stroke:var(--accent);stroke-width:5;stroke-linecap:round;pointer-events:none}
.legend{display:flex;flex-wrap:wrap;gap:6px var(--s-4)} .legend li{display:flex;align-items:center;gap:6px}
.key{width:14px;height:14px;display:inline-block}
.sheets{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:var(--s-4) var(--s-5);min-width:0;align-items:start} .wide{grid-column:1/-1}
.sheet{display:flex;flex-direction:column;gap:var(--s-3);min-width:0}
.heads{display:grid;gap:var(--s-3);padding-bottom:6px;border-bottom:1px solid var(--line)}
.rows{display:flex;flex-direction:column}
.row{display:grid;gap:var(--s-3);align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}
.heads-gap,.row-gap{grid-template-columns:44px minmax(0,1fr) minmax(0,1.15fr) 64px}
.heads-sell,.row-sell{grid-template-columns:minmax(0,1fr) 104px} .why{grid-column:1/-1;color:var(--ink-2);font-size:var(--fs-1);margin-top:-4px}
.heads-contract,.row-contract{grid-template-columns:minmax(0,1fr) auto} .row-contract .fig{align-items:flex-end;text-align:right}
.row{padding:7px 0} .gain.is-words{font-size:var(--fs-2);font-family:var(--text);font-weight:600}
.pick{align-self:flex-start}
.heads span:last-child,.gain{text-align:right}
.cell{display:flex;flex-direction:column;min-width:0} .cell b,.who{overflow-wrap:anywhere}
.who,.pick{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.fig{align-items:flex-start}
.slot{font:var(--display-weight) var(--fs-3)/1 var(--display);letter-spacing:var(--display-track)}
.gain{font-size:var(--fs-4);line-height:1}
.meter{display:grid;grid-template-columns:minmax(0,1fr) 26px;gap:8px;align-items:center} .meter .num{text-align:right}
.track{position:relative;display:block;height:8px;background:var(--track);border-radius:var(--bar-radius)}
.fill{display:block;height:100%;background:var(--bar);border-radius:var(--bar-radius)} .fill.is-target{background:var(--bar-2)}
.tick{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink);margin-left:-1px}
.tabs{display:grid;grid-template-columns:repeat(11,minmax(0,1fr));gap:6px}
.tab{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 2px;border:1px solid var(--line);border-radius:var(--radius);background:var(--surface)}
.tab-code{font-size:var(--fs-1);color:var(--ink-2)} .tab-num{font-size:var(--fs-3);line-height:1}
.tab[aria-current]{border-color:var(--ink);box-shadow:inset 0 -3px 0 var(--ink)}
.panes{display:grid;grid-template-columns:250px minmax(0,1fr) 300px;gap:var(--s-5);align-items:start}
.roles{display:grid;gap:var(--s-3)} .role{display:flex;flex-direction:column;gap:1px}
.weights,.c-rows{display:flex;flex-direction:column;gap:7px}
.weights li{display:grid;grid-template-columns:minmax(0,1fr) 64px 16px;gap:8px;align-items:center;font-size:var(--fs-1)}
.weights .num{text-align:right} .low{display:block}
.check{display:flex;align-items:center;gap:6px;font-size:var(--fs-1)} .check input{accent-color:var(--ink);width:15px;height:15px;margin:0}
.d-rows{display:flex;flex-direction:column}
.d-row{display:grid;grid-template-columns:22px minmax(0,1fr) minmax(0,1.2fr) 36px;grid-template-areas:"rank who bar delta" ". meta cost cost";gap:1px var(--s-3);align-items:center;padding:8px;border-bottom:1px solid var(--line)}
.d-rank{grid-area:rank;color:var(--ink-2)} .d-who{grid-area:who;display:flex;gap:4px 6px;align-items:center;flex-wrap:wrap;min-width:0}
.d-bar{grid-area:bar;display:grid;grid-template-columns:minmax(0,1fr) 24px;gap:8px;align-items:center} .d-bar .num{text-align:right}
.d-delta{grid-area:delta;text-align:right;color:var(--ink-2)} .d-meta{grid-area:meta} .d-cost{grid-area:cost}
.unscored{grid-column:1/-1;color:var(--ink-2);font-size:var(--fs-1)}
.tag{font-size:12px;color:var(--ink-2);border:1px solid var(--line);border-radius:var(--radius);padding:0 5px;line-height:17px}
.is-squad .fill{background:var(--bar)} .d-row:not(.is-squad) .fill{background:var(--bar-2)}
.c-head{display:grid;grid-template-columns:1fr 1fr;gap:var(--s-3)}
.c-head div{display:flex;flex-direction:column;gap:2px;align-items:flex-start;min-width:0} .c-fit{font-size:var(--fs-5);line-height:1;margin-top:4px}
.c-rows li{display:grid;grid-template-columns:1fr 1fr;gap:3px var(--s-3);font-size:var(--fs-1)} .c-name{grid-column:1/-1}
.c-pair{display:grid;grid-template-columns:minmax(0,1fr) 20px;gap:6px;align-items:center} .c-pair .num{text-align:right}
.c-cost{display:flex;flex-direction:column;border-top:1px solid var(--line)}
.c-cost div{display:grid;grid-template-columns:1fr 1fr;gap:1px var(--s-3);padding:6px 0;border-bottom:1px solid var(--line);font-size:var(--fs-1)}
.c-cost dt{grid-column:1/-1;color:var(--ink-2)}
.verdict{font-size:var(--fs-1)} .verdict .pick{display:inline;margin-right:4px;font-weight:600}
@media (max-width:1200px){
  .app{grid-template-columns:minmax(0,1fr)}
  .rail{flex-direction:row;align-items:center;gap:var(--s-4);padding:10px var(--s-4);border-right:0;border-bottom:1px solid var(--line)}
  .brand{flex-direction:row;align-items:baseline;gap:8px} .links{flex-direction:row;flex:1} .stamp-time{margin:0}
  .main{padding:var(--s-4)} .body{grid-template-columns:minmax(0,440px) minmax(0,1fr)} .sheets{grid-template-columns:minmax(0,1fr)}
  .panes{grid-template-columns:250px minmax(0,1fr)} .compare{grid-column:1/-1}
  .compare .c-rows{display:grid;grid-template-columns:1fr 1fr;gap:8px var(--s-5)}
}
@media (max-width:760px){
  .rail{flex-wrap:wrap;gap:6px 12px} .stamp-time{display:none} .links{order:3;flex-basis:100%;justify-content:space-between}
  .links a{padding:6px 8px}
  .body,.panes{grid-template-columns:minmax(0,1fr)} .money{width:100%;justify-content:space-between;gap:var(--s-3)}
  .money div{padding-left:var(--s-3)} .money div:first-child{border-left:0;padding-left:0} .money dd{font-size:var(--fs-3)}
  .d-row{grid-template-areas:"rank who who delta" ". bar bar bar" ". meta meta meta" ". cost cost cost"}
  .pitch{aspect-ratio:68/100}
  h1{font-size:var(--fs-4)} .mk{width:86px} .mk-badge{width:38px;height:38px;font-size:var(--fs-3)} .ring{width:56px;height:54px}
  .heads{display:none} .row-gap{grid-template-columns:40px minmax(0,1fr) 56px;grid-template-areas:"slot a gain" ". b b"}
  .row-gap .slot{grid-area:slot} .row-gap .cell:nth-child(2){grid-area:a} .row-gap .cell:nth-child(3){grid-area:b} .row-gap .gain{grid-area:gain}
  .mk{transform:translate(-50%,-19px)}
  .tabs{grid-template-columns:repeat(6,minmax(0,1fr))} .compare .c-rows{display:flex}
  .needs{order:2} .compare{order:3}
}
'''

THEMES = [
    {
        "id": "tactics-board", "title": "Tactics board",
        "fonts": "family=Barlow+Condensed:wght@600;700&family=Barlow:wght@400;500;600",
        "css": '''
:root{--ground:#F3F5F2;--surface:#FFFFFF;--rail:#FFFFFF;--line:#D5DAD6;--ink:#17233C;--ink-2:#55607A;--accent:#D7301F;--accent-ink:#FFFFFF;--focus:#17233C;
--pitch:#2F7A4F;--pitch-line:rgba(255,255,255,.55);--pitch-ink:#E7F2EA;--frame:#AEB6BD;--track:#E3E7E4;--bar:#17233C;--bar-2:#7F8CA8;
--current:#17233C;--current-ink:#FFFFFF;--radius:6px;--pitch-radius:4px;--bar-radius:4px;
--display:"Barlow Condensed","Arial Narrow",sans-serif;--display-weight:700;--display-track:.005em;--figures:"Barlow Condensed","Arial Narrow",sans-serif;--figures-weight:700;--text:"Barlow","Segoe UI",sans-serif;
--fs-1:13px;--fs-2:15px;--fs-3:18px;--fs-4:24px;--fs-5:38px;--s-2:6px;--s-3:12px;--s-4:16px;--s-5:24px;--s-6:32px}
.pitch{border:8px solid var(--frame);box-shadow:inset 0 0 0 1px rgba(0,0,0,.25)}
.mk-badge{border-radius:50%;box-shadow:0 2px 0 rgba(0,0,0,.28)}
.is-strong .mk-badge{background:var(--ink);color:#fff}
.is-fine .mk-badge,.is-weak .mk-badge{background:#fff;color:var(--ink);box-shadow:0 2px 0 rgba(0,0,0,.28),inset 0 0 0 3px var(--ink)}
.is-weak .mk-badge{color:var(--accent);box-shadow:0 2px 0 rgba(0,0,0,.28)}
.is-none .mk-badge{background:transparent;color:#fff;border:2px dashed #fff;box-shadow:none}
.mk-name{background:#fff;color:var(--ink);border-radius:3px;box-shadow:0 1px 0 rgba(0,0,0,.25)}
.key{border-radius:50%} .key.is-strong{background:var(--ink)} .key.is-fine{box-shadow:inset 0 0 0 2px var(--ink);background:#fff}
.key.is-weak{box-shadow:0 0 0 2px var(--accent);background:#fff} .key.is-none{border:1.5px dashed var(--ink-2)}
.gain{color:var(--accent)} .row-gap .slot{color:var(--ink)}
.tab.is-weak .tab-num,.tab.is-none .tab-num{color:var(--accent)}
.d-delta.up{color:var(--ink);font-weight:700} .d-row.is-top{background:#fff;box-shadow:inset 3px 0 0 var(--ink)}
.tag.a-no{color:var(--accent);border-color:var(--accent)} .verdict .pick{color:var(--ink)}
''',
    },
    {
        "id": "scouts-report", "title": "Scout's report",
        "fonts": "family=Courier+Prime:wght@400;700&family=IBM+Plex+Sans:wght@400;500;600",
        "css": '''
:root{--ground:#E6ECF1;--surface:#FBFCFD;--rail:#DCE4EB;--line:#9FB2C6;--ink:#16263F;--ink-2:#4A5C76;--accent:#FFE64D;--accent-ink:#16263F;--focus:#16263F;
--pitch:#FBFCFD;--pitch-line:#16263F;--pitch-ink:#4A5C76;--stamp-red:#B8332B;--stamp-grey:#6B7A8F;--track:#D5DEE7;--bar:#16263F;--bar-2:#7C90A8;
--current:#16263F;--current-ink:#FBFCFD;--radius:0px;--pitch-radius:0px;--bar-radius:0px;
--display:"Courier Prime","Courier New",monospace;--display-weight:700;--display-track:-.01em;--figures:"Courier Prime","Courier New",monospace;--figures-weight:700;--text:"IBM Plex Sans","Segoe UI",sans-serif;
--fs-1:13px;--fs-2:15px;--fs-3:18px;--fs-4:20px;--fs-5:32px;--s-2:6px;--s-3:12px;--s-4:16px;--s-5:24px;--s-6:32px}
.sheet,.board{background:var(--surface);border:1px solid var(--ink);padding:var(--s-4)}
.sheet h2,.board-head{padding-bottom:8px;border-bottom:2px solid var(--ink)}
.pitch{border:1px solid var(--line);background-image:linear-gradient(var(--track) 1px,transparent 1px),linear-gradient(90deg,var(--track) 1px,transparent 1px);background-size:20px 20px}
.lines{stroke-width:.4}
.mk-badge{width:40px;height:40px;border:3px double currentColor;border-radius:50%;transform:rotate(-7deg);background:var(--surface);font-size:var(--fs-4)}
.is-strong .mk-badge{color:var(--ink)} .is-fine .mk-badge{color:var(--stamp-grey)} .is-weak .mk-badge{color:var(--stamp-red)}
.is-none .mk-badge{color:var(--ink-2);border:1px dashed var(--ink-2);transform:none}
.mk-name{background:var(--surface);color:var(--ink)} .mk-role{background:var(--surface);padding:0 4px}
.mk-fig{font-family:var(--figures);font-weight:700;color:var(--ink)}
.key{border-radius:50%;border:3px double var(--ink)} .key.is-fine{border-color:var(--stamp-grey)} .key.is-weak{border-color:var(--stamp-red)} .key.is-none{border:1px dashed var(--ink-2)}
.tag.a-no{color:var(--stamp-red);border-color:var(--stamp-red)}
.pick.is-top,.d-row.is-top .d-who b{background:var(--accent);box-shadow:-4px 0 0 var(--accent),4px 0 0 var(--accent)}
.tab.is-weak .tab-num,.tab.is-none .tab-num{color:var(--stamp-red)} .tab.is-fine .tab-num{color:var(--stamp-grey)}
.d-delta.up{color:var(--ink);font-weight:700} .seg,.tab,.tag,.caution select{border-color:var(--ink)}
.money div{border-left-color:var(--ink)}
''',
    },
    {
        "id": "matchday", "title": "Matchday",
        "fonts": "family=Archivo:wdth,wght@100..125,400..800",
        "css": '''
:root{--ground:#151226;--surface:#201B38;--rail:#1A1630;--line:#332C55;--ink:#EDEBFA;--ink-2:#A39DC4;--accent:#4BE3AE;--accent-ink:#0C2A20;--focus:#4BE3AE;
--pitch:#1B2A2C;--pitch-line:rgba(237,235,250,.22);--pitch-ink:#A39DC4;--violet:#8E7CFF;--violet-2:#5B4FB0;--weak:#FF8370;--track:#2C2650;--bar:#8E7CFF;--bar-2:#C9C2F0;
--current:#332C55;--current-ink:#EDEBFA;--radius:8px;--pitch-radius:12px;--bar-radius:4px;
--display:"Archivo","Arial Black",sans-serif;--display-weight:800;--display-track:-.01em;--figures:"Archivo","Arial Black",sans-serif;--figures-weight:800;--text:"Archivo","Segoe UI",sans-serif;
--fs-1:13px;--fs-2:15px;--fs-3:17px;--fs-4:21px;--fs-5:30px;--s-2:6px;--s-3:12px;--s-4:16px;--s-5:24px;--s-6:32px}
h1,h2,.brand-name,.slot,.num,.mk-badge,.money dd,.gain,.tab-num,.c-fit{font-stretch:125%}
.sheet,.board{background:var(--surface);border-radius:var(--radius);padding:var(--s-4)}
.pitch{background:repeating-linear-gradient(180deg,#1B2A2C 0 12.5%,#1F3032 12.5% 25%)}
.mk-badge{border-radius:10px;font-size:var(--fs-3)}
.is-strong .mk-badge{background:var(--violet);color:#14102B} .is-fine .mk-badge{background:var(--violet-2);color:#fff}
.is-weak .mk-badge{background:#2A1D2B;color:var(--weak);box-shadow:inset 0 0 0 2px var(--weak)}
.is-none .mk-badge{background:transparent;color:var(--ink-2);border:1.5px dashed var(--ink-2)}
.mk-name{color:var(--ink)}
.key{border-radius:4px} .key.is-strong{background:var(--violet)} .key.is-fine{background:var(--violet-2)} .key.is-weak{box-shadow:inset 0 0 0 2px var(--weak)} .key.is-none{border:1.5px dashed var(--ink-2)}
.tab.is-weak .tab-num,.tab.is-none .tab-num{color:var(--weak)}
.gain,.d-delta.up{color:var(--accent)} .pick.is-top b,.d-row.is-top .d-who b{color:var(--accent)}
.tab.is-strong .tab-num{color:var(--violet)} .tab[aria-current]{border-color:var(--ink);box-shadow:inset 0 -3px 0 var(--violet)}
.tag.a-no{color:var(--weak);border-color:var(--weak)} .tag.a-yes{color:var(--accent);border-color:var(--accent)}
.tick{background:var(--ink)} .check input{accent-color:var(--violet)} .verdict .pick{color:var(--accent)}
''',
    },
]


def page(theme, title, body):
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}, {theme["title"]}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{theme["fonts"]}&display=swap">
<style>{theme["css"]}{BASE}</style>
</head>
<body>
{body}
</body>
</html>
'''


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (OUT / f'{theme["id"]}.html').write_text(page(theme, "Home", home(theme)), encoding="utf-8")
        (OUT / f'{theme["id"]}--dense.html').write_text(page(theme, "Slot", dense(theme)), encoding="utf-8")
    print("XI:", {code: (P[pid]["name"], round(score)) for code, (pid, score) in XI.items()})
    print("gaps:", [(g["slot"]["slot"], g["gain"] and round(g["gain"])) for g in gaps()])
