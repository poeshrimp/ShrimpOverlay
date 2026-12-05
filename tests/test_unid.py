"""Unidentified uniques: the clipboard shows only the base, so the user picks which unique it is (sorted by poe.ninja
value); a base with one unique is named straight away; the search is that unique among unidentified copies."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
from shrimp import itemtext, items, trade
from shrimp.filters import build_chips

BELT = """Item Class: Belts
Rarity: Unique
Leather Belt
--------
Requirements:
Level: 8
--------
Item Level: 84
--------
+31 to maximum Life (implicit)
--------
Unidentified
"""
RING = BELT.replace("Belts", "Rings").replace("Leather Belt", "Moonstone Ring").replace(
    "+31 to maximum Life", "+20 to maximum Energy Shield")

DB = [{"text": "Headhunter Leather Belt", "name": "Headhunter", "type": "Leather Belt", "unique": True,
       "category": "accessories", "disc": None},
      {"text": "Wurm's Molt Leather Belt", "name": "Wurm's Molt", "type": "Leather Belt", "unique": True,
       "category": "accessories", "disc": None},
      {"text": "Replica Headhunter Leather Belt", "name": "Replica Headhunter", "type": "Leather Belt",
       "unique": True, "category": "accessories", "disc": None},
      {"text": "Leather Belt", "name": "", "type": "Leather Belt", "unique": False, "category": "accessories",
       "disc": None},
      {"text": "Moonstone Ring", "name": "", "type": "Moonstone Ring", "unique": False, "category": "accessories",
       "disc": None},
      {"text": "Lori's Lantern Moonstone Ring", "name": "Lori's Lantern", "type": "Moonstone Ring", "unique": True,
       "category": "accessories", "disc": None}]
PRICES = {"Headhunter": 9000.0, "Wurm's Molt": 1.0, "Lori's Lantern": 2.0}


class Index(unittest.TestCase):
    def test_uniques_on_a_base(self):
        idx = items.ItemIndex(DB)
        self.assertEqual([e["name"] for e in idx.uniques_on("Leather Belt")],
                         ["Headhunter", "Replica Headhunter", "Wurm's Molt"])
        self.assertEqual(idx.uniques_on("Iron Ring"), [])

    def test_unidentified_chip_only_for_a_named_unique(self):
        ctx = {"flags": {"unidentified"}}
        chips = build_chips({"unique": True, "name": "Headhunter", "category": "accessories"}, ctx, {"identified"})
        chip = next(c for c in chips if c["key"] == "unidentified")
        self.assertEqual((chip["group"], chip["fid"], chip["value"], chip["enabled"]),
                         ("misc_filters", "identified", {"option": "false"}, True))
        self.assertFalse(any(c["key"] == "unidentified" for c in build_chips({"unique": False}, ctx, {"identified"})))
        self.assertFalse(any(c["key"] == "unidentified"                           # the API must know the filter
                             for c in build_chips({"unique": True, "name": "X"}, ctx, {"corrupted"})))


class Engine(unittest.TestCase):
    def setUp(self):
        from test_core import EngineFlow
        EngineFlow.setUp(self)
        self.eng.item_idx = items.ItemIndex(DB)
        self.posted = []
        test = self

        class UI:
            def post(self, fn, *a): fn(*a)
            def __getattr__(self, n):
                return lambda *a, **k: test.posted.append(n)
        self.eng.ui = UI()

        def lookup(item, ctx=None):
            c = PRICES.get(item.get("name"))
            return {"chaos": c, "icon": f"https://web.poecdn.com/{item['name']}.png", "name": item["name"]} if c else None
        self.eng.ninja.lookup_item = lookup
        self.eng.ninja.icon_for = lambda name: None
        self.bodies = []
        self._orig = trade.search_and_fetch

        def fake(league, body, n_fetch=10):
            self.bodies.append(body)
            return {"id": "sid", "total": 2, "url": "u", "icon": None,
                    "listings": [{"amount": 50.0, "currency": "chaos", "account": "a", "whisper": "", "status": "online",
                                  "indexed": "", "stock": None, "icon": None}] * 2}
        trade.search_and_fetch = fake

    def tearDown(self):
        trade.search_and_fetch = self._orig

    def state(self, text):
        p = itemtext.parse(text)
        item, how = self.eng.item_idx.resolve(p)
        return self.eng.build_state(p, item, how)

    def test_several_possible_uniques_ask_first_and_search_nothing(self):
        st = self.state(BELT)
        self.eng.price_state(st)
        self.assertIn("price_show_unid", self.posted)
        self.assertEqual(self.bodies, [])                  # never "any unique on this base"
        self.assertEqual([c["name"] for c in st["unid"]["candidates"]],
                         ["Headhunter", "Wurm's Molt", "Replica Headhunter"])   # dearest first, unpriced last
        self.assertIsNone(st["unid"]["candidates"][2]["chaos"])
        self.assertIsNone(st["unid"]["pick"])

    def test_picking_one_searches_it_among_unidentified_copies(self):
        st = self.state(BELT)
        self.eng.price_state(st)
        self.eng.pick_unid(st, "Wurm's Molt")
        self.assertEqual(len(self.bodies), 1)
        q = self.bodies[0]["query"]
        self.assertEqual((q["name"], q["type"]), ("Wurm's Molt", "Leather Belt"))
        self.assertEqual(q["filters"]["misc_filters"]["filters"]["identified"], {"option": "false"})
        self.assertEqual((st["display_name"], st["base_line"], st["unid"]["pick"]),
                         ("Wurm's Molt", "Leather Belt", "Wurm's Molt"))
        self.assertTrue(st["item"]["unique"])
        self.assertEqual(st["ninja"]["chaos"], 1.0)        # poe.ninja line of the picked unique
        self.assertEqual(len(st["unid"]["candidates"]), 3)  # still there, to switch

    def test_switching_to_another_unique(self):
        st = self.state(BELT)
        self.eng.price_state(st)
        self.eng.pick_unid(st, "Wurm's Molt")
        self.eng.pick_unid(st, "Headhunter")
        self.assertEqual(self.bodies[-1]["query"]["name"], "Headhunter")
        self.eng.pick_unid(st, "Not a candidate")         # ignored
        self.assertEqual(len(self.bodies), 2)

    def test_a_base_with_one_unique_is_named_at_once(self):
        st = self.state(RING)
        self.eng.price_state(st)
        self.assertNotIn("price_show_unid", self.posted)
        self.assertEqual(st["display_name"], "Lori's Lantern")
        self.assertEqual(self.bodies[0]["query"]["name"], "Lori's Lantern")

    def test_identified_uniques_are_untouched(self):
        st = self.state(BELT.replace("Leather Belt\n", "Headhunter\nLeather Belt\n", 1).replace("Unidentified\n", ""))
        self.assertEqual(self.eng.unid_candidates(st), [])
        self.eng.price_state(st)
        self.assertNotIn("unid", st)
        self.assertNotIn("identified", self.bodies[0]["query"]["filters"].get("misc_filters", {}).get("filters", {}))


if __name__ == "__main__":
    unittest.main()
