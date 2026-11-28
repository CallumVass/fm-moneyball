"""Fit scores: attributes from the first day, match statistics as minutes build."""
from __future__ import annotations

import unittest

from analysis import scoring

STAT = "chalkboard-stats-headers-won-per90"
SLOT = {"slot": "DC", "position": "D (C)", "weights": {STAT: 5}}
TACTIC = {
    "slots": [{"slot": "DC", "inPossession": {"role": "Centre-Back"}, "outOfPossession": {"role": "Centre-Back"}}],
    "roles": [
        {"phase": "inPossession", "name": "Centre-Back", "keyAttributes": ["Heading", "Off The Ball"]},
        {"phase": "outOfPossession", "name": "Centre-Back", "keyAttributes": ["Heading", "Marking"]},
    ],
}


def player(pid, minutes=0, stat=None, source="target", **attributes):
    return {"id": pid, "name": pid, "source": source, "age": 25, "club": "X", "position": "D (C)", "positions": {"D (C)"},
            "minutes": minutes, "stats": {} if stat is None else {STAT: stat},
            "attributes": {key.replace("_", "-"): value if isinstance(value, tuple) else (value, value) for key, value in attributes.items()}}


def crowd():
    return [player(f"c{i}", heading=5 + i, marking=5 + i, movement=5 + i) for i in range(10)]


class RoleAttributes(unittest.TestCase):
    def test_an_attribute_both_roles_name_counts_twice(self):
        self.assertEqual(scoring.role_attributes(TACTIC), {"DC": {"heading": 2, "movement": 1, "marking": 1}})


class ScoreSlot(unittest.TestCase):
    def setUp(self):
        self.wanted = scoring.role_attributes(TACTIC)["DC"]

    def ranked(self, *extra, wanted=True):
        result = scoring.score_slot(SLOT, crowd() + list(extra), 450, self.wanted if wanted else None)
        return {entry["id"]: entry for entry in result["ranked"]}, result

    def test_a_player_with_no_minutes_is_scored_on_attributes(self):
        ranked, result = self.ranked(player("new", source="squad", heading=16, marking=16, movement=16))
        self.assertEqual(ranked["new"]["basis"], "attributes")
        self.assertGreater(ranked["new"]["score"], 90)
        self.assertEqual(result["waiting"], [])

    def test_scouted_ranges_give_a_band_and_too_little_knowledge_gives_no_score(self):
        ranked, result = self.ranked(player("range", heading=(6, 14), marking=(6, 14), movement=(6, 14)), player("dark", marking=12))
        self.assertLess(ranked["range"]["low"], ranked["range"]["score"])
        self.assertGreater(ranked["range"]["high"], ranked["range"]["score"])
        self.assertNotIn("dark", ranked)   # one of four weighted attributes known
        self.assertEqual([w["name"] for w in result["waiting"]], ["dark"])

    def test_statistics_take_a_growing_share_as_minutes_build(self):
        rest = [player(f"s{i}", minutes=2000, stat=float(i), heading=10, marking=10, movement=10) for i in range(6)]
        some = player("some", minutes=450, stat=9.0, heading=5, marking=5, movement=5)
        lots = player("lots", minutes=1800, stat=9.0, heading=5, marking=5, movement=5)
        ranked, _ = self.ranked(some, lots, *rest)
        self.assertEqual(ranked["some"]["basis"], "both")
        self.assertEqual(ranked["some"]["can"], ranked["lots"]["can"])
        self.assertGreater(ranked["lots"]["score"], ranked["some"]["score"])   # the same strong statistics count for more

    def test_without_attributes_the_score_is_statistics_alone(self):
        rest = [{**player(f"s{i}", minutes=900, stat=float(i)), "attributes": {}} for i in range(6)]
        result = scoring.score_slot(SLOT, rest, 450, None)
        self.assertEqual({entry["basis"] for entry in result["ranked"]}, {"matches"})
        self.assertEqual(result["ranked"][0]["id"], "s5")


if __name__ == "__main__":
    unittest.main()
