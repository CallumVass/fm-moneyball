"""Which style of play suits this squad, from how its players have actually performed.

Two halves. The first is arithmetic: each squad player is rated on a handful of traits (winning
headers, pressing, keeping the ball, ...) against every player in the database who plays on the
same line, and the squad's rating on a trait is the minutes-weighted average of the players it
applies to. The second is a judgement by Claude: which of those traits the current tactic holds
back or flatters, and which styles of play would lean on what the squad does well. Claude says what
each style leans on; the score for a style is then worked out here from the trait ratings, so the
ranking can be checked by eye.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import llm
from .scoring import attribute_label, percentile
from .stats import BY_ID

FILE = "style-advice.json"
MIN_MINUTES = 270   # a player needs this many to count, in the squad or in the yardstick
EVERY = 5           # league matches between one piece of advice and the next

# Which line a position belongs to. A player is measured against others on his line.
LINES = {
    "GK": "Goalkeepers", "D (C)": "Centre-backs",
    "D (R)": "Full-backs", "D (L)": "Full-backs", "WB (R)": "Full-backs", "WB (L)": "Full-backs",
    "DM": "Central midfield", "M (C)": "Central midfield",
    "M (R)": "Wide and attacking midfield", "M (L)": "Wide and attacking midfield",
    "AM (R)": "Wide and attacking midfield", "AM (L)": "Wide and attacking midfield", "AM (C)": "Wide and attacking midfield",
    "ST (C)": "Strikers", "ST": "Strikers",
}
ORDER = ["Goalkeepers", "Centre-backs", "Full-backs", "Central midfield", "Wide and attacking midfield", "Strikers"]
OUTFIELD = ORDER[1:]

TRAITS = [
    {"id": "aerial", "name": "Winning headers", "lines": ["Centre-backs", "Central midfield", "Strikers"],
     "stats": ["chalkboard-stats-headers-won-ratio", "chalkboard-stats-headers-won-per90", "chalkboard-stats-key-headers-per90"]},
    {"id": "pressing", "name": "Pressing", "lines": ["Central midfield", "Wide and attacking midfield", "Strikers", "Full-backs"],
     "stats": ["chalkboard-stats-pressures-attempted-per90", "chalkboard-stats-pressures-completed-per90", "chalkboard-stats-possession-won-per90"]},
    {"id": "running", "name": "Running", "lines": OUTFIELD,
     "stats": ["chalkboard-stats-distance-covered-per90", "chalkboard-stats-sprints-per90"]},
    {"id": "retention", "name": "Keeping the ball", "lines": OUTFIELD,
     "stats": ["chalkboard-stats-pass-completion-ratio", "chalkboard-stats-possession-lost-per90"]},
    {"id": "progression", "name": "Passing it forward", "lines": ["Centre-backs", "Full-backs", "Central midfield"],
     "stats": ["chalkboard-stats-progressive-passes-per90", "chalkboard-stats-passes-attempted-per90"]},
    {"id": "carrying", "name": "Carrying the ball", "lines": ["Full-backs", "Wide and attacking midfield", "Strikers"],
     "stats": ["chalkboard-stats-dribbles-made-per90"]},
    {"id": "crossing", "name": "Crossing", "lines": ["Full-backs", "Wide and attacking midfield"],
     "stats": ["chalkboard-stats-open-play-crosses-attempted-per90", "chalkboard-stats-open-play-crosses-completion-ratio"]},
    {"id": "creating", "name": "Creating chances", "lines": ["Central midfield", "Wide and attacking midfield", "Strikers"],
     "stats": ["expected-assists-per90", "chalkboard-stats-open-play-key-passes-per90", "chalkboard-stats-chances-created-per90"]},
    {"id": "finishing", "name": "Finishing", "lines": ["Wide and attacking midfield", "Strikers"],
     "stats": ["non-penalty-expected-goals-per90", "chalkboard-stats-expected-goals-per-shot", "chalkboard-stats-converstion-rate",
               "chalkboard-stats-shots-on-target-ratio"]},
    {"id": "ballwinning", "name": "Winning the ball", "lines": ["Centre-backs", "Full-backs", "Central midfield"],
     "stats": ["chalkboard-stats-tackles-completed-per90", "chalkboard-stats-tackle-completion-ratio", "chalkboard-stats-interceptions-per90"]},
    {"id": "boxdefending", "name": "Defending the box", "lines": ["Centre-backs"],
     "stats": ["chalkboard-stats-clearances-per90", "chalkboard-stats-blocks-per90", "chalkboard-stats-shots-blocked-defending-per90"]},
    {"id": "shotstopping", "name": "Shot-stopping", "lines": ["Goalkeepers"],
     "stats": ["chalkboard-stats-expected-goals-prevented-per90", "chalkboard-stats-save-ratio"]},
]
# The attributes behind each trait: what a player can do, whether or not a match has shown it yet.
ABILITY = {
    "aerial": ["heading", "jumping-reach", "bravery", "strength"],
    "pressing": ["work-rate", "stamina", "aggression", "teamwork", "anticipation"],
    "running": ["pace", "acceleration", "stamina"],
    "retention": ["first-touch", "passing", "composure", "technique", "decisions"],
    "progression": ["passing", "vision", "technique"],
    "carrying": ["dribbling", "acceleration", "agility", "balance", "flair"],
    "crossing": ["crossing", "technique"],
    "creating": ["vision", "passing", "flair", "technique"],
    "finishing": ["finishing", "composure", "movement"],
    "ballwinning": ["tackling", "anticipation", "aggression", "positioning"],
    "boxdefending": ["marking", "positioning", "heading", "strength", "concentration"],
    "shotstopping": ["reflexes", "handling", "one-on-ones", "aerial-reach", "command-of-area"],
}
# How much a player's agreed playing time says he will be on the pitch, before any minutes exist.
STANDING = (("star", 1.0), ("important", 1.0), ("regular", 1.0), ("first-choice", 1.0), ("squad", 0.6), ("rotation", 0.6),
            ("impact", 0.5), ("backup", 0.3), ("fringe", 0.25), ("prospect", 0.2), ("emergency", 0.1), ("surplus", 0.1))
PLAYED = 450 * 11   # squad minutes (five matches' worth) before minutes take over from agreed playing time
TRAIT = {trait["id"]: trait for trait in TRAITS}


def middle(span: tuple[float, float] | None) -> float | None:
    return None if span is None else (span[0] + span[1]) / 2


def standing(player: dict) -> float:
    words = (player.get("about") or {}).get("playingTime", "").lower()
    return next((weight for word, weight in STANDING if word in words), 0.4)


def lines_of(player: dict) -> list[str]:
    found = {LINES[p] for p in player["positions"] if p in LINES}
    return [line for line in ORDER if line in found]


def profile(players: list[dict], others: list[dict] | None = None, min_minutes: int = MIN_MINUTES) -> dict:
    """The squad's rating on each trait, the players behind it, and how deep each line is.

    A trait has two ratings. `can` comes from attributes and exists from the first day: every squad
    player counts, weighted by agreed playing time until minutes build up, and is measured against
    every known player on his line. `does` comes from match statistics, for players with enough
    minutes. `score` is what a style is judged on: what the squad can do, or what it has done where
    attributes were not collected. `others` are database players from earlier runs; they widen the
    yardstick only.
    """
    mine = {p["id"] for p in players}
    everyone = players + [o for o in others or [] if o["id"] not in mine]
    counted = [p for p in everyone if p["minutes"] >= min_minutes]
    squad = [p for p in players if p["source"] == "squad"]
    regulars = [p for p in squad if p["minutes"] >= min_minutes]
    by_line: dict[str, list[dict]] = {line: [] for line in ORDER}
    for player in counted:
        for line in lines_of(player):
            by_line[line].append(player)
    known: dict[str, list[dict]] = {line: [] for line in ORDER}   # anyone with attributes on show
    for player in everyone:
        if player.get("attributes"):
            for line in lines_of(player):
                known[line].append(player)

    def has_done(player: dict, trait: dict, line: str) -> float | None:
        ranks = []
        for stat_id in trait["stats"]:
            value = player["stats"].get(stat_id)
            pool = [p["stats"][stat_id] for p in by_line[line] if p["stats"].get(stat_id) is not None]
            if value is None or len(pool) < 5:
                continue
            rank = percentile(value, pool)
            ranks.append(1 - rank if BY_ID[stat_id]["better"] == "low" else rank)
        return 100 * sum(ranks) / len(ranks) if ranks else None

    def can_do(player: dict, trait: dict, line: str) -> float | None:
        ranks = []
        for attribute in ABILITY[trait["id"]]:
            value = middle(player.get("attributes", {}).get(attribute))
            pool = [m for m in (middle(p["attributes"].get(attribute)) for p in known[line]) if m is not None]
            if value is None or len(pool) < 5:
                continue
            ranks.append(percentile(value, pool))
        return 100 * sum(ranks) / len(ranks) if ranks else None

    def best(rate, player: dict, trait: dict) -> float | None:
        marks = [m for m in (rate(player, trait, line) for line in lines_of(player) if line in trait["lines"]) if m is not None]
        return round(max(marks)) if marks else None   # judged on the line that shows him best

    by_minutes = sum(p["minutes"] for p in squad) >= PLAYED

    def weight(player: dict) -> float:
        return player["minutes"] if by_minutes else standing(player)

    def average(rated: list[tuple[dict, float]], weigh) -> int | None:
        total = sum(weigh(p) for p, _ in rated)
        return round(sum(weigh(p) * mark for p, mark in rated) / total) if total else None

    def named(rated: list[tuple[dict, float]]) -> list[dict]:
        return [{"id": p["id"], "name": p["name"], "score": mark} for p, mark in rated]

    people = {p["id"]: {"id": p["id"], "name": p["name"], "position": p["position"], "minutes": p["minutes"], "age": p.get("age"),
                        "rating": p["rating"], "lines": lines_of(p), "about": p.get("about") or {}, "traits": {}, "done": {}}
              for p in squad}
    traits = []
    for trait in TRAITS:
        able = sorted(((p, m) for p, m in ((p, best(can_do, p, trait)) for p in squad) if m is not None), key=lambda pair: -pair[1])
        done = sorted(((p, m) for p, m in ((p, best(has_done, p, trait)) for p in regulars) if m is not None), key=lambda pair: -pair[1])
        for player, mark in able:
            people[player["id"]]["traits"][trait["id"]] = mark
        for player, mark in done:
            people[player["id"]]["done"][trait["id"]] = mark
        can, does = average(able, weight), average(done, lambda p: p["minutes"])
        values = [m for m in (middle(p["attributes"].get(a)) for p, _ in able for a in ABILITY[trait["id"]]) if m is not None]
        rated = able or done
        traits.append({
            "id": trait["id"], "name": trait["name"], "lines": trait["lines"],
            "stats": [BY_ID[s]["label"] for s in trait["stats"]],
            "attributes": [attribute_label(a) for a in ABILITY[trait["id"]]],
            "can": can, "does": does, "score": can if can is not None else does,
            "value": round(sum(values) / len(values), 1) if values else None,   # the plain attribute average, out of 20
            "players": len(rated),
            "best": named(rated[:3]),
            "worst": named(rated[-2:]) if len(rated) > 4 else [],
        })
    depth = [{"line": line, "players": [p["name"] for p in squad if line in lines_of(p)]} for line in ORDER]
    order = (lambda p: -p["minutes"]) if by_minutes else (lambda p: -standing({"about": p["about"]}))
    return {"traits": traits, "people": sorted(people.values(), key=order), "depth": depth,
            "yardstick": len(counted), "known": len({p["id"] for line in known.values() for p in line}),
            "attributes": any(t["can"] is not None for t in traits), "matches": any(t["does"] is not None for t in traits),
            "minMinutes": min_minutes}


SYSTEM = (
    "You are a football analyst advising a manager on which style of play suits the squad he has. "
    "You reason from evidence, you know that statistics are shaped by the tactic they were earned in, "
    "and you say plainly what the evidence cannot show. Answer only through the structured output."
)

SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string", "description": "Two or three sentences: what this squad is built to do and the style that suits it."},
        "traits": {"type": "array", "items": {"type": "object", "properties": {
            "trait": {"type": "string", "enum": [t["id"] for t in TRAITS]},
            "reading": {"type": "string", "enum": ["shown", "held back", "flattered"],
                        "description": "shown: the rating can be taken as it is. held back: the current tactic suppresses these numbers, so the squad may be better than it looks. flattered: the tactic inflates them."},
            "note": {"type": "string", "description": "One sentence on why, naming the instruction or role responsible where there is one."},
        }, "required": ["trait", "reading", "note"]}},
        "styles": {"type": "array", "minItems": 4, "maxItems": 5, "items": {"type": "object", "properties": {
            "name": {"type": "string", "description": "A short plain name, such as 'High press' or 'Patient possession'."},
            "current": {"type": "boolean", "description": "True for the one entry that describes the tactic as it is played now."},
            "plays": {"type": "string", "description": "Two sentences on how the side plays with and without the ball."},
            "needs": {"type": "array", "minItems": 3, "maxItems": 6, "items": {"type": "object", "properties": {
                "trait": {"type": "string", "enum": [t["id"] for t in TRAITS]},
                "weight": {"type": "integer", "minimum": 1, "maximum": 10},
            }, "required": ["trait", "weight"]}},
            "formation": {"type": "string", "description": "The shape that fits the players available, such as 4-2-3-1, with a clause on why."},
            "instructions": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
                "instruction": {"type": "string"}, "value": {"type": "string"}}, "required": ["instruction", "value"]}},
            "suits": {"type": "array", "maxItems": 5, "items": {"type": "string"}, "description": "Players this style gets the most from, each with a clause of evidence."},
            "weak": {"type": "array", "maxItems": 4, "items": {"type": "string"}, "description": "Where the squad is short for this style: a line, a position or a player."},
            "risk": {"type": "string"},
        }, "required": ["name", "current", "plays", "needs", "formation", "instructions", "suits", "weak", "risk"]}},
        "advice": {"type": "string", "description": "What to do next, in three or four sentences: change style or not, and how to try it without wrecking the season."},
        "caveat": {"type": "string"},
    },
    "required": ["headline", "traits", "styles", "advice", "caveat"],
}


def league_games(form: dict | None) -> int:
    return sum(1 for match in (form or {}).get("season", []) if match.get("league"))


def key(club: str, form: dict | None, prof: dict | None = None) -> str:
    """Advice holds for a club until another five league matches have been played. Advice drawn
    from attributes alone is kept apart from advice that had matches to go on."""
    basis = "attributes" if prof and prof.get("attributes") else "matches"
    takeover = (form or {}).get("takeover")
    if takeover:
        return json.dumps([club, takeover["iso"], takeover["yours"] // EVERY, basis])
    return json.dumps([club, league_games(form) // EVERY, basis])


def build_prompt(data: dict, prof: dict, form: dict | None) -> str:
    """`data` is whatever has been collected: on a new save it may hold no tactic and no matches."""
    tactic, team = data.get("tactic"), data.get("team")
    takeover = (form or {}).get("takeover")
    lines = [f"Club: {data.get('clubName', '')}."]
    if tactic:
        lines += [
            f"Current tactic: {tactic['name']}",
            "Settings: " + ", ".join(f"{k} = {v}" for k, v in tactic["settings"].items()),
            "Roles now (slot: with the ball / without the ball): "
            + "; ".join(f"{s['slot']}: {s['inPossession'].get('role')} / {s['outOfPossession'].get('role')}" for s in data.get("slots", [])),
            "", "Team instructions as set now (the game's own names; use these names when you suggest settings):",
        ]
        lines += [f"- [{i['phase']}] {i['instruction']}: {i['value']}" for i in tactic["instructions"]]
    else:
        lines.append("No tactic has been read from the game yet: the manager is choosing one. Name team instructions as Football Manager does.")
    if takeover and not takeover["teamReady"]:
        lines += [
            "",
            f"Mid-season takeover: the manager arrived on {takeover['since']} after {takeover['before']} league games under "
            f"the previous manager, and has played only {takeover['yours']} league {'game' if takeover['yours'] == 1 else 'games'} "
            "since arriving. The players' match statistics and Data Hub figures come from the previous manager's system, not "
            "from the current tactic above. Do not blame the current tactic's instructions or roles for any gap between attributes "
            "and match statistics; read the match numbers as what the squad produced under the previous regime.",
        ]
    elif takeover:
        lines += [
            "",
            f"Mid-season takeover: the manager arrived on {takeover['since']} after {takeover['before']} league games under "
            f"the previous manager, and has played {takeover['yours']} league games since. Season-wide match figures still mix both spells.",
        ]
    if prof["attributes"]:
        lines += [
            "", f"Squad trait ratings from ATTRIBUTES, 0 to 100: what the squad can do. Each player is placed among the {prof['known']} players "
                "the club's scouts can see who play on the same line (50 is the middle of that group, which is mostly players at or "
                "below this level, so read the ratings against each other more than against 50), and the squad's rating weights "
                "players by how much they are expected to play. 'value' is the plain average of those attributes out of 20."
                + (" Where a 'matches' rating follows, it is the same trait measured from this season's match statistics: what the squad has done."
                   if prof["matches"] else " No match has been played, so there are no match statistics at all."),
        ]
    else:
        lines += ["", f"Squad trait ratings from MATCH STATISTICS, 0 to 100, against the {prof['yardstick']} database players with "
                      f"{prof['minMinutes']}+ minutes on the same line (attributes were not collected):"]
    for trait in prof["traits"]:
        best = ", ".join(f"{b['name']} {b['score']}" for b in trait["best"])
        source = ", ".join(trait["attributes"] if prof["attributes"] else trait["stats"])
        extra = f", value {trait['value']}" if trait.get("value") is not None else ""
        done = f", matches {trait['does']}" if prof["attributes"] and trait.get("does") is not None else ""
        lines.append(f"- {trait['id']} ({trait['name']}; from {source}; applies to {', '.join(trait['lines'])}): "
                     f"{trait['score']}{extra}{done} over {trait['players']} players. Best: {best}")
    lines += ["", "Squad players (positions, age, agreed playing time, minutes; what the staff say; trait ratings"
                  + (", then match ratings where he has the minutes" if prof["matches"] and prof["attributes"] else "") + "):"]
    for person in prof["people"]:
        about = person.get("about") or {}
        said = "; ".join(f"{name} {about[key]}" for name, key in (("best position", "bestPosition"), ("best role", "bestRole"), ("style", "style"),
                                                                  ("strongest", "strongest"), ("weakest", "weakest"), ("injury", "injury")) if about.get(key))
        marks = ", ".join(f"{k} {v}" for k, v in person["traits"].items()) or ", ".join(f"{k} {v}" for k, v in person["done"].items())
        done = "; in matches: " + ", ".join(f"{k} {v}" for k, v in person["done"].items()) if person["traits"] and person["done"] else ""
        age = f", {int(person['age'])}" if person.get("age") else ""
        lines.append(f"- {person['name']}: {person['position']}{age}, {about.get('playingTime', 'playing time unknown')}, "
                     f"{int(person['minutes'])} minutes. {said}. Traits: {marks}{done}")
    lines += ["", "Depth by line: " + "; ".join(f"{d['line']}: {len(d['players'])} ({', '.join(d['players'])})" for d in prof["depth"])]
    if team:
        lines += ["", f"The team against its league ({team.get('league', '')}, placed {team.get('place', '?')}). {team.get('summary', '')}"]
        for group in team["groups"]:
            for stat in group["stats"]:
                rank = f", {stat['rank']} of {stat['of']} (1 is the highest figure)" if stat.get("rank") else ""
                lines.append(f"- {stat['name']}: {stat['team']} against a league average of {stat['league']}{rank}")
        goals = team.get("goals") or {}
        for side, label_ in (("scored", "Goals scored"), ("conceded", "Goals conceded")):
            half = goals.get(side) or {}
            if half.get("assists"):
                lines.append(f"- {label_}, by the pass before: " + ", ".join(f"{k} {v}" for k, v in half["assists"].items() if v))
    recent, earlier = (form or {}).get("recent") or {}, (form or {}).get("earlier") or {}
    if takeover:
        inh = takeover["inherited"]
        parts = [f"Inherited before {takeover['since']} ({takeover['before']} league games): {inh['pointsAGame']} points a game, "
                 f"{inh['forAGame']} scored, {inh['againstAGame']} conceded."]
        if recent.get("played"):
            parts.append(f"Since arriving (last {recent['played']}): {recent['pointsAGame']} points a game, "
                         f"{recent['forAGame']} scored, {recent['againstAGame']} conceded.")
        lines += ["", " ".join(parts)]
    elif recent.get("played"):
        lines += ["", f"League form: last {recent['played']}: {recent['pointsAGame']} points a game, {recent['forAGame']} scored, "
                      f"{recent['againstAGame']} conceded. The {earlier.get('played', 0)} before: {earlier.get('pointsAGame')} points a game, "
                      f"{earlier.get('forAGame')} scored, {earlier.get('againstAGame')} conceded."]
    lines += [
        "",
        "First, for every trait, give a reading. Where there are match ratings beside the attribute ratings, say 'held back' when "
        "the squad can do more than its matches show (and name the instruction or role responsible), 'flattered' when its matches "
        "show more than its attributes support, and 'shown' when they agree. With no match statistics, mark every trait 'shown' "
        "and use the note for the one thing a manager should know about it (who carries it, or how thin it is).",
        "Then give four or five distinct styles of play this squad could use"
        + (", one of which must describe the tactic as it is played now (current = true)." if tactic else "; no tactic is in use yet, so set current = false for all.")
        + " For each, say which traits it leans on and how heavily (weights 1 to 10); the page works out the style's score from "
        "those weights and the ratings above, so weight honestly what the style needs, not what this squad happens to have. "
        "Give the formation that suits the players available (count the players on each line, and who is injured), the team "
        "instructions to set with the setting you would choose, who it suits, where the squad is short for it, and what it risks. "
        "In 'weak', name the positions that most need a signing for that style.",
        "Be honest about limits: attributes say what a player can do, not that he will; the yardstick is the players the scouts "
        "can see, not the division; and nothing here says how strong the opposition is. Do not invent figures. Write plainly, "
        "for a manager, in British football English.",
    ]
    return "\n".join(lines)


def draft(data: dict, prof: dict, form: dict, model: str = "opus") -> tuple[dict, float]:
    return llm.ask(build_prompt(data, prof, form), SCHEMA, model=model, system=SYSTEM)


def load(data_dir: Path) -> dict:
    file = data_dir / FILE
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def current(data_dir: Path, club: str, form: dict | None, prof: dict | None = None) -> dict | None:
    kept = load(data_dir)
    return kept.get("advice") if kept.get("key") == key(club, form, prof) else None


def save(data_dir: Path, club: str, form: dict | None, advice: dict, prof: dict | None = None) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    content = {"key": key(club, form, prof), "advice": advice}
    (data_dir / FILE).write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")


def enough(form: dict | None, prof: dict | None = None) -> bool:
    """Advice on style needs something behind it: the squad's attributes, or a body of matches."""
    return bool(prof and prof.get("attributes")) or league_games(form) >= EVERY


