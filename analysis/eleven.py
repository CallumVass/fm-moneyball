"""Who to start: the eleven picked in the game against the eleven the fit scores would pick.

The Tactics screen lists the squad in pitch order, the picked eleven first, then the bench (S1,
S2, ...), then everyone else, with a status flag on each player. That list is written by the F11
tour. Here each picked player is matched to his slot and compared with the strongest available
eleven, where staying put is worth a few points so only changes that matter are suggested.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .dataset import best_eleven

KEEP = 3.0      # points a picked player is given for staying in his slot
CLEAR = 8.0     # a gain this big is a change worth making; smaller is a close call
WEAK = 50.0     # under this, the best scored option does not suit the slot: no one is recommended
THIN = 270      # fewer minutes than this is too little to trust a score on
FLAGS = {"Inj": "Injured", "Rst": "Needs a rest", "Loa": "On loan", "Lst": "Transfer listed", "Wnt": "Wanted elsewhere", "Unh": "Unhappy"}
OUT = {"Inj"}


def short(name: str) -> str:
    """'Kai Tanner' and '22 | K. Tanner' both become 'k tanner'."""
    name = name.split("|")[-1].strip()
    parts = [p for p in re.split(r"[\s.]+", name) if p]
    if not parts:
        return ""
    # Initial and last name only: the game shortens 'Sonny Blu Lo-Everton' to 'S. Lo-Everton'.
    return (parts[0][0] + " " + parts[-1]).lower() if len(parts) > 1 else parts[0].lower()


def load(export_dir: Path) -> dict | None:
    """The newest squad list from the Tactics screen: who is picked, on the bench, and flagged."""
    files = sorted(export_dir.glob("*-TacticalPlannerTool.json")) if export_dir.is_dir() else []
    if not files:
        return None
    raw = json.loads(files[-1].read_text(encoding="utf-8-sig"))
    at = {column["Id"]: index for index, column in enumerate(raw.get("columns", []))}
    if "overview-position" not in at or "name" not in at:
        return None

    def cell(row: list, column: str) -> str:
        index = at.get(column)
        return (row[index] or "").strip() if index is not None and index < len(row) else ""

    rows = [{
        "picked": cell(row, "overview-position"), "name": cell(row, "name").split("|")[-1].strip(),
        "key": short(cell(row, "name")), "ip": cell(row, "ip-role"), "oop": cell(row, "oop-role"),
        "flag": cell(row, "inf-team"),
    } for row in raw.get("rows", [])]
    return {"at": raw.get("exportedAt", ""), "rows": rows}


def place(slots: list[dict], rows: list[dict]) -> dict[str, dict]:
    """Which picked row stands in which slot: the same position and roles, taken in pitch order."""
    starters = [r for r in rows if r["picked"] and r["picked"] != "Pick" and not re.fullmatch(r"S\d+", r["picked"])]
    placed, used = {}, set()
    for slot in slots:
        want = (slot["position"], slot["inPossession"].get("abbreviation"),
                slot["outOfPossession"].get("abbreviation"))
        loose = None
        for index, row in enumerate(starters):
            if index in used or row["picked"] != want[0]:
                continue
            if (row["ip"], row["oop"]) == want[1:]:
                loose = index
                break
            loose = index if loose is None else loose
        if loose is not None:
            used.add(loose)
            placed[slot["slot"]] = starters[loose]
    return placed


def build(data: dict, planner: dict | None) -> dict | None:
    if not planner or data.get("empty"):
        return None
    by_key: dict[str, list[dict]] = {}
    for player in data["squad"]:
        by_key.setdefault(short(player["name"]), []).append(player)

    def find(row: dict) -> dict | None:
        found = by_key.get(row["key"], [])
        return found[0] if len(found) == 1 else None

    flags = {}
    for row in planner["rows"]:
        player = find(row)
        if player and row["flag"]:
            flags[player["id"]] = row["flag"]
    out = {player_id for player_id, flag in flags.items() if flag in OUT}

    placed = place(data["slots"], planner["rows"])
    picked = {code: find(row) for code, row in placed.items()}
    picked_id = {code: player["id"] for code, player in picked.items() if player}
    unpicked = sum(1 for row in placed.values() if row["name"].lower() == "none selected")
    if len(picked_id) + unpicked < len(data["slots"]) // 2:
        return None   # the list could not be matched to the tactic's slots

    options = {}
    for slot in data["slots"]:
        code = slot["slot"]
        options[code] = [
            (player["id"], player["fits"][code]["score"] + (KEEP if picked_id.get(code) == player["id"] else 0))
            for player in data["squad"] if code in player["fits"] and player["id"] not in out
        ]
    strongest = best_eleven(options)
    players = {player["id"]: player for player in data["squad"]}

    def person(player: dict | None, code: str) -> dict | None:
        if player is None:
            return None
        fit = player["fits"].get(code)
        return {"id": player["id"], "name": player["name"], "fit": fit["score"] if fit else None,
                "rating": player["rating"], "minutes": player["minutes"], "basis": fit.get("basis", "matches") if fit else None,
                "flag": FLAGS.get(flags.get(player["id"], ""))}

    def slim(person: dict) -> bool:
        """A score resting on a few minutes of statistics alone; attributes do not need minutes."""
        return person.get("basis") == "matches" and (person["minutes"] or 0) < THIN

    where = {player_id: code for code, player_id in picked_id.items()}
    rows = []
    for slot in data["slots"]:
        code = slot["slot"]
        now = person(picked.get(code), code)
        choice = strongest.get(code)
        best = person(players[choice[0]], code) if choice else None
        row = {"slot": code, "role": slot["inPossession"].get("role"), "picked": now, "best": best, "gain": None, "from": None, "with": []}
        if code in placed and placed[code]["name"].lower() == "none selected":
            row["verdict"] = "empty"
        elif now is None:
            row["verdict"] = "unknown"
        elif now["id"] in out:
            row["verdict"] = "out"
        elif best is None or best["id"] == now["id"]:
            row["verdict"] = "keep"
        else:
            row["from"] = where.get(best["id"])  # set when the suggestion already starts elsewhere
            if now["fit"] is None:
                row["verdict"] = "unscored"
            else:
                row["gain"] = round(best["fit"] - now["fit"], 1)
                thin = slim(best)
                row["verdict"] = "try" if thin else "change" if row["gain"] >= CLEAR else "close"
        rows.append(row)

    # A suggestion that moves a starter leaves his own slot to someone else, so those slots are
    # judged together: what the whole reshuffle gains, not each half of it.
    by_slot = {r["slot"]: r for r in rows}
    linked: dict[str, set] = {}
    for row in rows:
        if row["from"]:
            linked.setdefault(row["slot"], set()).add(row["from"])
            linked.setdefault(row["from"], set()).add(row["slot"])
    seen = set()
    for start in linked:
        group, waiting = [], [start]
        while waiting:
            code = waiting.pop()
            if code in seen:
                continue
            seen.add(code)
            group.append(by_slot[code])
            waiting += linked[code]
        if len(group) < 2 or any(r["gain"] is None for r in group):
            continue
        net = round(sum(r["gain"] for r in group), 1)
        thin = any(r["from"] is None and slim(r["best"]) for r in group)
        for r in group:
            r["gain"], r["verdict"], r["with"] = net, "try" if thin else "change" if net >= CLEAR else "close", [g["slot"] for g in group if g is not r]

    # Where even the best scored option is a poor fit, nobody is put forward: the slot needs a signing.
    in_range = {gap["slot"]: gap.get("target") for gap in data.get("gaps", [])}
    for row in rows:
        if row["best"] and row["best"]["fit"] is not None and row["best"]["fit"] < WEAK:
            target = in_range.get(row["slot"])
            row.update(verdict="fix", gain=None, option=row["best"], best=None,
                       target=None if not target else {"id": target["id"], "score": target["score"]})

    order = {"fix": -1, "empty": 0, "out": 0, "change": 1, "try": 2, "close": 3}
    changes = sorted((r for r in rows if r["verdict"] in order), key=lambda r: (order[r["verdict"]], -(r["gain"] or 0)))
    scored = [r for r in rows if r["picked"] and r["picked"]["fit"] is not None and (r["best"] or r.get("option"))]
    bench = []
    for row in planner["rows"]:
        if not re.fullmatch(r"S\d+", row["picked"]):
            continue
        player = find(row)
        entry = {"name": row["name"], "id": None, "slot": None, "fit": None, "flag": FLAGS.get(row["flag"])}
        if player:
            entry.update(id=player["id"], name=player["name"], slot=player["bestSlot"], fit=player["bestScore"])
        bench.append(entry)
    started = set(picked_id.values()) | {b["id"] for b in bench}
    left_out = [
        {"id": p["id"], "name": p["name"], "slot": p["bestSlot"], "fit": p["bestScore"], "minutes": p["minutes"],
         "flag": FLAGS.get(flags.get(p["id"], ""))}
        for p in data["squad"] if p["id"] not in started and p["bestScore"] is not None
    ]
    return {
        "at": planner["at"], "rows": rows, "changes": [r["slot"] for r in changes], "bench": bench, "leftOut": left_out,
        "pickedFit": round(sum(r["picked"]["fit"] for r in scored) / len(scored), 1) if scored else None,
        "bestFit": (lambda fits: round(sum(fits) / len(fits), 1) if fits else None)(
            [(r["best"] or r["option"])["fit"] for r in (scored or rows) if r["best"] or r.get("option")]),
        "thin": THIN,
    }
