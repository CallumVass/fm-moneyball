"""Build the one data set the report page draws from.

The page only draws; every number in it is worked out here, so the scoring lives in one place.
"""
from __future__ import annotations

from collections import Counter

from .finances import money
from .scoring import attribute_label, role_attributes
from .stats import BY_ID

TARGETS_SHOWN = 150
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MARK_ORDER = {"yes": 0, "stretch": 1, "no": 2}


def afford(cost: tuple[float, float] | None, limit: float | None) -> str | None:
    """"yes" when the whole range fits the limit, "stretch" when only its low end does, "no" when none of it does."""
    if cost is None or limit is None:
        return None
    return "yes" if cost[1] <= limit else "stretch" if cost[0] <= limit else "no"


def worse(*marks: str | None) -> str | None:
    """One budget mark from several: a signing has to fit every limit, so the worst known mark counts."""
    known = [mark for mark in marks if mark]
    return max(known, key=MARK_ORDER.__getitem__) if known else None


def fit_state(score: float | None) -> str:
    """How a fit is drawn: strong 65 and over, fine 50 to 64, weak under 50, none when nobody is scored."""
    if score is None:
        return "none"
    return "strong" if score >= 65 else "fine" if score >= 50 else "weak"


def best_eleven(options: dict[str, list[tuple[str, float]]]) -> dict[str, tuple[str, float]]:
    """The eleven with the highest total fit, each player used once.

    `options` maps each slot to the (player id, fit) pairs that can fill it. A slot with no
    option is left out of the answer. Works through the players one at a time, keeping the best
    total for every set of filled slots (2^11 sets at most), so it stays fast for any squad size.
    """
    codes = list(options)
    bit = {code: 1 << index for index, code in enumerate(codes)}
    choices: dict[str, list[tuple[str, float]]] = {}
    for code, entries in options.items():
        for player_id, score in entries:
            choices.setdefault(player_id, []).append((code, score))

    best: dict[int, tuple[float, tuple]] = {0: (0.0, ())}
    for player_id, slots in choices.items():
        after = dict(best)
        for filled, (total, picks) in best.items():
            for code, score in slots:
                if filled & bit[code]:
                    continue
                key, value = filled | bit[code], total + score
                if key not in after or value > after[key][0] + 1e-9:
                    after[key] = (value, picks + ((code, player_id, score),))
        best = after
    _, picks = max(best.values(), key=lambda entry: entry[0])
    return {code: (player_id, score) for code, player_id, score in picks}


def gaps(slots: list[dict], eleven: dict[str, tuple[str, float]], marks: dict[str, str | None]) -> list[dict]:
    """Slots where a target in range beats your best-eleven player, biggest gain first.

    A slot nobody in the squad fills always counts, and comes before the rest. `slots` carry
    `ranked` entries (id, score, source) highest first; `marks` is each target's budget mark.
    """
    rows = []
    for slot in slots:
        mine = eleven.get(slot["slot"])
        target = next((entry for entry in slot["ranked"]
                       if entry["source"] == "target" and marks.get(entry["id"]) != "no"
                       and (mine is None or entry["score"] > mine[1])), None)
        if target is None and mine is not None:
            continue
        rows.append({
            "slot": slot["slot"],
            "mine": None if mine is None else {"id": mine[0], "score": mine[1]},
            "target": None if target is None else {"id": target["id"], "score": target["score"]},
            "gain": None if mine is None or target is None else round(target["score"] - mine[1], 1),
        })
    rows.sort(key=lambda row: (row["mine"] is not None, -(row["gain"] or 0)))
    return rows


def contract_date(text: str | None) -> tuple[int, int, int] | None:
    """"30/5/2027" as (2027, 5, 30); None when there is no contract."""
    parts = (text or "").split("/")
    if len(parts) != 3 or not all(part.strip().isdigit() for part in parts):
        return None
    day, month, year = (int(part) for part in parts)
    return year, month, day


def date_text(text: str | None) -> str:
    when = contract_date(text)
    return "No contract" if when is None else f"{when[2]} {MONTHS[when[1] - 1]} {when[0]}"


