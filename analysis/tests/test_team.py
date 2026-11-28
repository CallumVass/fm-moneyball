"""The team picture: figures read from the Data Hub, each judged against what the tactic expects."""
import shutil
import tempfile
import unittest
from pathlib import Path

from analysis import cli, datahub, team

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "base"


class DataHub(unittest.TestCase):
    def setUp(self):
        self.team = datahub.build(FIXTURE / "exports")

    def test_figures_carry_the_league_average(self):
        attack, defence = self.team["groups"][:2]
        self.assertEqual((attack["title"], defence["title"]), ("Attack", "Defence"))
        passing = attack["stats"][0]
        self.assertEqual((passing["name"], passing["team"], passing["league"]), ("Pass completion", 77.5, 85.5))
        self.assertEqual(defence["rating"], "Performing better than average")

    def test_goals_for_and_against(self):
        goals = self.team["goals"]
        self.assertEqual(goals["scored"]["positions"], {"ST": 8, "AML": 1, "AMR": 6, "DM": 1, "DC": 1, "GK": 1})
        self.assertEqual(goals["scored"]["times"]["76-90"], 5)
        self.assertEqual(goals["conceded"]["assists"]["Cross"], 5)
        self.assertEqual((goals["scored"]["total"], goals["conceded"]["total"]), (18, 12))

    def test_charts_are_read_as_numbers_from_where_the_badges_sit(self):
        groups = {group["title"]: group for group in self.team["groups"]}
        tackles = next(s for s in groups["Defensive"]["stats"] if s["label"] == "Tackles Attempted per Game")
        self.assertEqual((tackles["team"], tackles["rank"], tackles["of"]), (14.4, 1, 24))
        passes = next(s for s in groups["Possession"]["stats"] if s["label"] == "Passes Attempted per Game")
        self.assertEqual(passes["rank"], 24)

    def test_a_figure_on_a_card_takes_its_rank_from_the_chart_and_is_not_repeated(self):
        attack = self.team["groups"][0]["stats"]
        self.assertEqual((attack[0]["label"], attack[0]["rank"]), ("Pas %", 24))
        everything = [s["label"] for g in self.team["groups"] for s in g["stats"]]
        self.assertNotIn("Pass Completion Ratio (%)", everything)

    def test_nothing_collected_is_none(self):
        self.assertIsNone(datahub.build(Path(tempfile.mkdtemp())))


class Verdicts(unittest.TestCase):
    def test_a_shortfall_the_style_causes_is_expected_and_one_it_does_not_is_a_concern(self):
        self.assertEqual(team.verdict("below", "high", "below"), "expected")
        self.assertEqual(team.verdict("below", "high", "above"), "concern")
        self.assertEqual(team.verdict("above", "low", "around"), "concern")

    def test_a_strength_is_as_intended_or_a_bonus(self):
        self.assertEqual(team.verdict("below", "low", "below"), "as-intended")
        self.assertEqual(team.verdict("above", "high", "around"), "bonus")

    def test_level_and_neither(self):
        self.assertEqual(team.verdict("around", "high", "above"), "level")
        self.assertEqual(team.verdict("above", "neither", "above"), "as-intended")
        self.assertEqual(team.verdict("above", "neither", "below"), "off-style")

    def test_within_five_percent_is_level(self):
        self.assertEqual(team.against(75.5, 73.6), "around")
        self.assertEqual(team.against(77.5, 85.5), "below")


class Drafting(unittest.TestCase):
    def test_expectations_are_drafted_once_per_setup_and_judged(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        shutil.copy(FIXTURE / "data" / "profiles.json", folder / "profiles.json")
        asked = []

        def fake(tactic, stats, model):
            asked.append(len(stats))
            return {s["label"]: {"label": s["label"], "better": "high", "expected": "below", "matters": 5, "why": "Test."} for s in stats}, 0.01

        redraft = cli.Redraft(FIXTURE / "exports", folder, team_draft=fake)
        redraft.run()
        redraft.run()
        self.assertEqual(asked, [37])
        data = cli.build_data(FIXTURE / "exports", folder, 45)
        passing = data["team"]["groups"][0]["stats"][0]
        self.assertEqual(passing["verdictText"], "Expected for this style")
        self.assertTrue(data["team"]["judged"])


class Needs(unittest.TestCase):
    def test_a_concern_points_at_the_slots_that_weigh_its_answer_and_leads_their_focus(self):
        from analysis import focuses
        concern = {"label": "Headers Won Ratio (%)", "name": "Headers won", "team": 45.7, "league": 49.3}
        picture = {"concerns": [concern]}
        slot = {"slot": "DCL", "state": "weak", "position": "D (C)", "inPossession": {"role": "X", "abbreviation": "X"},
                "outOfPossession": {"role": "Y"}, "weights": [
                    {"id": "chalkboard-stats-tackles-completed-per90", "weight": 9},
                    {"id": "chalkboard-stats-interceptions-per90", "weight": 8},
                    {"id": "chalkboard-stats-clearances-per90", "weight": 7},
                    {"id": "chalkboard-stats-headers-won-ratio", "weight": 3}]}
        data = {"slots": [slot], "gaps": [{"slot": "DCL"}]}
        team.mark(data, picture)
        self.assertEqual(data["gaps"][0]["teamNeeds"][0]["concern"], "Headers won")
        made = focuses.plan(data, team.needs(picture))[0]
        self.assertEqual(made["Stats"][0]["Stat"], "Headers Won Ratio (%)")
        self.assertEqual(len(made["Stats"]), 3)
        self.assertEqual(focuses.plan(data)[0]["Stats"][0]["Stat"], "Tackles/90 Minutes")


if __name__ == "__main__":
    unittest.main()
