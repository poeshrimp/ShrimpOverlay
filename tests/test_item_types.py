"""Every kind of item prices: currency, fragments, Threads, maps, gems (transfigured too), jewels (abyss, cluster,
timeless, Watcher's Eye), flasks, tinctures, every equipment slot, uniques (Foulborn too), heist and logbooks.
Plus the per-type default ticks (`filters.item_rules`) and the query shapes the trade site needs for them."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import samples_types as S
from shrimp import items, itemtext, trade
from shrimp.filters import build_chips, item_rules, area_bracket, norm_text, INFLUENCE_STATS
from shrimp.statmatch import merge_hybrids

DB = [
    {"text": "Map", "name": "", "type": "Map", "unique": False, "category": "maps", "disc": "map"},
    {"text": "Blighted Map", "name": "", "type": "Map", "unique": False, "category": "maps", "disc": "blighted"},
    {"text": "Kinetic Blast", "name": "", "type": "Kinetic Blast", "unique": False, "category": "gems", "disc": None},
    {"text": "Kinetic Blast of Clustering", "name": "", "type": "Kinetic Blast", "unique": False,
     "category": "gems", "disc": "alt_x"},
    {"text": "Headhunter Leather Belt", "name": "Headhunter", "type": "Leather Belt", "unique": True,
     "category": "accessories", "disc": None},
    {"text": "Leather Belt", "name": "", "type": "Leather Belt", "unique": False, "category": "accessories",
     "disc": None},
    {"text": "Breach Thread", "name": "", "type": "Breach Thread", "unique": False, "category": "maps", "disc": None},
]


def parse(name):
    p = itemtext.parse(S.ALL[name])
    assert p["ok"], (name, p["error"])
    return p


def stat(text, value=None, **kw):
    r = {"kind": "stat", "text": text, "value": value, "enabled": True, "min": value, "min_default": value,
         "max": None, "id": kw.pop("id", "explicit.x"), "group": kw.pop("group", "Explicit")}
    r.update(kw)
    return r


class EveryItemParses(unittest.TestCase):
    def test_every_sample_parses_with_class_and_rarity(self):
        for name, text in S.ALL.items():
            with self.subTest(name):
                p = itemtext.parse(text)
                self.assertTrue(p["ok"], p["error"])
                self.assertTrue(p["item_class"])
                self.assertTrue(p["rarity"])
                self.assertTrue(p["base"] or p["name"])
                itemtext.to_ctx(p)                                  # never raises

    def test_map_tier_from_the_name(self):
        p = parse("MAP_RARE")
        self.assertEqual((p["base"], p["map_tier"]), ("Map (Tier 16)", 16))

    def test_area_level_for_logbooks_and_contracts(self):
        for name in ("LOGBOOK", "HEIST_CONTRACT"):
            with self.subTest(name):
                self.assertTrue(parse(name).get("area_level"))
        self.assertEqual(area_bracket(80), 78)
        self.assertEqual(area_bracket(83), 83)
        self.assertIsNone(area_bracket(60))
        self.assertIsNone(area_bracket(None))

    def test_foulborn_flag(self):
        self.assertIn("foulborn", parse("UNIQUE_FOULBORN")["flags"])


class Resolve(unittest.TestCase):
    def setUp(self):
        self.idx = items.ItemIndex(DB)

    def test_new_and_old_map_names_are_the_generic_map(self):
        for name in ("MAP_RARE", "MAP_OLD"):
            with self.subTest(name):
                ent, how = self.idx.resolve(parse(name))
                self.assertEqual((ent["type"], ent["disc"]), ("Map", "map"))

    def test_transfigured_gem_keeps_its_discriminator(self):
        ent, _ = self.idx.resolve(parse("GEM_TRANSFIGURED"))
        self.assertEqual((ent["type"], ent["disc"]), ("Kinetic Blast", "alt_x"))

    def test_foulborn_unique_is_the_unique_itself(self):
        ent, how = self.idx.resolve(parse("UNIQUE_FOULBORN"))
        self.assertEqual((ent["name"], how), ("Headhunter", "unique"))

    def test_thread(self):
        ent, _ = self.idx.resolve(parse("THREAD"))
        self.assertEqual(ent["type"], "Breach Thread")

    def test_old_cache_without_discriminators_is_refetched(self):
        self.assertTrue(items.usable_cache(DB))
        self.assertFalse(items.usable_cache([{"text": "Map", "type": "Map"}]))
        self.assertFalse(items.usable_cache([]))
        self.assertEqual(items.parse_items({"result": [{"label": "Gems", "entries": [
            {"type": "Kinetic Blast", "text": "Kinetic Blast of Clustering", "disc": "alt_x"}]}]})[0]["disc"], "alt_x")


class OriginatorMap(unittest.TestCase):
    """An Originator map (T16.5) is priced as one: its implicit stays ticked, every other map modifier does not."""

    def rows(self):
        return [{"kind": "stat", "id": "implicit.stat_2696470877", "enabled": False,
                 "text": "Area is Influenced by the Originator's Memories"},
                {"kind": "stat", "id": "explicit.stat_hexproof", "enabled": True, "text": "Monsters are Hexproof"}]

    def test_implicit_ticked(self):
        from shrimp.filters import item_rules
        rows = item_rules(self.rows(), {"type": "Map", "unique": False}, {"item_class": "Maps"}, "rare")
        self.assertEqual([r["enabled"] for r in rows], [True, False])

    def test_keeps_the_originator_art(self):
        from shrimp import engine
        art = "https://web.poecdn.com/gen/image/x/y/Map.png?mm=1"
        state = {"category": "maps", "rows": self.rows(), "ctx": {"map_tier": 16}, "item": {"type": "Map"}}
        eng = engine.Engine.__new__(engine.Engine)
        eng._icon_source = lambda st, hit: art
        orig = engine.gameicons.is_originator
        engine.gameicons.is_originator = lambda u: True
        try:
            self.assertEqual(eng._icon_for(state, None), art)
            state["rows"] = self.rows()[1:]                    # a plain map: never the Originator picture
            self.assertNotEqual(eng._icon_for(state, None), art)
        finally:
            engine.gameicons.is_originator = orig


class Chips(unittest.TestCase):
    def chips(self, name, item=None):
        p = parse(name)
        return {c["key"]: c for c in build_chips(item or {"unique": False}, itemtext.to_ctx(p), None)}

    def test_eldritch_ids(self):
        c = self.chips("BELT_ELDRITCH")
        self.assertEqual((c["exarch"]["fid"], c["eater"]["fid"]), ("searing_item", "tangled_item"))

    def test_influence_is_a_stat_chip(self):
        c = self.chips("SHIELD_INFLUENCED")
        self.assertTrue(c["crusader"]["stat"])
        self.assertEqual(c["crusader"]["fid"], INFLUENCE_STATS["crusader"])

    def test_plain_maps_exclude_blighted(self):
        c = self.chips("MAP_RARE")
        self.assertEqual((c["blighted"]["fid"], c["blighted"]["value"]), ("map_blighted", {"option": "false"}))

    def test_foulborn_chip(self):
        c = self.chips("UNIQUE_FOULBORN", {"unique": True, "name": "Headhunter"})
        self.assertEqual(c["foulborn"]["fid"], "mutated")

    def test_white_base_ticks_item_level(self):
        c = self.chips("NORMAL_BASE", {"unique": False, "category": "armour"})
        ilvl = next(v for k, v in c.items() if v.get("fid") == "ilvl")
        self.assertTrue(ilvl["enabled"])


class Query(unittest.TestCase):
    def test_option_stats_are_sent_as_options(self):
        self.assertEqual(trade.stat_filter("enchant.stat_3948993189|12", {"min": 1}),
                         {"id": "enchant.stat_3948993189", "value": {"option": 12}, "disabled": False})
        self.assertEqual(trade.stat_filter("explicit.stat_1", {"min": 5}),
                         {"id": "explicit.stat_1", "value": {"min": 5}, "disabled": False})

    def test_influence_chip_becomes_a_stat_filter(self):
        chip = {"key": "crusader", "label": "Crusader", "group": "stats", "fid": INFLUENCE_STATS["crusader"],
                "value": {}, "enabled": True, "stat": True}
        q = trade.build_query({"unique": False, "type": "Archon Kite Shield"}, [], [chip], "L",
                              {"category": "armour.shield"})["query"]
        ids = [f["id"] for g in q["stats"] for f in g["filters"]]
        self.assertIn(INFLUENCE_STATS["crusader"], ids)
        self.assertNotIn("stats", q["filters"])


class Hybrids(unittest.TestCase):
    def test_hybrid_phys_is_added_to_the_plain_line(self):
        a = {"id": "explicit.phys", "group": "Explicit", "value": 177.0, "rolls": [(177, 170, 179)], "tier": 1,
             "tier_shown": 'T1 "Merciless"'}
        b = {"id": "explicit.phys", "group": "Explicit", "value": 70.0, "rolls": [(70, 65, 74)], "tier": 2,
             "tier_shown": 'T2 "Dictator\'s"'}
        out = merge_hybrids([a, b])
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["value"], out[0]["rolls"], out[0]["tier"]), (247.0, [(247, 235, 253)], 1))

    def test_option_stats_are_not_added(self):
        a = {"id": "explicit.x|1", "group": "Explicit", "value": 1.0}
        self.assertEqual(len(merge_hybrids([a, dict(a)])), 2)


class Rules(unittest.TestCase):
    def test_unique_line_by_line(self):
        rows = [{"kind": "pseudo", "enabled": True, "text": "+# total maximum Life", "value": 120},
                {"kind": "equip", "equip": "es", "enabled": True},
                stat("+# to maximum Life", 60.0, folded=True, range=(50, 70)),
                stat("+# to Strength", 50.0, range=None)]
        item_rules(rows, {"unique": True, "name": "X"}, {"advanced": True}, "unique")
        self.assertEqual([r["enabled"] for r in rows], [False, False, True, False])
        self.assertTrue(rows[3]["fixed"])                           # no range: the same on every copy

    def test_weapon_local_lines_are_inside_dps(self):
        rows = [{"kind": "equip", "equip": "dps", "enabled": True},
                stat("#% increased Physical Damage", 247.0),
                stat("Adds # to # Fire Damage", 30.0),
                stat("+# to Level of Socketed Bow Gems", 1.0, group="Implicit"),
                stat("+# to Accuracy Rating", 175.0)]
        item_rules(rows, {"category": "weapons"}, {}, "rare")
        self.assertEqual([r["enabled"] for r in rows], [True, False, False, True, True])

    def test_norm_text(self):
        self.assertEqual(norm_text("+12.5% increased Physical Damage"), "# increased physical damage")

    def test_white_base_is_only_the_base(self):
        rows = [{"kind": "equip", "equip": "ar", "enabled": True}, stat("+#% to all Elemental Resistances", 12.0)]
        item_rules(rows, {"category": "armour"}, {}, "normal")
        self.assertFalse(any(r["enabled"] for r in rows))

    def test_timeless_seed_is_exact(self):
        rows = [stat("Bathed in the blood of # sacrificed in the name of Kaom", 18000.0,
                     id="explicit.pseudo_timeless_jewel_kaom"),
                stat("Passives in radius are Conquered by the Karui", None)]
        item_rules(rows, {"unique": True, "name": "Lethal Pride"}, {}, "unique")
        self.assertEqual((rows[0]["enabled"], rows[0]["min"], rows[0]["max"]), (True, 18000.0, 18000.0))
        self.assertFalse(rows[1]["enabled"])

    def test_cluster_jewel(self):
        rows = [{"kind": "pseudo", "enabled": True, "text": "x", "value": 1},
                stat("Adds # Passive Skills", 8.0, id="enchant.count", group="Enchant"),
                stat("Added Small Passive Skills grant: 12% increased Fire Damage", None,
                     id="enchant.stat_3948993189|12", group="Enchant"),
                stat("1 Added Passive Skill is Prismatic Heart", 1.0),
                stat("Added Small Passive Skills also grant: +5 to Strength", 5.0)]
        item_rules(rows, {"category": "jewels"}, {"item_class": "Jewels", "base": "Large Cluster Jewel"}, "rare")
        self.assertEqual([r["enabled"] for r in rows], [False, True, True, True, False])
        self.assertEqual(rows[1]["max"], 8.0)                       # fewer passives = better
        self.assertIsNone(rows[3]["min"])

    def test_maps_and_logbooks_skip_mods(self):
        for cls in ("Maps", "Expedition Logbooks", "Contracts"):
            with self.subTest(cls):
                rows = [stat("Monsters deal #% extra Physical Damage as Fire", 90.0)]
                item_rules(rows, {"category": "maps"}, {"item_class": cls, "base": "x"}, "rare")
                self.assertFalse(rows[0]["enabled"])


class ExchangeIds(unittest.TestCase):
    def test_plain_maps_trade_by_tier_on_the_exchange(self):
        from shrimp.engine import Engine
        eng = Engine.__new__(Engine)
        eng.static = {"map (tier 16)": {"id": "map-tier-16"}}
        st = {"parsed": {"map_tier": 16, "rarity": "Normal", "flags": []}}
        self.assertEqual(eng._exchange_id({"text": "Map"}, st), "map-tier-16")
        st["parsed"]["rarity"] = "Rare"                             # rare maps are priced by their mods
        self.assertIsNone(eng._exchange_id({"text": "Map"}, st))
        st["parsed"].update(rarity="Normal", flags=["blighted"])
        self.assertIsNone(eng._exchange_id({"text": "Map"}, st))


class OpenAffixes(unittest.TestCase):
    LOOKUP = {"empty prefix": ("pseudo.pseudo_number_of_empty_prefix_mods", "# Empty Prefix Modifiers"),
              "empty suffix": ("pseudo.pseudo_number_of_empty_suffix_mods", "# Empty Suffix Modifiers")}

    def rows(self, name, item, rarity="rare", lookup=None):
        from shrimp.filters import empty_affix_rows
        return {r["id"].split("_")[-2]: r for r in
                empty_affix_rows(item, parse(name), rarity, self.LOOKUP if lookup is None else lookup)}

    def test_headers_are_counted_once_per_modifier(self):
        p = parse("BELT_ELDRITCH")
        self.assertEqual(p["affix_count"], {"prefix": 1, "suffix": 2})
        bow = parse("BOW_6L")                                 # the hybrid phys / accuracy prefix is one header
        self.assertLessEqual(bow["affix_count"]["prefix"], 3)

    def test_open_slots_offered_unticked(self):
        r = self.rows("BELT_ELDRITCH", {"category": "accessories"})
        self.assertEqual((r["prefix"]["value"], r["suffix"]["value"]), (2, 1))
        self.assertFalse(r["prefix"]["enabled"])
        self.assertEqual(r["prefix"]["min_default"], 2)
        self.assertEqual(r["prefix"]["section"], "Open affixes")

    def test_nothing_when_it_cannot_matter(self):
        self.assertEqual(self.rows("BELT_ELDRITCH", {"category": "accessories", "unique": True}), {})
        self.assertEqual(self.rows("BELT_ELDRITCH", {"category": "maps"}), {})
        self.assertEqual(self.rows("BELT_ELDRITCH", {"category": "accessories"}, lookup={}), {})  # stat unknown
        p = parse("BELT_ELDRITCH")
        p["flags"].add("corrupted")
        from shrimp.filters import empty_affix_rows
        self.assertEqual(empty_affix_rows({"category": "accessories"}, p, "rare", self.LOOKUP), [])

    def test_jewels_hold_two_magic_one(self):
        from shrimp.filters import max_affixes
        self.assertEqual(max_affixes({"category": "jewels"}, {"item_class": "Jewels"}, "rare"), 2)
        self.assertEqual(max_affixes({"category": "jewels"}, {"item_class": "Abyss Jewels"}, "rare"), 2)
        self.assertEqual(max_affixes({"category": "armour"}, {"item_class": "Helmets"}, "rare"), 3)
        self.assertEqual(max_affixes({"category": "armour"}, {"item_class": "Helmets"}, "magic"), 1)
        self.assertIsNone(max_affixes({"category": "armour"}, {"item_class": "Helmets"}, "normal"))

    def test_magic_items_do_not_tick_their_open_slot(self):
        from shrimp.filters import build_filters
        p = parse("BELT_ELDRITCH")
        p["affix_count"] = {"prefix": 0, "suffix": 1}       # a magic belt with one suffix: its prefix is open
        rows = build_filters({"category": "accessories"}, [], self.LOOKUP, rarity="magic", parsed=p)
        self.assertTrue(rows)
        self.assertFalse(any(r["enabled"] for r in rows if r.get("open_affix")))


class Presets(unittest.TestCase):
    def rows(self):
        return [{"kind": "stat", "value": 95.0, "min": 85, "max": None},
                {"kind": "pseudo", "value": 37, "min": 33, "max": None},
                {"kind": "stat", "value": -12.0, "min": -12, "max": None},
                {"kind": "stat", "value": 8.0, "min": None, "max": 8.0},          # cluster: fewer passives is better
                {"kind": "equip", "value": 641.3, "min": 577, "max": 700},
                {"kind": "stat", "value": None, "min": None, "max": None},        # "Cannot be Frozen"
                {"kind": "stat", "value": 50.0, "min": None, "max": None, "fixed": True}]

    def test_exact_is_the_items_own_rolls(self):
        from shrimp.filters import apply_preset
        rows = self.rows()
        apply_preset(rows, 0.0)
        self.assertEqual([(r["min"], r["max"]) for r in rows],
                         [(95.0, None), (37, None), (-12.0, None), (None, 8.0), (641.3, None), (None, None),
                          (None, None)])

    def test_broader_lowers_minimums_and_raises_maximums(self):
        from shrimp.filters import apply_preset
        rows = self.rows()
        apply_preset(rows, 0.10)
        self.assertEqual([(r["min"], r["max"]) for r in rows[:5]],
                         [(85.0, None), (33.0, None), (-13.0, None), (None, 9.0), (577.2, None)])
        rows = self.rows()
        apply_preset(rows, 0.30)
        self.assertEqual([r["min"] for r in rows[:3]], [66.0, 25.0, -15.0])
        self.assertEqual(rows[3]["max"], 11.0)


if __name__ == "__main__":
    unittest.main()
