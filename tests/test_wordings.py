"""The game's own wordings: '6% reduced X' = 'increased X' at -6, '90% less ...', negative-value lines, stats that
wrap over several lines, reminder text, '— Unscalable Value', properties such as 'Corpse Level'."""
import os, sys, unittest
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk  # noqa: F401
from shrimp import gamedata, itemtext, items, trade
from shrimp.statmatch import StatIndex

TRANSLATIONS = [
    {"ids": ["base_movement_velocity_+%"], "trade_stats": [{"id": "explicit.stat_ms"}, {"id": "implicit.stat_ms"}],
     "English": [{"string": "{0}% increased Movement Speed", "index_handlers": [[]]},
                 {"string": "{0}% reduced Movement Speed", "index_handlers": [["negate"]]}]},
    {"ids": ["power_charge_duration_+%_final"], "trade_stats": [{"id": "explicit.stat_pcd"}],
     "English": [{"string": "{0}% more Power Charge Duration", "index_handlers": [[]]},
                 {"string": "{0}% less Power Charge Duration", "index_handlers": [["negate"]]}]},
    {"ids": ["suppressed_prevent"], "trade_stats": [{"id": "explicit.stat_sup"}],
     "English": [{"string": "Players Prevent +{0}% of Suppressed Spell Damage", "index_handlers": [[]]},
                 {"string": "Players have {0}% to amount of Suppressed Spell Damage Prevented",
                  "index_handlers": [[]]}]},
    {"ids": ["wrap"], "trade_stats": [{"id": "explicit.stat_wrap"}],
     "English": [{"string": "Gain {0}% of Damage as Extra Fire\nwhile you have a Power Charge",
                  "index_handlers": [[]]}]},
]
STATS = [
    {"id": "explicit.stat_ms", "text": "#% increased Movement Speed", "group": "Explicit"},
    {"id": "implicit.stat_ms", "text": "#% increased Movement Speed", "group": "Implicit"},
    {"id": "explicit.stat_pcd", "text": "#% more Power Charge Duration", "group": "Explicit"},
    {"id": "explicit.stat_sup", "text": "Players Prevent +#% of Suppressed Spell Damage", "group": "Explicit"},
    {"id": "explicit.stat_wrap", "text": "Gain #% of Damage as Extra Fire\nwhile you have a Power Charge",
     "group": "Explicit"},
    {"id": "explicit.stat_fire", "text": "+#% to Fire Resistance", "group": "Explicit"},
    {"id": "explicit.stat_rav", "text": "Grants Level # Ravenous", "group": "Explicit"},
]


def index():
    idx = StatIndex(STATS)
    idx.set_aliases(gamedata.build_compact({"stat_translations": TRANSLATIONS})["aliases"])
    return idx


class Aliases(unittest.TestCase):
    def test_negate_handler_read(self):
        self.assertTrue(gamedata._negates({"index_handlers": [["negate"]]}))
        self.assertTrue(gamedata._negates({"index_handlers": [["negate_and_double"]]}))
        self.assertFalse(gamedata._negates({"index_handlers": [[]]}))
        self.assertFalse(gamedata._negates({}))

    def test_aliases_built_per_wording(self):
        al = gamedata.build_compact({"stat_translations": TRANSLATIONS})["aliases"]
        self.assertEqual(al["# reduced movement speed"] if "# reduced movement speed" in al else
                         next(v for k, v in al.items() if "reduced movement speed" in k), [["stat_ms", True, False]])
        self.assertTrue(any(v[0][2] for k, v in al.items() if "extra fire" in k))     # wraps over lines

    def test_old_cache_gets_aliases_without_full_rebuild(self):
        with mock.patch.object(gamedata, "_download", return_value=TRANSLATIONS) as dl, \
                mock.patch.object(gamedata, "_save") as save:
            data = gamedata.add_aliases({"v": gamedata.COMPACT_VERSION, "templates": {}})
        dl.assert_called_once_with("stat_translations.json")
        save.assert_called_once()
        self.assertIn("aliases", data)
        with mock.patch.object(gamedata, "_download") as dl:
            gamedata.add_aliases(data)
        dl.assert_not_called()

    def test_offline_keeps_cache_usable(self):
        with mock.patch.object(gamedata, "_download", side_effect=OSError("offline")):
            data = gamedata.add_aliases({"v": gamedata.COMPACT_VERSION})
        self.assertNotIn("aliases", data)


