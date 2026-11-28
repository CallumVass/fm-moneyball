"""The recruitment focuses the squad needs, written where the mod can read them.

The game's "new recruitment focus" form takes a position, a role with and without the ball,
stats to look for and a ceiling on value. This turns each weak slot into those choices. The mod
creates the focuses in the game when F9 is pressed; nothing here touches the game.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# The app's stats as the form names them: the menu group to open, then the entry to pick. The form
# can only ask for a high value, so stats where low is better have no entry, and neither do the
# stats the form does not offer (progressive passes, sprints and most goalkeeping figures).
FORM_STATS = {
    "stats-goals-per90": ("Attacking", "Goals/90 Minutes"),
    "non-penalty-expected-goals-per90": ("Attacking", "Expected Goals/90 Minutes"),
    "chalkboard-stats-shots-per90": ("Attacking", "Shots/90 Minutes"),
    "chalkboard-stats-shots-on-target-ratio": ("Attacking", "Shots On Target (%)"),
    "chalkboard-stats-assists-per90": ("Attacking", "Assists/90 Minutes"),
    "expected-assists-per90": ("Attacking", "Open Play Expected Assists"),
    "chalkboard-stats-key-passes-per90": ("Attacking", "Key Passes/90 Minutes"),
    "chalkboard-stats-open-play-key-passes-per90": ("Attacking", "Open Play Key Passes"),
    "chalkboard-stats-chances-created-per90": ("Attacking", "Chances Created"),
    "chalkboard-stats-open-play-crosses-completion-ratio": ("Attacking", "Cross Completion %"),
    "chalkboard-stats-pass-completion-ratio": ("Attacking", "Pass Completion (%)"),
    "chalkboard-stats-dribbles-made-per90": ("Movement", "Dribbles/90 Minutes"),
    "chalkboard-stats-distance-covered-per90": ("Movement", "Distance Covered / 90 Minutes"),
    "chalkboard-stats-pressures-attempted-per90": ("Defending", "Pressures Attempted"),
    "chalkboard-stats-pressures-completed-per90": ("Defending", "Pressures completed"),
    "chalkboard-stats-possession-won-per90": ("Defending", "Possession Won"),
    "chalkboard-stats-tackles-completed-per90": ("Defending", "Tackles/90 Minutes"),
    "chalkboard-stats-tackle-completion-ratio": ("Defending", "Tackles Won Ratio (%)"),
    "chalkboard-stats-key-tackles-per90": ("Defending", "Key Tackles"),
    "chalkboard-stats-interceptions-per90": ("Defending", "Interceptions/90 Minutes"),
    "chalkboard-stats-blocks-per90": ("Defending", "Blocks/90 Minutes"),
    "chalkboard-stats-shots-blocked-defending-per90": ("Defending", "Shots Blocked"),
    "chalkboard-stats-clearances-per90": ("Defending", "Clearances/90 Minutes"),
    "chalkboard-stats-key-headers-per90": ("Defending", "Key Headers"),
    "chalkboard-stats-headers-won-per90": ("General", "Headers Won"),
    "chalkboard-stats-headers-won-ratio": ("General", "Headers Won Ratio (%)"),
    "stats-clean-sheets-per90": ("Goalkeeping", "Clean Sheets"),
}
MOST = 3        # focuses at a time: scouts are few, and three weak slots is already a rebuild
STATS_EACH = 3  # the slot's heaviest stats that the form offers


def plan(data: dict, needs: dict[str, dict] | None = None) -> list[dict]:
    """One focus per weak or empty slot, the biggest gap first. `needs` are the player statistics
    that answer a team concern: where a slot's profile has one, it is asked for first."""
    needs = needs or {}
    if data.get("empty"):
        return []
    slots = {slot["slot"]: slot for slot in data["slots"]}
    order = [gap["slot"] for gap in data["gaps"]]
    wanted = [code for code in order if slots[code]["state"] in ("weak", "empty", "uncovered", "none")][:MOST]
    budget = (data.get("club") or {}).get("transferBudget")
    focuses = []
    for code in wanted:
        slot = slots[code]
        ranked = [w for w in sorted(slot["weights"], key=lambda w: (w["id"] not in needs, -w["weight"])) if w["id"] in FORM_STATS][:STATS_EACH]
        stats = [FORM_STATS[w["id"]] for w in ranked]
        team_needs = [{"Stat": FORM_STATS[w["id"]][1], "Concern": needs[w["id"]]["concern"]} for w in ranked if w["id"] in needs]
        focuses.append({
            "Slot": code,
            # The name the game gives a focus by itself, position then role: "AM (R)-IW". The mod looks
            # for it in the game's list of focuses, so the same focus is never created twice.
            "Name": f"{slot['position']}-{slot['inPossession'].get('abbreviation') or ''}",
            "InPossession": slot["inPossession"].get("role"),
            "OutOfPossession": slot["outOfPossession"].get("role"),
            "OutOfPossessionSlot": slot.get("slotWithoutBall"),
            "Stats": [{"Group": group, "Stat": stat} for group, stat in stats[:STATS_EACH]],
            "MaxValue": int(budget) if budget else None,
            "TeamNeeds": team_needs,   # for the page; the mod ignores it
        })
    return focuses


def write(exports: Path, data: dict) -> None:
    """Save the plan beside the mod's own files. Skipped where there is no mod folder, as in tests."""
    folder = exports.parent / "fm-moneyball"
    if not folder.is_dir():
        return
    content = json.dumps({"Made": data.get("lastExport", ""), "Focuses": data.get("focuses", [])}, indent=2, ensure_ascii=False)
    file = folder / "focuses.json"
    if file.exists() and file.read_text(encoding="utf-8") == content:
        return
    partial = folder / "focuses.json.part"
    partial.write_text(content, encoding="utf-8")
    os.replace(partial, file)
