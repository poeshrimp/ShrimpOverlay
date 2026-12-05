"""Combined (pseudo) stats, modifier-form OR groups, trade options (one per seller, listed within), search cache."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk  # noqa: F401  (tab_price imports tkinter)
from shrimp import pseudo, trade
from shrimp.filters import build_filters, or_ids
from shrimp.statmatch import StatIndex, norm_stat

PSEUDO_DB = [{"id": "pseudo.pseudo_" + t.lower().replace(" ", "_").replace("#", "n").replace("%", "pct").replace("+", ""),
              "text": t, "group": "Pseudo"} for t in (
    "+#% total Elemental Resistance", "+#% total to Fire Resistance", "+#% total to Cold Resistance",
    "+#% total to Lightning Resistance", "+#% total to Chaos Resistance", "+# total to all Attributes",
    "+# total to Strength", "+# total to Dexterity", "+# total to Intelligence", "+# total maximum Life",
    "+# total maximum Mana", "+# total maximum Energy Shield", "+#% total Attack Speed",
    "#% increased Elemental Damage", "#% increased Fire Damage", "#% increased Burning Damage")]
INDEX = pseudo.pseudo_index(PSEUDO_DB)


def m(text, value, group="Explicit", local=False, variants=None):
    return {"id": "explicit." + norm_stat(text).replace(" ", "_"), "text": text, "norm": norm_stat(text),
            "value": value, "group": group, "local": local, "raw": text.replace("#", f"{value:g}", 1),
            "variants": variants or {}}


def totals(rows):
    return {r["text"]: r["value"] for r in rows}


class PseudoRules(unittest.TestCase):
    def test_resistances_add_up_and_single_ones_fold(self):
        fire, cold, allres = m("+#% to Fire Resistance", 30), m("+#% to Cold Resistance", 25), \
            m("+#% to all Elemental Resistances", 12)
        rows, folded = pseudo.compute([fire, cold, allres], INDEX)
        self.assertEqual(totals(rows)["+#% total Elemental Resistance"], 30 + 25 + 36)
        self.assertNotIn("+#% total to Fire Resistance", totals(rows))      # per-element totals are noise
        self.assertEqual(folded, {id(fire), id(cold), id(allres)})

    def test_hybrid_sources_stay_visible(self):
        fc = m("+#% to Fire and Chaos Resistances", 20)
        rows, folded = pseudo.compute([fc], INDEX)
        t = totals(rows)
        self.assertEqual((t["+#% total Elemental Resistance"], t["+#% total to Chaos Resistance"]), (20, 20))
        self.assertNotIn(id(fc), folded)

    def test_strength_adds_half_to_life_and_life_is_required(self):
        life, st = m("+# to maximum Life", 80), m("+# to Strength", 40)
        rows, _ = pseudo.compute([life, st], INDEX)
        self.assertEqual(totals(rows)["+# total maximum Life"], 100)
        rows, _ = pseudo.compute([st], INDEX)
        self.assertNotIn("+# total maximum Life", totals(rows))             # Strength alone is not a life roll

    def test_local_mods_never_feed_global_totals(self):
        rows, folded = pseudo.compute([m("+# to maximum Energy Shield", 40, local=True)], INDEX)
        self.assertEqual(rows, [])
        self.assertEqual(folded, set())

    def test_specific_damage_replaces_the_generic_total(self):
        rows, _ = pseudo.compute([m("#% increased Elemental Damage", 20), m("#% increased Fire Damage", 25)], INDEX)
        t = totals(rows)
        self.assertEqual(t["#% increased Fire Damage"], 45)
        self.assertNotIn("#% increased Elemental Damage", t)

    def test_attribute_totals(self):
        rows, _ = pseudo.compute([m("+# to all Attributes", 10)], INDEX)
        self.assertEqual(totals(rows), {"+# total to all Attributes": 10})
        rows, _ = pseudo.compute([m("+# to all Attributes", 10), m("+# to Dexterity", 40)], INDEX)
        t = totals(rows)
        self.assertEqual(t["+# total to Dexterity"], 50)
        self.assertNotIn("+# total to all Attributes", t)
        self.assertNotIn("+# total to Strength", t)                          # under 30% of the top total: noise
        rows, _ = pseudo.compute([m("+# to all Attributes", 10), m("+# to Dexterity", 20)], INDEX)
        self.assertEqual(totals(rows)["+# total to Strength"], 10)

    def test_uniques_need_two_rolls_to_combine(self):
        rows, _ = pseudo.compute([m("+# to maximum Life", 80)], INDEX, unique=True)
        self.assertEqual(rows, [])
        rows, _ = pseudo.compute([m("+#% to Fire Resistance", 30), m("+#% to Cold Resistance", 30)], INDEX,
                                 unique=True)
        self.assertEqual(totals(rows)["+#% total Elemental Resistance"], 60)

    def test_lone_crafted_chaos_res_is_not_ticked(self):
        rows, _ = pseudo.compute([m("+#% to Chaos Resistance", 20, group="Crafted")], INDEX)
        self.assertFalse(rows[0]["enabled"])
        rows, _ = pseudo.compute([m("+#% to Chaos Resistance", 20)], INDEX)
        self.assertTrue(rows[0]["enabled"])

    def test_missing_catalogue_entries_are_skipped(self):
        rows, folded = pseudo.compute([m("+#% to Fire Resistance", 30)], {})
        self.assertEqual((rows, folded), ([], set()))


class FilterRows(unittest.TestCase):
    def test_folded_mods_stay_listed_but_unticked(self):
        fire = m("+#% to Fire Resistance", 45)
        dex = m("+# to Dexterity", 50)
        rows = build_filters({"unique": False}, [fire, dex], INDEX, rarity="rare")
        by = {r["text"]: r for r in rows}
        self.assertTrue(by["+#% to Fire Resistance"]["folded"])
        self.assertFalse(by["+#% to Fire Resistance"]["enabled"])
        self.assertTrue(by["+#% total Elemental Resistance"]["enabled"])

    def test_magic_item_ticks_its_totals_instead_of_the_folded_mod(self):
        ms = m("+#% to Cold Resistance", 30)
        rows = build_filters({"unique": False}, [ms], INDEX, rarity="magic")
        by = {r["text"]: r for r in rows}
        self.assertTrue(by["+#% total Elemental Resistance"]["enabled"])
        self.assertFalse(by["+#% to Cold Resistance"]["enabled"])


class FormGroups(unittest.TestCase):
    V = {"Explicit": "explicit.x", "Fractured": "fractured.x", "Crafted": "crafted.x", "Implicit": "implicit.x"}

    def test_which_forms_count(self):
        self.assertEqual(or_ids("Explicit", self.V), ["explicit.x", "fractured.x"])
        self.assertEqual(or_ids("Crafted", self.V), ["crafted.x", "explicit.x", "fractured.x"])
        self.assertIsNone(or_ids("Fractured", self.V))                       # fractured is what makes it special
        self.assertIsNone(or_ids("Implicit", self.V))
        self.assertIsNone(or_ids("Explicit", {"Explicit": "explicit.x"}))

    def test_query_sends_a_count_group_and_keeps_the_roll(self):
        rows = [{"kind": "stat", "id": "explicit.x", "any_of": ["explicit.x", "fractured.x"], "enabled": True,
                 "min": 40, "max": None},
                {"kind": "stat", "id": "explicit.y", "enabled": True, "min": 5, "max": None}]
        body = trade.build_query({"unique": False, "type": "Ring"}, rows, [], "L", {"category": "accessory.ring"},
                                 "nonunique")
        stats = body["query"]["stats"]
        self.assertEqual(stats[0], {"type": "and", "filters": [{"id": "explicit.y", "value": {"min": 5},
                                                                 "disabled": False}]})
        self.assertEqual(stats[1]["type"], "count")
        self.assertEqual(stats[1]["value"], {"min": 1})
        self.assertEqual([(f["id"], f["value"]) for f in stats[1]["filters"]],
                         [("explicit.x", {"min": 40}), ("fractured.x", {"min": 40})])

    def test_more_than_three_groups_fold_into_one(self):
        """The trade site refuses a fourth count group unless logged in: fold them, every mod still required."""
        rows = [{"kind": "stat", "id": f"explicit.{k}", "any_of": [f"explicit.{k}", f"fractured.{k}"], "enabled": True,
                 "min": 10 + i, "max": None} for i, k in enumerate("abcd")]
        body = trade.build_query({"unique": False, "type": "Ring"}, rows, [], "L", {"category": "accessory.ring"},
                                 "nonunique")
        stats = body["query"]["stats"]
        self.assertEqual(len(stats), 1)
        self.assertEqual((stats[0]["type"], stats[0]["value"]), ("count", {"min": 4}))
        self.assertEqual([(f["id"], f["value"]["min"]) for f in stats[0]["filters"]][:3],
                         [("explicit.a", 10), ("fractured.a", 10), ("explicit.b", 11)])        # each keeps its roll
        three = trade.build_query({"unique": False, "type": "Ring"}, rows[:3], [], "L", {"category": "accessory.ring"},
                                  "nonunique")["query"]["stats"]
        self.assertEqual([g["value"]["min"] for g in three], [1, 1, 1])                      # three: left as they are
        self.assertEqual(trade.MAX_COUNT_GROUPS, 3)

    def test_uniques_get_plain_ids(self):
        ms = m("#% increased Damage", 19)
        ms["variants"] = {"Explicit": ms["id"], "Fractured": "fractured.dmg"}
        u = build_filters({"unique": True}, [ms], INDEX)
        r = build_filters({"unique": False}, [ms], INDEX, rarity="rare")
        self.assertIsNone(next(x for x in u if x["text"] == ms["text"])["any_of"])     # uniques: never fractured
        self.assertIsNotNone(next(x for x in r if x["text"] == ms["text"])["any_of"])

    def test_badge_cycles_wide_then_single_per_form(self):
        from shrimp.ui.tab_price import next_variant, variant_badge
        row = {"group": "Explicit", "id": "explicit.x", "variants": dict(self.V),
               "any_of": or_ids("Explicit", self.V)}
        seen = [variant_badge(row)]
        for _ in range(5):
            next_variant(row)
            seen.append(variant_badge(row))
        self.assertEqual(seen, ["EXP+", "EXP", "FRC", "CRF+", "CRF", "IMP"])
        next_variant(row)
        self.assertEqual((variant_badge(row), row["id"]), ("EXP+", "explicit.x"))


class TradeOptions(unittest.TestCase):
    def test_collapse_and_listed_within(self):
        body = trade.build_query({"unique": False, "type": "Ring"}, [], [], "L",
                                 {"collapse": True, "indexed": "3days"})
        tf = body["query"]["filters"]["trade_filters"]["filters"]
        self.assertEqual(tf, {"collapse": {"option": "true"}, "indexed": {"option": "3days"}})
        body = trade.build_query({"unique": False, "type": "Ring"}, [], [], "L", {})
        self.assertNotIn("trade_filters", body["query"]["filters"])

    def test_same_search_within_a_minute_is_not_sent_again(self):
        calls = []
        orig = trade._search_and_fetch
        trade._search_and_fetch = lambda league, body, n, spread=False: calls.append(1) or {"total": 3, "listings": []}
        try:
            trade.clear_cache()
            a = trade.search_and_fetch("L", {"q": 1})
            a["stage"] = "mutated by the engine"
            b = trade.search_and_fetch("L", {"q": 1})
            trade.search_and_fetch("L", {"q": 2})
        finally:
            trade._search_and_fetch = orig
            trade.clear_cache()
        self.assertEqual(len(calls), 2)
        self.assertTrue(b["cached"])
        self.assertNotIn("stage", b)                 # the cached copy is not changed by what callers do to theirs


class EngineOptions(unittest.TestCase):
    def test_engine_passes_trade_options_only_when_the_api_knows_them(self):
        from test_core import EngineFlow
        import samples as S
        EngineFlow.setUp(self)
        bodies = []
        orig = trade.search_and_fetch
        trade.search_and_fetch = lambda league, body, n=10: bodies.append(body) or {
            "id": "s", "total": 1, "listings": [], "icon": None, "url": "u"}
        try:
            self.eng.cfg.update({"collapse_listings": True, "listed_within": "1week"})
            self.eng.filter_ids = {"collapse"}
            st = EngineFlow.state(self, S.RARE_GLOVES)
            res = self.eng._search(st)
        finally:
            trade.search_and_fetch = orig
        tf = bodies[-1]["query"]["filters"]["trade_filters"]["filters"]
        self.assertEqual(tf, {"collapse": {"option": "true"}})
        self.assertTrue(res["collapsed"])
        self.assertIsNone(res["listed_within"])


if __name__ == "__main__":
    unittest.main()
