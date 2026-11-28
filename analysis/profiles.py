"""Draft a statistical profile for each slot in the tactic.

A profile says which match stats show a player doing that slot's job in this tactic, and how
much each one matters. Claude drafts them from the role cards and team instructions; the result
is written to data/profiles.json, which is meant to be read and edited by hand.
"""
from __future__ import annotations

import json

from . import llm
from .stats import BY_ID, STATS

SCHEMA = {
    "type": "object",
    "properties": {
        "profiles": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "slot": {"type": "string"},
                    "summary": {"type": "string"},
                    "weights": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "stat": {"type": "string", "enum": [stat["id"] for stat in STATS]},
                                "weight": {"type": "integer", "minimum": 1, "maximum": 10},
                            },
                            "required": ["stat", "weight"],
                        },
                    },
                    "rationale": {"type": "string"},
                },
                "required": ["slot", "summary", "weights", "rationale"],
            },
        }
    },
    "required": ["profiles"],
}


def build_prompt(tactic: dict) -> str:
    cards = {(card["phase"], card["name"]): card for card in tactic["roles"]}

    def describe(phase: str, role: dict) -> str:
        card = cards.get((phase, role["role"]))
        if card is None:
            return f"{role['role'] or role['abbreviation']} (no role card captured)"
        traits = f" Traits: {', '.join(card['traits'])}." if card["traits"] else ""
        return f"{card['name']}.{traits} {card['description']} Key attributes the game lists: {', '.join(card['keyAttributes'])}."

    lines = [
        f"Tactic: {tactic['name']}",
        "Settings: " + ", ".join(f"{k} = {v}" for k, v in tactic["settings"].items()),
        "",
        "Team instructions:",
    ]
    lines += [f"- [{i['phase']}] {i['instruction']}: {i['value']}" for i in tactic["instructions"]]
    lines += ["", "Slots. Each has one role with the ball and another without it:"]
    for slot in tactic["slots"]:
        lines += [
            f"- slot {slot['slot']} ({slot['position']})",
            f"    in possession: {describe('inPossession', slot['inPossession'])}",
            f"    out of possession: {describe('outOfPossession', slot['outOfPossession'])}",
        ]
    lines += ["", "Available stats (id: label, and which direction is good):"]
    lines += [f"- {s['id']}: {s['label']} ({s['better']} is better) [{s['group']}]" for s in STATS]
    lines += [
        "",
        "For every slot, write the statistical profile of the player this tactic needs there.",
        "- Choose 8 to 12 stats that best show a player doing that slot's job, covering both its roles.",
        "- Weight each from 1 to 10 by how much it matters for the slot in this tactic. Weights are importance only: "
        "never use a low weight to mean a stat should be low. Direction is already recorded per stat, so include a "
        "'low is better' stat with a high weight when avoiding it matters.",
        "- Let the team instructions shift the weights. A low block and direct counter-attacking play ask for different "
        "output than a high press and patient possession.",
        "- The key attributes are only a hint about what the role does. Players are judged on match output, not attributes.",
        "- Only goalkeepers should use the Goalkeeping stats.",
        "- summary: one sentence a manager would recognise. rationale: two or three sentences on why these stats and weights.",
        "Return one profile per slot, using the slot codes exactly as given.",
    ]
    return "\n".join(lines)


def draft(tactic: dict, model: str, only: list[str] | None = None, saved: dict | None = None) -> tuple[dict, float]:
    """Draft the profiles. With `only`, draft just those slots and keep the saved profile for the rest."""
    prompt = build_prompt(tactic)
    if only is not None:
        prompt = prompt.replace(
            "Return one profile per slot, using the slot codes exactly as given.",
            "Return a profile only for these slots, using the slot codes exactly as given: " + ", ".join(only) + ".")
    answer, cost = llm.ask(prompt, SCHEMA, model=model)
    drafted = {profile["slot"]: profile for profile in answer["profiles"]}
    kept = {slot["slot"]: slot for slot in (saved or {}).get("slots", [])}

    slots = []
    for slot in tactic["slots"]:
        if only is not None and slot["slot"] not in only:
            slots.append(kept[slot["slot"]])
            continue
        profile = drafted.get(slot["slot"])
        if profile is None:
            raise RuntimeError(f"no profile came back for slot {slot['slot']}")
        weights = {}
        for item in sorted(profile["weights"], key=lambda w: -w["weight"]):
            weights[item["stat"]] = item["weight"]
        slots.append({
            "slot": slot["slot"],
            "position": slot["position"],
            "inPossession": slot["inPossession"]["role"],
            "outOfPossession": slot["outOfPossession"]["role"],
            "summary": profile["summary"],
            "weights": weights,
            "rationale": profile["rationale"],
        })
    return {"tactic": tactic["name"], "basis": basis(tactic), "slots": slots}, cost


