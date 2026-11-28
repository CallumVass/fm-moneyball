"""The rules the screens draw from, tested where they live: analysis/dataset.py."""
from __future__ import annotations

import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from analysis import cli, dataset

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "base"


class BestEleven(unittest.TestCase):
    def test_a_player_best_at_two_slots_goes_where_the_total_is_highest(self):
        # Ann is the best at both slots. Putting her at ST (90) leaves Bob at AM (30): 120.
        # Putting her at AM (80) and Bob at ST (85) gives 165, the best total.
        eleven = dataset.best_eleven({
            "ST": [("ann", 90.0), ("bob", 85.0)],
            "AM": [("ann", 80.0), ("bob", 30.0)],
        })
        self.assertEqual(eleven, {"ST": ("bob", 85.0), "AM": ("ann", 80.0)})

    def test_each_player_is_used_once_and_an_unplayable_slot_stays_empty(self):
        eleven = dataset.best_eleven({
            "GK": [("cal", 60.0)],
            "DC": [("cal", 70.0), ("dee", 40.0)],
            "WBR": [],
        })
        self.assertNotIn("WBR", eleven)
        self.assertEqual(eleven, {"GK": ("cal", 60.0), "DC": ("dee", 40.0)})
        players = [player for player, _ in eleven.values()]
        self.assertEqual(len(players), len(set(players)))

    def test_a_big_squad_is_still_quick(self):
        options = {f"S{slot}": [(f"p{player}", float((player * 7 + slot * 13) % 100)) for player in range(60)] for slot in range(11)}
        started = time.perf_counter()
        eleven = dataset.best_eleven(options)
        self.assertEqual(len(eleven), 11)
        self.assertEqual(len({player for player, _ in eleven.values()}), 11)
        self.assertLess(time.perf_counter() - started, 5)


class Affordability(unittest.TestCase):
    def test_the_worse_of_fee_and_wage_counts(self):
        self.assertEqual(dataset.worse("yes", "no"), "no")
        self.assertEqual(dataset.worse("no", "stretch"), "no")
        self.assertEqual(dataset.worse("stretch", "yes"), "stretch")
        self.assertEqual(dataset.worse("yes", "yes"), "yes")

    def test_an_unknown_mark_does_not_hide_the_known_one(self):
        self.assertEqual(dataset.worse(None, "stretch"), "stretch")
        self.assertIsNone(dataset.worse(None, None))

    def test_fee_within_budget_but_wage_out_of_reach_is_out_of_reach(self):
        fee = dataset.afford((0.0, 1000.0), 1500.0)
        wage = dataset.afford((2000.0, 3000.0), 1000.0)
        self.assertEqual((fee, wage), ("yes", "no"))
        self.assertEqual(dataset.worse(fee, wage), "no")


def slot(code: str, *ranked: tuple[str, float, str]) -> dict:
    return {"slot": code, "ranked": [{"id": i, "score": s, "source": src} for i, s, src in ranked]}


class Gaps(unittest.TestCase):
    def test_an_empty_slot_comes_first_then_the_biggest_gain(self):
        slots = [
            slot("AMR", ("t1", 70.0, "target"), ("me1", 50.0, "squad")),           # +20
            slot("DC", ("t2", 80.0, "target"), ("me2", 40.0, "squad")),            # +40
            slot("WBR", ("t3", 60.0, "target")),                                   # nobody of yours
            slot("GK", ("me3", 60.0, "squad"), ("t4", 55.0, "target")),            # no target beats him
            slot("ST", ("t5", 90.0, "target"), ("me4", 45.0, "squad")),            # only an out-of-reach target
        ]
        eleven = {"AMR": ("me1", 50.0), "DC": ("me2", 40.0), "GK": ("me3", 60.0), "ST": ("me4", 45.0)}
        marks = {"t1": "stretch", "t2": "yes", "t3": "stretch", "t4": "yes", "t5": "no"}
        rows = dataset.gaps(slots, eleven, marks)
        self.assertEqual([row["slot"] for row in rows], ["WBR", "DC", "AMR"])
        self.assertIsNone(rows[0]["gain"])
        self.assertEqual(rows[0]["target"]["id"], "t3")
        self.assertEqual(rows[1]["gain"], 40.0)

    def test_the_best_target_in_range_is_named_not_the_best_overall(self):
        rows = dataset.gaps([slot("ST", ("far", 90.0, "target"), ("near", 70.0, "target"), ("me", 45.0, "squad"))],
                            {"ST": ("me", 45.0)}, {"far": "no", "near": "stretch"})
        self.assertEqual(rows[0]["target"]["id"], "near")