class Matching(unittest.TestCase):
    def setUp(self):
        self.idx = index()

    def test_reduced_is_negative_increased(self):
        m = self.idx.match("5% reduced Movement Speed", fuzzy=False)
        self.assertEqual((m["id"], m["value"], m["negated"], m["alias"]), ("explicit.stat_ms", -5, True, True))

    def test_less_is_negative_more(self):
        m = self.idx.match("90% less Power Charge Duration", fuzzy=False)
        self.assertEqual((m["id"], m["value"]), ("explicit.stat_pcd", -90))

    def test_negative_value_wording(self):
        m = self.idx.match("Players have -20% to amount of Suppressed Spell Damage Prevented", fuzzy=False)
        self.assertEqual((m["id"], m["value"], m["negated"]), ("explicit.stat_sup", -20, False))

    def test_plain_wording_unchanged(self):
        m = self.idx.match("12% increased Movement Speed", fuzzy=False)
        self.assertEqual((m["id"], m["value"]), ("explicit.stat_ms", 12))
        self.assertFalse(m.get("negated"))

    def test_multiline_only_matches_wrapping_stats(self):
        m = self.idx.match("Gain 10% of Damage as Extra Fire\nwhile you have a Power Charge", fuzzy=False,
                           multiline=True)
        self.assertEqual(m["id"], "explicit.stat_wrap")
        self.assertIsNone(self.idx.match("5% reduced Movement Speed\n+10% to Fire Resistance", fuzzy=False,
                                         multiline=True))

    def test_no_fuzzy_guess_when_asked(self):
        self.assertIsNone(self.idx.match("15% less Damage taken", fuzzy=False))


class Parsing(unittest.TestCase):
    def test_unscalable_marker_and_corpse_level(self):
        p = itemtext.parse("Item Class: Corpses\nRarity: Normal\nPerfect Forest Warrior\n--------\n"
                           "Corpse Level: 70\n--------\nItem Level: 83\n--------\n"
                           "Grants Level 20 Ravenous — Unscalable Value\n")
        self.assertEqual(p["props"].get("Corpse Level"), "70")
        self.assertEqual([m["text"] for m in p["mods"]], ["Grants Level 20 Ravenous"])


class EngineRows(unittest.TestCase):
    def setUp(self):
        from shrimp.engine import Engine

        class UI:
            def post(self, fn, *a): fn(*a)
            def __getattr__(self, n): return lambda *a, **k: None
        self.eng = Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, UI())
        self.eng.stat_idx = index()
        self.eng.pseudo = trade.pseudo_lookup(STATS)
        self.eng.item_idx = items.ItemIndex([{"text": "Lioneye's Remorse", "name": "Lioneye's Remorse",
                                              "type": "Pinnacle Tower Shield", "unique": True,
                                              "category": "armour", "disc": None}])

    def test_unique_lines_all_read(self):
        text = ("Item Class: Shields\nRarity: Unique\nLioneye's Remorse\nPinnacle Tower Shield\n--------\n"
                "Item Level: 80\n--------\n"
                "5(4-6)% reduced Movement Speed\n"
                "Gain 10% of Damage as Extra Fire\nwhile you have a Power Charge\n"
                "(Reminder text about something)\n"
                "+-10% to Fire Resistance\n")
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        st = self.eng.build_state(p, item, how)
        self.assertEqual(st["unmatched_info"], [])
        rows = {r["id"]: r for r in st["rows"] if r.get("kind") == "stat"}
        ms = rows["explicit.stat_ms"]
        self.assertEqual(ms["value"], -5)
        self.assertIn("explicit.stat_wrap", rows)
        from shrimp.ui.tab_price import render_text
        self.assertEqual(render_text(ms), "5% reduced Movement Speed")
        self.assertEqual(render_text({"text": "+#% to Fire Resistance", "value": -10}), "-10% to Fire Resistance")


if __name__ == "__main__":
    unittest.main()
