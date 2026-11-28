"""Transfer history: one row per deal however many exports hold it, and sums that add up."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from analysis import transfers

COLUMNS = ["date", "player-name", "{club}", "stats-overall-appearances", "goals", "stats-overall-assists", "average-rating", "fee"]


def export(folder: Path, batch: str, suffix: str, club_column: str, rows: list[list[str]]) -> None:
    columns = [{"Id": c.replace("{club}", club_column)} for c in COLUMNS]
    (folder / f"{batch}-RecruitmentTransferHistoryReport{suffix}.json").write_text(
        json.dumps({"screen": "RecruitmentTransferHistoryReport", "columns": columns, "rows": rows}), encoding="utf-8")


class Transfers(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())

    def test_the_same_deal_in_two_exports_is_listed_once_with_the_newest_figures(self) -> None:
        export(self.folder, "20260801-100000", "", "selling-team", [["13/7/2026", "George Alexander", "Hornchurch", "1", "0", "0", "6.19", "£5K"]])
        export(self.folder, "20260901-100000", "", "selling-team", [["13/7/2026", "George Alexander", "Hornchurch", "5", "2", "0", "6.80", "£5K"]])
        season = transfers.build(self.folder, [{"id": "7", "name": "George Alexander"}])[0]
        self.assertEqual(len(season["in"]), 1)
        self.assertEqual((season["in"][0]["apps"], season["in"][0]["rating"], season["in"][0]["id"]), ("5", 6.8, "7"))

    def test_two_deals_each_way_add_up_and_a_blank_fee_is_undisclosed_not_free(self) -> None:
        export(self.folder, "20260801-100000", "", "selling-team", [
            ["13/7/2026", "George Alexander", "Hornchurch", "1", "0", "0", "6.19", "£5K"],
            ["3/8/2026", "Brad Withers", "Free Agent", "0", "0", "0", "-", "£0"]])
        export(self.folder, "20260801-100000", "-2", "buying-team", [
            ["6/7/2026", "Ogo Obi", "Dulwich Hamlet", "0", "0", "0", "-", "£12K"],
            ["13/7/2026", "Owen Dean", "Yeovil", "0 (1)", "0", "0", "-", ""]])
        season = transfers.build(self.folder, [])[0]
        self.assertEqual((season["spent"], season["received"], season["net"], season["undisclosed"]), (5000, 12000, 7000, 1))
        self.assertEqual([row["name"] for row in season["in"]], ["Brad Withers", "George Alexander"])   # newest first
        self.assertEqual([row["feeText"] for row in season["out"]], ["Undisclosed", "£12K"])
        self.assertEqual(season["in"][0]["feeText"], "Free")
        self.assertIsNone(season["out"][0]["id"])

    def test_the_season_is_the_one_the_game_was_showing(self) -> None:
        export(self.folder, "20260801-100000", "", "buying-team", [["28/6/2026", "Harry Cooksley", "Free Agent", "0", "0", "0", "-", "£0"]])
        (self.folder / "20260801-100000-GameVersion-Text.json").write_text(json.dumps({"texts": ["Transfer History", "Season 2026/27"]}), encoding="utf-8")
        self.assertEqual([s["season"] for s in transfers.build(self.folder, [])], ["2026/27"])

    def test_without_the_games_label_a_deal_in_june_belongs_to_the_season_before(self) -> None:
        export(self.folder, "20270801-100000", "", "buying-team", [
            ["28/6/2027", "Harry Cooksley", "Free Agent", "0", "0", "0", "-", "£0"],
            ["2/7/2027", "Ogo Obi", "Dulwich Hamlet", "0", "0", "0", "-", "£0"]])
        self.assertEqual([s["season"] for s in transfers.build(self.folder, [])], ["2027/28", "2026/27"])

    def test_nothing_exported_is_no_seasons(self) -> None:
        self.assertEqual(transfers.build(self.folder, []), [])


if __name__ == "__main__":
    unittest.main()
