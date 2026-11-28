"""Read the team's figures against what its tactic is trying to do.

Being below the league average is not a fault in itself. A side set up to counter-attack directly
will complete fewer passes than most, by design. So each figure is judged against an expectation
drafted from the tactic: which way the style pushes it, and how much it matters. The expectations
are a judgement by Claude, like the slot profiles, and are kept per setup.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import llm
from . import profiles as profiles_module

FILE = "team-expectations.json"
NEAR = 0.05  # within 5% of the league average counts as level with it

SCHEMA = {
    "type": "object",
    "properties": {
        "stats": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "label": {"type": "string"},
                    "better": {"type": "string", "enum": ["high", "low", "neither"]},
                    "expected": {"type": "string", "enum": ["below", "around", "above"]},
                    "matters": {"type": "integer", "minimum": 1, "maximum": 10},
                    "why": {"type": "string"},
                },
                "required": ["label", "better", "expected", "matters", "why"],
            },
        },
    },
    "required": ["stats"],
}


def build_prompt(tactic: dict, stats: list[dict]) -> str:
    lines = [
        f"Tactic: {tactic['name']}",
        "Settings: " + ", ".join(f"{k} = {v}" for k, v in tactic["settings"].items()),
        "", "Team instructions:",
    ]
    lines += [f"- [{i['phase']}] {i['instruction']}: {i['value']}" for i in tactic["instructions"]]
    lines += ["", "Roles (with the ball / without the ball):"]
    lines += [f"- {s['slot']}: {s['inPossession']['role']} / {s['outOfPossession']['role']}" for s in tactic["slots"]]
    lines += ["", "Team statistics the game reports against the league average (label: meaning):"]
    lines += [f"- {s['label']}: {s['name']}" for s in stats]
    lines += [
        "",
        "For every statistic, say how a team playing this tactic well should compare with its league's average.",
        "- better: whether a higher figure is good for a team in general ('high'), a lower one ('low'), or neither.",
        "- expected: where this tactic, working as designed, naturally puts the figure against the league average: "
        "'below', 'around' or 'above'. This is about the style, not about quality. A direct counter-attacking side "
        "completes fewer passes than average by design; a low block lets the opposition pass in front of it.",
        "- matters: 1 to 10, how much this figure decides whether the tactic is working.",
        "- why: one plain sentence a manager would recognise, saying what the tactic does to this figure.",
        "Return one entry per statistic, using the labels exactly as given.",
    ]
    return "\n".join(lines)


def draft(tactic: dict, stats: list[dict], model: str = "sonnet") -> tuple[dict, float]:
    answer, cost = llm.ask(build_prompt(tactic, stats), SCHEMA, model=model)
    return {entry["label"]: entry for entry in answer["stats"]}, cost


def key(tactic: dict) -> str:
    """The setup these expectations belong to: its team-wide choices and every slot's two roles."""
    roles = [[s["slot"], s["inPossession"]["role"], s["outOfPossession"]["role"]] for s in tactic["slots"]]
    return json.dumps([profiles_module.basis(tactic), roles], sort_keys=True)


def load(data_dir: Path) -> dict:
    file = data_dir / FILE
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}


def labels(team: dict) -> list[dict]:
    seen, out = set(), []
    for group in team["groups"]:
        for stat in group["stats"]:
            if stat["label"] not in seen:
                seen.add(stat["label"])
                out.append({"label": stat["label"], "name": stat["name"]})
    return out


def missing(tactic: dict, team: dict, data_dir: Path) -> list[dict]:
    """The statistics that have no expectation yet for this setup."""
    known = load(data_dir).get(key(tactic), {})
    return [stat for stat in labels(team) if stat["label"] not in known]


def ensure(tactic: dict, team: dict, data_dir: Path, model: str = "sonnet", drafter=draft) -> float:
    """Draft whatever is missing for this setup and save it. Returns the cost, 0 if nothing was needed."""
    need = missing(tactic, team, data_dir)
    if not need:
        return 0.0
    drafted, cost = drafter(tactic, need, model)
    library = load(data_dir)
    library.setdefault(key(tactic), {}).update(drafted)
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / FILE).write_text(json.dumps(library, indent=2, ensure_ascii=False), encoding="utf-8")
    return cost


def against(team_value: float | None, league: float | None) -> str:
    if team_value is None or league is None:
        return "around"
    if league == 0:
        return "around" if team_value == 0 else "above"
    gap = (team_value - league) / abs(league)
    return "around" if abs(gap) < NEAR else ("above" if gap > 0 else "below")