def contracts(eleven: dict[str, tuple[str, float]], squad: list[dict]) -> dict:
    """Best-eleven players, soonest contract end first, then highest fit; and how many share the soonest date."""
    by_id = {player["id"]: player for player in squad}
    rows = [{"id": player_id, "slot": code, "fit": score, "expires": by_id[player_id]["expires"]}
            for code, (player_id, score) in eleven.items()]
    rows.sort(key=lambda row: (contract_date(row["expires"]) is None, contract_date(row["expires"]) or (0, 0, 0), -row["fit"]))
    dates = [contract_date(player["expires"]) for player in squad]
    soonest = min((when for when in dates if when), default=None)
    note = ""
    if soonest:
        count = dates.count(soonest)
        when = f"{soonest[2]} {MONTHS[soonest[1] - 1]} {soonest[0]}"
        note = f"{count} of {len(squad)} {'ends' if count == 1 else 'end'} on {when}"
    return {"note": note, "rows": rows}


def stale_note(stale: list[str]) -> str:
    """The warning shown when the tactic's roles moved on from the ones the profiles were drafted for."""
    if not stale:
        return ""
    names = stale[0] if len(stale) == 1 else ", ".join(stale[:-1]) + " and " + stale[-1]
    if len(stale) == 1:
        return f"Scores for {names} still describe the old role, until its profile is redrafted."
    return f"Scores for {names} still describe the old roles, until their profiles are redrafted."


def share_below(value: float, pool: list[float]) -> float:
    return sum(1 for other in pool if other < value) / max(len(pool) - 1, 1)


def sell_cases(squad: list[dict], min_minutes: int) -> list[dict]:
    """Rank squad players by the case for selling: worth a lot, and either a poor fit or playing badly.

    The case is how poor the fit or form is (whichever is worse), scaled up for the players
    who would raise the most money.
    """
    values = [p["valueHigh"] for p in squad if p["valueHigh"] is not None]
    wages = [p["wageHigh"] for p in squad if p["wageHigh"] is not None]
    cases = []
    for player in squad:
        reasons = []
        misfit = form = None
        if not player["eligible"]:
            misfit = 1.0
            reasons.append(f"No slot in this tactic uses his position ({player['position']})")
        elif player["bestScore"] is not None:
            misfit = 1 - player["bestScore"] / 100
            slot = player["bestSlot"]
            if player["bestScore"] < 45:
                reasons.append(f"Fits his best slot ({slot}) at only {round(player['bestScore'])}")
            better = sum(1 for other in squad
                         if other["id"] != player["id"] and other["fits"].get(slot, {}).get("score", -1) > player["bestScore"])
            if better >= 2:
                reasons.append(f"{better} squad players fit {slot} better")
        if player["rating"] is not None and player["minutes"] >= min_minutes:
            form = min(max((6.9 - player["rating"]) / 0.9, 0.0), 1.0)
            if player["rating"] < 6.5:
                reasons.append(f"Average rating {player['rating']:.2f}")

        known = [x for x in (misfit, form) if x is not None]
        if not known:
            cases.append({"id": player["id"], "case": None, "reasons": [f"Fewer than {min_minutes} minutes, too little to judge"]})
            continue
        worth = share_below(player["valueHigh"], values) if player["valueHigh"] is not None else 0.5
        if player["valueHigh"] is not None and worth >= 0.67:
            reasons.append("One of your more valuable players")
        if player["wageHigh"] is not None and share_below(player["wageHigh"], wages) >= 0.67:
            reasons.append("One of your higher earners")
        cases.append({"id": player["id"], "case": round(100 * max(known) * (0.4 + 0.6 * worth)), "reasons": reasons})
    cases.sort(key=lambda c: (c["case"] is None, -(c["case"] or 0)))
    return cases


