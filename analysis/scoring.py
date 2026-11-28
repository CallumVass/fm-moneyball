"""Score players against each slot's profile.

A player's score for a slot is the weighted average of their percentile on each stat in the
profile, measured against everyone else who can play that position and has enough minutes.
Percentiles keep stats with different units comparable and stop one extreme number dominating.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .stats import BY_ID

SQUAD_SCREENS = {"SquadScreen", "TeamSquadReport"}


def number(text: str | None) -> float | None:
    """Parse a cell such as "1,234", "45%", "0.31" or "£400 p/w"; dashes and blanks are missing."""
    if text is None:
        return None
    match = re.search(r"-?\d[\d,]*\.?\d*", text)
    if not match:
        return None
    return float(match.group().replace(",", ""))


# What the staff say about a player, and how he is: the game's own words, kept as they are.
ABOUT = {
    "bestPosition": "assistant-opinion-best-position", "bestRole": "assistant-opinion-best-role",
    "style": "assistant-opinion-player-style", "strongest": "scouted-strongest-area-of-game",
    "weakest": "scouted-weakest-area-of-game", "morale": "morale", "happiness": "happiness",
    "playingTime": "playing-time", "playingTimeHappiness": "playing-time-happiness",
    "injury": "injury", "injuryRisk": "overall-injury-risk",
}


def attribute(text: str | None) -> tuple[float, float] | None:
    """An attribute as the game shows it: "12" for one that is known, "8-14" for a scout's range,
    a dash or a blank for one nobody has seen. Returns (lowest, highest) or None."""
    found = re.fullmatch(r"\s*(\d{1,2})(?:\s*-\s*(\d{1,2}))?\s*", text or "")
    if not found:
        return None
    low = float(found.group(1))
    return (low, float(found.group(2)) if found.group(2) else low)


def positions(text: str | None) -> set[str]:
    """Expand "D/WB (RL), M (C)" into {"D (R)", "D (L)", "WB (R)", "WB (L)", "M (C)"}."""
    found: set[str] = set()
    for part in (text or "").split(","):
        match = re.match(r"\s*([A-Z/]+)\s*(?:\(([RLC]+)\))?", part)
        if not match:
            continue
        for line in match.group(1).split("/"):
            if match.group(2):
                found.update(f"{line} ({side})" for side in match.group(2))
            else:
                found.add(line)
    return found


def load_players(export_dir: Path) -> list[dict]:
    """Read the newest export of each table that carries player IDs, squad tables first."""
    newest: dict[str, tuple[str, dict]] = {}
    for path in sorted(export_dir.glob("*.json")):
        if path.name.endswith("-Tactic.json"):
            continue
        table = json.loads(path.read_text(encoding="utf-8-sig"))
        ids = [column.get("Id") for column in table.get("columns", [])]
        if "unique-id" not in ids:
            continue
        kind = "squad" if table.get("screen") in SQUAD_SCREENS else "target"
        newest[kind] = (path.name, table)

    players: dict[str, dict] = {}
    for kind in ("target", "squad"):  # squad last, so your own players win a clash
        if kind not in newest:
            continue
        file, table = newest[kind]
        players.update(read_table(table, kind, file))
    return list(players.values())


def read_table(table: dict, kind: str, file: str) -> dict[str, dict]:
    """The players in one exported table, by the game's ID."""
    players: dict[str, dict] = {}
    ids = [column.get("Id") for column in table["columns"]]
    for row in table["rows"]:
        cells = dict(zip(ids, row))
        uid = cells.get("unique-id")
        if not uid:
            continue
        players[uid] = {
            "id": uid,
            "name": cells.get("portrait-name") or cells.get("name") or uid,
            "source": kind,
            "position": cells.get("position") or "",
            "positions": sorted(positions(cells.get("position"))),
            "age": number(cells.get("age")),
            "club": cells.get("club"),
            "minutes": number(cells.get("stats-minutes")) or 0,
            "rating": number(cells.get("average-rating")),
            "value": cells.get("transfer-value") or "",
            "wage": cells.get("wage") or "",
            "expires": cells.get("contract-expiry-date") or "",
            "stats": {stat_id: number(cells.get(stat_id)) for stat_id in BY_ID},
            "attributes": {key[len("attribute-"):]: span for key, span in
                           ((key, attribute(value)) for key, value in cells.items() if key and key.startswith("attribute-")) if span},
            "about": {name: text for name, text in ((name, (cells.get(column) or "").strip()) for name, column in ABOUT.items())
                      if text and text != "-"},
            "file": file,
        }
    return players


