"""Command line entry point: python3 -m analysis <command>."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
import threading
import time
from datetime import datetime
from pathlib import Path

from . import eleven as eleven_module
from . import styles as styles_module
from . import datahub
from . import dataset
from . import finances
from . import focuses
from . import profiles as profiles_module
from . import results as results_module
from . import review as review_module
from . import report as report_module
from . import scoring
from . import server
from . import tactic as tactic_module
from . import team as team_module
from . import transfers as transfers_module

ROOT = Path(__file__).resolve().parent.parent


def default_exports() -> Path:
    """The game's export folder on Windows, or in WSL where the game is installed on C:."""
    if os.environ.get("FM_EXPORT_DIR"):
        return Path(os.environ["FM_EXPORT_DIR"])
    game = Path("Steam/steamapps/common/Football Manager 27")
    if os.name == "nt":
        return Path(os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)") / game / "BepInEx/fm-export"
    return Path("/mnt/c/Program Files (x86)") / game / "BepInEx/fm-export"


DEFAULT_EXPORTS = default_exports()
DATA = ROOT / "data"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def command_tactic(args: argparse.Namespace) -> None:
    merged = tactic_module.merge(tactic_module.load_snapshots(args.exports))
    args.data.mkdir(parents=True, exist_ok=True)
    out = args.data / "tactic.json"
    out.write_text(json.dumps(merged, indent=2, ensure_ascii=False), encoding="utf-8")
    print(tactic_module.summarise(merged))
    print(f"\n  Written to {out}")


def command_profiles(args: argparse.Namespace) -> None:
    tactic_file = args.data / "tactic.json"
    if not tactic_file.exists():
        raise SystemExit("Run the tactic command first.")
    out = args.data / "profiles.json"
    if out.exists() and not args.force:
        # The file is meant to be edited by hand, so a redraft has to be asked for.
        print(profiles_module.summarise(json.loads(out.read_text(encoding="utf-8"))))
        print(f"  Showing the saved profiles in {out}. Use --force to draft them again.")
        return
    drafted, cost = profiles_module.draft(json.loads(tactic_file.read_text(encoding="utf-8")), args.model)
    out.write_text(json.dumps(drafted, indent=2, ensure_ascii=False), encoding="utf-8")
    print(profiles_module.summarise(drafted))
    print(f"  Written to {out} (drafting cost ${cost:.2f})")


def last_export(exports: Path) -> str:
    """When the newest export was made, as the rail shows it: "18 Nov, 09:40"."""
    files = sorted(exports.glob("*.json"))
    if not files:
        return ""
    newest = files[-1]
    try:
        made = datetime.fromisoformat(json.loads(newest.read_text(encoding="utf-8-sig")).get("exportedAt") or "")
    except ValueError:
        made = datetime.fromtimestamp(newest.stat().st_mtime)
    return f"{made.day} {MONTHS[made.month - 1]}, {made:%H:%M}"


