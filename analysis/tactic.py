"""Merge the tactic snapshots the exporter writes into one description of the tactic.

Each export of the tactics screen captures only what was visible: the pitch, one side of the
team instructions, or one role card. This reads every snapshot for the most recent tactic and
combines them, resolving the pitch's role abbreviations (WCB, SAM) to the full role cards.
"""
from __future__ import annotations

import json
from datetime import datetime
import re
from pathlib import Path

IN_POSSESSION = "In Possession Role"
OUT_OF_POSSESSION = "Out of Possession Role"

# Pitch slot codes mapped to the position label the role picker shows for that slot.
SLOT_POSITION = {
    "GK": "GK",
    "DR": "D (R)", "DL": "D (L)", "DCR": "D (C)", "DC": "D (C)", "DCL": "D (C)",
    "WBR": "WB (R)", "WBL": "WB (L)",
    "DMR": "DM", "DMC": "DM", "DML": "DM",
    "MR": "M (R)", "ML": "M (L)", "MCR": "M (C)", "MC": "M (C)", "MCL": "M (C)",
    "AMR": "AM (R)", "AML": "AM (L)", "AMCR": "AM (C)", "AMC": "AM (C)", "AMCL": "AM (C)",
    "STR": "ST (C)", "ST": "ST (C)", "STL": "ST (C)",
}


def load_snapshots(export_dir: Path) -> list[dict]:
    snapshots = []
    for path in sorted(export_dir.glob("*-Tactic.json")):
        snapshot = json.loads(path.read_text(encoding="utf-8-sig"))
        snapshot["_file"] = path.name
        snapshots.append(snapshot)
    return snapshots


def made_at(snapshot: dict) -> datetime | None:
    """When a snapshot was written, from its file name (20261118-093916-607-Tactic.json)."""
    try:
        return datetime.strptime((snapshot.get("_file") or "")[:15], "%Y%m%d-%H%M%S")
    except ValueError:
        return None


def last_run(snapshots: list[dict], gap_seconds: int = 180) -> list[dict]:
    """The snapshots of the newest run: those with no long pause between one file and the next."""
    run = [snapshots[-1]]
    for snapshot in reversed(snapshots[:-1]):
        later, earlier = made_at(run[0]), made_at(snapshot)
        if later is None or earlier is None or (later - earlier).total_seconds() > gap_seconds:
            break
        run.insert(0, snapshot)
    return run


def role_card(picker: dict) -> dict | None:
    """Turn a role picker capture into a role card, or None if it is not laid out as expected."""
    detail = picker.get("detailTexts") or []
    texts = picker.get("allTexts") or []
    if "Key Attributes" not in detail or not detail:
        return None
    kind = next((t for t in texts if t in (IN_POSSESSION, OUT_OF_POSSESSION)), None)
    if kind is None:
        return None

    # The card reads: traits, description, "Key Attributes", the attributes, then the role's name.
    before = detail[: detail.index("Key Attributes")]
    if before[:1] == ["Role Ability"]:
        before = before[2:]  # the selected player's rating for the role, not a trait of the role
    position = texts[texts.index(kind) + 1] if texts.index(kind) + 1 < len(texts) else None
    return {
        "name": detail[-1],
        "phase": "inPossession" if kind == IN_POSSESSION else "outOfPossession",
        "position": position,
        "traits": before[:-1],
        "description": before[-1] if before else "",
        "keyAttributes": picker.get("keyAttributes") or [],
        "alternatives": [
            {"name": option["role"], "traits": option.get("traits") or []}
            for option in picker.get("options") or []
            if option.get("role") and option["role"] != detail[-1]
        ],
    }


def initials(name: str) -> str:
    return "".join(word[0] for word in re.split(r"[\s-]+", name) if word).upper()


def is_subsequence(abbreviation: str, name: str) -> bool:
    letters = iter(re.sub(r"[^a-z]", "", name.lower()))
    return all(letter in letters for letter in abbreviation.lower())


def resolve(abbreviation: str | None, phase: str, position: str | None, cards: list[dict]) -> dict | None:
    """Find the role card a pitch abbreviation stands for.

    The game does not print the full name on the pitch, so the abbreviation is matched against
    the cards captured for that phase: its letters must appear in order in the role's name, and
    the best match is the one whose initials equal it, then the one captured for the same position.
    """
    if not abbreviation:
        return None
    candidates = [c for c in cards if c["phase"] == phase and is_subsequence(abbreviation, c["name"])]
    if not candidates:
        return None
    candidates.sort(key=lambda c: (initials(c["name"]) != abbreviation.upper(), c["position"] != position, len(c["name"])))
    return candidates[0]


