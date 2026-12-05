"""Loot filter styles for the Div card explorer: parsing, first-match rules, finding the game's filter, fallbacks."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
from shrimp import lootfilter as L

FILTER = """
#===== NeverSink-like excerpt =====
Show # $type->divination $tier->excustomstack !apex_sdiv
\tStackSize >= 3
\tClass == "Divination Cards"
\tBaseType == "The Fortunate"
\tSetFontSize 45
\tSetTextColor 0 0 255 255
\tSetBackgroundColor 255 255 255 255

Show # $type->divination $tier->t1 !apex_sdiv
\tClass == "Divination Cards"
\tBaseType == "House of Mirrors" "The Doctor"
\tSetFontSize 45
\tSetTextColor 0 0 255 255
\tSetBorderColor 0 0 255 255
\tSetBackgroundColor 255 255 255 255
\tPlayAlertSound 6 300
\tMinimapIcon 0 Red Star

Show # %H8 $type->divination $tier->t2 !divination_a
\tClass == "Divination Cards"
\tBaseType == "The Fortunate" "The Nurse"
\tSetTextColor 255 255 255
\tSetBorderColor 255 255 255
\tSetBackgroundColor 0 20 180

Show
\tClass "Divination"
\tBaseType "Humil"
\tSetBackgroundColor 39 141 192
\tContinue

Hide # $type->divination $tier->t5
\tClass == "Divination Cards"
\tBaseType == "Humility" "Rain of Chaos"
\tSetTextColor 39 141 192
\tSetBackgroundColor 20 20 0

Show # $type->divination $tier->restex
\tClass == "Divination Cards"
\tSetTextColor 255 0 255
\tSetBackgroundColor 100 0 100
"""


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Parse(unittest.TestCase):
    def setUp(self):
        self.blocks = L.parse(FILTER)

    def test_blocks_and_styles(self):
        self.assertEqual(len(self.blocks), 6)
        t1 = self.blocks[1]
        self.assertEqual((t1["show"], t1["tier"]), (True, "t1"))
        self.assertEqual(t1["conds"], [("Class", "==", ["Divination Cards"]),
                                       ("BaseType", "==", ["House of Mirrors", "The Doctor"])])
        self.assertEqual(t1["style"], {"size": 45, "text": (0, 0, 255), "border": (0, 0, 255), "bg": (255, 255, 255)})

    def test_first_match_wins_and_unjudgeable_conditions_are_skipped(self):
        doc = L.style_for(self.blocks, "Divination Cards", "The Doctor")
        self.assertEqual((doc["tier"], doc["bg"], doc["text"], doc["hidden"]), ("t1", (255, 255, 255), (0, 0, 255), False))
        fort = L.style_for(self.blocks, "Divination Cards", "The Fortunate")     # stack-size block does not apply
        self.assertEqual(fort["tier"], "t2")

    def test_hide_and_continue(self):
        hum = L.style_for(self.blocks, "Divination Cards", "Humility")
        self.assertTrue(hum["hidden"])
        self.assertEqual(hum["bg"], (39, 141, 192))          # the Continue block's colour carries over
        self.assertEqual(hum["text"], (39, 141, 192))
        rain = L.style_for(self.blocks, "Divination Cards", "Rain of Chaos")
        self.assertEqual((rain["hidden"], rain["bg"]), (True, (20, 20, 0)))

    def test_unknown_card_gets_the_catch_all_and_other_classes_nothing(self):
        self.assertEqual(L.style_for(self.blocks, "Divination Cards", "Brand New Card")["tier"], "restex")
        self.assertIsNone(L.style_for(self.blocks, "Currency", "Divine Orb"))

    def test_price_tiers_when_there_is_no_filter(self):
        self.assertEqual(L.price_style(5000, 200)["tier"], "t1")
        self.assertEqual(L.price_style(150, 200)["tier"], "t2")
        self.assertEqual(L.price_style(15, 200)["tier"], "t3")
        self.assertEqual(L.price_style(3, 200)["tier"], "t4")
        self.assertEqual(L.price_style(0.5, 200)["tier"], "t5")


class Finding(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()

    def _config(self, name):
        with open(os.path.join(self.dir, "production_Config.ini"), "w", encoding="utf-8") as f:
            f.write(f"[UI]\nfoo=1\nitem_filter={name}\nitem_filter_loaded_successfully=None\n")

    def test_the_selected_local_filter_is_found(self):
        self._config("Strict.filter")
        p = os.path.join(self.dir, "Strict.filter")
        _write(p, FILTER)
        self.assertEqual(L.find_user_filter(self.dir), p)

    def test_online_filter_in_its_folder_or_missing(self):
        self._config("xEN6PZT6")
        self.assertIsNone(L.find_user_filter(self.dir))                 # online filter not on disk
        os.makedirs(os.path.join(self.dir, "OnlineFilters"))
        p = os.path.join(self.dir, "OnlineFilters", "xEN6PZT6")
        _write(p, FILTER)
        self.assertEqual(L.find_user_filter(self.dir), p)

    def test_online_copy_found_by_its_name_or_as_the_newest(self):
        online = os.path.join(self.dir, "OnlineFilters")
        os.makedirs(online)
        old = os.path.join(online, "a1")
        _write(old, "#name:Old League" + chr(10) + FILTER)
        os.utime(old, (1000, 1000))
        mine = os.path.join(online, "b2")
        _write(mine, "#name:Shrimp Strict" + chr(10) + FILTER)
        self._config("Shrimp Strict")
        self.assertEqual(L.find_user_filter(self.dir), mine)                      # matched by "#name:"
        self.assertEqual(L.filter_name(mine), "Shrimp Strict")
        self._config("Something Else")
        self.assertEqual(L.find_user_filter(self.dir), mine)                      # newest copy the game saved
        os.utime(mine, (500, 500))
        self.assertEqual(L.find_user_filter(self.dir), old)

    def test_signature_changes_when_the_game_saves_a_new_version(self):
        self._config("Strict.filter")
        p = os.path.join(self.dir, "Strict.filter")
        _write(p, FILTER)
        os.utime(p, (1000, 1000))
        orig = L.game_dir
        L.game_dir = lambda: self.dir
        try:
            a = L.signature()
            os.utime(p, (2000, 2000))
            self.assertNotEqual(a, L.signature())
            self.assertEqual(L.signature()[0], p)
        finally:
            L.game_dir = orig

    def test_a_chosen_file_wins(self):
        p = os.path.join(self.dir, "mine.filter")
        _write(p, FILTER)
        self.assertEqual(L.find_user_filter(self.dir, override=p), p)

    def test_neversink_cache_and_offline_fallback(self):
        orig = L.NS_CACHE
        L.NS_CACHE = os.path.join(self.dir, "ns.filter")
        try:
            calls = []
            self.assertEqual(L._neversink(fetch=lambda: calls.append(1) or FILTER), FILTER)
            self.assertEqual(L._neversink(fetch=lambda: calls.append(1) or "new"), FILTER)    # fresh cache
            self.assertEqual(len(calls), 1)

            def offline():
                raise OSError("down")
            self.assertEqual(L._neversink(force=True, fetch=offline), FILTER)                # stale copy kept
            os.remove(L.NS_CACHE)
            self.assertIsNone(L._neversink(force=True, fetch=offline))
        finally:
            L.NS_CACHE = orig


if __name__ == "__main__":
    unittest.main()
