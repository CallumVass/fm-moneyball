"""The team's own numbers, read from the game's Data Hub (collected with F6).

The squad screens say how each player fits his slot. This says how the team is doing against its
league: figures with the league average beside them, and how goals are scored and conceded.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

# The game's short labels, spelt out.
NAMES = {
    "Pas %": "Pass completion", "Tck %": "Tackles won", "Gl/Gm": "Goals a game",
    "Np-xG/90": "Non-penalty xG a game", "Conc/Gm": "Goals conceded a game", "xGA/Gm": "xG against a game",
    "Sh/Gm": "Shots a game", "Shot %": "Shots on target", "Fld/Gm": "Fouls won a game",
    "Drb/Gm": "Dribbles a game", "Cr %": "Cross completion",
    "F 3rd Pas Ag/Gm": "Opposition passes in your final third a game", "Fls/Gm": "Fouls made a game",
    "Cln Sh": "Clean sheets", "OpPPDA": "Opposition passes per defensive action (OpPPDA)",
    "Psn W/Gm": "Possession won a game",
    "Headers Won Ratio (%)": "Headers won", "Opposition Conversion Rate (%)": "Opposition conversion rate",
    "Conversion Rate (%)": "Conversion rate", "Average Defensive Line Height per game (Yards)": "Defensive line height (yards)",
}
CARDS = (("TeamAttacking", "Attack"), ("TeamDefending", "Defence"))


def latest(export_dir: Path) -> dict[str, dict]:
    """The newest capture of each part. The figures come with every F10; the charts only with F6."""
    captures = {}
    for path in sorted(export_dir.glob("*-DataHub-*.json")):
        label = path.name.split("-DataHub-", 1)[1].removesuffix(".json")
        captures[label] = path
    out = {}
    for path in captures.values():
        capture = json.loads(path.read_text(encoding="utf-8-sig"))
        out[capture["label"]] = capture
    return out


def made(path: Path) -> datetime:
    return datetime.strptime(path.name[:15], "%Y%m%d-%H%M%S")


def number(text: str) -> float | None:
    try:
        return float(text.replace(",", "").replace("%", ""))
    except ValueError:
        return None


def card(capture: dict) -> dict:
    """An opened card: each figure, the league's average for it, and the analyst's line."""
    items = capture["items"]
    stats, team = [], None
    for index, item in enumerate(items):
        if item["name"] == "subject_Value":
            team = number(item["text"])
        elif item["name"] == "Label" and team is not None and items[index - 1]["name"] == "comparison_Value":
            stats.append({"label": item["text"], "name": NAMES.get(item["text"], item["text"]),
                          "team": team, "league": number(items[index - 1]["text"])})
            team = None
    texts = [item["text"] for item in items]
    note = texts[texts.index("Summary") + 1] if "Summary" in texts and texts.index("Summary") + 1 < len(texts) else ""
    league = next((item["text"].removesuffix(" Average") for item in items if item["name"] == "average_text"), "")
    return {"stats": stats, "note": note, "league": league}


def key_findings(capture: dict) -> dict:
    """The front page: the overall verdict, the rating on each card, and the players it singles out."""
    items = capture["items"]
    summary = next((item["text"] for item in items if item["name"] == "PerformanceSummary"), "")
    place = next((item["text"].strip("()") for item in items if re.fullmatch(r"\(\d+\w\w\)", item.get("text", ""))), "")
    tiles, current = [], None
    for item in items:
        text = item.get("text", "")
        if item["name"] == "title-text":
            current = {"title": text, "rating": "", "text": ""}
            tiles.append(current)
        elif current is not None and item["name"] == "Label" and text.startswith("Performing"):
            current["rating"] = text
        elif current is not None and item["name"] == "text" and current["rating"] and not current["text"]:
            current["text"] = text
    ratings = {tile["title"].title().replace(" ", ""): tile["rating"] for tile in tiles}
    callouts = [tile for tile in tiles if " - " in tile["title"]]
    return {"summary": summary, "place": place, "ratings": ratings, "callouts": callouts}


def sections(items: list[dict], start_names: tuple[str, ...] = ("text", "HeaderText")) -> dict[str, list[dict]]:
    """Split a Goal Analysis tab into its Scoring and Conceding halves."""
    halves: dict[str, list[dict]] = {}
    current = None
    for item in items:
        if item["name"] in start_names and item.get("text") in ("Scoring", "Conceding"):
            current = halves.setdefault(item["text"], [])
        elif current is not None:
            current.append(item)
    return halves


def pairs_after(items: list[dict], heading: str, stop: tuple[str, ...]) -> dict[str, int]:
    """Label-then-count pairs under a heading, such as goal types."""
    texts = [item.get("text", "") for item in items]
    if heading not in texts:
        return {}
    found, index = {}, texts.index(heading) + 1
    while index + 1 < len(texts) and texts[index] not in stop:
        count = number(texts[index + 1])
        if count is None:
            break
        found[texts[index]] = int(count)
        index += 2
    return found


def goals(captures: dict[str, dict]) -> dict:
    """How goals are scored and conceded: by type, time, position and the pass before them."""
    out = {"scored": {}, "conceded": {}}
    names = {"Scoring": "scored", "Conceding": "conceded"}
    if "Goals" in captures:
        for half, items in sections(captures["Goals"]["items"]).items():
            times, texts = {}, items
            for index, item in enumerate(texts):
                if item["name"] == "RangeText" and index > 0:
                    count = number(texts[index - 1].get("text", ""))
                    if count is not None:
                        times[item["text"]] = int(count)
            out[names[half]].update({"types": pairs_after(items, "Goal Types", ("Goal Times",)), "times": times})
    if "Assists" in captures:
        for half, items in sections(captures["Assists"]["items"]).items():
            texts = [item.get("text", "") for item in items]
            notes = texts[texts.index("Summary") + 1:] if "Summary" in texts else []
            out[names[half]].update({"assists": pairs_after(items, "Assist Types", ("Summary",)),
                                     "notes": [note for note in notes if len(note) > 20]})
    if "Positions" in captures:
        for half, items in sections(captures["Positions"]["items"]).items():
            positions = {}
            for index, item in enumerate(items):
                if item["name"] == "LabelText" and index + 1 < len(items):
                    count = number(items[index + 1].get("text", ""))
                    if count:
                        positions[item["text"]] = int(count)
            out[names[half]]["positions"] = positions
    for half in out.values():
        half["total"] = sum((half.get("types") or {}).values())
    return out


def club_of(image: str) -> str:
    """The club a badge belongs to. The game names each badge image after its club, at any size."""
    match = re.match(r"\w+:UI: (.+?) \d+x\d+", image or "")
    return match.group(1) if match else ""


def line(ticks: list[tuple[float, float]]):
    """The straight line through an axis's numbered marks: a place on screen to a value."""
    if len(ticks) < 2:
        return None
    (p0, v0), (p1, v1) = min(ticks), max(ticks)
    if p0 == p1:
        return None
    return lambda place: v0 + (place - p0) * (v1 - v0) / (p1 - p0)


