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
                if other.lower() != f["text"].lower():          # the same line, other case = same line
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


class Patch330(unittest.TestCase):
    """3.30 map lines the older game-data export lacks (rare-only suffixes, Delirium reward types, rewordings)."""

    def test_rare_only_suffixes_are_offered(self):
        texts = {f["text"]: f for f in FAMS.values()}
        for t in ("Area contains a buried Pandemonium Sentinel", "Area contains a buried Apex Sentinel",
                  "Area contains a buried Stalker Sentinel", "Area contains a Mirage",
                  "Area contains the Viridian Wildwood", "Area contains an Evocator of Beidat",
                  "Area contains an Evocator of K'Tash", "Area contains an Evocator of Ghorr",
                  "Area contains a Mirror of Delirium"):
            self.assertEqual(texts[t]["kind"], "rare only", t)
        self.assertIn("Delirium Reward Type: Currency", texts)
        self.assertIn("Area is Influenced by the Originator's Memories", texts)        # the "T16.5" maps

    def test_old_wordings_are_gone(self):
        texts = {f["text"] for f in FAMS.values()}
        self.assertNotIn("Area contains an Empowered Mirage which covers the entire Map", texts)
        self.assertNotIn("Contains a Vaal Side Area", texts)
        self.assertIn("Threads dropped in Area have #% increased chance to be Blight Threads", texts)


class Delirious(unittest.TestCase):
    def test_at_most_every_value(self):
        for n in range(0, 160):
            r = re.compile("are " + M.at_most(n) + "%")
            for v in range(0, 260):
                self.assertEqual(bool(r.search(f"are {v}% Delirious")), v <= n, (n, v, M.at_most(n)))

    def test_range_terms(self):
        rx, problems = M.build({}, mins={"deli_min": 20, "deli_max": 40})
        terms = [re.compile(t.strip('"'), re.I) for t in rx.split('" "')]
        for v, ok in ((19, False), (20, True), (33, True), (40, True), (41, False)):
            line = f"Players in Area are {v}% Delirious"
            self.assertEqual(all(t.search(line) for t in terms), ok, v)
        self.assertEqual(problems, [])
        self.assertTrue(M.build({}, mins={"deli_min": 40, "deli_max": 20})[1])        # min above max is said

    def test_range_is_kept_in_presets(self):
        sel = M.Selection(FAMS)
        sel.set_min("deli_min", "15")
        sel.set_min("deli_max", "35%")
        again = M.Selection(FAMS).from_cfg(sel.to_cfg())
        self.assertEqual(again.mins, {"deli_min": 15, "deli_max": 35})


class Saved(unittest.TestCase):
    def test_cycle_save_and_load(self):
        s = M.Selection(Build.F)
        self.assertEqual([s.cycle("a"), s.cycle("a"), s.cycle("a")], ["avoid", "want", ""])
        s.cycle("b")
        s.cycle("c"); s.cycle("c")
        s.set_min("quantity", "90%")
        s.set_min("rarity", "abc")
        d = s.to_cfg()
        self.assertEqual(d, {"avoid": ["b"], "want": ["c"], "want_all": False, "mins": {"quantity": 90},
                             "tiers": [], "specials": []})
        t = M.Selection(Build.F).from_cfg(dict(d, avoid=["b", "gone"], mins={"quantity": 90, "bogus": 5}))
        self.assertEqual((t.to_cfg(), t.regex()), (d, s.regex()))

    def test_search_words_in_any_order(self):
        self.assertTrue(all("cursed" in f["text"].lower() and "vulner" in f["text"].lower()
                            for f in M.search(FAMS, "vulner cursed")))
        self.assertEqual(len(M.search(FAMS, "")), len(FAMS))



class TierIcons(unittest.TestCase):
    def test_tier_terms(self):
        cases = {(16,): '"tier: 16"', (14, 15, 16): '"tier: 1[4-6]"', (6, 7): '"tier: [67]"',
                 (2, 3, 4, 6, 10, 12): '"tier: ([2-46]|1[02])"', (5, 9, 16): '"tier: ([59]|16)"'}
        for ts, want in cases.items():
            self.assertEqual(M.tier_term(ts), (want, []), ts)
        self.assertEqual(M.tier_term(range(1, 17)), ("", []))          # all = no filter
        self.assertEqual(M.tier_term(()), ("", []))

    def test_tier_one_is_ambiguous(self):
        term, probs = M.tier_term([1])
        self.assertEqual(term, '"tier: 1"')
        self.assertTrue(probs and "T10" in probs[0])
        self.assertEqual(M.tier_term([1] + list(range(10, 17))), ('"tier: 1"', []))

    def test_terms_match_only_their_tiers(self):
        import re
        for ts in [(16,), (6, 7), (2, 3, 4, 6, 10, 12), (5, 9, 16), (11, 12, 13, 14, 15, 16)]:
            rx = re.compile(M.tier_term(ts)[0].strip('"'), re.I)
            got = {t for t in range(1, 18) if rx.search(f"Map Tier: {t}")}
            self.assertEqual(got, set(ts), ts)

    def test_build_and_save(self):
        s = M.Selection(Build.F)
        s.toggle_tier(16); s.toggle_tier(15); s.toggle_special("blighted"); s.toggle_special("nightmare")
        rx, probs = s.regex()
        self.assertEqual(rx, '"tier: 1[56]" "nightmare|blighted"')
        t = M.Selection(Build.F).from_cfg(dict(s.to_cfg(), tiers=[15, 16, 99, "x"], specials=["blighted",
                                                                                              "nightmare", "bogus"]))
        self.assertEqual(t.regex(), (rx, probs))
        s.clear()
        self.assertEqual((s.tiers, s.specials, s.regex()[0]), (set(), set(), ""))

    def test_special_words_hit_no_modifier(self):
        for w in M.SPECIAL_TOKENS.values():
            self.assertFalse([f for f in FAMS.values() if w in f["text"].lower()], w)


if __name__ == "__main__":
    unittest.main()
