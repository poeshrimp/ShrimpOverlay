"""Map rolling regex: the bundled modifier tokens, the number regex, the built string and the saved selection."""
import os, re, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import mapregex as M

FAMS = M.families()


def hits(token, line):
    return M._matches(token, line)


class Data(unittest.TestCase):
    def test_bundled_file_has_every_line_with_a_token(self):
        self.assertGreater(len(FAMS), 80)
        for f in FAMS.values():
            self.assertTrue(f["token"], f["text"])
            self.assertTrue(re.fullmatch(r"[a-z' ]+(\.\*[a-z' ]+)?", f["token"]), f["token"])

    def test_each_token_hits_its_own_line_and_no_other(self):
        texts = [f["text"] for f in FAMS.values()]
        for f in FAMS.values():
            self.assertTrue(hits(f["token"], f["text"]), f["text"])
            for other in texts + list(M.NOISE):
                if other != f["text"]:
                    self.assertFalse(hits(f["token"], other), (f["token"], f["text"], other))

    def test_tokens_work_on_real_numbers_too(self):
        reflect = next(f for f in FAMS.values() if f["text"] == "Players have #% to all maximum Resistances")
        self.assertTrue(hits(reflect["token"], "Players have -10% to all maximum Resistances"))
        self.assertEqual(M.template("Players have -10% to all maximum Resistances"), reflect["text"])
        self.assertEqual(M.template("+(20-30)% Monster Chaos Resistance"), "#% Monster Chaos Resistance")


class Tokens(unittest.TestCase):
    def test_shortest_token_and_pair_fallback(self):
        self.assertEqual(M.shortest_token(["Monsters are Hexproof"], ["Monsters are Stunned"]), "e h")      # ties: alphabetical
        self.assertIsNone(M.shortest_token(["abc def"], ["abc def ghi"]))
        pair = M.pair_token("Unique Boss has #% increased Area of Effect",
                            ["Monsters have #% increased Area of Effect", "Unique Boss has #% increased Life"])
        self.assertIn(".*", pair)
        self.assertTrue(hits(pair, "Unique Boss has 30% increased Area of Effect"))
        self.assertFalse(hits(pair, "Monsters have 30% increased Area of Effect"))


class Numbers(unittest.TestCase):
    def test_at_least_matches_exactly_the_numbers_from_n(self):
        for n in (0, 1, 7, 9, 10, 40, 75, 90, 99, 100, 110, 125, 199, 250):
            rx = re.compile("^" + M.at_least(n) + "$")
            for v in range(0, 400):
                self.assertEqual(bool(rx.match(str(v))), v >= n, (n, v, M.at_least(n)))


class Build(unittest.TestCase):
    F = {"a": {"token": "hex"}, "b": {"token": "f b"}, "c": {"token": "o al"}, "d": {"token": "num"}}

    def test_avoid_want_any_all_and_minimums(self):
        rx, probs = M.build(self.F, avoid=["a", "c"], want=["b", "d"], mins={"quantity": 80, "pack": 0})
        self.assertEqual(rx, '"!hex|o al" "f b|num" "m q.*(8\\d|9\\d|\\d{3})%"')
        self.assertEqual(probs, [])
        rx, _ = M.build(self.F, want=["b", "d"], want_all=True)
        self.assertEqual(rx, '"f b" "num"')
        self.assertEqual(M.build(self.F)[0], "")

    def test_too_long_is_reported(self):
        many = {str(i): {"token": "x" * 10} for i in range(30)}
        rx, probs = M.build(many, avoid=list(many))
        self.assertGreater(len(rx), M.MAX_LEN)
        self.assertTrue(probs and "250" in probs[0])

    def test_the_string_does_what_it_says_on_a_map(self):
        """Run the built string the way the game's search does (terms ANDed, ! negates) against a map's text."""
        avoid = [i for i, f in FAMS.items() if "reflect" in f["text"].lower() or "Cannot Regenerate" in f["text"]]
        rx, _ = M.build(FAMS, avoid=avoid, mins={"quantity": 70})

        def game(text):
            low = text.lower()
            for term in re.findall(r'"([^"]*)"', rx):
                neg = term.startswith("!")
                found = re.search(term[1:] if neg else term, low) is not None
                if found == neg:
                    return False
            return True
        good = ("Item Class: Maps\nRarity: Rare\nGrim Hollow\nStrand Map\n--------\nMap Tier: 16\nItem Quantity: +82% (augmented)\n"
                "--------\nMonsters are Hexproof\nArea has patches of Burning Ground\n")
        bad = good + "Rare Monsters have Elemental Thorns reflecting 140 Elemental Damage\n"
        low_q = good.replace("+82%", "+62%")
        self.assertTrue(game(good))
        self.assertFalse(game(bad))
        self.assertFalse(game(low_q))


class Saved(unittest.TestCase):
    def test_cycle_save_and_load(self):
        s = M.Selection(Build.F)
        self.assertEqual([s.cycle("a"), s.cycle("a"), s.cycle("a")], ["avoid", "want", ""])
        s.cycle("b")
        s.cycle("c"); s.cycle("c")
        s.set_min("quantity", "90%")
        s.set_min("rarity", "abc")
        d = s.to_cfg()
        self.assertEqual(d, {"avoid": ["b"], "want": ["c"], "want_all": False, "mins": {"quantity": 90}})
        t = M.Selection(Build.F).from_cfg(dict(d, avoid=["b", "gone"], mins={"quantity": 90, "bogus": 5}))
        self.assertEqual((t.to_cfg(), t.regex()), (d, s.regex()))

    def test_search_words_in_any_order(self):
        self.assertTrue(all("cursed" in f["text"].lower() and "vulner" in f["text"].lower()
                            for f in M.search(FAMS, "vulner cursed")))
        self.assertEqual(len(M.search(FAMS, "")), len(FAMS))


if __name__ == "__main__":
    unittest.main()