class Redraft:
    """Redrafts the slot profiles by itself when the tactic moves on from the one they describe.

    The draft is a Claude call that takes about a minute, so the live page runs it on a thread
    and shows that it is working. `run` does the same work at once, for the report command.
    """
    QUIET = 15    # seconds without a new export before drafting, so a half-finished F11 run is not read
    RETRY = 300   # seconds before a failed draft is tried again

    def __init__(self, exports: Path, data_dir: Path, model: str = "sonnet", draft=profiles_module.draft,
                 team_draft=team_module.draft, review_draft=review_module.draft,
                 style_draft=styles_module.draft):
        self.exports, self.data_dir, self.model, self.draft, self.team_draft = exports, data_dir, model, draft, team_draft
        self.review_draft = review_draft
        self.style_draft = style_draft
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.error = ""
        self.failed_at = 0.0
        self.changes = 0

    def token(self) -> str:
        return f"/{self.changes}"

    def ensure(self) -> dict:
        """Make sure a draft is under way, and say how it is going."""
        with self.lock:
            working = self.thread is not None and self.thread.is_alive()
            if not working and (not self.error or time.time() - self.failed_at > self.RETRY):
                self.error = ""
                self.changes += 1
                self.thread = threading.Thread(target=self.work, daemon=True)
                self.thread.start()
                working = True
            return {"state": "working"} if working else {"state": "failed", "error": self.error}

    def work(self) -> None:
        try:
            while time.time() - newest_export(self.exports) < self.QUIET:
                time.sleep(1)
            self.run()
        except BaseException as problem:  # SystemExit from a missing tactic included: report it, keep serving
            self.error = str(problem) or type(problem).__name__
            self.failed_at = time.time()
        self.changes += 1

    def run(self) -> float:
        """Redraft whatever is outdated right now. Returns what the drafts cost, 0 if nothing was needed."""
        form = current_form(self.exports)
        if not any(self.exports.glob("*-Tactic.json")):
            return self.run_style({}, form)   # a new save: the squad can be read before any tactic
        cost = self.run_profiles(form)
        # The review reads the finished picture, so it comes last.
        tactic = tactic_module.merge(tactic_module.load_snapshots(self.exports))
        club = club_name(scoring.load_players(self.exports))
        if review_module.ready(form) and review_module.current(self.data_dir, tactic, form, club) is None:
            data = build_data(self.exports, self.data_dir, 450)
            if not data.get("empty"):
                review, spent = self.review_draft(data, form)   # data carries the dressing room too
                review_module.save(self.data_dir, tactic, form, review, club)
                cost += spent
        return cost + self.run_style(build_data(self.exports, self.data_dir, 450), form)

    def run_style(self, data: dict, form: dict) -> float:
        """Advice on style: drafted from attributes on the first day, then again every few league matches."""
        prof = squad_profile(self.exports)
        club = club_name(scoring.load_players(self.exports))
        if not styles_module.enough(form, prof) or styles_module.current(self.data_dir, club, form, prof) is not None:
            return 0.0
        known = {} if data.get("empty") else data
        advice, spent = self.style_draft({**known, "clubName": club}, prof, form)
        styles_module.save(self.data_dir, club, form, advice, prof)
        return spent

    def run_profiles(self, form: dict | None = None) -> float:
        tactic = tactic_module.merge(tactic_module.load_snapshots(self.exports))
        saved = load_profiles(self.data_dir, tactic)
        need, _ = profiles_module.outdated(tactic, saved)
        # The team's figures are read against the same tactic, so their expectations follow it too.
        # After a mid-season takeover, hold off until the manager has enough league games of their own.
        takeover = (form or {}).get("takeover")
        team = datahub.build(self.exports)
        judge_team = team is not None and (not takeover or takeover["teamReady"])
        team_cost = team_module.ensure(tactic, team, self.data_dir, self.model, self.team_draft) if judge_team else 0.0
        if not need:
            return team_cost
        # Setups drafted before are kept, so going back to one costs nothing and scores as it did.
        library = load_library(self.data_dir)
        if saved is not None:
            profiles_module.remember(library, saved, today())
        found = profiles_module.recall(library, tactic, saved)
        missing = [slot["slot"] for slot in tactic["slots"] if slot["slot"] not in found]
        cost = 0.0
        if missing:
            whole = len(missing) == len(tactic["slots"])
            on_hand = {"slots": list(found.values())}
            drafted, cost = self.draft(tactic, self.model, None if whole else missing, on_hand)
        else:
            drafted = {"tactic": tactic["name"], "basis": profiles_module.basis(tactic),
                       "slots": [found[slot["slot"]] for slot in tactic["slots"]]}
        profiles_module.remember(library, drafted, today())
        save_json(self.data_dir / LIBRARY, library)
        save_profiles(self.data_dir, drafted)
        return cost + team_cost


def squad_profile(exports: Path) -> dict:
    return styles_module.profile(scoring.load_players(exports), scoring.seen_players(exports))


def club_name(players: list[dict]) -> str:
    names = Counter(p["club"] for p in players if p["source"] == "squad" and p["club"] and p["club"] != "-")
    return names.most_common(1)[0][0] if names else ""


def style_part(exports: Path, data_dir: Path, players: list[dict], form: dict, redraft: "Redraft | None") -> dict:
    """The Style page's data. It needs only the squad, so it is there before any tactic or match."""
    prof = styles_module.profile(players, scoring.seen_players(exports))
    club = club_name(players)
    ready = styles_module.enough(form, prof)
    advice = styles_module.current(data_dir, club, form, prof) if ready else None
    style = styles_module.build(prof, advice)
    style["waiting"] = not ready
    if ready and advice is None and redraft:
        redraft.ensure()
    return style


def current_form(exports: Path) -> dict:
    """Recent results, with the dressing room's ratings, so a review is redone when the mood shifts."""
    form = results_module.form(results_module.load(exports), since=results_module.arrived(exports))
    form["mood"] = ", ".join(f"{d['title']} {d['rating']}" for d in results_module.dynamics(exports))
    return form


LIBRARY = "setups.json"


def today() -> str:
    now = datetime.now()
    return f"{now.day} {MONTHS[now.month - 1]} {now.year}"


def load_library(data_dir: Path) -> list[dict]:
    file = data_dir / LIBRARY
    return json.loads(file.read_text(encoding="utf-8")) if file.exists() else []