def chart(capture: dict, own: str) -> list[dict]:
    """A scatter chart, read as numbers: both of its statistics for every club, found from where
    each badge sits against the numbers along the axes. Returns the two statistics for our club."""
    items = capture["items"]
    names = {item["name"]: item.get("text", "") for item in items if item["name"] in ("XAxisText", "YAxisText")}
    marks = [item for item in items if item["name"] == "" and number(item.get("text", "x")) is not None]
    badges = [item for item in items if item.get("image")]
    if len(names) < 2 or len(marks) < 4 or not badges:
        return []
    # The marks along the bottom share a height; the rest run up the side.
    heights: dict[int, list[dict]] = {}
    for mark in marks:
        heights.setdefault(round(mark["y"]), []).append(mark)
    along = max(heights.values(), key=len)
    up = [mark for mark in marks if mark not in along]
    x_line = line([(m["x"] + m["w"] / 2, number(m["text"])) for m in along])
    y_line = line([(m["y"] + m["h"] / 2, number(m["text"])) for m in up])
    if not x_line or not y_line:
        return []
    clubs = {club_of(b["image"]): (x_line(b["x"] + b["w"] / 2), y_line(b["y"] + b["h"] / 2)) for b in badges}
    if own not in clubs:
        return []
    texts = [item.get("text", "") for item in items]
    note = texts[texts.index("Summary") + 1] if "Summary" in texts and texts.index("Summary") + 1 < len(texts) else ""
    title = capture["label"].split("-", 2)[-1].capitalize()
    stats = []
    for axis, which in (("XAxisText", 0), ("YAxisText", 1)):
        values = sorted((point[which] for point in clubs.values()), reverse=True)
        mine = clubs[own][which]
        places = 0 if abs(max(values)) >= 1000 else 1 if abs(max(values)) >= 10 else 2
        stats.append({
            "label": names[axis], "name": NAMES.get(names[axis], names[axis]), "team": round(mine, places),
            "league": round(sum(values) / len(values), places),
            "rank": values.index(mine) + 1, "of": len(values), "chart": title, "chartNote": note,
        })
    return stats