class Contracts(unittest.TestCase):
    def test_soonest_end_first_then_highest_fit_and_no_contract_last(self):
        squad = [
            {"id": "x", "expires": "30/6/2027"}, {"id": "y", "expires": "30/5/2027"},
            {"id": "z", "expires": "30/5/2027"}, {"id": "w", "expires": "N/A"},
            {"id": "bench", "expires": "30/5/2027"}, {"id": "old", "expires": "30/5/2028"},
        ]
        eleven = {"ST": ("x", 70.0), "AM": ("y", 50.0), "DC": ("z", 60.0), "GK": ("w", 90.0), "DL": ("old", 80.0)}
        result = dataset.contracts(eleven, squad)
        self.assertEqual([row["id"] for row in result["rows"]], ["z", "y", "x", "old", "w"])
        self.assertEqual(result["note"], "3 of 6 end on 30 May 2027")

    def test_a_date_reads_in_words(self):
        self.assertEqual(dataset.date_text("30/5/2027"), "30 May 2027")
        self.assertEqual(dataset.date_text("-"), "No contract")


class StaleNote(unittest.TestCase):
    def test_one_or_more_changed_slots(self):
        self.assertEqual(dataset.stale_note(["DML"]), "Scores for DML still describe the old role, until its profile is redrafted.")
        self.assertEqual(dataset.stale_note(["DML", "ST"]), "Scores for DML and ST still describe the old roles, until their profiles are redrafted.")
        self.assertEqual(dataset.stale_note([]), "")


class FromTheFixture(unittest.TestCase):
    """The game's export of 18 Nov 2026, the data the approved mockups were drawn from."""

    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        shutil.copy(FIXTURE / "data" / "profiles.json", cls.dir / "profiles.json")
        cls.data = cli.build_data(FIXTURE / "exports", cls.dir, 45)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def test_every_target_carries_the_worse_of_its_two_marks(self):
        for target in self.data["targets"]:
            self.assertEqual(target["afford"], dataset.worse(target["affordFee"], target["affordWage"]), target["name"])

    def test_your_best_is_the_best_eleven_player_everywhere(self):
        slots = {s["slot"]: s for s in self.data["slots"]}
        self.assertIsNone(slots["WBR"]["best"])
        dml = slots["DML"]
        spong = next(p for p in self.data["squad"] if p["name"] == "Jack Spong")
        self.assertEqual(dml["best"]["id"], spong["id"])
        self.assertEqual(spong["elevenSlot"], "DML")
        gyamfi = next(p for p in self.data["targets"] if p["name"] == "Junior Gyamfi")
        self.assertEqual(gyamfi["fits"]["DML"]["gain"], round(gyamfi["fits"]["DML"]["score"] - dml["best"]["score"], 1))

    def test_home_lists_and_header(self):
        self.assertEqual([g["slot"] for g in self.data["gaps"][:4]], ["WBR", "DML", "GK", "AML"])
        self.assertEqual(self.data["contracts"]["note"], "17 of 24 end on 30 May 2027")
        self.assertEqual(self.data["clubName"], "Farnham")
        self.assertEqual(self.data["lastExport"], "18 Nov, 09:40")
        self.assertEqual(self.data["staleSlots"], [])

    def test_money_comes_as_numbers_for_the_what_if(self):
        george = next(p for p in self.data["squad"] if p["name"] == "George Alexander")
        self.assertEqual((george["valueLow"], george["valueHigh"], george["wageHigh"]), (3000.0, 30000.0, 800.0))
        self.assertEqual((george["valueText"], george["wageText"]), ("£3K to £30K", "£800 a week"))


if __name__ == "__main__":
    unittest.main()