def verdict(actual: str, better: str, expected: str) -> str:
    """as-intended, expected, concern, bonus or level: what a figure means for this tactic."""
    if actual == "around":
        return "level"
    if better == "neither":
        return "as-intended" if actual == expected else "off-style"
    good = (actual == "above") == (better == "high")
    if good:
        return "as-intended" if actual == expected else "bonus"
    return "expected" if actual == expected else "concern"


WORDS = {
    "as-intended": "As intended", "expected": "Expected for this style", "concern": "A concern",
    "bonus": "A bonus", "level": "Level with the league", "off-style": "Not what the style expects",
}


def judge(team: dict, tactic: dict, data_dir: Path) -> None:
    """Add a verdict to every figure, and list the concerns that matter most."""
    known = load(data_dir).get(key(tactic), {})
    concerns = []
    for group in team["groups"]:
        for stat in group["stats"]:
            stat["against"] = against(stat["team"], stat["league"])
            expectation = known.get(stat["label"])
            if expectation is None:
                stat.update({"verdict": None, "verdictText": "", "why": "", "matters": 0})
                continue
            stat["verdict"] = verdict(stat["against"], expectation["better"], expectation["expected"])
            stat.update({"verdictText": WORDS[stat["verdict"]], "why": expectation["why"], "matters": expectation["matters"],
                         "expected": expectation["expected"], "better": expectation["better"]})
            if stat["verdict"] == "concern" and stat["label"] not in {c["label"] for c in concerns}:
                concerns.append({**stat, "group": group["title"]})
    team["concerns"] = sorted(concerns, key=lambda c: -c["matters"])
    team["judged"] = bool(known)


# Which player statistics answer a team figure. A team that wins too few headers needs players who
# win headers, so a concern points at the slots whose profiles already weigh those statistics.
ANSWERS = {
    "Gl/Gm": ["stats-goals-per90", "chalkboard-stats-converstion-rate"],
    "Np-xG/90": ["non-penalty-expected-goals-per90", "chalkboard-stats-expected-goals-per-shot"],
    "Sh/Gm": ["chalkboard-stats-shots-per90"],
    "Shot %": ["chalkboard-stats-shots-on-target-ratio"],
    "Conversion Rate (%)": ["chalkboard-stats-converstion-rate", "expected-goals-overperformance"],
    "Drb/Gm": ["chalkboard-stats-dribbles-made-per90"],
    "Cr %": ["chalkboard-stats-open-play-crosses-completion-ratio"],
    "Crosses Attempted per Game": ["chalkboard-stats-open-play-crosses-attempted-per90"],
    "Pas %": ["chalkboard-stats-pass-completion-ratio"],
    "Passes Attempted per Game": ["chalkboard-stats-passes-attempted-per90"],
    "Possession Lost per Game": ["chalkboard-stats-possession-lost-per90"],
    "Psn W/Gm": ["chalkboard-stats-possession-won-per90"],
    "Tck %": ["chalkboard-stats-tackle-completion-ratio"],
    "Tackles Attempted per Game": ["chalkboard-stats-tackles-completed-per90"],
    "Clearances per Game": ["chalkboard-stats-clearances-per90"],
    "Blocks per Game": ["chalkboard-stats-blocks-per90", "chalkboard-stats-shots-blocked-defending-per90"],
    "Headers Won Ratio (%)": ["chalkboard-stats-headers-won-ratio", "chalkboard-stats-headers-won-per90"],
    "Fls/Gm": ["stats-fouls-made"],
    "Conc/Gm": ["stats-conceded-per90"],
    # Set pieces are defended in the air.
    "Set piece goals against": ["chalkboard-stats-headers-won-ratio", "chalkboard-stats-key-headers-per90"],
    "Opposition Expected Set Piece Assists per game": ["chalkboard-stats-headers-won-ratio", "chalkboard-stats-key-headers-per90"],
}


def needs(team: dict | None) -> dict[str, dict]:
    """Player statistic id to the team concern it answers, the concern that matters most winning."""
    found: dict[str, dict] = {}
    for concern in (team or {}).get("concerns", []):
        for stat_id in ANSWERS.get(concern["label"], []):
            found.setdefault(stat_id, {"concern": concern["name"], "team": concern["team"], "league": concern["league"]})
    return found


def mark(data: dict, team: dict | None) -> None:
    """Note on every slot, and every gap, which of its profile's statistics answer a team concern."""
    wanted = needs(team)
    by_slot = {}
    for slot in data.get("slots", []):
        slot["teamNeeds"] = [{"id": w["id"], **wanted[w["id"]]} for w in sorted(slot["weights"], key=lambda w: -w["weight"]) if w["id"] in wanted]
        by_slot[slot["slot"]] = slot["teamNeeds"]
    for gap in data.get("gaps", []):
        gap["teamNeeds"] = by_slot.get(gap["slot"], [])
