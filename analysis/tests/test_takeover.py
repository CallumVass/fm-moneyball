"""Mid-season takeovers: joining a club after the previous manager has already played matches."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

from analysis import cli, results, review, styles

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "base"


def match_row(when: str, opposition: str, venue: str, score: str, competition: str = "Enterprise South") -> list[dict]:
    return [
        {"name": "", "text": when},
        {"name": "", "text": "15:00"},
        {"name": "primary-text", "text": opposition},
        {"name": "", "text": venue},
        {"name": "primary-text", "text": score},
        {"name": "primary-text", "text": competition},
    ]


class ArrivedDate(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.exports = self.root / "fm-export"
        self.exports.mkdir()

    def test_reads_earliest_run_date_from_runs_json(self):
        mod = self.root / "fm-moneyball"
        mod.mkdir()
        (mod / "runs.json").write_text(json.dumps([
            {"Date": "2/1/2027", "Club": "Torquay", "Files": []},
            {"Date": "25/12/2026", "Club": "Torquay", "Files": []},
        ]), encoding="utf-8")
        self.assertEqual(results.arrived(self.exports), date(2026, 12, 25))

    def test_falls_back_to_earliest_text_export_date(self):
        (self.exports / "20261225-100000-GameVersion-Text.json").write_text(json.dumps({
            "texts": ["PORTAL", "FRI", "25/12/2026", "Torquay"],
        }), encoding="utf-8")
        self.assertEqual(results.arrived(self.exports), date(2026, 12, 25))

    def test_returns_none_when_no_date_source_exists(self):
        self.assertIsNone(results.arrived(self.exports))


class FormSplit(unittest.TestCase):
    def setUp(self):
        self.before = [
            {"date": f"Sat {d} Oct 2026", "opposition": f"Old{d}", "venue": "H", "for": 0, "against": 2, "outcome": "L", "competition": "League", "league": True}
            for d in (3, 10, 17, 24, 31)
        ]
        self.yours = [
            {"date": f"Sat {d} Jan 2027", "opposition": f"New{d}", "venue": "H", "for": 2, "against": 0, "outcome": "W", "competition": "League", "league": True}
            for d in (2, 9, 16, 23, 30)
        ]

    def test_christmas_arrival_splits_inherited_from_yours_and_gates_thresholds(self):
        day_one = results.form(self.before, since=date(2026, 12, 25))
        tk = day_one["takeover"]
        self.assertIsNotNone(tk)
        self.assertEqual((tk["since"], tk["before"], tk["yours"]), ("25 Dec 2026", 5, 0))
        self.assertFalse(tk["reviewReady"])
        self.assertFalse(tk["teamReady"])
        self.assertEqual(day_one["recent"]["played"], 0)
        self.assertEqual(tk["inherited"]["lost"], 5)

        after_three = results.form(self.before + self.yours[:3], since=date(2026, 12, 25))
        self.assertTrue(after_three["takeover"]["reviewReady"])
        self.assertFalse(after_three["takeover"]["teamReady"])
        self.assertEqual((after_three["recent"]["played"], after_three["recent"]["won"]), (3, 3))
        self.assertEqual([m["opposition"] for m in after_three["matches"]], ["New2", "New9", "New16"])

        after_five = results.form(self.before + self.yours, since=date(2026, 12, 25))
        self.assertTrue(after_five["takeover"]["reviewReady"])
        self.assertTrue(after_five["takeover"]["teamReady"])

    def test_normal_start_and_next_season_are_not_takeovers(self):
        normal = results.form(self.before[:2] + self.yours, since=date(2026, 10, 20))
        self.assertIsNone(normal["takeover"])

        next_season = results.form(self.yours, since=date(2026, 12, 25))
        self.assertIsNone(next_season["takeover"])


class EndToEndTakeover(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.exports = self.root / "fm-export"
        self.data = self.root / "data"
        self.mod = self.root / "fm-moneyball"
        shutil.copytree(FIXTURE / "exports", self.exports)
        self.data.mkdir()
        self.mod.mkdir()
        shutil.copy(FIXTURE / "data" / "profiles.json", self.data / "profiles.json")
        (self.mod / "runs.json").write_text(json.dumps([{"Date": "25/12/2026", "Club": "Farnham", "Files": []}]), encoding="utf-8")

        self.team_calls = 0
        self.review_prompts: list[str] = []
        self.style_prompts: list[str] = []

    def write_fixtures(self, rows: list[dict]) -> None:
        (self.exports / "20261225-120000-000-DataHub-Fixtures.json").write_text(
            json.dumps({"label": "Fixtures", "panel": "CalendarTool", "items": rows}), encoding="utf-8"
        )

    def make_redraft(self) -> cli.Redraft:
        def fake_team(tactic, stats, model):
            self.team_calls += 1
            return {s["label"]: {"label": s["label"], "better": "high", "expected": "around", "matters": 5, "why": "Test."} for s in stats}, 0.0

        def fake_review(data, form):
            self.review_prompts.append(review.build_prompt(data, form))
            return {"headline": "OK", "diagnosis": [], "tweaks": [], "keep": [], "caveat": ""}, 0.0

        def fake_style(data, prof, form):
            self.style_prompts.append(styles.build_prompt(data, prof, form))
            return {"headline": "OK", "traits": [], "styles": [], "advice": "", "caveat": ""}, 0.0

        return cli.Redraft(self.exports, self.data, team_draft=fake_team, review_draft=fake_review, style_draft=fake_style)

    def test_gates_review_at_3_games_and_team_judgement_at_5_games(self):
        inherited = (
            match_row("Sat 3 Oct 2026", "Old 0", "A", "1 - 0")
            + match_row("Sat 10 Oct 2026", "Old A", "H", "0 - 2")
            + match_row("Sat 17 Oct 2026", "Old B", "A", "2 - 0")
            + match_row("Sat 24 Oct 2026", "Old C", "H", "0 - 1")
            + match_row("Sat 31 Oct 2026", "Old D", "A", "3 - 1")
        )
        # Day 1 at Christmas: 0 games played under you
        self.write_fixtures(inherited)
        self.make_redraft().run()
        data = cli.build_data(self.exports, self.data, 45)
        self.assertEqual(self.team_calls, 0)
        self.assertEqual(self.review_prompts, [])
        self.assertIsNone(data["review"])
        self.assertTrue(data["team"]["inherited"])
        self.assertEqual(data["team"]["concerns"], [])
        self.assertFalse(data["team"]["judged"])
        self.assertEqual(len(self.style_prompts), 1)
        self.assertIn("Mid-season takeover", self.style_prompts[0])
        self.assertIn("previous manager's system", self.style_prompts[0])

        # After 3 league games under you: tactic review runs (with takeover context), team still waits for 5
        yours_three = (
            match_row("Sat 26 Dec 2026", "New A", "H", "2 - 0")
            + match_row("Tue 29 Dec 2026", "New B", "A", "1 - 2")
            + match_row("Sat 2 Jan 2027", "New C", "H", "1 - 1")
        )
        self.write_fixtures(inherited + yours_three)
        self.make_redraft().run()
        data = cli.build_data(self.exports, self.data, 45)
        self.assertEqual(self.team_calls, 0)
        self.assertEqual(len(self.review_prompts), 1)
        self.assertIsNotNone(data["review"])
        self.assertIn("Mid-season takeover", self.review_prompts[0])
        self.assertIn("New A", self.review_prompts[0])
        self.assertNotIn("Old A", self.review_prompts[0])
        self.assertTrue(data["team"]["inherited"])

        # After 5 league games under you: team judgement turns on with mixedNote, and style refreshes
        yours_five = yours_three + (
            match_row("Sat 9 Jan 2027", "New D", "A", "0 - 1")
            + match_row("Sat 16 Jan 2027", "New E", "H", "3 - 1")
        )
        self.write_fixtures(inherited + yours_five)
        self.make_redraft().run()
        data = cli.build_data(self.exports, self.data, 45)
        self.assertEqual(self.team_calls, 1)
        self.assertTrue(data["team"]["judged"])
        self.assertNotIn("inherited", data["team"])
        self.assertIn("5 league games from before you arrived on 25 Dec 2026", data["team"]["mixedNote"])
        self.assertEqual(len(self.style_prompts), 2)


if __name__ == "__main__":
    unittest.main()
