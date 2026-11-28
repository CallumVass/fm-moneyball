import unittest

from analysis import eleven


def slot(code, position, ip, oop):
    return {"slot": code, "position": position, "inPossession": {"abbreviation": ip, "role": ip},
            "outOfPossession": {"abbreviation": oop, "role": oop}}


def man(pid, name, fits, minutes=900):
    best = max(fits.items(), key=lambda i: i[1], default=(None, None))
    return {"id": pid, "name": name, "rating": 6.9, "minutes": minutes, "bestSlot": best[0], "bestScore": best[1],
            "fits": {code: {"score": score} for code, score in fits.items()}}


def row(picked, name, ip="", oop="", flag=""):
    return {"picked": picked, "name": name, "key": eleven.short(name), "ip": ip, "oop": oop, "flag": flag}


SLOTS = [slot("GK", "GK", "GK", "GK"), slot("AMR", "AM (R)", "IW", "AM"), slot("AML", "AM (L)", "IF", "AM")]


def data(squad):
    return {"slots": SLOTS, "squad": squad}


class ElevenTest(unittest.TestCase):
    def test_names_from_the_squad_list_and_the_tactics_screen_meet(self):
        self.assertEqual(eleven.short("22 | K. Tanner"), eleven.short("Kai Tanner"))
        self.assertEqual(eleven.short("11 | T. Cook-Appiah"), eleven.short("Trae Cook-Appiah"))
        self.assertEqual(eleven.short("10 | S. Lo-Everton"), eleven.short("Sonny Blu Lo-Everton"))

    def test_a_small_gain_does_not_unseat_the_picked_player(self):
        squad = [man("1", "Al Keeper", {"GK": 60}), man("2", "Bo Keeper", {"GK": 62}),
                 man("3", "Cy Wing", {"AMR": 70}), man("4", "Di Wing", {"AML": 70})]
        rows = [row("GK", "1 | A. Keeper", "GK", "GK"), row("AM (R)", "7 | C. Wing", "IW", "AM"), row("AM (L)", "11 | D. Wing", "IF", "AM"),
                row("S1", "13 | B. Keeper")]
        out = eleven.build(data(squad), {"at": "", "rows": rows})
        self.assertEqual([r["verdict"] for r in out["rows"]], ["keep", "keep", "keep"])
        self.assertEqual(out["changes"], [])
        self.assertEqual(out["bench"][0]["slot"], "GK")

    def test_a_clear_gain_is_a_change_and_few_minutes_make_it_a_try(self):
        squad = [man("1", "Al Keeper", {"GK": 50}), man("2", "Bo Keeper", {"GK": 70}),
                 man("3", "Cy Wing", {"AMR": 40}), man("5", "Ed Wing", {"AMR": 80}, minutes=100), man("4", "Di Wing", {"AML": 70})]
        rows = [row("GK", "A. Keeper", "GK", "GK"), row("AM (R)", "C. Wing", "IW", "AM"), row("AM (L)", "D. Wing", "IF", "AM")]
        out = eleven.build(data(squad), {"at": "", "rows": rows})
        by = {r["slot"]: r for r in out["rows"]}
        self.assertEqual((by["GK"]["verdict"], by["GK"]["gain"]), ("change", 20))
        self.assertEqual(by["AMR"]["verdict"], "try")
        self.assertEqual(out["changes"], ["GK", "AMR"])
        self.assertEqual([p["name"] for p in out["leftOut"]], ["Bo Keeper", "Ed Wing"])

    def test_two_starters_swapping_are_judged_as_one_reshuffle(self):
        squad = [man("1", "Al Keeper", {"GK": 60}), man("3", "Cy Wing", {"AMR": 60, "AML": 75}), man("4", "Di Wing", {"AMR": 62, "AML": 52})]
        rows = [row("GK", "A. Keeper", "GK", "GK"), row("AM (R)", "C. Wing", "IW", "AM"), row("AM (L)", "D. Wing", "IF", "AM")]
        out = eleven.build(data(squad), {"at": "", "rows": rows})
        by = {r["slot"]: r for r in out["rows"]}
        self.assertEqual((by["AMR"]["verdict"], by["AMR"]["gain"], by["AMR"]["with"]), ("change", 25, ["AML"]))
        self.assertEqual(by["AML"]["from"], "AMR")

    def test_an_injured_starter_is_out_and_never_suggested(self):
        squad = [man("1", "Al Keeper", {"GK": 80}), man("2", "Bo Keeper", {"GK": 55}),
                 man("3", "Cy Wing", {"AMR": 70}), man("4", "Di Wing", {"AML": 70})]
        rows = [row("GK", "A. Keeper", "GK", "GK", flag="Inj"), row("AM (R)", "C. Wing", "IW", "AM"), row("AM (L)", "D. Wing", "IF", "AM")]
        out = eleven.build(data(squad), {"at": "", "rows": rows})
        self.assertEqual(out["rows"][0]["verdict"], "out")
        self.assertEqual(out["rows"][0]["best"]["name"], "Bo Keeper")

    def test_a_slot_with_nobody_selected_is_empty(self):
        squad = [man("1", "Al Keeper", {"GK": 80}), man("3", "Cy Wing", {"AMR": 70}), man("4", "Di Wing", {"AML": 70})]
        rows = [row("GK", "None Selected", "GK", "GK"), row("AM (R)", "C. Wing", "IW", "AM"), row("AM (L)", "D. Wing", "IF", "AM")]
        out = eleven.build(data(squad), {"at": "", "rows": rows})
        self.assertEqual((out["rows"][0]["verdict"], out["rows"][0]["best"]["name"]), ("empty", "Al Keeper"))
        self.assertEqual(out["changes"], ["GK"])

    def test_a_poor_fit_with_no_better_option_is_not_recommended(self):
        squad = [man("1", "Al Keeper", {"GK": 35}), man("3", "Cy Wing", {"AMR": 70}), man("4", "Di Wing", {"AML": 70})]
        rows = [row("GK", "A. Keeper", "GK", "GK"), row("AM (R)", "C. Wing", "IW", "AM"), row("AM (L)", "D. Wing", "IF", "AM")]
        scene = data(squad)
        scene["gaps"] = [{"slot": "GK", "target": {"id": "9", "score": 71}}]
        out = eleven.build(scene, {"at": "", "rows": rows})
        keeper = out["rows"][0]
        self.assertEqual((keeper["verdict"], keeper["best"], keeper["option"]["name"], keeper["target"]["score"]), ("fix", None, "Al Keeper", 71))
        self.assertEqual(out["changes"], ["GK"])


if __name__ == "__main__":
    unittest.main()
