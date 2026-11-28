"""The season's results so far, read from the game's fixture list (Portal > Calendar > Fixtures).

The Data Hub's figures are season averages, which hide a run of bad form. These are the matches
themselves, newest last.
"""
from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

DATE = re.compile(r"\w{3} (\d{1,2}) (\w{3}) (\d{4})")
SCORE = re.compile(r"(\d+) - (\d+)")
MONTH_NAMES = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MONTHS = {name: index for index, name in enumerate(MONTH_NAMES, 1)}
WEEKDAYS = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"}
INHERITED_MIN = 3   # league matches before your first export that mark a mid-season takeover
REVIEW_MIN = 3      # league matches under you before the tactic review runs after a takeover
TEAM_MIN = 5        # league matches under you before season-long Data Hub figures are judged against your tactic


def match_date(text: str) -> date | None:
    """'Sat 24 Oct 2026' as a date; None if unreadable."""
    found = DATE.fullmatch(text or "")
    if not found or found.group(2) not in MONTHS:
        return None
    try:
        return date(int(found.group(3)), MONTHS[found.group(2)], int(found.group(1)))
    except ValueError:
        return None


def game_date(text: str) -> date | None:
    """'25/12/2026' (the top bar's date) as a date; None if unreadable."""
    parts = (text or "").strip().split("/")
    if len(parts) != 3 or not all(part.isdigit() for part in parts):
        return None
    try:
        return date(int(parts[2]), int(parts[1]), int(parts[0]))
    except ValueError:
        return None


def format_date(when: date) -> str:
    return f"{when.day} {MONTH_NAMES[when.month - 1]} {when.year}"


def arrived(export_dir: Path) -> date | None:
    """The in-game date of the first F10 run at this club, from runs.json or the earliest text export.

    Tidy resets runs.json whenever you switch clubs or start a new save, so its earliest date is
    when you first opened this club.
    """
    if not export_dir.is_dir():
        return None
    runs_file = export_dir.parent / "fm-moneyball" / "runs.json"
    if runs_file.is_file():
        try:
            runs = json.loads(runs_file.read_text(encoding="utf-8-sig"))
            dates = [when for run in runs if isinstance(run, dict) and (when := game_date(run.get("Date", "")))]
            if dates:
                return min(dates)
        except (OSError, ValueError):
            pass
    dates = []
    for path in sorted(export_dir.glob("*-Text.json")):
        try:
            texts = json.loads(path.read_text(encoding="utf-8-sig")).get("texts", [])
        except (OSError, ValueError):
            continue
        for first, second in zip(texts[:30], texts[1:31]):
            if str(first).upper() in WEEKDAYS and (when := game_date(str(second))):
                dates.append(when)
                break
    return min(dates) if dates else None


def load(export_dir: Path) -> list[dict]:
    """Every match played, oldest first. The game writes a score home side first, so an away
    match's score is turned round to read ours first."""
    files = sorted(export_dir.glob("*-DataHub-Fixtures.json")) if export_dir.is_dir() else []
    if not files:
        return []
    items = json.loads(files[-1].read_text(encoding="utf-8-sig"))["items"]
    matches, seen = [], set()
    index = 0
    while index < len(items):
        text = items[index].get("text", "")
        if not DATE.fullmatch(text):
            index += 1
            continue
        row = []
        index += 1
        while index < len(items) and not DATE.fullmatch(items[index].get("text", "")) and items[index]["name"] != "Month":
            row.append(items[index])
            index += 1
        named = [item.get("text", "") for item in row if item["name"] == "primary-text"]
        venue = next((item["text"] for item in row if item.get("text") in ("H", "A", "N")), "")
        score = next((SCORE.fullmatch(name) for name in named if SCORE.fullmatch(name)), None)
        if not score or not named or text in seen:
            continue   # not played yet, or the same row drawn twice
        seen.add(text)
        home, away = int(score.group(1)), int(score.group(2))
        ours, theirs = (away, home) if venue == "A" else (home, away)
        matches.append({
            "date": text, "opposition": named[0], "venue": venue, "for": ours, "against": theirs,
            "outcome": "W" if ours > theirs else "L" if ours < theirs else "D",
            "competition": named[-1], "league": "Friendly" not in named[-1] and "Cup" not in named[-1] and "Trophy" not in named[-1],
        })
    return matches


