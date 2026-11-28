"""A review of the tactic when results turn: what the evidence says is going wrong, and the few
changes most likely to help.

It reads the recent results against the earlier ones, the team's figures against what the tactic
expects, how goals are being conceded, and how well each of the eleven fits his slot. The review is
a judgement by Claude, kept until another match is played or the tactic changes.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import llm
from . import team as team_module

FILE = "tactic-review.json"
SYSTEM = (
    "You are an experienced Football Manager tactician reviewing a manager's tactic from evidence. "
    "You are careful: you separate what the evidence shows from what it only hints at, and you prefer "
    "one or two targeted changes to a rebuild. Answer only through the structured output."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "diagnosis": {"type": "array", "items": {"type": "object", "properties": {
            "finding": {"type": "string"}, "evidence": {"type": "string"}}, "required": ["finding", "evidence"]}},
        "tweaks": {"type": "array", "items": {"type": "object", "properties": {
            "change": {"type": "string"},
            "kind": {"type": "string", "enum": ["instruction", "role", "personnel", "mentality", "shape", "squad"]},
            "why": {"type": "string"}, "evidence": {"type": "string"}, "risk": {"type": "string"},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]}},
            "required": ["change", "kind", "why", "evidence", "risk", "confidence"]}},
        "keep": {"type": "array", "items": {"type": "string"}},
        "caveat": {"type": "string"},
    },
    "required": ["headline", "diagnosis", "tweaks", "keep", "caveat"],
}


def ready(form: dict | None) -> bool:
    """A review needs matches to read; after a mid-season takeover, it waits for your own league games."""
    if not form or not form.get("matches"):
        return False
    takeover = form.get("takeover")
    return bool(takeover["reviewReady"]) if takeover else True


def key(tactic: dict, form: dict, club: str = "") -> str:
    """A review holds for one club, tactic and set of results."""
    last = form["matches"][-1]["date"] if form["matches"] else ""
    since = (form.get("takeover") or {}).get("iso") or ""
    return json.dumps([team_module.key(tactic), club, last, form.get("mood", ""), since, "season first"])


def build_prompt(data: dict, form: dict) -> str:
    tactic, team = data["tactic"], data.get("team")
    players = {player["id"]: player for player in data["squad"]}
    recent, earlier = form["recent"], form["earlier"]
    takeover = form.get("takeover")
    lines = [
        f"Club: {data.get('clubName', '')}. Tactic: {tactic['name']}",
        "Settings: " + ", ".join(f"{k} = {v}" for k, v in tactic["settings"].items()),
        "", "Team instructions as set now:",
    ]
    lines += [f"- [{i['phase']}] {i['instruction']}: {i['value']}" for i in tactic["instructions"]]
    if takeover:
        inh = takeover["inherited"]
        lines += [
            "",
            f"Mid-season takeover: this manager arrived on {takeover['since']} after {takeover['before']} league games "
            f"under the previous manager (W{inh['won']} D{inh['drawn']} L{inh['lost']}, {inh['pointsAGame']} points a game, "
            f"{inh['forAGame']} scored, {inh['againstAGame']} conceded). The manager has played {takeover['yours']} league "
            f"{'game' if takeover['yours'] == 1 else 'games'} since arriving.",
            f"Important: the Data Hub season averages, goal breakdowns and player season statistics still include those "
            f"{takeover['before']} games from before {takeover['since']}. Judge the current tactic from the matches since "
            f"{takeover['since']}; treat season-wide figures as inherited context, not proof against this tactic.",
        ]
    lines += ["", "The eleven (slot: role with the ball / without the ball; player, fit score out of 100 for that role from his match statistics, average rating):"]
    eleven = data.get("eleven")
    picked = {row["slot"]: row["picked"] for row in eleven["rows"]} if eleven else {}
    for slot in data["slots"]:
        best, mine = slot.get("best"), picked.get(slot["slot"])
        who = "nobody scored yet"
        if eleven and next((r["verdict"] for r in eleven["rows"] if r["slot"] == slot["slot"]), "") == "empty":
            who = "nobody is picked here on the team sheet at the moment"
        elif mine:  # the player picked in the game, when the Tactics screen has been read
            fit = "not scored" if mine["fit"] is None else f"fit {round(mine['fit'])}"
            who = (f"{mine['name']}, {fit}, rating {mine['rating'] or '?'}, {int(mine['minutes'] or 0)} minutes"
                   + (f", flagged: {mine['flag']}" if mine["flag"] else ""))
        elif best:
            player = players.get(best["id"], {})
            who = f"{player.get('name', '?')}, fit {round(best['score'])}, rating {player.get('rating') or '?'}, {int(player.get('minutes') or 0)} minutes"
        lines.append(f"- {slot['slot']}: {slot['inPossession'].get('role')} / {slot['outOfPossession'].get('role')}; {who}")
    if eleven:
        others = [b for b in eleven["bench"] + eleven["leftOut"] if b.get("fit") is not None]
        if others:
            lines += ["", "Others available (best slot, fit there, minutes played; under 270 minutes is thin evidence):"]
            lines += [f"- {b['name']}: {b['slot']}, fit {round(b['fit'])}, {int(players.get(b['id'], {}).get('minutes') or 0)} minutes"
                      + (f", {b['flag']}" if b.get("flag") else "") for b in others]
    season = data.get("season")
    if season:
        note = f"including {takeover['before']} before you arrived, " if takeover else ""
        lines += ["", f"The club's season as a whole ({season['games']} league games on the fixture list, {note}"
                      "goals a game and league standing cover every league match):"]
        for end in (season["attack"], season["defence"]):
            place = f", {end['fromBottom']} from the bottom of {end['of']}" if end.get("fromBottom") else ""
            par = f" against a league average of {end['league']} ({end['gap']}% worse)" if end.get("league") else ""
            lines.append(f"- {end['title']}: {end['aGame']} goals a game{par}{place}. " + ". ".join(end["facts"]) + ".")
    heading = f"Results since you arrived ({takeover['since']}), oldest first (our score first):" if takeover else "Results, oldest first (our score first):"
    lines += ["", heading]
    lines += [f"- {m['date']}, {'home' if m['venue'] == 'H' else 'away'} v {m['opposition']}: {m['for']}-{m['against']} ({m['outcome']}), {m['competition']}" for m in form["matches"]]
    if recent["played"]:
        prefix = f"Your league form since {takeover['since']}, last {recent['played']}" if takeover else f"League form, last {recent['played']}"
        lines += [
            "",
            f"{prefix}: W{recent['won']} D{recent['drawn']} L{recent['lost']}, "
            f"{recent['pointsAGame']} points a game, scoring {recent['forAGame']} and conceding {recent['againstAGame']} a game.",
        ]
    if earlier["played"]:
        lines.append(f"The {earlier['played']} league games before that: W{earlier['won']} D{earlier['drawn']} L{earlier['lost']}, "
                     f"{earlier['pointsAGame']} points a game, scoring {earlier['forAGame']} and conceding {earlier['againstAGame']} a game.")
    if team:
        prefix = "Club season figures (including matches before your arrival)" if takeover else "Season figures"
        lines += ["", f"{prefix} against the {team['league']} average (ours / league, rank by highest where known, and how it reads for this tactic):"]
        for group in team["groups"]:
            for stat in group["stats"]:
                rank = f", {stat['rank']} of {stat['of']}" if stat.get("rank") else ""
                lines.append(f"- {stat['name']}: {stat['team']} / {stat['league']}{rank}. {stat.get('verdictText') or ''}")
        for label, half in (("scored", team["goals"]["scored"]), ("conceded", team["goals"]["conceded"])):
            lines.append(f"Goals {label} ({half.get('total')}): by the pass before {half.get('assists')}; by time {half.get('times')}; "
                         f"by position of the scorer {half.get('positions')}. " + " ".join(half.get("notes") or []))
        lines.append("The game's analysts say: " + team["summary"])
    if data.get("dynamics"):
        lines += ["", "The dressing room, from the game's Dynamics screen:"]
        lines += [f"- {d['title']}: {d['rating']}. " + " ".join(d["notes"]) for d in data["dynamics"]]
    if takeover:
        lines += [
            "",
            f"Review the tactic. Because this manager only took over on {takeover['since']}, judge the current tactic primarily "
            "from the matches since arrival, comparing attack and defence with what the manager inherited. Do not blame the "
            "current tactic for season-long Data Hub figures built up under the previous manager. Then give at most four changes, "
            "the most valuable first. Each change must be exact enough to make in the game: name the team instruction "
            "and its new setting, or the slot and its new role, or which player to move or rest. Tie each to evidence "
            "given above, say what it risks, and how confident you are.",
            "Be honest about limits: the sample since arrival is still small, season figures are mixed with the previous "
            "manager's games, and fitness and opposition strength are not in the data. Where the dressing room explains the form better than the tactic does, say so plainly and say what to do about it. Where the evidence does not point "
            "at the tactic, say so. Do not invent figures. 'keep' lists what is working and should be left alone. "
            "Write plainly, for a manager, in British football English.",
        ]
    else:
        lines += [
            "",
            "Review the tactic. Start from the season as a whole and judge the attack and the defence separately: say which "
            "end of the pitch is the bigger problem over the season and why. Only then look at recent form, and say whether it "
            "changes that picture or is a short run inside it. Do not let the last six games set the agenda on their own. "
            "Then give at most four changes, the most valuable first, aimed at the bigger season-long problem before the "
            "smaller one. Each change must be exact enough to make in the game: name the team instruction "
            "and its new setting, or the slot and its new role, or which player to move or rest. Tie each to evidence "
            "given above, say what it risks, and how confident you are.",
            "Be honest about limits: the season figures are averages that lag behind a recent slump, six games is a small "
            "sample, and fitness and opposition strength are not in the data. Where the dressing room explains the form better than the tactic does, say so plainly and say what to do about it. Where the evidence does not point "
            "at the tactic, say so. Do not invent figures. 'keep' lists what is working and should be left alone. "
            "Write plainly, for a manager, in British football English.",
        ]
    return "\n".join(lines)


def draft(data: dict, form: dict, model: str = "opus") -> tuple[dict, float]:
    return llm.ask(build_prompt(data, form), SCHEMA, model=model, system=SYSTEM)


def load(data_dir: Path) -> dict:
    file = data_dir / FILE
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def current(data_dir: Path, tactic: dict, form: dict, club: str = "") -> dict | None:
    kept = load(data_dir)
    return kept.get("review") if kept.get("key") == key(tactic, form, club) else None


def save(data_dir: Path, tactic: dict, form: dict, review: dict, club: str = "") -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    content = {"key": key(tactic, form, club), "after": form["matches"][-1]["date"], "review": review}
    (data_dir / FILE).write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
