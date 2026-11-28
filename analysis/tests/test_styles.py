import unittest

from analysis import styles
from analysis.stats import BY_ID


def player(pid, source, position, minutes, attributes=None, about=None, **stats):
    filled = {stat_id: None for stat_id in BY_ID}
    filled.update({key.replace("_", "-"): value for key, value in stats.items()})
    return {"id": pid, "name": pid, "source": source, "position": position, "positions": [position],
            "minutes": minutes, "rating": 6.8, "stats": filled, "attributes": attributes or {}, "about": about or {}}


HEAD = "chalkboard_stats_headers_won_ratio"


class StylesTest(unittest.TestCase):
    def setUp(self):
        others = [player(f"t{i}", "target", "D (C)", 900, **{HEAD: 40 + i}) for i in range(10)]
        self.players = others + [
            player("tall", "squad", "D (C)", 900, **{HEAD: 80}),
            player("short", "squad", "D (C)", 300, **{HEAD: 30}),
            player("cameo", "squad", "D (C)", 90, **{HEAD: 99}),
        ]

    def test_a_trait_is_the_minutes_weighted_standing_of_the_squad(self):
        aerial = next(t for t in styles.profile(self.players)["traits"] if t["id"] == "aerial")
        self.assertEqual([b["name"] for b in aerial["best"]], ["tall", "short"])   # the cameo has too few minutes
        self.assertGreater(aerial["best"][0]["score"], 90)
        self.assertLess(aerial["best"][1]["score"], 10)
        self.assertGreater(aerial["does"], 60)   # the regular counts three times the fringe player

    def test_players_seen_in_earlier_runs_widen_the_yardstick_only(self):
        extra = [player("old", "target", "D (C)", 900, **{HEAD: 99}), player("tall", "target", "D (C)", 900, **{HEAD: 1})]
        prof = styles.profile(self.players, extra)
        self.assertEqual(prof["yardstick"], 13)
        self.assertEqual(next(t for t in prof["traits"] if t["id"] == "aerial")["best"][0]["name"], "tall")

    def test_attributes_rate_the_squad_before_a_match_is_played(self):
        def man(pid, source, heading, time=""):
            return player(pid, source, "D (C)", 0, attributes={"heading": (heading, heading)}, about={"playingTime": time})
        others = [man(f"t{i}", "target", 5 + i) for i in range(10)] + [player("blur", "target", "D (C)", 0, attributes={"heading": (2, 20)})]
        prof = styles.profile(others + [man("star", "squad", 16, "Important Player"), man("kid", "squad", 5, "Fringe Player")])
        aerial = next(t for t in prof["traits"] if t["id"] == "aerial")
        self.assertTrue(prof["attributes"])
        self.assertFalse(prof["matches"])
        self.assertEqual(aerial["does"], None)
        self.assertEqual([b["name"] for b in aerial["best"]], ["star", "kid"])
        self.assertGreater(aerial["can"], 70)       # the important player counts four times the fringe one
        self.assertEqual(aerial["score"], aerial["can"])
        self.assertEqual(aerial["value"], 10.5)

    def test_a_style_is_scored_from_its_weights_and_untested_traits_are_named(self):
        prof = {"traits": [{"id": "aerial", "score": 80}, {"id": "retention", "score": 20}, {"id": "pressing", "score": None}],
                "yardstick": 10, "minMinutes": 270}
        advice = {"headline": "", "advice": "", "caveat": "",
                  "traits": [{"trait": "retention", "reading": "held back", "note": "direct passing"}],
                  "styles": [
                      {"name": "Now", "current": True, "needs": [{"trait": "aerial", "weight": 5}, {"trait": "retention", "weight": 5}]},
                      {"name": "Long", "current": False, "needs": [{"trait": "aerial", "weight": 9}, {"trait": "retention", "weight": 1}, {"trait": "pressing", "weight": 9}]},
                      {"name": "Level", "current": False, "needs": [{"trait": "aerial", "weight": 1}, {"trait": "retention", "weight": 1}]},
                  ]}
        out = styles.build(prof, advice)["advice"]["styles"]
        self.assertEqual([(s["name"], s["score"]) for s in out], [("Long", 74), ("Level", 50), ("Now", 50)])
        self.assertEqual(out[0]["untested"], ["Keeping the ball"])

    def test_advice_is_kept_for_five_league_matches(self):
        def form(n):
            return {"season": [{"league": True}] * n}
        self.assertFalse(styles.enough(form(4)))
        self.assertTrue(styles.enough(None, {"attributes": True}))   # attributes are enough on the first day
        self.assertNotEqual(styles.key("A", form(10)), styles.key("A", form(10), {"attributes": True}))
        self.assertEqual(styles.key("A", form(10)), styles.key("A", form(14)))
        self.assertNotEqual(styles.key("A", form(14)), styles.key("A", form(15)))
        self.assertNotEqual(styles.key("A", form(10)), styles.key("B", form(10)))


if __name__ == "__main__":
    unittest.main()