# Chart statistics that the Key Findings cards already give under a shorter label.
SAME = {
    "Goals per Game": "Gl/Gm", "Conceded per Game": "Conc/Gm", "Tackles Won Ratio (%)": "Tck %",
    "Shots per Game": "Sh/Gm", "Shots On Target Ratio (%)": "Shot %", "Pass Completion Ratio (%)": "Pas %",
    "Fouls Against per Game": "Fld/Gm", "Dribbles Per Game": "Drb/Gm", "Cross Completion (%)": "Cr %",
    "Possession Won per Game": "Psn W/Gm", "Opposition Passes Per Defensive Action": "OpPPDA",
    "Final Third Passes Against per game": "F 3rd Pas Ag/Gm",
}


def charts(captures: dict[str, dict], own: str, cards: list[dict]) -> list[dict]:
    """The scatter charts by the game's own headings, each statistic once. A statistic a card
    already shows stays on the card, and gains its league rank from the chart."""
    on_cards = {stat["label"]: stat for card_group in cards for stat in card_group["stats"]}
    groups: dict[str, dict] = {}
    seen: set[str] = set()
    for label, capture in captures.items():
        if not label.startswith("Chart-") or capture.get("panel") != "ScatterGraphCard":
            continue
        heading = label.split("-", 2)[1]
        for stat in chart(capture, own):
            if stat["label"] in seen:
                continue
            seen.add(stat["label"])
            if SAME.get(stat["label"]) in on_cards:
                for card_group in cards:
                    for shown in card_group["stats"]:
                        if shown["label"] == SAME[stat["label"]]:
                            shown.update({"rank": stat["rank"], "of": stat["of"]})
                continue
            groups.setdefault(heading, {"key": "chart-" + heading, "title": heading, "rating": "", "note": "", "stats": []})["stats"].append(stat)
    return list(groups.values())


def build(export_dir: Path) -> dict | None:
    """Everything read from the Data Hub, or None when F6 has never been pressed."""
    captures = latest(export_dir) if export_dir.is_dir() else {}
    if "KeyFindings" not in captures:
        return None
    front = key_findings(captures["KeyFindings"])
    groups, league = [], ""
    for label, title in CARDS:
        if label not in captures:
            continue
        opened = card(captures[label])
        league = league or opened["league"]
        groups.append({"key": label, "title": title, "rating": front["ratings"].get(label, ""),
                       "note": opened["note"], "stats": opened["stats"]})
    own = next((club_of(item["image"]) for item in captures["KeyFindings"]["items"] if item.get("image")), "")
    groups += charts(captures, own, groups)
    collected = made(sorted(export_dir.glob("*-DataHub-KeyFindings.json"))[-1])
    return {
        "summary": front["summary"], "place": front["place"], "league": league,
        "groups": groups, "callouts": front["callouts"], "goals": goals(captures),
        "collected": f"{collected.day} {collected:%b}, {collected:%H:%M}",
        "hasCharts": len(groups) > len(CARDS),
    }
