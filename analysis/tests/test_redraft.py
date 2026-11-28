"""The profiles follow the tactic: a changed role, instruction or formation is redrafted, nothing else is."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from analysis import cli, profiles, tactic as tactic_module

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "base"
PITCH = "20261118-094012-Tactic.json"


class Scene(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        shutil.copytree(FIXTURE / "exports", self.dir / "exports")
        (self.dir / "data").mkdir()
        shutil.copy(FIXTURE / "data" / "profiles.json", self.dir / "data" / "profiles.json")
        self.exports, self.data = self.dir / "exports", self.dir / "data"
        self.asked = []

    def edit(self, name, change):
        file = self.exports / name
        snapshot = json.loads(file.read_text(encoding="utf-8-sig"))
        change(snapshot)
        file.write_text(json.dumps(snapshot), encoding="utf-8")

    def fake_draft(self, tactic, model, only=None, saved=None):
        """Stands in for the Claude call: every drafted slot gets one recognisable weight."""
        self.asked.append(only)
        kept = {slot["slot"]: slot for slot in (saved or {}).get("slots", [])}
        slots = []
        for slot in tactic["slots"]:
            if only is not None and slot["slot"] not in only:
                slots.append(kept[slot["slot"]])
                continue
            slots.append({"slot": slot["slot"], "position": slot["position"], "inPossession": slot["inPossession"]["role"],
                          "outOfPossession": slot["outOfPossession"]["role"], "summary": "Redrafted.",
                          "weights": {"chalkboard-stats-tackles-completed-per90": 7}, "rationale": "Test."})
        return {"tactic": tactic["name"], "basis": profiles.basis(tactic), "slots": slots}, 0.01

    def redraft(self):
        return cli.Redraft(self.exports, self.data, draft=self.fake_draft, team_draft=self.fake_team)

    @staticmethod
    def fake_team(tactic, stats, model):
        """Stands in for the Claude call that drafts what the tactic expects of each team figure."""
        return {s["label"]: {"label": s["label"], "better": "high", "expected": "around", "matters": 5, "why": "Test."} for s in stats}, 0.0

    def saved(self):
        return json.loads((self.data / "profiles.json").read_text(encoding="utf-8"))

    def tactic(self):
        return tactic_module.merge(tactic_module.load_snapshots(self.exports))


class NothingChanged(Scene):
    def test_no_draft_and_the_page_fills(self):
        self.assertEqual(self.redraft().run(), 0.0)
        self.assertEqual(self.asked, [])
        data = cli.build_data(self.exports, self.data, 45, self.redraft())
        self.assertNotIn("empty", data)
        self.assertEqual(data["staleSlots"], [])

    def test_old_profiles_take_todays_instructions_as_theirs(self):
        saved = self.saved()
        saved.pop("basis", None)
        (self.data / "profiles.json").write_text(json.dumps(saved), encoding="utf-8")
        self.assertEqual(self.redraft().run(), 0.0)
        self.assertEqual(self.saved()["basis"], profiles.basis(self.tactic()))


class RoleChanged(Scene):
    def setUp(self):
        super().setUp()
        self.redraft().run()  # records the basis
        self.edit(PITCH, lambda s: next(x for x in s["slots"] if x["slot"] == "DML").update(inPossessionRole="DLP"))

    def test_only_that_slot_is_redrafted(self):
        before = {slot["slot"]: slot for slot in self.saved()["slots"]}
        self.redraft().run()
        self.assertEqual(self.asked, [["DML"]])
        after = {slot["slot"]: slot for slot in self.saved()["slots"]}
        self.assertEqual(after["DML"]["summary"], "Redrafted.")
        self.assertEqual(after["DML"]["inPossession"], "Deep-Lying Playmaker")
        self.assertEqual({code: slot for code, slot in after.items() if code != "DML"},
                         {code: slot for code, slot in before.items() if code != "DML"})
        self.assertEqual(profiles.outdated(self.tactic(), self.saved()), ([], ""))

    def test_without_redrafting_the_page_warns_and_keeps_its_scores(self):
        data = cli.build_data(self.exports, self.data, 45)
        self.assertEqual(data["staleSlots"], ["DML"])
        self.assertIn("DML", data["staleNote"])


class InstructionChanged(Scene):
    def setUp(self):
        super().setUp()
        self.redraft().run()
        changed = []

        def change(snapshot):
            for item in snapshot.get("instructions") or []:
                if not changed:
                    item["value"] = "Something Else"
                    changed.append(item["instruction"])
        for path in sorted(self.exports.glob("*-Tactic.json")):
            if not changed:
                self.edit(path.name, change)
        self.assertTrue(changed)

    def test_every_slot_is_redrafted(self):
        need, why = profiles.outdated(self.tactic(), self.saved())
        self.assertEqual(len(need), 11)
        self.assertIn("every slot", why)
        self.redraft().run()
        self.assertEqual(self.asked, [None])
        self.assertTrue(all(slot["summary"] == "Redrafted." for slot in self.saved()["slots"]))

    def test_without_redrafting_the_warning_names_the_instructions(self):
        data = cli.build_data(self.exports, self.data, 45)
        self.assertIn("still describe the old tactic", data["staleNote"])


class FormationChanged(Scene):
    def setUp(self):
        super().setUp()
        self.redraft().run()
        self.edit(PITCH, lambda s: next(x for x in s["slots"] if x["slot"] == "DC").update(slot="AMC"))

    def test_the_new_slot_is_drafted_and_the_dropped_one_goes(self):
        need, why = profiles.outdated(self.tactic(), self.saved())
        self.assertEqual(need, ["AMC"])
        self.assertIn("formation changed", why)
        self.redraft().run()
        codes = [slot["slot"] for slot in self.saved()["slots"]]
        self.assertIn("AMC", codes)
        self.assertNotIn("DC", codes)
        self.assertNotIn("empty", cli.build_data(self.exports, self.data, 45, self.redraft()))

    def test_the_page_says_it_is_working_instead_of_failing(self):
        redraft = self.redraft()
        redraft.QUIET = 0
        data = cli.build_data(self.exports, self.data, 45, redraft)
        self.assertTrue(data["empty"])
        self.assertEqual(data["drafting"]["title"], "Your tactic changed")
        redraft.thread.join(10)
        self.assertNotIn("empty", cli.build_data(self.exports, self.data, 45, redraft))

    def test_a_failed_draft_is_reported_and_not_hammered(self):
        def broken(*args, **kwargs):
            raise RuntimeError("claude exited with 1")
        redraft = cli.Redraft(self.exports, self.data, draft=broken, team_draft=self.fake_team)
        redraft.QUIET = 0
        cli.build_data(self.exports, self.data, 45, redraft)
        redraft.thread.join(10)
        first = redraft.changes
        data = cli.build_data(self.exports, self.data, 45, redraft)
        self.assertEqual(data["drafting"]["title"], "The new profiles could not be drafted")
        self.assertIn("claude exited with 1", data["drafting"]["text"])
        self.assertEqual(redraft.changes, first)  # no second attempt straight away

    def test_switched_off_it_asks_for_profiles(self):
        data = cli.build_data(self.exports, self.data, 45)
        self.assertEqual(data["missing"], ["profiles"])


class FirstTime(Scene):
    def test_profiles_are_drafted_without_a_command(self):
        (self.data / "profiles.json").unlink()
        redraft = self.redraft()
        redraft.QUIET = 0
        data = cli.build_data(self.exports, self.data, 45, redraft)
        self.assertEqual(data["drafting"]["title"], "Reading your tactic")
        redraft.thread.join(10)
        self.assertEqual(self.asked, [None])
        self.assertNotIn("empty", cli.build_data(self.exports, self.data, 45, redraft))


if __name__ == "__main__":
    unittest.main()


class GoingBack(Scene):
    """Change to another setup, then back: the first setup's profiles return without a draft."""

    def to(self, role):
        self.edit(PITCH, lambda s: next(x for x in s["slots"] if x["slot"] == "DML").update(inPossessionRole=role))

    def test_the_old_profiles_come_back_untouched(self):
        self.redraft().run()
        original = self.saved()
        self.to("DLP")
        self.redraft().run()
        self.assertEqual(self.asked, [["DML"]])
        self.to("DM")
        self.assertEqual(self.redraft().run(), 0.0)
        self.assertEqual(self.asked, [["DML"]])  # nothing more was drafted
        self.assertEqual(self.saved()["slots"], original["slots"])
        self.to("DLP")
        self.redraft().run()
        self.assertEqual(self.asked, [["DML"]])  # and the second setup is remembered too
        self.assertEqual(next(s for s in self.saved()["slots"] if s["slot"] == "DML")["summary"], "Redrafted.")

    def test_the_tactic_screen_lists_both_with_the_one_in_use_first(self):
        self.redraft().run()
        self.to("DLP")
        self.redraft().run()
        rows = cli.build_data(self.exports, self.data, 45, self.redraft())["setups"]
        self.assertEqual([row["current"] for row in rows], [True, False])
        self.assertTrue(all(row["style"] == "Direct Counter-Attack, Cautious" for row in rows))