def basis(tactic: dict) -> dict:
    """The team-wide choices every profile was shaped by. If these change, every slot is redrafted."""
    return {
        "settings": dict(tactic["settings"]),
        "instructions": [[item["phase"], item["instruction"], item["value"]] for item in tactic["instructions"]],
    }


def listed(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def outdated(tactic: dict, profiles: dict | None) -> tuple[list[str], str]:
    """The slots whose profile no longer describes the tactic, and a sentence saying what changed.

    A changed style, mentality or team instruction outdates every slot. Otherwise only the slots
    that are new, moved or have a different role are outdated, and the rest keep their profile.
    """
    everything = [slot["slot"] for slot in tactic["slots"]]
    if profiles is None:
        return everything, "This is the first time your tactic has been read."
    if "basis" in profiles and profiles["basis"] != basis(tactic):
        was, now = profiles["basis"]["settings"], tactic["settings"]
        moved = [f"{key} is now {now[key]}" for key in now if was.get(key) != now[key]]
        what = listed(moved) if moved else "The team instructions changed"
        return everything, f"{what}, so every slot is looked at again."
    drafted = {slot["slot"]: slot for slot in profiles["slots"]}
    new = [code for code in everything if code not in drafted]
    stale = [code for code in stale_slots(tactic, profiles) if code not in new]
    if new:
        also = f" The roles for {listed(stale)} changed too." if stale else ""
        return new + stale, f"The formation changed: {listed(new)} {'is' if len(new) == 1 else 'are'} new.{also}"
    if stale:
        return stale, f"The {'role' if len(stale) == 1 else 'roles'} for {listed(stale)} changed."
    return [], ""


def summarise(profiles: dict) -> str:
    lines = [profiles["tactic"], ""]
    for slot in profiles["slots"]:
        lines.append(f"{slot['slot']} ({slot['position']}): {slot['inPossession']} / {slot['outOfPossession']}")
        lines.append(f"  {slot['summary']}")
        for stat_id, weight in slot["weights"].items():
            stat = BY_ID[stat_id]
            direction = "" if stat["better"] == "high" else "  (lower is better)"
            lines.append(f"    {weight:>2}  {stat['label']}{direction}")
        lines.append("")
    return "\n".join(lines)


def stale_slots(tactic: dict, profiles: dict) -> list[str]:
    """Slots whose roles in the tactic no longer match the roles their profile was drafted for."""
    drafted = {slot["slot"]: slot for slot in profiles["slots"]}
    stale = []
    for slot in tactic["slots"]:
        profile = drafted.get(slot["slot"])
        if profile is None:
            stale.append(slot["slot"])
            continue
        if profile.get("position") != slot["position"]:
            stale.append(slot["slot"])
            continue
        for phase in ("inPossession", "outOfPossession"):
            role = slot[phase]["role"]
            if role is not None and role != profile[phase]:
                stale.append(slot["slot"])
                break
    return stale


def slot_key(slot: dict) -> tuple:
    return (slot["slot"], slot["position"], slot["inPossession"], slot["outOfPossession"])


def signature(profiles: dict) -> str:
    """Identifies a setup: the team-wide choices plus every slot's position and two roles."""
    return json.dumps([profiles["basis"], [slot_key(slot) for slot in profiles["slots"]]], sort_keys=True)


def remember(library: list[dict], profiles: dict, when: str) -> bool:
    """Keep a setup's profiles for the day the tactic comes back to it. True if the library changed."""
    mark = signature(profiles)
    for kept in library:
        if signature(kept) == mark:
            if kept["slots"] == profiles["slots"]:
                return False
            kept["slots"] = profiles["slots"]  # the same setup, drafted or edited again: the newest wins
            return True
    library.append({**profiles, "savedAt": when})
    return True


def recall(library: list[dict], tactic: dict, current: dict | None) -> dict:
    """Profiles already written for this tactic's slots, by slot code: no draft is needed for these.

    A profile fits when it was drafted under the same team-wide choices for the same position and
    roles, whether it sits in the current file or in a setup saved earlier.
    """
    now = basis(tactic)
    on_hand = {}
    for kept in library + ([current] if current else []):
        if kept.get("basis") == now:
            on_hand.update({slot_key(slot): slot for slot in kept["slots"]})
    found = {}
    for slot in tactic["slots"]:
        roles = (slot["inPossession"]["role"], slot["outOfPossession"]["role"])
        fit = on_hand.get((slot["slot"], slot["position"], *roles))
        if fit is not None and None not in roles:
            found[slot["slot"]] = fit
    return found