def build(prof: dict, advice: dict | None) -> dict:
    """What the page draws: the trait ratings, and the styles scored against them when advice exists."""
    out = {"traits": prof["traits"], "yardstick": prof["yardstick"], "known": prof.get("known", 0), "minMinutes": prof["minMinutes"],
           "attributes": prof.get("attributes", False), "matches": prof.get("matches", False), "advice": None}
    if not advice:
        return out
    score = {t["id"]: t["score"] for t in prof["traits"]}
    reading = {t["trait"]: t for t in advice["traits"]}
    for trait in out["traits"]:
        said = reading.get(trait["id"], {})
        trait["reading"], trait["note"] = said.get("reading", "shown"), said.get("note", "")
    styles = []
    for style in advice["styles"]:
        needs = [n for n in style["needs"] if score.get(n["trait"]) is not None]
        weight = sum(n["weight"] for n in needs)
        entry = dict(style)
        entry["needs"] = sorted(({"trait": n["trait"], "name": TRAIT[n["trait"]]["name"], "weight": n["weight"], "score": score[n["trait"]],
                                  "reading": reading.get(n["trait"], {}).get("reading", "shown")} for n in needs), key=lambda n: -n["weight"])
        entry["score"] = round(sum(n["weight"] * score[n["trait"]] for n in needs) / weight) if weight else None
        entry["untested"] = [n["name"] for n in entry["needs"] if n["reading"] == "held back"]
        styles.append(entry)
    # Level scores go to a change before the style in use, then in the order Claude gave them.
    styles = [s for _, s in sorted(enumerate(styles), key=lambda pair: (-(pair[1]["score"] or 0), pair[1]["current"], pair[0]))]
    out["advice"] = {"headline": advice["headline"], "styles": styles, "advice": advice["advice"], "caveat": advice["caveat"]}
    return out
