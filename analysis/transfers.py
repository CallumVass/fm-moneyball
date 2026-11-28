"""The club's completed transfers, read from the game's Transfer History report.

Each F10 exports the season on show. Exports are kept, so the same deal turns up many times:
the newest export of a deal wins, because his appearances and rating move on after he signs.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .finances import money

SCREEN = "RecruitmentTransferHistoryReport"
DIRECTION = {"selling-team": "in", "buying-team": "out"}   # the column that names the other club
SEASON = re.compile(r"^Season (\d{4}/\d{2})$")
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def day(text: str) -> tuple[int, int, int] | None:
    parts = text.split("/")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    return int(parts[2]), int(parts[1]), int(parts[0])


def season_shown(table_file: Path) -> str | None:
    """The season the report was showing, from the screen text exported in the same run."""
    batch = "-".join(table_file.name.split("-")[:2])
    for text_file in table_file.parent.glob(f"{batch}-*-Text.json"):
        for text in json.loads(text_file.read_text(encoding="utf-8-sig")).get("texts", []):
            match = SEASON.match(text)
            if match:
                return match.group(1)
    return None


def season_of(when: tuple[int, int, int]) -> str:
    """Only when the game's own label is missing: a season runs July to June."""
    start = when[0] if when[1] >= 7 else when[0] - 1
    return f"{start}/{(start + 1) % 100:02d}"


def fee(text: str) -> tuple[float | None, str]:
    """The fee as a number and as words. The game leaves it blank when the deal has further clauses."""
    amount = money(text)
    if amount is None:
        return None, "Undisclosed"
    return amount[1], "Free" if amount[1] == 0 else text.strip()


def deals(export_dir: Path) -> list[dict]:
    """Every deal the exports hold, each once."""
    found: dict[tuple, dict] = {}
    for path in sorted(export_dir.glob(f"*-{SCREEN}*.json")):   # oldest first, so the newest overwrites
        table = json.loads(path.read_text(encoding="utf-8-sig"))
        ids = [column["Id"] for column in table.get("columns", [])]
        direction = next((DIRECTION[i] for i in ids if i in DIRECTION), None)
        if direction is None:
            continue
        shown = season_shown(path)   # the game decides which season a deal belongs to
        for row in table.get("rows", []):
            cells = dict(zip(ids, row))
            when = day(cells.get("date", ""))
            if when is None or not cells.get("player-name"):
                continue
            amount, words = fee(cells.get("fee", ""))
            rating = cells.get("average-rating", "")
            found[(direction, when, cells["player-name"])] = {
                "direction": direction,
                "season": shown or season_of(when),
                "when": when,
                "date": f"{when[2]} {MONTHS[when[1] - 1]} {when[0]}",
                "name": cells["player-name"],
                "club": cells.get("selling-team") or cells.get("buying-team") or "",
                "apps": cells.get("stats-overall-appearances", ""),
                "goals": cells.get("goals", ""),
                "assists": cells.get("stats-overall-assists", ""),
                "rating": float(rating) if rating.replace(".", "", 1).isdigit() else None,
                "fee": amount,
                "feeText": words,
            }
    return list(found.values())


def build(export_dir: Path, squad: list[dict]) -> list[dict]:
    """Seasons, newest first, each with its deals in and out (newest first) and what they came to.

    A signing still at the club carries his squad id, so the page can show how he fits now.
    """
    by_name = {player["name"]: player for player in squad}
    seasons: dict[str, dict] = {}
    for deal in sorted(deals(export_dir), key=lambda d: d["when"], reverse=True):
        season = seasons.setdefault(deal["season"], {"season": deal["season"], "in": [], "out": []})
        here = by_name.get(deal["name"]) if deal["direction"] == "in" else None
        row = {key: deal[key] for key in ("date", "name", "club", "apps", "goals", "assists", "rating", "fee", "feeText")}
        row["id"] = here["id"] if here else None
        season[deal["direction"]].append(row)
    for season in seasons.values():
        season["spent"] = sum(row["fee"] or 0 for row in season["in"])
        season["received"] = sum(row["fee"] or 0 for row in season["out"])
        season["net"] = season["received"] - season["spent"]
        season["undisclosed"] = sum(1 for row in season["in"] + season["out"] if row["fee"] is None)
    return sorted(seasons.values(), key=lambda s: s["season"], reverse=True)