def form(matches: list[dict], last: int = 6, since: date | None = None) -> dict:
    """The league run lately against the league run before it.

    When `since` is set and at least INHERITED_MIN league matches happened strictly before it,
    this is a mid-season takeover: recent and earlier cover only your matches since `since`,
    and the previous manager's record sits separately under `takeover`.
    """
    def summary(games: list[dict]) -> dict:
        n = len(games)
        points = sum(3 if g["outcome"] == "W" else 1 if g["outcome"] == "D" else 0 for g in games)
        return {
            "played": n, "won": sum(g["outcome"] == "W" for g in games), "drawn": sum(g["outcome"] == "D" for g in games),
            "lost": sum(g["outcome"] == "L" for g in games), "points": points,
            "pointsAGame": round(points / n, 2) if n else None,
            "forAGame": round(sum(g["for"] for g in games) / n, 2) if n else None,
            "againstAGame": round(sum(g["against"] for g in games) / n, 2) if n else None,
        }

    if since is not None:
        before, yours = [], []
        for match in matches:
            when = match_date(match["date"])
            (yours if when is not None and when >= since else before).append(match)
        before_league = [match for match in before if match["league"]]
        if len(before_league) >= INHERITED_MIN:
            yours_league = [match for match in yours if match["league"]]
            takeover = {
                "since": format_date(since),
                "iso": since.isoformat(),
                "before": len(before_league),
                "yours": len(yours_league),
                "inherited": summary(before_league),
                "reviewReady": len(yours_league) >= REVIEW_MIN,
                "reviewNeed": REVIEW_MIN,
                "teamReady": len(yours_league) >= TEAM_MIN,
                "teamNeed": TEAM_MIN,
            }
            return {
                "recent": summary(yours_league[-last:]),
                "earlier": summary(yours_league[:-last]),
                "matches": yours[-10:] if yours else matches[-10:],
                "yoursMatches": yours,
                "season": matches,
                "takeover": takeover,
            }

    league = [match for match in matches if match["league"]]
    recent, earlier = league[-last:], league[:-last]
    return {"recent": summary(recent), "earlier": summary(earlier), "matches": matches[-10:], "season": matches, "takeover": None}


def picture(form: dict | None, team: dict | None) -> dict | None:
    """The season as a whole, attack and defence apart, so a bad month does not hide a bad year.

    The match counts come from the fixture list, which can miss the earliest games; the goals a
    game and league standing come from the Data Hub, which covers every league match.
    """
    league = [m for m in (form or {}).get("season", []) if m.get("league")]
    if not league:
        return None
    n = len(league)
    stats = {s["label"]: s for group in (team or {}).get("groups", []) for s in group["stats"]}

    def end(title: str, label: str, own: str, worst_is_high: bool, facts: list[str]) -> dict:
        stat = stats.get(label, {})
        ours = stat.get("team", round(sum(m[own] for m in league) / n, 2))
        par, rank, of = stat.get("league"), stat.get("rank"), stat.get("of")
        gap = None if not par else round(100 * ((ours - par) if worst_is_high else (par - ours)) / par)
        return {"title": title, "aGame": ours, "league": par, "gap": gap,   # gap: per cent worse than the league average
                "fromBottom": None if not rank else rank if worst_is_high else of - rank + 1, "of": of, "facts": facts}

    blanks = sum(m["for"] == 0 for m in league)
    low = sum(m["for"] <= 1 for m in league)
    clean = sum(m["against"] == 0 for m in league)
    leaky = sum(m["against"] >= 2 for m in league)
    return {
        "games": n,
        "attack": end("Attack", "Gl/Gm", "for", False, [f"Scored one or fewer in {low} of {n}", f"Failed to score in {blanks}"]),
        "defence": end("Defence", "Conc/Gm", "against", True, [f"Conceded two or more in {leaky} of {n}", f"Clean sheets in {clean}"]),
    }


HEADINGS = ("Managerial Support", "Club Atmosphere", "Team Cohesion")


def dynamics(export_dir: Path) -> list[dict]:
    """The dressing room as the game's Dynamics screen puts it: a rating and the remarks under it
    for the manager's support, the atmosphere and the team's cohesion, then any issues."""
    files = sorted(export_dir.glob("*-DataHub-Dynamics.json")) if export_dir.is_dir() else []
    if not files:
        return []
    items = [item for item in json.loads(files[-1].read_text(encoding="utf-8-sig"))["items"] if item.get("text")]
    floor = next((item["y"] for item in items if item["text"] == "Issues"), 1e9)
    out = []
    for heading in (item for item in items if item["text"] in HEADINGS):
        # Each heading tops a column: its remarks sit below it, within its width, above the Issues strip.
        below = sorted((item for item in items if heading["y"] < item["y"] < floor
                        and heading["x"] - 5 <= item["x"] <= heading["x"] + heading["w"] and item is not heading),
                       key=lambda item: item["y"])
        if below:
            out.append({"title": heading["text"], "rating": below[0]["text"], "notes": [item["text"] for item in below[1:]]})
    issues = [item["text"] for item in items if floor < item["y"] < floor + 150 and item["text"] != "Issues" and len(item["text"]) > 12]
    if issues and not issues[0].startswith("There are currently no issues"):
        out.append({"title": "Issues", "rating": "", "notes": issues})
    return out
