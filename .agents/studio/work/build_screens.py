"""Draws every screen of the approved look (Tactics board) from the app's live data.

Run from the project folder:  python3 .agents/studio/work/build_screens.py
Each output file is self-contained HTML in .agents/studio/design/screens/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[3]))

import build_directions as bd  # noqa: E402
from analysis import finances  # noqa: E402
from analysis.dataset import afford as afford_cost  # noqa: E402

D, P, SLOTS, XI, E = bd.D, bd.P, bd.SLOTS, bd.XI, bd.E
OUT = Path(__file__).parent.parent / "design" / "screens"
THEME = bd.THEMES[0]
ORDER = {"yes": 0, "stretch": 1, "no": 2}
STAMP = "Last export 18 Nov, 09:40"


def rail(_theme, current):
    links = "".join(f'<a href="#"{" aria-current=\"page\"" if name == current else ""}>{name}</a>'
                    for name in ("Home", "Slots", "Targets", "Sell", "Tactic"))
    return f'''<nav class="rail" aria-label="Main">
  <div class="brand"><span class="brand-name">Moneyball</span><span class="brand-club">Farnham</span></div>
  <div class="links">{links}</div>
  <p class="stamp-time">{STAMP}</p>
</nav>'''


bd.rail = rail


def best_in(code):
    mine = XI.get(code)
    return (P[mine[0]], mine[1]) if mine else (None, None)


def tabs(current):
    out = ""
    for s in D["slots"]:
        _, score = best_in(s["slot"])
        out += (f'<a href="#" class="tab is-{bd.state(score)}"{" aria-current=\"page\"" if s["slot"] == current else ""}>'
                f'<span class="tab-code">{s["slot"]}</span><span class="tab-num">{round(score) if score is not None else "none"}</span></a>')
    return f'<nav class="tabs" aria-label="Slots">{out}</nav>'


def tags(p, a):
    if p["source"] == "squad":
        return '<span class="tag">Squad</span>'
    return f'<span class="tag">Target</span><span class="tag a-{a or "unknown"}">{bd.AFFORD[a]}</span>'


def signed(n):
    r = round(n)
    return f"+{r}" if r > 0 else f"−{abs(r)}" if r < 0 else "0"


VERDICT = {"yes": "Within budget.", "stretch": "A stretch. Only the low end of his value fits.",
           "no": "Out of reach. His value and wage are above what you have.", None: "Budget unknown."}


# ---------------------------------------------------------------- slot

def slot_page(code):
    slot = SLOTS[code]
    yours, best = best_in(code)

    def role_block(title, r):
        return (f'<div class="role"><span class="sub">{title}</span><b>{E(r["role"])}</b>'
                + (f'<span class="traits">{E(", ".join(r["traits"]))}</span>' if r["traits"] else "") + "</div>")

    weights = "".join(
        f'<li><span class="w-name">{E(w["label"])}{"<span class=\"low\">lower is better</span>" if w["low"] else ""}</span>'
        f'<span class="track"><span class="fill" style="width:{w["weight"] * 10}%"></span></span><span class="num">{w["weight"]}</span></li>'
        for w in slot["weights"])

    rows, hidden, rank, picked = "", 0, 0, None
    for r in slot["ranked"]:
        p = P[r["id"]]
        squad = p["source"] == "squad"
        a = None if squad else bd.afford(p)
        if a == "no":
            hidden += 1
            continue
        rank += 1
        if picked is None and not squad:
            picked = p
        delta = "" if squad or best is None else signed(r["score"] - best)
        tick = "" if best is None else f'<span class="tick" style="left:{best}%"></span>'
        rows += (f'<li class="d-row{" is-squad" if squad else ""}{" is-top" if p is picked else ""}"{" aria-current=\"true\"" if p is picked else ""}>'
                 f'<span class="d-rank num">{rank}</span>'
                 f'<span class="d-who"><a href="#"><b>{E(p["name"])}</b></a>{tags(p, a)}</span>'
                 f'<span class="d-bar"><span class="track"><span class="fill" style="width:{r["score"]}%"></span>{tick}</span><span class="num">{round(r["score"])}</span></span>'
                 f'<span class="d-delta num{" up" if delta.startswith("+") else ""}">{delta}</span>'
                 f'<span class="d-meta">{round(p["age"])}, {E(p["club"])}, {round(p["minutes"])} min</span>'
                 f'<span class="d-cost">{bd.value(p)}, {bd.wage(p)}</span></li>')
    for p in D["squad"]:
        if code in p["eligible"] and code not in p["fits"]:
            rows += (f'<li class="d-row is-squad is-unscored"><span class="d-rank num"></span>'
                     f'<span class="d-who"><a href="#"><b>{E(p["name"])}</b></a><span class="tag">Squad</span></span>'
                     f'<span class="d-bar"><span class="unscored">Not scored, {round(p["minutes"])} of {D["minMinutes"]} minutes</span></span>'
                     f'<span class="d-delta"></span><span class="d-meta">{round(p["age"])}, {E(p["club"])}</span>'
                     f'<span class="d-cost">{bd.value(p)}, {bd.wage(p)}</span></li>')

    pool = slot["pool"]
    lede = f'Fit from 0 to 100 against the {pool} player{"" if pool == 1 else "s"} who can play here.'
    if pool < 5:
        lede += " With so few, the score says little."
    if best is not None:
        lede += f" The line marks your best, {round(best)}."
    count = f' <span class="sub">{hidden} hidden</span>' if hidden else ""

    def head(p, score, kind):
        if p is None:
            return f'<div><span class="tag">Squad</span><b>Nobody plays here</b><span class="sub">No squad player has {E(slot["position"])} as a position</span></div>'
        return (f'<div><span class="tag">{kind}</span><a href="#"><b>{E(p["name"])}</b></a><span class="sub">{round(p["age"])}, {E(p["club"])}</span>'
                f'<span class="c-fit num">{round(score)}</span></div>')

    compare = ""
    if picked:
        theirs = {s["label"]: s for s in picked["fits"][code]["stats"]}
        ours = {s["label"]: s for s in yours["fits"][code]["stats"]} if yours else {}
        pairs = ""
        for w in slot["weights"][:7]:
            a, b = theirs.get(w["label"]), ours.get(w["label"])
            if not a:
                continue
            right = (f'<span class="c-pair"><span class="track"><span class="fill" style="width:{b["percentile"]}%"></span></span><span class="num">{b["percentile"]}</span></span>'
                     if b else '<span class="c-pair"></span>')
            pairs += (f'<li><span class="c-name">{E(w["label"])}</span>'
                      f'<span class="c-pair"><span class="track"><span class="fill is-target" style="width:{a["percentile"]}%"></span></span><span class="num">{a["percentile"]}</span></span>{right}</li>')

        def pair(label, fn):
            return f'<div><dt>{label}</dt><dd>{fn(picked)}</dd><dd>{fn(yours) if yours else ""}</dd></div>'

        a = bd.afford(picked)
        compare = f'''<section class="sheet compare"><h2>Compare</h2>
      <div class="c-head">{head(picked, picked["fits"][code]["score"], "Target")}{head(yours, best, "Squad")}</div>
      <p class="sub c-note">Percentile for each stat, most important first.</p>
      <ol class="c-rows">{pairs}</ol>
      <dl class="c-cost">{pair("Value", bd.value)}{pair("Wage", bd.wage)}{pair("Contract ends", lambda p: bd.date(p["expires"]))}</dl>
      <p class="verdict a-{a}">{VERDICT[a]}</p>
    </section>'''

    return f'''<div class="app">
{rail(THEME, "Slots")}
<main class="main slotpage">
  <header class="top">
    <div class="title"><h1>{E(bd.role(slot))}</h1><p class="summary">{E(slot["summary"])}</p></div>
    {bd.money_strip()}
  </header>
  {tabs(code)}
  <div class="panes">
    <section class="sheet needs"><h2>What the slot needs</h2>
      <div class="roles">{role_block("With the ball", slot["inPossession"])}{role_block("Without the ball", slot["outOfPossession"])}</div>
      <h3>Stats that count, by weight</h3>
      <ol class="weights">{weights}</ol>
    </section>
    <section class="sheet depth"><div class="depth-head"><h2>Depth chart</h2>
        <label class="check"><input type="checkbox" checked> Hide out of reach{count}</label></div>
      <p class="lede">{lede}</p>
      <ol class="d-rows">{rows}</ol>
    </section>
    {compare}
  </div>
</main>
</div>'''


# ---------------------------------------------------------------- home, with nothing collected

def home_empty():
    return f'''<div class="app">
<nav class="rail" aria-label="Main">
  <div class="brand"><span class="brand-name">Moneyball</span></div>
  <div class="links"><a href="#" aria-current="page">Home</a><a href="#">Slots</a><a href="#">Targets</a><a href="#">Sell</a><a href="#">Tactic</a></div>
  <p class="stamp-time">No export yet</p>
</nav>
<main class="main home">
  <header class="top"><div class="title"><h1>Nothing collected yet</h1></div></header>
  <div class="body">
    <section class="board" aria-label="Best eleven"><div class="pitch">{bd.PITCH_LINES}</div></section>
    <div class="sheets"><section class="sheet wide steps"><h2>Collect from the game</h2>
      <p class="lede">With Football Manager in front, press each key once. It moves through the screens by itself. This page fills in when it finishes.</p>
      <ol class="rows">
        <li class="row row-step"><kbd>F11</kbd><span class="cell"><b>Your tactic</b><span class="sub">Formation, both roles for every slot and the team instructions. Press it again only when you change the tactic.</span></span></li>
        <li class="row row-step"><kbd>F10</kbd><span class="cell"><b>Your squad, the player database and finances</b><span class="sub">About 25 seconds. Press it after each match.</span></span></li>
      </ol></section></div>
  </div>
</main>
</div>'''


# ---------------------------------------------------------------- targets

def targets_page():
    rows, hidden, lesser = [], 0, 0
    for p in D["targets"]:
        code = p.get("bestSlot")
        if not code:
            continue
        a = bd.afford(p)
        if a == "no":
            hidden += 1
            continue
        _, best = best_in(code)
        gain = None if best is None else p["bestScore"] - best
        if gain is not None and round(gain) <= 0:
            lesser += 1
            continue
        rows.append((p, code, a, best, gain))
    rows.sort(key=lambda r: (-(999 if r[4] is None else r[4]), -r[0]["bestScore"]))

    body = ""
    for p, code, a, best, gain in rows:
        tick = "" if best is None else f'<span class="tick" style="left:{best}%"></span>'
        gain_text = '<span class="t-gain is-words">No cover</span>' if gain is None else f'<span class="t-gain num{" up" if gain > 0.5 else ""}">{signed(gain)}</span>'
        rating = f'{p["rating"]:.2f}' if p.get("rating") else ""
        body += (f'<li class="t-row"><span class="t-who"><a href="#"><b>{E(p["name"])}</b></a><span class="sub">{round(p["age"])}, {E(p["club"])}</span></span>'
                 f'<span class="t-slot slot">{code}</span>'
                 f'<span class="t-bar"><span class="track"><span class="fill is-target" style="width:{p["bestScore"]}%"></span>{tick}</span><span class="num">{round(p["bestScore"])}</span></span>'
                 f'{gain_text}'
                 f'<span class="t-min" data-label="Minutes">{round(p["minutes"])}</span><span class="t-rating" data-label="Rating">{rating}</span>'
                 f'<span class="t-value" data-label="Value">{bd.value(p)}</span><span class="t-wage" data-label="Wage">{bd.wage(p)}</span>'
                 f'<span class="t-ends" data-label="Ends">{bd.date(p["expires"])}</span>'
                 f'<span class="t-budget"><span class="tag a-{a or "unknown"}">{bd.AFFORD[a]}</span></span></li>')

    chips = '<button aria-pressed="true">All slots</button>' + "".join(f'<button aria-pressed="false">{s["slot"]}</button>' for s in D["slots"])
    return f'''<div class="app">
{rail(THEME, "Targets")}
<main class="main targets">
  <header class="top">
    <div class="title"><h1>Targets</h1><p class="summary">{len(rows)} players in range would improve your best eleven. Each is shown in the slot he fits best.</p></div>
    {bd.money_strip()}
  </header>
  <div class="filters"><div class="chips" role="group" aria-label="Slot">{chips}</div>
    <div class="checks"><label class="check"><input type="checkbox" checked> Only upgrades <span class="sub">{lesser} hidden</span></label>
    <label class="check"><input type="checkbox" checked> Hide out of reach <span class="sub">{hidden} hidden</span></label></div></div>
  <section class="sheet">
    <div class="t-heads heads"><span>Player</span><span>Slot</span><span>Fit, with your best marked</span>
      <button class="sort" aria-label="Gain, sorted highest first">Gain <span class="arrow" aria-hidden="true"></span></button>
      <span>Minutes</span><span>Rating</span><span>Value</span><span>Wage a week</span><span>Contract ends</span><span>Budget</span></div>
    <ol class="t-rows">{body}</ol>
  </section>
</main>
</div>'''


# ---------------------------------------------------------------- sell

def contract(p):
    ends = bd.date(p["expires"])
    return "No wage or contract listed" if ends == "No contract" else f'{bd.wage(p)}, ends {ends}'


def sell_page():
    club = D["club"]
    cases = [c for c in D["sell"] if c["case"] is not None]
    unjudged = [P[c["id"]] for c in D["sell"] if c["case"] is None]
    ticked = [P[c["id"]] for c in cases[:2]]
    eleven = {pid: code for code, (pid, _) in XI.items()}

    rows = ""
    for c in cases:
        p = P[c["id"]]
        on = p in ticked
        role = f'{eleven[p["id"]]} in your best eleven, fit {round(XI[eleven[p["id"]]][1])}' if p["id"] in eleven else \
            (f'Best at {p["bestSlot"]}, fit {round(p["bestScore"])}' if p.get("bestSlot") else "No slot for his position")
        rows += (f'<li class="s-row{" is-top" if on else ""}"><label class="s-tick"><input type="checkbox"{" checked" if on else ""} aria-label="What if you sold {E(p["name"])}"></label>'
                 f'<span class="s-who"><a href="#"><b>{E(p["name"])}</b></a><span class="sub">{round(p["age"])}, {E(p["position"])}. {role}</span></span>'
                 f'<span class="meter"><span class="track"><span class="fill" style="width:{c["case"]}%"></span></span><span class="num">{c["case"]}</span></span>'
                 f'<span class="s-why">{E(". ".join(c["reasons"]))}</span>'
                 f'<span class="s-money"><span>{bd.value(p)}</span><span class="sub">{contract(p)}</span></span></li>')

    wages = sum(finances.money(p["wage"])[1] for p in ticked)
    low = sum(finances.money(p["value"])[0] for p in ticked)
    high = sum(finances.money(p["value"])[1] for p in ticked)
    transfer, wage_room = club["transferBudget"] + low, club["maxWage"] + wages

    def mark(p, t, w):
        marks = [m for m in (afford_cost(finances.money(p["value"]), t), afford_cost(finances.money(p["wage"]), w)) if m]
        return max(marks, key=lambda m: ORDER[m]) if marks else None

    opened = []
    for p in D["targets"]:
        if not p.get("bestSlot"):
            continue
        before, after = bd.afford(p), mark(p, transfer, wage_room)
        if before and after and ORDER[after] < ORDER[before]:
            opened.append((p, before, after))
    opened.sort(key=lambda r: -r[0]["bestScore"])
    opened_rows = "".join(
        f'<li class="row row-open"><span class="cell"><a href="#"><b>{E(p["name"])}</b></a><span class="sub">{p["bestSlot"]}, fit {round(p["bestScore"])}. {bd.value(p)}</span></span>'
        f'<span class="cell fig"><span class="tag a-{after}">{bd.AFFORD[after]}</span><span class="sub">was {bd.AFFORD[before].lower()}</span></span></li>'
        for p, before, after in opened[:5])
    more = f'<p class="sub">and {len(opened) - 5} more</p>' if len(opened) > 5 else ""
    holes = ""
    for p in ticked:
        code = eleven.get(p["id"])
        if code:
            cover = next((P[r["id"]] for r in SLOTS[code]["ranked"]
                          if P[r["id"]]["source"] == "squad" and P[r["id"]] not in ticked and r["id"] not in eleven), None)
            holes += (f'<p class="hole">{E(p["name"])} is the {code} in your best eleven. '
                      + (f'{E(cover["name"])} is next there.' if cover else "Nobody else is scored there.") + "</p>")

    waiting = "".join(f'<li><a href="#">{E(p["name"])}</a><span class="sub">{round(p["minutes"])} min</span></li>' for p in unjudged)
    return f'''<div class="app">
{rail(THEME, "Sell")}
<main class="main sell">
  <header class="top">
    <div class="title"><h1>Cases to sell</h1><p class="summary">A high case means he is worth a lot to someone else and either fits poorly or is playing badly.</p></div>
    {bd.money_strip()}
  </header>
  <div class="s-panes">
    <section class="sheet">
      <div class="s-heads heads"><span></span><span>Player</span><span>Case</span><span>Why</span><span>Value and wage</span></div>
      <ol class="s-rows">{rows}</ol>
      <h2 class="apart minor">Too few minutes to judge</h2>
      <ul class="waiting">{waiting}</ul>
    </section>
    <aside class="s-side">
      <section class="sheet"><h2>If you sold the ticked players</h2>
        <p class="lede">Selling {len(ticked)} players frees {bd.money(wages, True)} and {bd.money(low)} to {bd.money(high)} in fees. Only the low end is counted.</p>
        <dl class="money whatif"><div><dt>Transfer budget</dt><dd>{bd.money(transfer)}</dd><span class="sub">now {bd.money(club["transferBudget"])}</span></div>
          <div><dt>Wage budget</dt><dd>{bd.money(wage_room, True)}</dd><span class="sub">now {bd.money(club["maxWage"], True)}</span></div></dl>
        {holes}
        <h3>Targets this brings closer</h3>
        <ol class="rows">{opened_rows}</ol>{more}
      </section>
      <section class="sheet"><h2>Budgets</h2>
        <p class="lede">Read from the game's Finances screen. Type a figure to use your own.</p>
        <form class="budget"><label>Transfer budget<input type="text" inputmode="decimal" placeholder="{bd.money(club["transferBudget"])}"></label>
          <label>Wage budget left, a week<input type="text" inputmode="decimal" placeholder="{bd.money(club["maxWage"])}"></label>
          <button type="submit" disabled>Save budgets</button></form>
      </section>
    </aside>
  </div>
</main>
</div>'''


# ---------------------------------------------------------------- player

def number(v):
    return "" if v is None else f"{v:.2f}".rstrip("0").rstrip(".")


def player_page(pid, code):
    p = P[pid]
    a = bd.afford(p)
    slot = SLOTS[code]
    yours, best = best_in(code)
    ours = {s["label"]: s for s in yours["fits"][code]["stats"]} if yours else {}

    fits = ""
    for c, fit in sorted(p["fits"].items(), key=lambda kv: -kv[1]["score"]):
        mine, mine_score = best_in(c)
        tick = "" if mine_score is None else f'<span class="tick" style="left:{mine_score}%"></span>'
        versus = "Nobody plays here" if mine is None else f'{signed(fit["score"] - mine_score)} on {E(mine["name"])}, {round(mine_score)}'
        fits += (f'<li class="f-row{" is-top" if c == code else ""}"><a href="#" class="slot">{c}</a>'
                 f'<span class="d-bar"><span class="track"><span class="fill is-target" style="width:{fit["score"]}%"></span>{tick}</span><span class="num">{round(fit["score"])}</span></span>'
                 f'<span class="sub f-vs">{E(bd.role(SLOTS[c]))}. {versus}</span></li>')

    stats = ""
    for s in sorted(p["fits"][code]["stats"], key=lambda s: -s["weight"]):
        b = ours.get(s["label"])
        tick = f'<span class="tick" style="left:{b["percentile"]}%"></span>' if b else ""
        stats += (f'<li class="p-row"><span class="p-name">{E(s["label"])}{"<span class=\"low\">lower is better</span>" if s["low"] else ""}</span>'
                  f'<span class="p-val num">{number(s["value"])}</span>'
                  f'<span class="d-bar"><span class="track"><span class="fill is-target" style="width:{s["percentile"]}%"></span>{tick}</span><span class="num">{s["percentile"]}</span></span>'
                  f'<span class="p-yours num">{number(b["value"]) if b else ""}</span>'
                  f'<span class="p-weight num">{s["weight"]}</span></li>')
    seg = "".join(f'<button aria-pressed="{"true" if c == code else "false"}">{c}</button>' for c in p["fits"])
    rating = f'{p["rating"]:.2f}' if p.get("rating") else "None"
    return f'''<div class="app">
{rail(THEME, "Targets")}
<main class="main player">
  <header class="top">
    <div class="title"><h1>{E(p["name"])}</h1>
      <p class="summary who-line"><span class="tag">Target</span><span class="tag a-{a}">{bd.AFFORD[a]}</span> {round(p["age"])}, {E(p["club"])}. Plays {E(p["position"])}.</p></div>
    {bd.money_strip()}
  </header>
  <div class="p-panes">
    <div class="p-side">
      <section class="sheet"><h2>Fit by slot</h2><ol class="f-rows">{fits}</ol></section>
      <section class="sheet"><h2>Cost</h2>
        <dl class="facts"><div><dt>Value</dt><dd>{bd.value(p)}</dd></div><div><dt>Wage</dt><dd>{bd.wage(p)}</dd></div>
          <div><dt>Contract ends</dt><dd>{bd.date(p["expires"])}</dd></div><div><dt>Minutes played</dt><dd>{round(p["minutes"])}</dd></div>
          <div><dt>Average rating</dt><dd>{rating}</dd></div></dl>
        <p class="verdict a-{a}">{VERDICT[a]}</p></section>
    </div>
    <section class="sheet"><div class="depth-head"><h2>The stats behind his fit</h2>
        <div class="seg" role="group" aria-label="Slot">{seg}</div></div>
      <p class="lede">Percentile among the {slot["pool"]} players who can play {code}. The line marks {E(yours["name"])}, your best there.</p>
      <div class="p-heads heads"><span>Stat, most important first</span><span>His</span><span>Percentile</span><span>Yours</span><span>Weight</span></div>
      <ol class="p-rows">{stats}</ol>
    </section>
  </div>
</main>
</div>'''


# ---------------------------------------------------------------- tactic

def tactic_page(changed=()):
    tactic = D["tactic"]
    rows = ""
    for s in D["slots"]:
        def cell(r):
            return f'<span class="cell"><b>{E(r["role"])}</b><span class="sub">{E(", ".join(r["traits"]))}</span></span>'
        stale = s["slot"] in changed
        looks = ('<span class="cell"><span class="tag a-no">Role changed</span><span class="sub">Still scored as a Defensive Midfielder</span></span>'
                 if stale else f'<span class="cell sub">{E(s["summary"])}</span>')
        ip = dict(s["inPossession"], role="Deep-Lying Playmaker", traits=["Holds Position", "Expressive"]) if stale else s["inPossession"]
        rows += (f'<li class="row r-row"><a href="#" class="slot">{s["slot"]}</a>{cell(ip)}{cell(s["outOfPossession"])}{looks}</li>')

    groups, order = {}, []
    for i in tactic["instructions"]:
        if i["phase"] not in groups:
            order.append(i["phase"])
        groups.setdefault(i["phase"], []).append(i)
    blocks = "".join(
        f'<div class="i-group"><h3>{E(phase)}</h3><dl>'
        + "".join(f'<div><dt>{E(i["instruction"])}</dt><dd>{E(i["value"])}</dd></div>' for i in groups[phase]) + "</dl></div>"
        for phase in order)
    warn = ('<p class="warn" role="status"><b>Your tactic changed.</b> Scores for DML still describe the old role, '
            'until its profile is redrafted.</p>') if changed else ""
    name = tactic["name"].split(" - ")[0]
    return f'''<div class="app">
{rail(THEME, "Tactic")}
<main class="main tactic">
  <header class="top">
    <div class="title"><h1>{E(name)}</h1><p class="summary">As read from the game. Press F11 on the Tactics screen after you change it.</p></div>
    <dl class="money"><div><dt>Mentality</dt><dd>{E(tactic["settings"]["Mentality"])}</dd></div><div><dt>Style</dt><dd>{E(tactic["settings"]["Style"])}</dd></div></dl>
  </header>
  {warn}
  <section class="sheet"><h2>Roles</h2>
    <div class="heads r-heads"><span>Slot</span><span>With the ball</span><span>Without the ball</span><span>What the scores look for</span></div>
    <ol class="rows">{rows}</ol></section>
  <section class="sheet"><h2>Team instructions</h2><div class="i-groups">{blocks}</div></section>
</main>
</div>'''


# ---------------------------------------------------------------- styles for the new screens

EXTRA = '''
:root{--shadow:rgba(0,0,0,.28);--pitch-edge:rgba(0,0,0,.25);--s-1:4px}
a:hover b,.links a:hover{text-decoration:underline;text-underline-offset:3px} .links a[aria-current]:hover{text-decoration:none}
.verdict{font-size:var(--fs-2);font-weight:600} .verdict.a-no{color:var(--accent)}
.d-row[aria-current]{background:var(--surface);box-shadow:inset 3px 0 0 var(--ink)}
.filters{display:flex;justify-content:space-between;align-items:center;gap:var(--s-3) var(--s-5);flex-wrap:wrap}
.chips{display:flex;flex-wrap:wrap;gap:var(--s-2)}
.chips button,.budget button{border:1px solid var(--line);background:var(--surface);border-radius:var(--radius);padding:5px 10px;font-size:var(--fs-1);font-weight:500;cursor:pointer}
.chips button[aria-pressed=true]{background:var(--current);color:var(--current-ink);border-color:var(--current)}
.sort{border:0;background:none;padding:0;font-size:var(--fs-1);color:var(--ink);font-weight:600;cursor:pointer;display:inline-flex;gap:5px;align-items:center;justify-content:flex-end}
.arrow{border:4px solid transparent;border-top-color:var(--ink);border-bottom:0}
.t-heads,.t-row{display:grid;grid-template-columns:minmax(0,1.5fr) 44px minmax(0,1.3fr) 60px 60px 52px minmax(0,1fr) minmax(0,1fr) 96px 104px;gap:var(--s-3);align-items:center}
.t-row{padding:7px 0;border-bottom:1px solid var(--line)}
.t-who{display:flex;flex-direction:column;min-width:0} .t-bar{display:grid;grid-template-columns:minmax(0,1fr) 24px;gap:8px;align-items:center}
.t-bar .num,.t-gain,.t-min,.t-rating,.t-heads>:nth-child(4),.t-heads>:nth-child(5),.t-heads>:nth-child(6){text-align:right}
.t-gain{color:var(--ink-2)} .t-gain.up{color:var(--accent);font-size:var(--fs-3)} .t-gain.is-words{color:var(--accent);font-weight:600;font-size:var(--fs-1)}
.t-min,.t-rating,.t-value,.t-wage,.t-ends{font-size:var(--fs-1)}
.s-panes{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:var(--s-6);align-items:start}
.s-side{display:flex;flex-direction:column;gap:var(--s-5);min-width:0}
.s-heads,.s-row{display:grid;grid-template-columns:20px minmax(0,1.2fr) 104px minmax(0,1.5fr) minmax(0,1fr);gap:var(--s-3);align-items:center}
.s-row{padding:8px;border-bottom:1px solid var(--line)} .s-heads{padding:0 8px 6px}
.s-row.is-top{background:var(--surface);box-shadow:inset 3px 0 0 var(--ink)}
.s-tick input{width:16px;height:16px;accent-color:var(--ink);margin:0;display:block}
.s-who,.s-money{display:flex;flex-direction:column;min-width:0} .s-why{font-size:var(--fs-1);color:var(--ink-2)}
.apart{margin-top:var(--s-4)} h2.minor{font:600 var(--fs-2)/1.3 var(--text);letter-spacing:0} .waiting{display:flex;flex-wrap:wrap;gap:var(--s-2) var(--s-5)} .waiting li{display:flex;gap:6px;align-items:baseline}
.whatif{gap:var(--s-5)} .whatif div:first-child{border-left:0;padding-left:0}
.hole{font-size:var(--fs-1);color:var(--accent);font-weight:500}
.row-open{grid-template-columns:minmax(0,1fr) auto} .row-open .fig{align-items:flex-end}
.budget{display:grid;gap:var(--s-3);align-items:end}
.budget label{display:flex;flex-direction:column;gap:var(--s-1);font-size:var(--fs-1);color:var(--ink-2)}
.budget input{border:1px solid var(--line);border-radius:var(--radius);padding:7px 9px;background:var(--surface);font-size:var(--fs-2);color:var(--ink);min-width:0}
.budget button{grid-column:1/-1;justify-self:start;background:var(--current);color:var(--current-ink);border-color:var(--current);font-size:var(--fs-2);padding:7px 14px}
.budget button:disabled{background:var(--track);border-color:var(--track);color:var(--ink-2);cursor:default}
.checks{display:flex;gap:var(--s-3) var(--s-5);flex-wrap:wrap} .t-heads>:last-child{text-align:left}
.p-row .d-bar,.f-row .d-bar{grid-area:auto} .budget{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
.cell .tag{align-self:flex-start} .r-heads>:last-child{text-align:left}
.who-line{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.p-panes{display:grid;grid-template-columns:380px minmax(0,1fr);gap:var(--s-6);align-items:start}
.p-side{display:flex;flex-direction:column;gap:var(--s-5);min-width:0}
.f-row{display:grid;grid-template-columns:44px minmax(0,1fr);gap:2px var(--s-3);align-items:center;padding:8px;border-bottom:1px solid var(--line)}
.f-row.is-top{background:var(--surface);box-shadow:inset 3px 0 0 var(--ink)} .f-vs{grid-column:2}
.facts div{display:flex;justify-content:space-between;gap:var(--s-3);padding:6px 0;border-bottom:1px solid var(--line)} .facts dt{color:var(--ink-2)}
.p-heads,.p-row{display:grid;grid-template-columns:minmax(0,1.3fr) 56px minmax(0,1.4fr) 56px 52px;gap:var(--s-3);align-items:center}
.p-row{padding:7px 0;border-bottom:1px solid var(--line)} .p-val,.p-yours,.p-weight,.p-heads>:nth-child(2),.p-heads>:nth-child(4),.p-heads>:nth-child(5){text-align:right}
.p-yours{color:var(--ink-2)}
.r-heads,.r-row{grid-template-columns:44px minmax(0,1fr) minmax(0,1fr) minmax(0,1.6fr)} .r-row{align-items:start}
.i-groups{columns:3;column-gap:var(--s-6)} .i-group{break-inside:avoid;margin-bottom:var(--s-4);display:flex;flex-direction:column;gap:var(--s-1)}
.i-group div{display:flex;justify-content:space-between;gap:var(--s-3);padding:5px 0;border-bottom:1px solid var(--line);font-size:var(--fs-1)}
.i-group dt{color:var(--ink-2)} .i-group dd{font-weight:600;text-align:right}
.warn{border-block:1px solid var(--line);padding:10px 0} .warn b{color:var(--accent)}
.steps{max-width:60ch} .row-step{grid-template-columns:56px minmax(0,1fr);align-items:start;padding:12px 0}
kbd{font:var(--display-weight) var(--fs-3)/1 var(--display);border:1px solid var(--ink);border-radius:var(--radius);padding:8px 0;text-align:center;background:var(--surface);box-shadow:0 2px 0 var(--ink)}
@media (max-width:1200px){
  .s-panes,.p-panes{grid-template-columns:minmax(0,1fr)} .s-side{display:grid;grid-template-columns:1fr 1fr}
  .app{grid-template-rows:auto minmax(0,1fr)}
  .t-heads,.t-row{grid-template-columns:minmax(0,1.5fr) 40px minmax(0,1.2fr) 52px minmax(0,1fr) minmax(0,1fr) 100px}
  .t-min,.t-rating,.t-ends,.t-heads>:nth-child(5),.t-heads>:nth-child(6),.t-heads>:nth-child(9){display:none}
  .i-groups{columns:2}
}
@media (max-width:760px){
  .s-side{grid-template-columns:minmax(0,1fr)}
  .s-heads,.t-heads,.r-heads{display:none}
  .t-row{grid-template-columns:minmax(0,1fr) 40px 56px;grid-template-areas:"who slot gain" "bar bar bar" "value wage budget"}
  .t-who{grid-area:who} .t-slot{grid-area:slot} .t-gain{grid-area:gain} .t-bar{grid-area:bar} .t-value{grid-area:value} .t-wage{grid-area:wage} .t-budget{grid-area:budget;justify-self:end}
  .s-row{grid-template-columns:20px minmax(0,1fr) 96px;grid-template-areas:"tick who meter" ". why why" ". money money"}
  .s-tick{grid-area:tick} .s-who{grid-area:who} .s-row .meter{grid-area:meter} .s-why{grid-area:why} .s-money{grid-area:money}
  .p-heads{display:none} .p-row{grid-template-columns:minmax(0,1fr) 48px;grid-template-areas:"name val" "bar bar"}
  .p-name{grid-area:name} .p-val{grid-area:val} .p-row .d-bar{grid-area:bar} .p-yours,.p-weight{display:none}
  .r-row{grid-template-columns:44px minmax(0,1fr);grid-template-areas:"slot a" ". b" ". c"} .r-row>:nth-child(2){grid-area:a} .r-row>:nth-child(3){grid-area:b} .r-row>:nth-child(4){grid-area:c}
  .i-groups{columns:1} .budget{grid-template-columns:minmax(0,1fr)}
}
'''

CSS = (THEME["css"].replace("#D7301F", "#C92A1A").replace("#fff", "var(--surface)").replace("rgba(0,0,0,.28)", "var(--shadow)").replace("rgba(0,0,0,.25)", "var(--pitch-edge)")
       + bd.BASE + EXTRA)


def page(title, body):
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Moneyball, {title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{THEME["fonts"]}&display=swap">
<style>{CSS}</style>
</head>
<body>
{body}
</body>
</html>
'''


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    gyamfi = next(p["id"] for p in D["targets"] if p["name"] == "Junior Gyamfi")
    screens = {
        "home": ("Home", bd.home(THEME)),
        "home--empty": ("Home", home_empty()),
        "slot": ("Slot", slot_page("DML")),
        "slot--nobody": ("Slot", slot_page("WBR")),
        "targets": ("Targets", targets_page()),
        "sell": ("Sell", sell_page()),
        "player": ("Player", player_page(gyamfi, "DML")),
        "tactic": ("Tactic", tactic_page()),
        "tactic--changed": ("Tactic", tactic_page(changed=("DML",))),
    }
    for name, (title, body) in screens.items():
        (OUT / f"{name}.html").write_text(page(title, body), encoding="utf-8")
    print(" ".join(screens))
