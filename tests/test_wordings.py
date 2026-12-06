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


class Derived(unittest.TestCase):
    def setUp(self):
        db = STATS + [
            {"id": "explicit.stat_block", "text": "+#% Chance to Block (Shields)", "group": "Explicit"},
            {"id": "explicit.effect_ge", "text": "Socketed Gems are Supported by Level # Greater Spell Echo Support",
             "group": "Explicit"},
            {"id": "explicit.effect_ice", "text": "Grants Level # Icestorm", "group": "Explicit"},
            {"id": "explicit.stat_thorns", "text": "Rare Monsters have Elemental Thorns reflecting # Elemental Damage",
             "group": "Explicit"},
            {"id": "explicit.stat_leech", "text": "#% of Damage Leeched as Life", "group": "Explicit"}]
        tr = TRANSLATIONS + [
            {"ids": ["thorns"], "trade_stats": [{"id": "explicit.stat_thorns"}],
             "English": [{"string": "Rare Monsters have [ElementalThorns|Elemental Thorns] reflecting {0} Elemental "
                                    "Damage", "index_handlers": [[]]}]},
            {"ids": ["sockets"], "English": [{"string": "Has one socket of each colour", "index_handlers": []}]},
            {"ids": ["spell_leech"], "English": [{"string": "{0}% of Spell Damage Leeched as Life",
                                                  "index_handlers": [[]]}]}]
        self.idx = StatIndex(db)
        self.idx.set_aliases(gamedata.build_compact({"stat_translations": tr})["aliases"])

    def test_site_tag_skill_and_support_wordings(self):
        self.assertEqual(self.idx.match("+6% Chance to Block", fuzzy=False)["id"], "explicit.stat_block")
        self.assertEqual(self.idx.match("Socketed Gems are Supported by Level 1 Greater Spell Echo",
                                        fuzzy=False)["id"], "explicit.effect_ge")
        self.assertEqual(self.idx.match("Grants Level 1 Icestorm Skill", fuzzy=False)["id"], "explicit.effect_ice")

    def test_markup_resolved(self):
        m = self.idx.match("Rare Monsters have Elemental Thorns reflecting 1200 Elemental Damage", fuzzy=False)
        self.assertEqual((m["id"], m["value"]), ("explicit.stat_thorns", 1200))

    def test_known_without_trade_stat_is_not_guessed(self):
        self.assertTrue(self.idx.not_on_trade("Has one socket of each colour"))
        self.assertTrue(self.idx.not_on_trade("1% of Spell Damage Leeched as Life"))     # fuzzy would say 'Damage'
        self.assertFalse(self.idx.not_on_trade("5% reduced Movement Speed"))
        self.assertFalse(self.idx.not_on_trade("Some line nobody knows"))


