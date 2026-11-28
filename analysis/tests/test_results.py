"""Results read from the game's fixture list."""
import json
import tempfile
import unittest
from pathlib import Path

from analysis import results


def row(date, opposition, venue, score, competition="Enterprise South"):
    items = [{"name": "", "text": date}, {"name": "", "text": "15:00"}, {"name": "primary-text", "text": opposition}, {"name": "", "text": venue}]
    if score:
        items.append({"name": "primary-text", "text": score})
    return items + [{"name": "primary-text", "text": competition}]


class Results(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp())
        items = (row("Sat 24 Oct 2026", "Braintree", "H", "0 - 1") + row("Tue 27 Oct 2026", "Chesham", "A", "3 - 1")
                 + row("Sat 3 Oct 2026", "Oxford City", "A", "0 - 2", "English FA Cup Third Qualifying Round")
                 + row("Tue 27 Oct 2026", "Chesham", "A", "3 - 1") + row("Tue 3 Nov 2026", "Chelmsford", "A", None))
        (folder / "20261118-180000-000-DataHub-Fixtures.json").write_text(json.dumps({"items": items}))
        self.matches = results.load(folder)

    def test_scores_read_ours_first_and_unplayed_or_repeated_rows_are_left_out(self):
        self.assertEqual([(m["opposition"], m["for"], m["against"], m["outcome"]) for m in self.matches],
                         [("Braintree", 0, 1, "L"), ("Chesham", 1, 3, "L"), ("Oxford City", 2, 0, "W")])

    def test_form_counts_league_games_only(self):
        recent = results.form(self.matches)["recent"]
        self.assertEqual((recent["played"], recent["lost"], recent["againstAGame"]), (2, 2, 2.0))

    def test_the_season_picture_judges_each_end_against_the_league(self):
        team = {"groups": [{"stats": [{"label": "Gl/Gm", "team": 0.9, "league": 1.2, "rank": 19, "of": 24},
                                      {"label": "Conc/Gm", "team": 1.4, "league": 1.2, "rank": 3, "of": 24}]}]}
        season = results.picture(results.form(self.matches), team)
        self.assertEqual((season["attack"]["gap"], season["attack"]["fromBottom"]), (25, 6))
        self.assertEqual((season["defence"]["gap"], season["defence"]["fromBottom"]), (17, 3))
        self.assertEqual(season["attack"]["facts"], ["Scored one or fewer in 2 of 2", "Failed to score in 1"])
        self.assertIsNone(results.picture({"season": []}, team))


if __name__ == "__main__":
    unittest.main()