def setups(data_dir: Path, profiles: dict) -> list[dict]:
    """The saved setups as the Tactic screen lists them, the one in use first."""
    library = load_library(data_dir)
    if profiles_module.remember(library, profiles, today()):
        save_json(data_dir / LIBRARY, library)
    mark = profiles_module.signature(profiles)
    rows = [{
        "name": (kept.get("tactic") or "Unnamed tactic").split(" - ")[0],
        "style": ", ".join(value for value in (kept["basis"]["settings"].get(key) for key in ("Style", "Mentality")) if value),
        "shape": " ".join(slot["slot"] for slot in kept["slots"]),
        "savedAt": kept.get("savedAt", ""),
        "current": profiles_module.signature(kept) == mark,
    } for kept in library]
    return sorted(rows, key=lambda row: not row["current"])


def newest_export(exports: Path) -> float:
    return max((path.stat().st_mtime for path in exports.glob("*.json")), default=0.0)


def save_json(file: Path, content) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    partial = file.with_name(file.name + ".part")
    partial.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(partial, file)  # never leave a half-written file for the page to read


def save_profiles(data_dir: Path, profiles: dict) -> None:
    save_json(data_dir / "profiles.json", profiles)


def load_profiles(data_dir: Path, tactic: dict) -> dict | None:
    file = data_dir / "profiles.json"
    if not file.exists():
        return None
    profiles = json.loads(file.read_text(encoding="utf-8"))
    if "basis" not in profiles:
        # Drafted before team instructions were recorded: take today's as the ones they describe.
        profiles = {"tactic": profiles.get("tactic"), "basis": profiles_module.basis(tactic), "slots": profiles["slots"]}
        save_profiles(data_dir, profiles)
    return profiles


def build_data(exports: Path, data_dir: Path, min_minutes: int, redraft: Redraft | None = None) -> dict:
    """Everything the page draws. With nothing collected yet, says so instead of failing."""
    players = scoring.load_players(exports) if exports.is_dir() else []
    blank = {"empty": True, "minMinutes": min_minutes, "lastExport": last_export(exports) if exports.is_dir() else ""}
    missing = [name for name, absent in (
        ("tactic", not exports.is_dir() or not any(exports.glob("*-Tactic.json"))),
        ("players", not players),
    ) if absent]
    form = current_form(exports) if exports.is_dir() else {"matches": [], "season": [], "recent": {"played": 0}, "earlier": {"played": 0}, "takeover": None, "mood": ""}
    takeover = form.get("takeover")
    if players:   # the squad alone is enough for the Style page, on a save with no tactic read yet
        blank["clubName"] = club_name(players)
        blank["takeover"] = takeover
        blank["style"] = style_part(exports, data_dir, players, form, redraft)
    if "tactic" in missing:
        return {**blank, "missing": missing + ([] if (data_dir / "profiles.json").exists() else ["profiles"])}
    # Merging the snapshots is cheap, so the tactic always reflects the latest export.
    tactic = tactic_module.merge(tactic_module.load_snapshots(exports))
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "tactic.json").write_text(json.dumps(tactic, indent=2, ensure_ascii=False), encoding="utf-8")
    profiles = load_profiles(data_dir, tactic)
    need, why = profiles_module.outdated(tactic, profiles)
    progress = None
    if need:
        covered = profiles is not None and {s["slot"] for s in tactic["slots"]} <= {s["slot"] for s in profiles["slots"]}
        progress = redraft.ensure() if redraft else {"state": "off"}
        if progress["state"] == "working":
            return {**blank, "missing": missing, "drafting": {
                "title": "Reading your tactic" if profiles is None else "Your tactic changed",
                "text": f"{why} Working out which stats {'each slot needs' if len(need) > 1 else 'that slot now needs'}. "
                        "This takes about a minute, and the page fills in by itself when it is done."}}
        if not covered and progress["state"] == "failed":
            return {**blank, "missing": missing, "drafting": {
                "title": "The new profiles could not be drafted",
                "text": f"{why} Drafting them failed ({progress['error']}). It is tried again every five minutes."}}
        if not covered:
            return {**blank, "missing": missing + ["profiles"]}
    if missing:
        return {**blank, "missing": missing}
    scores = scoring.score(profiles, players, min_minutes, tactic)
    data = dataset.build(tactic, profiles, scores, players, finances.load(exports))
    data["staleSlots"] = need
    if need and len(need) < len(tactic["slots"]):
        data["staleNote"] = dataset.stale_note(need)
    else:
        data["staleNote"] = f"{why} The scores still describe the old tactic, until the profiles are redrafted." if need else ""
    if progress and progress["state"] == "failed":
        data["staleNote"] += f" Redrafting failed ({progress['error']}); it is tried again every five minutes."
    # The focuses always come from the full 450-minute cut-off, whatever the page is set to, so a
    # few early cameos never send the scouts anywhere.
    steady = data if min_minutes == 450 else dataset.build(
        tactic, profiles, scoring.score(profiles, players, 450, tactic), players, finances.load(exports))
    team = datahub.build(exports)
    if team:
        if takeover and not takeover["teamReady"]:
            team["concerns"] = []
            team["judged"] = False
            team["inherited"] = True
            team["inheritedNote"] = (
                f"These season averages come mostly from the {takeover['before']} league games before you arrived on "
                f"{takeover['since']}. Figures are judged against your tactic once you have {takeover['teamNeed']} "
                f"league games of your own ({takeover['yours']} played)."
            )
        else:
            if team_module.missing(tactic, team, data_dir) and redraft:
                redraft.ensure()  # drafted in the background; the page refreshes when it lands
            team_module.judge(team, tactic, data_dir)
            if takeover:
                team["mixedNote"] = (
                    f"Season averages still include {takeover['before']} league games from before you arrived on {takeover['since']}."
                )
    data["team"] = team
    data["takeover"] = takeover
    data["dynamics"] = results_module.dynamics(exports)
    data["form"] = form if form["matches"] else None
    data["season"] = results_module.picture(form, team)
    review_ok = review_module.ready(form)
    club = data.get("clubName", "")
    data["review"] = review_module.current(data_dir, tactic, form, club) if review_ok else None
    if review_ok and data["review"] is None and redraft:
        redraft.ensure()
    # A slot's statistics that answer a team concern are marked, and asked of the scouts first.
    team_module.mark(data, team)
    data["focuses"] = focuses.plan(steady, team_module.needs(team))
    data["setups"] = [] if need else setups(data_dir, profiles)
    data["lastExport"] = last_export(exports)
    data["transfers"] = transfers_module.build(exports, data["squad"])
    data["eleven"] = eleven_module.build(data, eleven_module.load(exports))
    data["style"] = style_part(exports, data_dir, players, form, redraft)
    return data