def seen_players(export_dir: Path) -> list[dict]:
    """Every database player seen in any kept run, as he stood the last time he was seen.

    The database list shrinks and grows with what the scouts know, so one run can hold few players
    with minutes. As a yardstick for the squad, anyone measured this season will do.
    """
    seen: dict[str, dict] = {}
    for path in sorted(export_dir.glob("*.json")):
        if path.name.endswith("-Tactic.json") or "-DataHub-" in path.name:
            continue
        table = json.loads(path.read_text(encoding="utf-8-sig"))
        if "unique-id" not in [column.get("Id") for column in table.get("columns", [])] or table.get("screen") in SQUAD_SCREENS:
            continue
        seen.update(read_table(table, "target", path.name))
    return list(seen.values())


# The game's name for an attribute where it is not simply the id with spaces.
NAMES = {"movement": "Off the Ball", "jumping-reach": "Jumping Reach", "work-rate": "Work Rate", "first-touch": "First Touch",
         "one-on-ones": "One on Ones", "aerial-reach": "Aerial Reach", "command-of-area": "Command of Area"}
FULL = 1800      # minutes by which match statistics carry their full share of a fit score
SHARE = 0.7      # that full share; the rest stays with attributes, which say what the role asks for
KNOWN = 0.5      # a player is scored on attributes once this much of what the roles ask for is known


def attribute_label(attribute: str) -> str:
    return NAMES.get(attribute, attribute.replace("-", " ").title())


def attribute_id(label: str) -> str:
    """'Off The Ball' on a role card is the attribute 'movement'."""
    by_label = {name.lower(): key for key, name in NAMES.items()}
    return by_label.get(label.strip().lower(), label.strip().lower().replace(" ", "-"))


def role_attributes(tactic: dict | None) -> dict[str, dict[str, int]]:
    """For each slot, the attributes its two role cards list as key. One named by both counts twice."""
    if not tactic:
        return {}
    cards = {(card["phase"], card["name"]): card for card in tactic.get("roles", [])}
    out = {}
    for slot in tactic["slots"]:
        wanted: dict[str, int] = {}
        for phase in ("inPossession", "outOfPossession"):
            card = cards.get((phase, slot[phase].get("role")), {})
            for name in card.get("keyAttributes", []):
                key = attribute_id(name)
                wanted[key] = wanted.get(key, 0) + 1
        out[slot["slot"]] = wanted
    return out


def percentile(value: float, pool: list[float]) -> float:
    below = sum(1 for other in pool if other < value)
    equal = sum(1 for other in pool if other == value)
    return (below + 0.5 * equal) / len(pool)


