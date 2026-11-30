"""Testy převodu záznamu z addonu SvedciKronika (runlog.py). python3 -m unittest discover -s tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import runlog  # noqa: E402

FIX = Path(__file__).resolve().parent / "fixtures" / "SvedciKronika.lua"
PARTY = {"players": [{"name": "Kozel", "chars": ["kozel-mourningale"]},
                     {"name": "Zrza", "chars": ["zrza-jegod"]},
                     {"name": "Johnie", "chars": ["johnie-rotking", "johnie-tusklord"]},
                     {"name": "Hora", "chars": ["horaes-velký"]}]}


class LuaParse(unittest.TestCase):
    def test_wow_format(self):
        db = runlog.load_saved(FIX)
        self.assertEqual(db["client"], 11507)
        self.assertEqual(len(db["runs"]), 2)
        self.assertEqual(db["runs"][0]["events"][2]["who"], "Johnie Rotking")

    def test_escapes_and_utf8(self):
        raw = 'X = {\n["a"] = "ř\\"\\\\\\n",\n[1] = 2,\n}\n'.encode("utf-8").decode("latin-1")
        x = runlog._deep(runlog.parse_lua(raw)["X"], runlog.fix_bytes)
        self.assertEqual(x["a"], 'ř"\\\n')
        self.assertEqual(x[1], 2)

    def test_list_and_scalars(self):
        self.assertEqual(runlog.parse_lua("A = {1, -2.5, true, nil, \"x\"}")["A"], [1, -2.5, True, None, "x"])


class Names(unittest.TestCase):
    def test_full_first_and_unknown(self):
        who = runlog.resolver(PARTY)
        self.assertEqual(who("Kozel Mourningale"), "kozel-mourningale")
        self.assertEqual(who("Zrza"), "zrza-jegod")
        self.assertEqual(who("Horaes Velký"), "horaes-velký")
        self.assertEqual(who("Johnie"), "Johnie")          # dvě postavy, křestní nestačí
        self.assertEqual(who("Deviate Raptor"), "Deviate Raptor")


class Summary(unittest.TestCase):
    def setUp(self):
        self.s = runlog.summarize(runlog.load_saved(FIX)["runs"][0], PARTY)

    def test_deaths_and_wipe(self):
        s = self.s
        self.assertEqual(s["dungeon"], "Wailing Caverns")
        self.assertEqual(s["minutes"], 90)
        self.assertEqual(len(s["deaths"]), 3)
        self.assertEqual(s["deaths"][2]["by"], "prostředí: falling")
        self.assertEqual(s["killers"], {"Deviate Raptor": 2, "prostředí: falling": 1})
        self.assertEqual(s["wipes"], [{"t": "0:30", "mob": "Deviate Raptor", "pull_by": "zrza-jegod", "deaths": 3}])
        self.assertEqual(s["pulls_by_player"], {"zrza-jegod": 1})

    def test_cc_res_boss_level(self):
        s = self.s
        self.assertEqual(s["cc_breaks"][0]["by"], "zrza-jegod")
        self.assertEqual(s["res"][0]["by"], "kozel-mourningale")
        self.assertEqual(s["dead_seconds"], {"kozel-mourningale": 153})
        self.assertEqual(s["bosses"][0]["name"], "Lady Anacondra")
        self.assertEqual(s["levels"], [{"t": "16:40", "who": "zrza-jegod", "level": 22}])

    def test_loot_keeps_uncommon_up(self):
        s = self.s
        self.assertEqual([(i["who"], i["item"]) for i in s["loot"]], [("johnie-rotking", "Snakeskin Bag")])
        self.assertEqual(s["needs"][0]["who"], "zrza-jegod")

    def test_loot_line_variants(self):
        link = "|cff1eff00|Hitem:123::::|h[Green Thing]|h|r"
        self.assertEqual(runlog.parse_loot(f"You won: {link}", "Kozel")["who"], "Kozel")
        r = runlog.parse_loot(f"Need Roll - 87 for {link} by Zrza", "Kozel")
        self.assertEqual((r["kind"], r["who"], r["value"]), ("roll", "Zrza", 87))
        self.assertIsNone(runlog.parse_loot("Zrza receives loot: 5 Copper.", "Kozel"))


class Addon02(unittest.TestCase):
    """Záznam z addonu 0.2: smrti i po konci souboje zapisovatele, alive s how."""
    def summarize(self, events):
        run = {"zone": "City of Dalaran", "start": 1795982511, "stop": 1795982511 + 3600, "me": "Kozel-Mourningale",
               "party": {n: {} for n in ("Kozel-Mourningale", "Zrza-Jegod", "Johnie-Rotking", "Horaes-Velký",
                                         "Cildac-Velky")},
               "events": events}
        return runlog.summarize(run, PARTY)

    def test_wipe_by_time_across_calm(self):
        # zapisovatel umře, jeho souboj skončí (calm), ostatní umírají dál bez fight
        s = self.summarize([
            {"e": "pull", "t": 291, "mob": "Dalaran Sorcerer"},
            {"e": "death", "t": 303, "who": "Cildac-Velky", "fight": True},
            {"e": "death", "t": 317, "who": "Kozel-Mourningale", "fight": True},
            {"e": "calm", "t": 318},
            {"e": "death", "t": 340, "who": "Horaes-Velký", "fight": True},
            {"e": "death", "t": 355, "who": "Zrza-Jegod", "fight": True},
            {"e": "death", "t": 900, "who": "Zrza-Jegod"},
        ])
        self.assertEqual(s["wipes"], [{"t": "4:51", "mob": "Dalaran Sorcerer", "pull_by": None, "deaths": 4}])
        self.assertNotIn("_t", s["deaths"][0])

    def test_scattered_deaths_are_no_wipe(self):
        s = self.summarize([{"e": "death", "t": t, "who": w} for t, w in
                            ((100, "Cildac-Velky"), (200, "Kozel-Mourningale"), (300, "Horaes-Velký"),
                             (400, "Zrza-Jegod"))])
        self.assertEqual(s["wipes"], [])

    def test_wipe_without_recent_pull(self):
        s = self.summarize([{"e": "pull", "t": 10, "mob": "Old"}] +
                           [{"e": "death", "t": 900 + i, "who": w} for i, w in
                            enumerate(("Cildac-Velky", "Kozel-Mourningale", "Horaes-Velký", "Zrza-Jegod"))])
        self.assertEqual(s["wipes"], [{"t": "15:00", "mob": None, "pull_by": None, "deaths": 4}])

    def test_alive_res_and_corpse_run(self):
        s = self.summarize([
            {"e": "death", "t": 100, "who": "Horaes-Velký"},
            {"e": "death", "t": 100, "who": "Zrza-Jegod"},
            {"e": "alive", "t": 130, "who": "Horaes-Velký", "dead": 30, "how": "res", "fight": True},
            {"e": "alive", "t": 300, "who": "Zrza-Jegod", "dead": 200, "how": "ghost"},
            {"e": "away", "t": 310}, {"e": "back", "t": 400},
        ])
        self.assertEqual(s["res"], [{"t": "2:10", "who": "horaes-velký", "by": None, "spell": None,
                                     "in_combat": True}])
        self.assertEqual(s["corpse_runs"], {"zrza-jegod": 1})
        self.assertEqual(s["dead_seconds"], {"zrza-jegod": 200, "horaes-velký": 30})


class Main(unittest.TestCase):
    def test_writes_runs_and_skips_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = runlog.RUNS
            runlog.RUNS = Path(tmp)
            try:
                runlog.main([str(FIX)])
            finally:
                runlog.RUNS = old
            files = sorted(p.name for p in Path(tmp).glob("*.json"))
            self.assertEqual(len(files), 1)
            self.assertTrue(files[0].endswith("-wailing-caverns.json"))
            data = json.loads((Path(tmp) / files[0]).read_text(encoding="utf-8"))
            self.assertEqual(data["bosses"][0], {"t": "15:00", "name": "Lady Anacondra"})


if __name__ == "__main__":
    unittest.main()
