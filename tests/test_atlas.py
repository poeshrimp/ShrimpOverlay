"""Atlas tab: the tree data and allocation, the strategy guide (node names exist, map scoring), the Maps view's sort /
filter, and the tab + tree panel headless (no display, no network)."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk
stub_tk.install()

from collections import deque

from shrimp import atlas_guide as G, atlastree as AT
from shrimp.ui.tab_atlas import map_rows


def m(name, layout, density, boss, **tags):
    return {"name": name, "type": "map", "atlas": True, "levels": [80, 83],
            "rating": {"layout": layout, "density": density, "boss": boss}, "tags": tags, "boss_note": "", "connected": []}


MAPS = [m("City Square", 10, 4, 6, boss_rushable=True, outdoors=True), m("Strand", 10, 0, 10, linear=True),
        m("Dunes", 9, 7, 8, boss_rushable=True, linear=True), m("Academy", 4, 7, 6),
        m("Crimson Temple", 4, 8, 3, boss_rushable=True, boss_phases=True)]


class TreeData(unittest.TestCase):
    def setUp(self):
        self.t = AT.load()

    def test_shape(self):
        self.assertEqual(self.t["points"], 150)
        self.assertGreater(len(self.t["nodes"]), 500)
        for s in self.t["start"]:
            self.assertIn(s, self.t["nodes"])

    def test_links_symmetric_and_all_reachable(self):
        nodes = self.t["nodes"]
        for i, n in nodes.items():
            for j in n["l"]:
                self.assertIn(i, nodes[j]["l"], f"{i}->{j} one-way")
        seen, q = set(self.t["start"]), deque(self.t["start"])
        while q:
            for nb in nodes[q.popleft()]["l"]:
                if nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        self.assertEqual(seen, set(nodes))

    def test_allocate_connects_and_counts(self):
        want = AT.by_name(self.t, ["Crystal Resonance"])
        self.assertEqual(len(want), 1)
        alloc = AT.allocate(self.t, want)
        self.assertIn(want[0], alloc)
        self.assertEqual(AT.connected(self.t, alloc), alloc)       # a connected set
        self.assertEqual(AT.points(self.t, alloc), len(alloc) - len(self.t["start"]))
        self.assertGreater(AT.points(self.t, alloc), 1)

    def test_connected_drops_cut_off_part(self):
        want = AT.by_name(self.t, ["Crystal Resonance"])[0]
        alloc = AT.allocate(self.t, [want])
        path = AT._path(self.t, list(self.t["start"]), want)
        cut = AT.connected(self.t, alloc - {path[0]})               # the first node after the start
        self.assertNotIn(want, cut)
        self.assertEqual(cut, set(self.t["start"]))

    def test_allocate_with_base_only_adds(self):
        a = AT.allocate(self.t, AT.by_name(self.t, ["Crystal Resonance"]))
        b = AT.allocate(self.t, AT.by_name(self.t, ["Recrystallisation"]), base=a)
        self.assertTrue(a <= b)
        self.assertEqual(AT.connected(self.t, b), b)


class Guide(unittest.TestCase):
    def test_every_named_node_exists(self):
        t = AT.load()
        names = {n["n"].lower() for n in t["nodes"].values() if n["k"] != "s"}
        for mech in G.MECHANICS:
            for nm in mech.get("nodes") or ():
                self.assertIn(nm.lower(), names, f"{mech['id']}: {nm}")
            if mech.get("pattern"):
                self.assertTrue(AT.matching(t, mech["pattern"]), mech["id"])

    def test_structure(self):
        ids = set()
        for mech in G.MECHANICS:
            self.assertEqual(len(mech["strategies"]), 2, mech["id"])
            self.assertTrue(1 <= len(mech["synergies"]) <= 2, mech["id"])
            for syn in mech["synergies"]:
                self.assertIn(syn["with"], G.BY_ID, mech["id"])
            for s in mech["strategies"]:
                self.assertNotIn(s["id"], ids)
                ids.add(s["id"])
                self.assertTrue(s["summary"] and s["how"])
            for src in mech["sources"]:
                self.assertIn(src, G.SOURCES)
        self.assertEqual(set(G.STRATEGIES), ids)

    def test_boss_rush_ranks_rushable_easy_bosses(self):
        top = G.best_maps(MAPS, G.STRATEGIES["boss_rush"], n=3)
        names = [mp["name"] for mp, _, _ in top]
        self.assertEqual(names[0], "City Square")                   # rushable + named in guides
        self.assertNotIn("Crimson Temple", names)                  # weak boss, phases
        self.assertIn("named in guides", top[0][2])

    def test_card_values_count_when_the_strategy_wants_them(self):
        st = next(s for s in G.STRATEGIES.values() if (s.get("maps") or {}).get("cards"))
        cv = {mp["name"]: (1000 if mp["name"] == "Academy" else 1) for mp in MAPS}
        with_cards = G.best_maps(MAPS, st, cv, n=5)
        without = G.best_maps(MAPS, st, None, n=5)
        pos = lambda rows: [mp["name"] for mp, _, _ in rows].index("Academy")
        self.assertLessEqual(pos(with_cards), pos(without))
        self.assertIn("rich card pool", dict((mp["name"], why) for mp, _, why in with_cards)["Academy"])

    def test_atlas_maps_takes_rated_atlas_maps_only(self):
        model = {"maps": {x["name"]: x for x in MAPS + [dict(m("Off", 1, 1, 1), atlas=False),
                                                         dict(m("Uniq", 1, 1, 1), type="unique map"),
                                                         dict(m("Norate", 1, 1, 1), rating={})]}}
        self.assertEqual([x["name"] for x in G.atlas_maps(model)], sorted(x["name"] for x in MAPS))
        self.assertEqual(G.atlas_maps(None), [])

    def test_strategies_for_map(self):
        got = G.strategies_for_map(MAPS[0], top=3)
        self.assertEqual(len(got), 3)
        self.assertTrue(all("mechanic" in s for s in got))


class MapRows(unittest.TestCase):
    def test_sorts(self):
        self.assertEqual([x["name"] for x in map_rows(MAPS, "boss")][:2], ["Strand", "Dunes"])
        self.assertEqual(map_rows(MAPS, "density")[0]["name"], "Crimson Temple")
        self.assertEqual(map_rows(MAPS, "name")[0]["name"], "Academy")
        cv = {"Dunes": 50, "Strand": 10}
        self.assertEqual([x["name"] for x in map_rows(MAPS, "cards", card_values=cv)][:2], ["Dunes", "Strand"])

    def test_filters_all_must_hold(self):
        self.assertEqual([x["name"] for x in map_rows(MAPS, "name", {"boss_rushable", "linear"})], ["Dunes"])
        self.assertEqual(map_rows(MAPS, "name", {"delirium_mirror"}), [])


class Tab(unittest.TestCase):
    def setUp(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        from shrimp.ui.tab_atlas import AtlasTab
        self.app = App(dict(load_config()))
        self.app.post = lambda fn, *a: fn(*a)

        class Eng:
            divcards = {"maps": {x["name"]: x for x in MAPS}}
        self.app.engine = Eng()
        self.tab = AtlasTab(self.app, self.app.content)

    def test_views_and_mechanics(self):
        for mech in G.MECHANICS:
            self.tab.set_mech(mech["id"])
            self.assertEqual(self.app.cfg["atlas_mech"], mech["id"])
        self.tab.show_map("Dunes")
        self.assertEqual(self.tab.view, "maps")
        self.assertEqual(self.tab.open_map, "Dunes")
        self.tab.set_sort("boss")
        self.tab.toggle_filter("linear", True)
        self.assertEqual(self.tab.filters, {"linear"})
        self.tab.set_view("strategies")
        self.assertEqual(self.app.cfg["atlas_view"], "strategies")

    def test_notes_saved_and_cleared(self):
        self.tab.save_note("boss_rush", "run with Maven")
        self.assertEqual(self.app.cfg["atlas_notes"]["boss_rush"], "run with Maven")
        self.tab.save_note("boss_rush", "  ")
        self.assertNotIn("boss_rush", self.app.cfg["atlas_notes"])

    def test_tree_panel_toggle_and_saved_picks(self):
        mech = G.BY_ID["essence"]
        st = mech["strategies"][0]
        self.tab.open_tree(mech, st)
        p = self.app.__dict__["atlas_panel"]
        self.assertTrue(p.wanted and p.wanted <= p.alloc)
        t = p.tree
        before = set(p.alloc)
        extra = next(i for i, n in t["nodes"].items() if i not in before and any(j in before for j in n["l"]))
        p.toggle(extra)
        self.assertIn(extra, p.alloc)
        self.assertEqual(self.app.cfg["atlas_alloc"][st["id"]], sorted(p.alloc))   # kept per strategy
        p.toggle(extra)
        self.assertEqual(p.alloc, before)
        p.toggle(t["start"][0])                                     # the start cannot be taken away
        self.assertEqual(p.alloc, before)
        # reopening uses the saved picks
        p.toggle(extra)
        self.tab.open_tree(mech, st)
        self.assertIn(extra, p.alloc)
        p.reset()
        self.assertNotIn(extra, p.alloc)


if __name__ == "__main__":
    unittest.main()
