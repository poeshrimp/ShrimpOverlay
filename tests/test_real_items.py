"""Real listed items of every trade category (tests/fixtures/trade_items.json, gathered by tools/item_sweep.py fetch)
through the whole price check: each must parse, be found in the trade item list and have every modifier line read
as the trade stat the site itself says it is.

Needs the catalogues the overlay downloads (stats, items, game data) in its data folder; skipped without them.
The real folder is read before tests/_isolate.py points LOCALAPPDATA elsewhere."""
import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
REAL = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.local/share"), "ShrimpOverlay-POE1")
HAVE = all(os.path.exists(os.path.join(REAL, n)) for n in ("stats_db.json", "items_db.json", "static_db.json"))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk  # noqa: F401

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "trade_items.json")


@unittest.skipUnless(HAVE and os.path.exists(FIXTURE), "no downloaded catalogues on this machine")
class RealItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from shrimp import config, gamedata
        import item_sweep
        saved = config.TMP, gamedata.COMPACT
        config.TMP, gamedata.COMPACT = REAL, os.path.join(REAL, "repoe_compact.json")
        try:
            cls.eng = item_sweep.load_engine()               # reads the real catalogues, writes nothing
        finally:
            config.TMP, gamedata.COMPACT = saved
        cls.sweep = item_sweep
        cls.items = [i for i in json.load(open(FIXTURE, encoding="utf-8"))["items"] if i.get("text")]

    def test_every_item_reads_like_the_trade_site(self):
        bad = []
        for it in self.items:
            probs = self.sweep.check_item(self.eng, it)
            if probs:
                bad.append(f"{it['cat']} {it['rarity_q'] or ''}: {it['text'].splitlines()[2:4]} {probs}")
        self.assertEqual(bad, [], f"{len(bad)} of {len(self.items)} real items:\n" + "\n".join(bad[:30]))


if __name__ == "__main__":
    unittest.main()