class Choosing(unittest.TestCase):
    """Several trade stats for one line: which one (or which ones) to search."""
    DB = [
        {"id": "explicit.stat_dex10", "text": "#% increased Attack Speed per 10 Dexterity", "group": "Explicit"},
        {"id": "explicit.stat_dex25", "text": "#% increased Attack Speed per 25 Dexterity", "group": "Explicit"},
        {"id": "explicit.stat_staff", "text": "+#% Chance to Block Attack Damage while wielding a Staff",
         "group": "Explicit"},
        {"id": "explicit.stat_staves", "text": "+#% Chance to Block Attack Damage while wielding a Staff (Staves)",
         "group": "Explicit"},
        {"id": "explicit.stat_sup_a", "text": "+#% chance to Suppress Spell Damage", "group": "Explicit"},
        {"id": "explicit.stat_sup_b", "text": "+#% chance to Suppress Spell Damage", "group": "Explicit"},
        {"id": "fractured.stat_sup_a", "text": "+#% chance to Suppress Spell Damage", "group": "Fractured"},
        {"id": "explicit.stat_blk", "text": "#% Chance to Block Attack Damage", "group": "Explicit"},
        {"id": "explicit.stat_blk_plus", "text": "+#% Chance to Block Attack Damage", "group": "Explicit"},
        {"id": "explicit.stat_ev", "text": "+# to Evasion Rating", "group": "Explicit"},
        {"id": "explicit.stat_ev_local", "text": "+# to Evasion Rating (Local)", "group": "Explicit"}]

    def setUp(self):
        from shrimp.statmatch import MatchCtx
        self.idx, self.Ctx = StatIndex(self.DB), MatchCtx

    def test_fixed_numbers_in_the_text_decide(self):
        self.assertEqual(self.idx.match("2% increased Attack Speed per 10 Dexterity")["id"], "explicit.stat_dex10")
        self.assertEqual(self.idx.match("2% increased Attack Speed per 25 Dexterity")["id"], "explicit.stat_dex25")

    def test_site_class_tag_on_its_class_only(self):
        staff = self.Ctx(True, False, "explicit", "Staves")
        self.assertEqual(self.idx.match("+20% Chance to Block Attack Damage while wielding a Staff", staff)["id"],
                         "explicit.stat_staves")
        amulet = self.Ctx(False, False, "explicit", "Amulets")
        self.assertEqual(self.idx.match("+2% Chance to Block Attack Damage while wielding a Staff", amulet)["id"],
                         "explicit.stat_staff")

    def test_sign_tells_two_stats_apart(self):
        self.assertEqual(self.idx.match("6% Chance to Block Attack Damage")["id"], "explicit.stat_blk")
        self.assertEqual(self.idx.match("+6% Chance to Block Attack Damage")["id"], "explicit.stat_blk_plus")

    def test_weapon_evasion_is_global(self):
        claw = self.Ctx(True, False, "explicit", "Claws")
        self.assertEqual(self.idx.match("+1287 to Evasion Rating", claw)["id"], "explicit.stat_ev")
        boots = self.Ctx(False, True, "explicit", "Boots")
        self.assertEqual(self.idx.match("+80 to Evasion Rating", boots)["id"], "explicit.stat_ev_local")

    def test_twins_are_searched_together(self):
        from shrimp.filters import any_of
        m = self.idx.match("+12% chance to Suppress Spell Damage")
        other = "explicit.stat_sup_b" if m["id"] == "explicit.stat_sup_a" else "explicit.stat_sup_a"
        self.assertEqual(m["twins"], {"Explicit": [other]})
        self.assertNotIn(other, m["variants"].values())                 # a twin is not a form of the stat
        ids = any_of(m["id"], "Explicit", m["variants"], m["twins"], unique=True)
        self.assertEqual(sorted(ids), sorted([m["id"], other]))       # uniques too: either listing is the item
        self.assertIsNone(any_of("explicit.x", "Explicit", {"Explicit": "explicit.x"}, {}, unique=True))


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

    def test_rare_icon_only_from_a_listing_of_the_same_base(self):
        st = {"item": {"type": "Citrine Amulet"}, "parsed": {"base": "Citrine Amulet"}, "rarity": "rare"}
        res = {"icon": "jade.png", "listings": [{"icon": "jade.png", "base": "Jade Amulet"},
                                                 {"icon": "citrine.png", "base": "Citrine Amulet"}]}
        self.assertEqual(self.eng._listing_icon(st, res), "citrine.png")
        other = {"icon": "onyx.png", "listings": [{"icon": "onyx.png", "base": "Onyx Amulet"}]}
        self.assertEqual(self.eng._listing_icon(st, other), "citrine.png")      # remembered from before
        self.eng._base_icons.clear()
        self.assertIsNone(self.eng._listing_icon(st, other))                    # never another base's picture
        bulk = {"icon": "chaos.png", "listings": [{"icon": "chaos.png"}]}
        self.assertEqual(self.eng._listing_icon({"item": {}, "parsed": {}, "rarity": "currency"}, bulk), "chaos.png")

    def test_wrapped_reminder_and_unsearchable_lines(self):
        self.eng.stat_idx.set_aliases(gamedata.build_compact({"stat_translations": TRANSLATIONS + [
            {"ids": ["sockets"], "English": [{"string": "Has one socket of each colour", "index_handlers": []}]}]})
            ["aliases"])
        text = ("Item Class: Shields\nRarity: Unique\nLioneye's Remorse\nPinnacle Tower Shield\n--------\n"
                "Item Level: 80\n--------\n"
                "12% increased Movement Speed\n"
                "(Reminder text that wraps\nover a second line about Fire Resistance)\n"
                "Has one socket of each colour\n")
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        st = self.eng.build_state(p, item, how)
        self.assertEqual(st["unmatched"], [])
        self.assertEqual(st["unsearchable"], ["Has one socket of each colour"])
        self.assertEqual([r["id"] for r in st["rows"] if r.get("kind") == "stat"], ["explicit.stat_ms"])


if __name__ == "__main__":
    unittest.main()