def merge(snapshots: list[dict]) -> dict:
    if not snapshots:
        raise SystemExit("No tactic snapshots found. Press F11 in the game first.")

    # Only use the last F11 run. An earlier run can hold a formation, a role or an instruction
    # that has since been changed or removed, and merging it in would bring that back.
    # Role descriptions are the exception: a role reads the same whenever it was opened, and F11 only
    # opens the ones it has not read before, so they are gathered from every run.
    cards: dict[tuple[str, str], dict] = {}
    for snapshot in snapshots:
        if snapshot.get("rolePicker"):
            card = role_card(snapshot["rolePicker"])
            if card:
                cards[(card["phase"], card["name"])] = card
    snapshots = last_run(snapshots)
    name = snapshots[-1].get("name")
    snapshots = [s for s in snapshots if s.get("name") == name]

    settings: dict[str, str] = {}
    instructions: dict[tuple[str, str], str] = {}
    slots: list[dict] = []
    without_ball: dict[str, str] = {}
    for snapshot in snapshots:
        settings.update(snapshot.get("settings") or {})
        for item in snapshot.get("instructions") or []:
            instructions[(item.get("phase") or "", item["instruction"])] = item.get("value")
        # On the instructions tab the markers have no position names; those are not a shape.
        if not all(slot.get("slot") for slot in snapshot.get("slots") or [{}]):
            continue
        if snapshot.get("slots") and snapshot.get("pitchView") == "OOP":
            # The pitch in its shape without the ball: the same players, in other positions.
            without_ball = {slot["number"]: slot["slot"] for slot in snapshot["slots"] if slot.get("number")}
        elif snapshot.get("slots"):
            slots = snapshot["slots"]

    card_list = list(cards.values())
    resolved_slots = []
    unresolved = []
    for slot in slots:
        position = SLOT_POSITION.get(slot["slot"], slot["slot"])
        entry = {"slot": slot["slot"], "position": position, "player": slot.get("player")}
        # Where this slot's player sits without the ball, when F11 saw that shape; else unknown.
        defends = without_ball.get(slot.get("number") or "")
        entry["slotWithoutBall"] = defends
        entry["positionWithoutBall"] = SLOT_POSITION.get(defends, defends) if defends else None
        for phase, key in (("inPossession", "inPossessionRole"), ("outOfPossession", "outOfPossessionRole")):
            abbreviation = slot.get(key)
            card = resolve(abbreviation, phase, position, card_list)
            entry[phase] = {"abbreviation": abbreviation, "role": card["name"] if card else None}
            if card is None:
                unresolved.append(f"{slot['slot']} {phase} ({abbreviation})")
        resolved_slots.append(entry)

    return {
        "name": name,
        "settings": settings,
        "slots": resolved_slots,
        "instructions": [
            {"phase": phase, "instruction": instruction, "value": value}
            for (phase, instruction), value in instructions.items()
        ],
        "roles": card_list,
        "unresolved": unresolved,
        "snapshots": len(snapshots),
    }


def summarise(tactic: dict) -> str:
    lines = [tactic["name"], "  " + ", ".join(f"{k}: {v}" for k, v in tactic["settings"].items()), ""]
    lines.append(f"  {'Slot':<5} {'Position':<8} {'In possession':<28} Out of possession")
    for slot in tactic["slots"]:
        ip, oop = slot["inPossession"], slot["outOfPossession"]
        lines.append(
            f"  {slot['slot']:<5} {slot['position']:<8} "
            f"{(ip['role'] or '? ' + str(ip['abbreviation'])):<28} {oop['role'] or '? ' + str(oop['abbreviation'])}"
        )
    lines.append("")
    lines.append(f"  {len(tactic['instructions'])} team instructions, {len(tactic['roles'])} role cards, "
                 f"{tactic['snapshots']} snapshots merged")
    if tactic["unresolved"]:
        lines.append("  Roles with no card captured: " + ", ".join(tactic["unresolved"]))
    return "\n".join(lines)