def score_slot(slot: dict, players: list[dict], min_minutes: int, wanted: dict[str, int] | None = None) -> dict:
    """Rank everyone who can play the slot.

    A fit score has two halves. What a player can do comes from the attributes the slot's roles
    ask for (`wanted`), and is there from the first day. What he has done comes from match
    statistics once he has `min_minutes`. Statistics take a growing share as his minutes build.
    """
    wanted = wanted or {}
    eligible = [p for p in players if slot["position"] in p["positions"]]
    pool = [p for p in eligible if p["minutes"] >= min_minutes]

    def middle(player: dict, key: str) -> float | None:
        span = (player.get("attributes") or {}).get(key)
        return None if span is None else (span[0] + span[1]) / 2

    values = {
        stat_id: [p["stats"][stat_id] for p in pool if p["stats"].get(stat_id) is not None]
        for stat_id in slot["weights"]
    }
    levels = {key: [m for m in (middle(p, key) for p in eligible) if m is not None] for key in wanted}

    def has_done(player: dict) -> tuple[float | None, dict]:
        total = weight_sum = 0.0
        detail = {}
        if player["minutes"] < min_minutes:
            return None, detail
        for stat_id, weight in slot["weights"].items():
            value = player["stats"].get(stat_id)
            if value is None or not values[stat_id]:
                continue
            rank = percentile(value, values[stat_id])
            if BY_ID[stat_id]["better"] == "low":
                rank = 1 - rank
            detail[stat_id] = {"value": value, "percentile": round(rank * 100)}
            total += weight * rank
            weight_sum += weight
        return (100 * total / weight_sum if weight_sum else None), detail

    def can_do(player: dict) -> tuple[float | None, dict, tuple[float, float] | None]:
        """His score from attributes, and the scores his scouted ranges allow at their low and high ends."""
        total = low = high = weight_sum = 0.0
        detail = {}
        for key, weight in wanted.items():
            span = (player.get("attributes") or {}).get(key)
            if span is None or len(levels[key]) < 5:
                continue
            rank = percentile((span[0] + span[1]) / 2, levels[key])
            detail[key] = {"low": span[0], "high": span[1], "percentile": round(rank * 100)}
            total += weight * rank
            low += weight * percentile(span[0], levels[key])
            high += weight * percentile(span[1], levels[key])
            weight_sum += weight
        if not weight_sum or weight_sum < KNOWN * sum(wanted.values()):
            return None, detail, None   # too little of him is known to the scouts
        return 100 * total / weight_sum, detail, (100 * low / weight_sum, 100 * high / weight_sum)

    ranked, scored = [], set()
    for player in eligible:
        does, stats = has_done(player)
        can, attributes, span = can_do(player)
        if does is None and can is None:
            continue
        if can is None:
            total, basis, share = does, "matches", 1.0
        elif does is None:
            total, basis, share = can, "attributes", 0.0
        else:
            share = SHARE * min(player["minutes"], FULL) / FULL
            total, basis = share * does + (1 - share) * can, "both"
        scored.add(player["id"])
        ranked.append({
            "id": player["id"], "name": player["name"], "source": player["source"],
            "age": player["age"], "club": player["club"], "minutes": player["minutes"],
            "score": round(total, 1), "basis": basis,
            "can": None if can is None else round(can, 1), "does": None if does is None else round(does, 1),
            # Where scouts have only seen ranges, the score could lie anywhere between these two.
            "low": round(total if span is None else total - (1 - share) * (can - span[0]), 1),
            "high": round(total if span is None else total + (1 - share) * (span[1] - can), 1),
            "stats": stats, "attributes": attributes if can is not None else {},
        })
    ranked.sort(key=lambda p: -p["score"])
    waiting = [p for p in eligible if p["id"] not in scored]

    return {
        "slot": slot["slot"],
        "pool": len(pool),
        "ranked": ranked,
        "eligible": [p["id"] for p in eligible],
        "waiting": [
            {"name": p["name"], "source": p["source"], "minutes": p["minutes"]}
            for p in sorted(waiting, key=lambda p: (p["source"] != "squad", -p["minutes"], p["name"]))
        ],
    }


def score(profiles: dict, players: list[dict], min_minutes: int, tactic: dict | None = None) -> dict:
    wanted = role_attributes(tactic)
    return {
        "minMinutes": min_minutes,
        "players": len(players),
        "squad": sum(1 for p in players if p["source"] == "squad"),
        "targets": sum(1 for p in players if p["source"] == "target"),
        "slots": [score_slot(slot, players, min_minutes, wanted.get(slot["slot"])) for slot in profiles["slots"]],
    }