def build(tactic: dict, profiles: dict, scores: dict, players: list[dict], club: dict) -> dict:
    profile_by_slot = {slot["slot"]: slot for slot in profiles["slots"]}

    cards = {(card["phase"], card["name"]): card for card in tactic.get("roles", [])}

    def role(tactic_slot: dict, phase: str) -> dict:
        card = cards.get((phase, tactic_slot[phase]["role"]), {})
        return {**tactic_slot[phase], "traits": card.get("traits", []), "description": card.get("description", "")}

    slots = []
    fits: dict[str, dict[str, dict]] = {}      # player id -> slot -> scored entry
    eligible: dict[str, list[str]] = {}        # player id -> slots they can play
    for tactic_slot, result in zip(tactic["slots"], scores["slots"]):
        code = tactic_slot["slot"]
        profile = profile_by_slot[code]
        for entry in result["ranked"]:
            fits.setdefault(entry["id"], {})[code] = entry
        for player_id in result["eligible"]:
            eligible.setdefault(player_id, []).append(code)
        drafted = {phase: profile.get(phase) for phase in ("inPossession", "outOfPossession")}
        changed = [drafted[phase] for phase in drafted
                   if tactic_slot[phase]["role"] is not None and drafted[phase] and tactic_slot[phase]["role"] != drafted[phase]]
        slots.append({
            "slot": code,
            "position": tactic_slot["position"],
            "slotWithoutBall": tactic_slot.get("slotWithoutBall"),
            "positionWithoutBall": tactic_slot.get("positionWithoutBall"),
            "inPossession": role(tactic_slot, "inPossession"),
            "outOfPossession": role(tactic_slot, "outOfPossession"),
            "summary": profile["summary"],
            "rationale": profile["rationale"],
            "scoredAs": " / ".join(changed) if changed else None,
            "weights": [
                {"id": stat_id, "label": BY_ID[stat_id]["label"], "weight": weight, "low": BY_ID[stat_id]["better"] == "low"}
                for stat_id, weight in profile["weights"].items()
            ],
            "attributes": [{"label": attribute_label(key), "weight": weight} for key, weight in
                           sorted(role_attributes(tactic).get(code, {}).items(), key=lambda item: -item[1])],
            "pool": result["pool"],
            "scored": len(result["ranked"]),
            "eligible": result["eligible"],
            # The strongest forty, and every squad player however far down he comes.
            "ranked": [{"id": e["id"], "score": e["score"], "source": e["source"]}
                       for place, e in enumerate(result["ranked"]) if place < 40 or e["source"] == "squad"],
        })

    # Your best eleven: each squad player once, the highest total fit. "Your best" in a slot means him.
    # An injured player is not in it: the game's squad list says who is out.
    injured = {p["id"] for p in players if p["source"] == "squad" and (p.get("about") or {}).get("injury")}
    eleven = best_eleven({
        slot["slot"]: [(e["id"], e["score"]) for e in slot["ranked"] if e["source"] == "squad" and e["id"] not in injured]
        for slot in slots
    })
    in_eleven = {player_id: code for code, (player_id, _) in eleven.items()}

    def describe(player: dict) -> dict:
        player_fits = fits.get(player["id"], {})
        best = max(player_fits.items(), key=lambda item: item[1]["score"], default=None)
        value, wage = money(player["value"]), money(player["wage"])
        is_target = player["source"] == "target"
        fee_mark = afford(value, club["transferBudget"]) if is_target else None
        wage_mark = afford(wage, club["maxWage"]) if is_target else None

        def gain(code: str, score: float) -> float | None:
            mine = eleven.get(code)
            return None if not is_target or mine is None else round(score - mine[1], 1)

        return {
            "valueLow": value[0] if value else None,
            "valueHigh": value[1] if value else None,
            "wageLow": wage[0] if wage else None,
            "wageHigh": wage[1] if wage else None,
            "valueText": value_text(player["value"]),
            "wageText": wage_text(player["wage"]),
            "endsText": date_text(player["expires"]),
            "rating": player["rating"],
            "affordFee": fee_mark,
            "affordWage": wage_mark,
            "afford": worse(fee_mark, wage_mark),
            "id": player["id"], "name": player["name"], "source": player["source"],
            "position": player["position"], "age": player["age"], "club": player["club"] or "",
            "minutes": player["minutes"], "value": player["value"], "wage": player["wage"], "expires": player["expires"],
            "eligible": eligible.get(player["id"], []),
            "injury": (player.get("about") or {}).get("injury"),
            "elevenSlot": in_eleven.get(player["id"]),
            "bestSlot": best[0] if best else None,
            "bestScore": best[1]["score"] if best else None,
            "bestGain": gain(best[0], best[1]["score"]) if best else None,
            "fits": {
                code: {
                    "score": entry["score"],
                    "low": entry.get("low", entry["score"]), "high": entry.get("high", entry["score"]),
                    "basis": entry.get("basis", "matches"), "can": entry.get("can"), "does": entry.get("does"),
                    "attributes": [
                        {"label": attribute_label(key), "low": detail["low"], "high": detail["high"], "percentile": detail["percentile"]}
                        for key, detail in entry.get("attributes", {}).items()
                    ],
                    "gain": gain(code, entry["score"]),
                    "stats": [
                        {"label": BY_ID[stat_id]["label"], "value": detail["value"], "percentile": detail["percentile"],
                         "weight": profile_by_slot[code]["weights"][stat_id], "low": BY_ID[stat_id]["better"] == "low"}
                        for stat_id, detail in entry["stats"].items()
                    ],
                }
                for code, entry in player_fits.items()
            },
        }

    squad = [describe(p) for p in players if p["source"] == "squad"]
    squad.sort(key=lambda p: (p["bestScore"] is None, -(p["bestScore"] or 0), p["name"]))

    # Targets are only worth listing once they have a score; keep the strongest.
    targets = [describe(p) for p in players if p["source"] == "target" and p["id"] in fits]
    targets.sort(key=lambda p: -(p["bestScore"] or 0))
    kept = {p["id"] for p in targets[:TARGETS_SHOWN]}
    for slot in slots:  # anyone ranked for a slot must be present so the page can show their name
        kept.update(entry["id"] for entry in slot["ranked"])
    targets = [p for p in targets if p["id"] in kept]
    marks = {p["id"]: p["afford"] for p in targets}

    for slot in slots:
        mine = eleven.get(slot["slot"])
        slot["best"] = None if mine is None else {"id": mine[0], "score": mine[1]}
        slot["state"] = fit_state(mine[1] if mine else None)
        for entry in slot["ranked"]:
            entry["gain"] = None if mine is None or entry["source"] == "squad" else round(entry["score"] - mine[1], 1)
        # Who would step in if your best there left: the next scored squad players outside the eleven.
        slot["cover"] = [e["id"] for e in slot["ranked"] if e["source"] == "squad" and e["id"] not in in_eleven]
        scored = {e["id"] for e in slot["ranked"]}
        slot["unscored"] = [p["id"] for p in squad if slot["slot"] in p["eligible"] and p["id"] not in scored]

    names = Counter(p["club"] for p in squad if p["club"] and p["club"] != "-")
    return {
        "tactic": {"name": tactic["name"], "settings": tactic["settings"], "instructions": tactic["instructions"]},
        "clubName": names.most_common(1)[0][0] if names else "",
        "minMinutes": scores["minMinutes"],
        "squadCount": scores["squad"],
        "targetCount": scores["targets"],
        "slots": slots,
        "squad": squad,
        "targets": targets,
        "gaps": gaps(slots, eleven, marks),
        "contracts": contracts(eleven, squad),
        "sell": sell_cases(squad, scores["minMinutes"]),
        "club": club,
    }


def value_text(text: str | None) -> str:
    """A value range as the page words it: "£1K to £28K", or "Unknown"."""
    return text.replace(" - ", " to ") if text and text != "N/A" else "Unknown"


def wage_text(text: str | None) -> str:
    """A wage as the page words it: "£400 a week", or "No wage"."""
    return text.replace(" - ", " to ").replace(" p/w", " a week") if text and text != "N/A" else "No wage"