def command_report(args: argparse.Namespace) -> None:
    if any(args.exports.glob("*-Tactic.json")):
        cost = Redraft(args.exports, args.data).run()
        if cost:
            print(f"The tactic changed, so the profiles were redrafted (${cost:.2f}).")
    data = build_data(args.exports, args.data, args.min_minutes)
    args.data.mkdir(parents=True, exist_ok=True)
    out = args.data / "report.html"
    out.write_text(report_module.render(data), encoding="utf-8")
    if data.get("empty"):
        print("Nothing collected yet: press F11 and F10 in the game (and draft the profiles) first.")
        print(f"Report written to {out}")
        return
    scored = sum(1 for player in data["squad"] + data["targets"] if player["bestScore"] is not None)
    print(f"{data['squadCount']} squad players and {data['targetCount']} targets read; "
          f"{scored} have {args.min_minutes}+ minutes and a score.")
    print(f"Report written to {out}")


def command_serve(args: argparse.Namespace) -> None:
    redraft = None if args.no_redraft else Redraft(args.exports, args.data)
    def build(exports: Path, minutes: int) -> dict:
        data = build_data(exports, args.data, minutes, redraft)
        focuses.write(exports, data)  # where the mod reads them when F9 is pressed
        return data

    server.run(args.exports, args.data, args.port, args.min_minutes, build,
               redraft.token if redraft else lambda: "")


def main() -> None:
    parser = argparse.ArgumentParser(prog="analysis", description="FM Moneyball analysis")
    parser.add_argument("--exports", type=Path, default=DEFAULT_EXPORTS, help="folder the exporter writes to")
    parser.add_argument("--data", type=Path, default=DATA, help="folder for profiles.json and the written report")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tactic", help="merge tactic snapshots into data/tactic.json").set_defaults(run=command_tactic)
    profiles = commands.add_parser("profiles", help="draft a stat profile per slot into data/profiles.json")
    profiles.add_argument("--force", action="store_true", help="redraft even if profiles.json exists")
    profiles.add_argument("--model", default="sonnet", help="Claude model alias to draft with")
    profiles.set_defaults(run=command_profiles)
    report = commands.add_parser("report", help="score players and write data/report.html")
    report.add_argument("--min-minutes", type=int, default=450, help="minutes needed before a player is scored")
    report.set_defaults(run=command_report)
    serve = commands.add_parser("serve", help="serve the report as a live page that updates after each export")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--min-minutes", type=int, default=450, help="minutes cut-off the page starts on")
    serve.add_argument("--no-redraft", action="store_true",
                       help="warn when the tactic has changed instead of redrafting the profiles")
    serve.set_defaults(run=command_serve)
    args = parser.parse_args()
    args.run(args)
