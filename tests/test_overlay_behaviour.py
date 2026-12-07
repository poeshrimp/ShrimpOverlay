"""Window closing rules, the Ctrl check, listed-item details and the filter-habit learning (bulb)."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402  (must run before any shrimp import)
import stub_tk  # noqa: F401
import samples as S
from shrimp import filters, learning, trade, winutil
from shrimp.ui import gfx, leave

WIN = (100, 100, 400, 300)          # x, y, w, h


class LeaveRules(unittest.TestCase):
    def test_moving_away_from_item_and_window_closes(self):
        self.assertEqual(leave.decide((1500, 900), [WIN], (560, 120), 70, False), (True, False))

    def test_near_the_item_or_the_window_stays(self):
        self.assertEqual(leave.decide((600, 130), [WIN], (560, 120), 70, False), (False, False))
        self.assertEqual(leave.decide((540, 380), [WIN], None, 70, False), (False, False))

    def test_entering_marks_the_window_as_yours(self):
        self.assertEqual(leave.decide((200, 200), [WIN], (560, 120), 70, False), (False, True))

    def test_after_entering_only_the_window_counts(self):
        # back over the item (90 px right of the window): the item spot no longer keeps it open
        self.assertEqual(leave.decide((590, 120), [WIN], (590, 120), 70, True), (True, True))
        self.assertEqual(leave.decide((530, 200), [WIN], (590, 120), 70, True), (False, True))

    def test_side_panel_counts_as_window(self):
        panel = (-200, 100, 290, 300)
        self.assertEqual(leave.decide((-100, 200), [WIN, panel], None, 70, True), (False, True))


class ClickAway(unittest.TestCase):
    """Ctrl+Alt+D keeps the window up while the cursor wanders; a click outside closes it."""

    def test_rule(self):
        panel = (-300, 100, 280, 500)
        self.assertTrue(leave.clicked_away((1500, 900), [WIN, panel], True, False))
        self.assertFalse(leave.clicked_away((1500, 900), [WIN], True, True))          # held since before: no click
        self.assertFalse(leave.clicked_away((1500, 900), [WIN], False, False))        # no button
        self.assertFalse(leave.clicked_away((200, 200), [WIN], True, False))          # inside the window
        self.assertFalse(leave.clicked_away((-100, 200), [WIN, panel], True, False))  # inside a side panel
        self.assertFalse(leave.clicked_away((1500, 900), [WIN], True, False, ours=True))   # a drop-down list

    def test_only_the_hotkey_window_closes_on_a_click(self):
        from shrimp.config import load_config
        from shrimp.ui.app import App
        app = App(dict(load_config()))
        app.wake((600, 400), None, True)                       # Ctrl+Alt+D
        self.assertTrue(app.locked and app._click_away)
        app.set_locked(True)                                   # the pin / moving it by hand: it stays
        self.assertFalse(app._click_away)
        app.wake((600, 400), None, True)
        app._wake_time -= 5
        orig = (winutil.key_down, winutil.cursor_pos)
        try:
            winutil.cursor_pos = lambda: (5000, 5000)
            app.root.winfo_containing = lambda *a: None
            winutil.key_down = lambda vk: False
            app._poll_click_away()
            self.assertTrue(app.visible)
            winutil.key_down = lambda vk: vk == winutil.VK_LBUTTON
            hidden = []
            app.hide = lambda *a: hidden.append(1)
            app._poll_click_away()
            self.assertEqual(hidden, [1])
            app.wake_manual()                                  # opened by hand (F4 / tray): no click rule
            self.assertFalse(app._click_away)
        finally:
            winutil.key_down, winutil.cursor_pos = orig


class CtrlHeld(unittest.TestCase):
    def setUp(self):
        self.orig = winutil.key_down
        winutil.KB_HOOK = True                   # these cases are about the hook's own record

    def tearDown(self):
        winutil.key_down = self.orig
        winutil.KB_HOOK = False
        sys.modules.pop("keyboard", None)

    def _kb(self, pressed):
        import types
        kb = types.ModuleType("keyboard")
        kb.is_pressed = lambda k: pressed
        sys.modules["keyboard"] = kb

    def test_a_stuck_windows_key_state_does_not_count(self):
        winutil.key_down = lambda vk: True
        self._kb(False)                   # the hook saw Ctrl go up: Windows' state is stale
        self.assertFalse(winutil.ctrl_held())

    def test_without_the_hook_the_keyboard_library_is_never_asked(self):
        """keyboard.is_pressed() would install the low-level hook, and a hook makes every key in the game wait."""
        winutil.KB_HOOK = False
        winutil.key_down = lambda vk: True
        import types
        kb = types.ModuleType("keyboard")
        kb.is_pressed = lambda k: (_ for _ in ()).throw(AssertionError("hook installed"))
        sys.modules["keyboard"] = kb
        self.assertTrue(winutil.ctrl_held())

    def test_only_a_blocked_check_key_gets_a_hook(self):
        names = ["check", "check_locked", "quick", "hide", "macro0"]
        self.assertEqual(winutil.hooked_hotkeys({"suppress_check_key": False}, names), [])
        self.assertEqual(winutil.hooked_hotkeys({}, names), [])
        self.assertEqual(winutil.hooked_hotkeys({"suppress_check_key": True}, names), ["check", "check_locked"])

    def test_poller_reads_the_usual_key_names(self):
        P = winutil.parse_hotkey
        self.assertEqual(P("ctrl+alt+d"), (frozenset({"ctrl", "alt"}), 0x44))
        self.assertEqual(P("num 5"), (frozenset(), 0x65))
        self.assertEqual(P("ctrl+page up"), (frozenset({"ctrl"}), 0x21))
        self.assertEqual(P("f12"), (frozenset(), 0x7B))
        self.assertIsNone(P("ctrl+"))
        self.assertIsNone(P("mouse4"))

    def test_both_agree(self):
        winutil.key_down = lambda vk: True
        self._kb(True)
        self.assertTrue(winutil.ctrl_held())
        winutil.key_down = lambda vk: False
        self.assertFalse(winutil.ctrl_held())


FETCHED = {"id": "x", "listing": {"price": {"amount": 40, "currency": "chaos"}, "indexed": "2026-12-01T10:00:00Z",
                                  "account": {"name": "Seller#1", "online": {"league": "L"}}, "whisper": "@a hi"},
           "item": {"name": "Doom Grip", "typeLine": "Apothecary's Gloves", "frameType": 2, "ilvl": 85,
                    "identified": True, "corrupted": True, "influences": {"hunter": True},
                    "implicitMods": ["+6% to Chaos Damage over Time Multiplier"],
                    "explicitMods": ["+80 to maximum Life", "+40% to Fire Resistance"],
                    "craftedMods": ["+15% to Cold Resistance"],
                    "sockets": [{"group": 0, "sColour": "R"}, {"group": 0, "sColour": "G"}, {"group": 1, "sColour": "B"}]}}

FETCHED_NEW = {"id": "y", "listing": FETCHED["listing"], "item": {   # the trade site's current shape (Dec 2026)
    "name": "Cataclysm Hand", "typeLine": "Apothecary's Gloves", "baseType": "Apothecary's Gloves", "rarity": "Rare",
    "frameType": 2, "ilvl": 84, "identified": True, "note": "~b/o 80 chaos",
    "sockets": [{"group": 0, "attr": "I", "sColour": "B"}],
    "properties": [{"name": "Armour", "values": [["156", 1]], "type": 16},
                   {"name": "Energy Shield", "values": [["44", 1]], "type": 18},
                   {"name": "Requires nothing", "values": [["1", 0]]}],
    "implicitMods": [{"description": "+16% to Damage over Time Multiplier", "domain": "implicit",
                      "mods": [{"level": 85, "magnitudes": [{"min": "14", "max": "18"}]}]}],
    "explicitMods": [
        {"description": "+12 to Dexterity", "domain": "explicit",
         "mods": [{"name": "of the Mongoose", "tier": "S10", "magnitudes": [{"min": "8", "max": "12"}]}]},
        {"description": "+44 to Armour\n+14 to maximum Energy Shield", "domain": "explicit",
         "mods": [{"name": "Sanctified", "tier": "P2", "magnitudes": [{"min": "28", "max": "48"},
                                                                    {"min": "13", "max": "22"}]}]},
        {"description": "+59 to maximum Life", "flags": {"crafted": True}, "domain": "crafted",
         "mods": [{"name": "Upgraded", "tier": "R4", "magnitudes": [{"min": "56", "max": "70"}]}]}],
    "extended": {"ar": 187, "es": 53, "text": "SXRlbQ=="}}}


class ListedItem(unittest.TestCase):
    def test_current_trade_format_keeps_every_mod_with_tier_and_rolls(self):
        info = trade.parse_listing(FETCHED_NEW)["item"]
        got = [(m["kind"], m["text"], m["tier"], m["ranges"]) for m in info["mods"]]
        self.assertEqual(got, [
            ("implicit", "+16% to Damage over Time Multiplier", "", "14–18"),
            ("explicit", "+12 to Dexterity", "S10", "8–12"),
            ("explicit", "+44 to Armour", "P2", "28–48, 13–22"),       # hybrid: rolls once
            ("explicit", "+14 to maximum Energy Shield", "P2", ""),
            ("crafted", "+59 to maximum Life", "R4", "56–70")])
        self.assertEqual(info["affixes"], {"prefix": 1, "suffix": 1})          # the hybrid counts once
        self.assertEqual(info["props"], [("Armour", "156"), ("Energy Shield", "44")])
        self.assertEqual(info["note"], "~b/o 80 chaos")

    def test_odd_entries_are_skipped_not_fatal(self):
        item = dict(FETCHED_NEW["item"], explicitMods=[None, 5, {"domain": "explicit"}, "+1 to Strength"])
        self.assertEqual([m["text"] for m in trade.item_details(item)["mods"]],
                         ["+16% to Damage over Time Multiplier", "+1 to Strength"])

    def test_details_are_kept_with_the_listing(self):
        lst = trade.parse_listing(FETCHED)
        info = lst["item"]
        self.assertEqual((info["name"], info["type"], info["rarity"], info["ilvl"]),
                         ("Doom Grip", "Apothecary's Gloves", "rare", 85))
        self.assertEqual([(m["kind"], m["text"]) for m in info["mods"]],
                         [("implicit", "+6% to Chaos Damage over Time Multiplier"), ("explicit", "+80 to maximum Life"),
                          ("explicit", "+40% to Fire Resistance"), ("crafted", "+15% to Cold Resistance")])
        self.assertEqual((info["sockets"], info["links"]), ("R-G B", 2))
        self.assertEqual(info["flags"], ["corrupted", "hunter"])
        self.assertEqual(lst["status"], "online")

    def test_offline_and_instant_buyout_status(self):
        off = dict(FETCHED, listing=dict(FETCHED["listing"], account={"name": "a"}))
        self.assertEqual(trade.parse_listing(off)["status"], "offline")
        fee = dict(FETCHED, listing=dict(FETCHED["listing"], account={"name": "a"}, fee=5))
        self.assertEqual(trade.parse_listing(fee)["status"], "online")

    def test_mods_your_search_required_are_marked(self):
        from shrimp.statmatch import norm_stat
        from shrimp.ui.tab_price import searched_norms
        state = {"rows": [
            {"kind": "stat", "text": "+# to maximum Life", "enabled": True},
            {"kind": "stat", "text": "+# to Dexterity", "enabled": False},
            {"kind": "pseudo", "text": "+#% total Elemental Resistance", "enabled": True}]}
        w = searched_norms(state)
        self.assertIn(norm_stat("+80 to maximum Life"), w)
        self.assertIn(norm_stat("+40% to Fire Resistance"), w)          # feeds the ticked resistance total
        self.assertNotIn(norm_stat("+41 to Dexterity"), w)


def gloves_state(rows, rarity="rare"):
    return {"rarity": rarity, "display_name": "X", "category": "armour",
            "parsed": {"item_class": "Gloves", "props": {"Armour": "200", "Energy Shield": "80"}, "is_armour": True,
                       "flags": set(), "base": "Apothecary's Gloves"},
            "rows": [dict(r) for r in rows]}


ROWS = [{"kind": "stat", "text": "+# to Dexterity", "enabled": False},
        {"kind": "pseudo", "id": "pseudo.life", "text": "+# total maximum Life", "enabled": True},
        {"kind": "equip", "equip": "ar", "text": "Armour", "enabled": True}]


class Learning(unittest.TestCase):
    def setUp(self):
        self.t = [1_000_000.0]
        self.path = os.path.join(tempfile.mkdtemp(), "learning.json")
        self.L = learning.Learner(self.path, now=lambda: self.t[0])

    def check(self, dex_on, life_on=True, rows=ROWS, mode="normal"):
        """One price check the way it runs: the overlay offers its ticks (habits applied), you set yours, you search."""
        st = gloves_state(rows)
        self.L.apply(st, mode)
        for r in st["rows"]:
            if r["kind"] == "stat" and dex_on is not None:
                r["enabled"] = dex_on
            elif r["kind"] == "pseudo":
                r["enabled"] = life_on
        self.L.observe(st)
        self.L.commit()
        self.t[0] += 3600
        return st

    def test_context_levels(self):
        self.assertEqual(learning.context(gloves_state(ROWS)),
                         ["g", "rare|Gloves", "rare|Gloves|str/int", "rare|Gloves|str/int|-"])
        u = gloves_state(ROWS, "unique")
        self.assertEqual(learning.context(u), ["g", "u|X"])

    def test_five_of_your_own_ticks_turn_it_on(self):
        for _ in range(4):
            self.check(dex_on=True)
        st = gloves_state(ROWS)
        self.assertEqual(self.L.apply(st), 0)                            # four is not a habit yet
        self.check(dex_on=True)
        st = gloves_state(ROWS)
        self.assertEqual(self.L.apply(st), 1)
        dex = st["rows"][0]
        self.assertEqual((dex["enabled"], dex.get("learned")), (True, True))
        self.assertNotIn("learned", st["rows"][2])                       # armour/DPS rows are not learned

    def test_defaults_left_alone_teach_nothing(self):
        for _ in range(20):
            self.check(dex_on=None)                                      # never touched: ticked stays ticked ...
        st = gloves_state(ROWS)
        self.assertEqual(self.L.apply(st), 0)
        self.assertFalse(any(r.get("learned") for r in st["rows"]))

    def test_combined_rows_are_never_learned(self):
        for _ in range(12):
            self.check(dex_on=None, life_on=False)                       # always unticks the life total
        st = gloves_state(ROWS)
        self.L.apply(st)
        self.assertTrue(st["rows"][1]["enabled"])
        self.assertFalse(st["rows"][1].get("learned"))

    def test_occasional_ticks_are_not_a_habit(self):
        for i in range(15):
            self.check(dex_on=(i % 3 == 0))                              # 5 ticks in 15 checks: a third of the time
        self.assertEqual(self.L.apply(gloves_state(ROWS)), 0)

    def test_unticking_a_default_is_learned_too(self):
        rows = [dict(ROWS[0], enabled=True)]
        for _ in range(5):
            self.check(dex_on=False, rows=rows)
        st = gloves_state(rows)
        self.L.apply(st)
        self.assertEqual((st["rows"][0]["enabled"], st["rows"][0]["learned"]), (False, True))

    def test_undoing_a_learned_tick_twice_stops_it(self):
        for _ in range(5):
            self.check(dex_on=True)
        for _ in range(2):
            st = self.check(dex_on=False)                                # offered ticked (bulb), you untick it
        self.assertTrue(st["rows"][0]["learned"])
        self.assertEqual(self.L.apply(gloves_state(ROWS)), 0)

    def test_habit_stays_with_its_kind_of_item(self):
        for _ in range(6):
            self.check(dex_on=True)
        boots = gloves_state(ROWS)
        boots["parsed"]["item_class"] = "Boots"
        self.assertEqual(self.L.apply(boots), 0)                         # gloves habit, not every item

    def test_careful_mode_needs_ten_and_off_does_nothing(self):
        for _ in range(6):
            self.check(dex_on=True, mode="careful")
        self.assertEqual(self.L.apply(gloves_state(ROWS), "careful"), 0)
        self.assertEqual(self.L.apply(gloves_state(ROWS), "off"), 0)
        for _ in range(4):
            self.check(dex_on=True, mode="careful")
        self.assertEqual(self.L.apply(gloves_state(ROWS), "careful"), 1)

    def test_only_the_last_search_of_a_check_counts(self):
        st = gloves_state(ROWS)
        self.L.apply(st)
        st["rows"][0]["enabled"] = True
        self.L.observe(st)
        st["rows"][0]["enabled"] = False                                # refined, searched again
        self.L.observe(st)
        self.L.commit()
        rec = self.L.counters["rare|Gloves"]["t+:s:# to dexterity"]
        self.assertEqual(rec[:2], [0.0, 1.0])

    def test_habits_fade(self):
        for _ in range(5):
            self.check(dex_on=True)
        self.t[0] += 60 * 7 * 86400                                    # most of a year later
        self.assertEqual(self.L.apply(gloves_state(ROWS)), 0)

    def test_saved_and_forgotten(self):
        for _ in range(5):
            self.check(dex_on=True)
        self.L.save()
        again = learning.Learner(self.path, now=lambda: self.t[0])
        self.assertEqual(again.apply(gloves_state(ROWS)), 1)
        again.reset()
        self.assertEqual(learning.Learner(self.path, now=lambda: self.t[0]).apply(gloves_state(ROWS)), 0)

    def test_old_counts_of_untouched_defaults_are_dropped(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"v": learning.VERSION, "loose2": True,
                       "counters": {"rare|Gloves": {"s:# to dexterity": [9, 9, 1], "m:v:*": [1, 9, 1]}}}, f)
        L = learning.Learner(self.path, now=lambda: 2.0)
        self.assertEqual(L.counters["rare|Gloves"], {"m:v:*": [1, 9, 1]})

    def test_folded_rows_keep_their_default(self):
        rows = [dict(ROWS[0], folded=True)]
        for _ in range(6):
            self.check(dex_on=True, rows=rows)
        st = gloves_state(rows)
        self.assertEqual(self.L.apply(st), 0)


MIN_ROWS = [{"kind": "stat", "text": "+# to maximum Life", "value": 100, "min_default": 90, "enabled": True},
            {"kind": "stat", "text": "+#% to Fire Resistance", "value": 40, "min_default": 36, "enabled": True},
            {"kind": "stat", "text": "+# to Dexterity", "value": 30, "min_default": 27, "enabled": False}]


class LearnMinimums(unittest.TestCase):
    """How far below the roll you set minimums, learned per kind of item (and per modifier)."""
    def setUp(self):
        self.t = [1_000_000.0]
        self.L = learning.Learner(os.path.join(tempfile.mkdtemp(), "l.json"), now=lambda: self.t[0])

    def searched(self, frac, rows=MIN_ROWS, rarity="rare"):
        st = gloves_state(rows, rarity)
        for r in st["rows"]:
            r["min"] = learning.loose_min(r, "v", frac) if r["enabled"] else r["min_default"]
            r["max"] = None
        self.L.observe(st)
        self.L.commit()
        self.t[0] += 3600

    def fresh(self, rows=MIN_ROWS, rarity="rare"):
        st = gloves_state(rows, rarity)
        for r in st["rows"]:
            r["min"], r["max"] = r["min_default"], None
        return st

    def test_looseness_of_a_row(self):
        r = dict(MIN_ROWS[0], min=80, max=None)
        self.assertEqual(learning.looseness(r), ("v", 0.2))
        self.assertIsNone(learning.looseness(dict(r, max=100)))          # searched by its maximum
        self.assertIsNone(learning.looseness(dict(r, min_default=100)))  # pinned to the roll by an item rule
        self.assertIsNone(learning.looseness(dict(r, fixed=True)))
        u = dict(r, unique=True, range=(100, 80, 120), min=96)
        self.assertEqual(learning.looseness(u), ("r", 0.1))               # 4 of a 40-wide range

    def test_two_checks_at_minus_30_percent_become_the_default(self):
        self.searched(0.30)
        st = self.fresh()
        self.assertEqual(self.L.apply_minimums(st), 0)                    # one check: nothing yet
        self.searched(0.30)
        self.searched(0.30)
        st = self.fresh()
        n = self.L.apply_minimums(st)
        life, fire, dex = st["rows"]
        self.assertEqual(n, 3)
        self.assertTrue(life["learned_min"])
        self.assertLess(life["min"], 90)                                  # moved toward 70, shrunk by the prior
        self.assertGreaterEqual(life["min"], 70)
        self.assertEqual(life["min"], life["min_default"])                # Reset keeps the learned minimum
        self.assertLess(dex["min"], 27)                                   # never-ticked rows follow the overall habit

    def test_exact_searchers_get_exact_minimums(self):
        for _ in range(6):
            self.searched(0.0)
        st = self.fresh()
        self.L.apply_minimums(st)
        self.assertEqual([r["min"] for r in st["rows"][:2]], [100.0, 40.0])

    def test_default_habit_changes_nothing(self):
        for _ in range(4):
            self.searched(0.10)
        st = self.fresh()
        self.assertEqual(self.L.apply_minimums(st), 0)
        self.assertFalse(any(r.get("learned_min") for r in st["rows"]))

    def test_per_modifier_habit(self):
        rows = [dict(r, enabled=True) for r in MIN_ROWS[:2]]
        for _ in range(6):
            st = gloves_state(rows)
            st["rows"][0]["min"], st["rows"][1]["min"] = 100, 28         # life exact, resistance -30%
            for r in st["rows"]:
                r["max"] = None
            self.L.observe(st)
            self.L.commit()
            self.t[0] += 3600
        st = self.fresh(rows)
        self.L.apply_minimums(st)
        life, fire = st["rows"]
        self.assertGreater(life["min"], 90)
        self.assertLess(fire["min"], 36)

    def test_unique_lines_learn_a_share_of_their_range(self):
        rows = [{"kind": "stat", "text": "+# to maximum Life", "value": 100, "min_default": 96,
                 "range": (100, 80, 120), "enabled": True}]
        for _ in range(4):
            st = gloves_state(rows, "unique")
            st["rows"][0].update(min=100, max=None)                       # always searches the exact roll
            self.L.observe(st)
            self.L.commit()
            self.t[0] += 3600
        st = self.fresh(rows, "unique")
        self.assertEqual(self.L.apply_minimums(st), 1)
        self.assertGreater(st["rows"][0]["min"], 96)
        # a rare's habit does not leak into this unique: its own kind ("r") and its own name level
        self.assertNotIn("m:v:*", self.L.counters["u|X"])

    def test_untouched_minimums_do_not_drift(self):
        """Searching with the offered minimums must not make the next ones looser (rounding down fed back)."""
        rows = [{"kind": "stat", "text": "+# to Dexterity", "value": 24, "min_default": 21, "enabled": True},
                {"kind": "stat", "text": "Gain # Life per Enemy Hit with Attacks", "value": 4, "min_default": 3,
                 "enabled": True}]
        for _ in range(3):
            self.searched(0.30, rows)
        seen = []
        for _ in range(12):
            st = self.fresh(rows)
            self.L.apply_minimums(st)
            for r in st["rows"]:
                r["min"] = r["min_default"]                               # searched as offered
            seen.append([r["min"] for r in st["rows"]])
            self.L.observe(st)
            self.L.commit()
            self.t[0] += 3600
        self.assertEqual(seen[-1], seen[2])                               # settled, not creeping down

    def test_a_small_roll_does_not_set_the_overall_habit(self):
        rows = [{"kind": "stat", "text": "Gain # Life per Enemy Hit with Attacks", "value": 4, "min_default": 3,
                 "enabled": True},
                {"kind": "stat", "text": "+# to Dexterity", "value": 30, "min_default": 27, "enabled": False}]
        for _ in range(4):
            st = gloves_state(rows)
            st["rows"][0].update(min=2, max=None)                         # 50% - all a roll of 4 can do
            st["rows"][1].update(min=27, max=None)
            self.L.observe(st)
            self.L.commit()
            self.t[0] += 3600
        st = self.fresh(rows)
        self.L.apply_minimums(st)
        self.assertEqual(st["rows"][1]["min"], 27)                        # Dexterity keeps the shipped minimum
        self.assertFalse(st["rows"][1].get("learned_min"))

    def test_drifted_minimums_from_before_are_dropped_once(self):
        path = os.path.join(tempfile.mkdtemp(), "l.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"v": learning.VERSION, "counters": {"g": {"m:v:*": [9, 10, 1], "t+:s:x": [1, 2, 1]}}}, f)
        L = learning.Learner(path, now=lambda: 2.0)
        self.assertEqual(L.counters["g"], {"t+:s:x": [1, 2, 1]})            # tick habits kept
        L.counters["g"]["m:v:*"] = [1, 2, 1]
        L.save()
        self.assertIn("m:v:*", learning.Learner(path, now=lambda: 2.0).counters["g"])

    def test_off_does_nothing(self):
        for _ in range(4):
            self.searched(0.30)
        self.assertEqual(self.L.apply_minimums(self.fresh(), "off"), 0)



class EngineLearning(unittest.TestCase):
    def test_engine_sets_minimums_by_habit(self):
        from test_core import EngineFlow
        EngineFlow.setUp(self)
        self.eng.learner = learning.Learner(os.path.join(tempfile.mkdtemp(), "l.json"))
        orig = trade.search_and_fetch
        trade.search_and_fetch = lambda league, body, n=10: {"id": "s", "total": 1, "listings": [], "icon": None,
                                                             "url": "u"}
        try:
            for _ in range(3):
                st = EngineFlow.state(self, S.RARE_GLOVES)
                filters.apply_preset(st["rows"], 0.30)      # the user always searches 30% under
                self.eng.search(st)
                self.eng.learner.commit()
            st = EngineFlow.state(self, S.RARE_GLOVES)
        finally:
            trade.search_and_fetch = orig
        self.assertGreater(st["learned_min"], 0)
        r = next(r for r in st["rows"] if r.get("learned_min"))
        self.assertLess(r["min"], r["value"] * 0.9)

    def test_engine_ticks_by_habit_after_five_of_your_ticks(self):
        from test_core import EngineFlow
        EngineFlow.setUp(self)
        self.eng.learner = learning.Learner(os.path.join(tempfile.mkdtemp(), "l.json"))
        orig = trade.search_and_fetch
        trade.search_and_fetch = lambda league, body, n=10: {"id": "s", "total": 1, "listings": [], "icon": None,
                                                             "url": "u"}
        try:
            for _ in range(5):
                st = EngineFlow.state(self, S.RARE_GLOVES)
                dex = next(r for r in st["rows"] if r["text"] == "+# to Dexterity" and r["kind"] == "stat")
                self.assertFalse(dex.get("learned"))
                dex["enabled"] = True                       # the user always ticks Dexterity
                self.eng.search(st)
                self.eng.learner.commit()                   # the next check would do this
            st = EngineFlow.state(self, S.RARE_GLOVES)
        finally:
            trade.search_and_fetch = orig
        dex = next(r for r in st["rows"] if r["text"] == "+# to Dexterity" and r["kind"] == "stat")
        self.assertTrue(dex["enabled"] and dex["learned"])
        self.assertEqual(st["learned"], 1)


class EngineSearchHistory(unittest.TestCase):
    def test_second_run_of_the_same_search_gets_a_recap(self):
        from test_core import EngineFlow
        from shrimp import historydb
        EngineFlow.setUp(self)
        self.eng._search_db = historydb.HistoryDB(os.path.join(tempfile.mkdtemp(), "s.sqlite"))
        orig = trade.search_and_fetch
        trade.search_and_fetch = lambda league, body, n=10: {
            "id": "s", "total": 2, "icon": None, "url": "u",
            "listings": [{"account": "A", "amount": 5, "currency": "chaos", "indexed": "t"},
                         {"account": "B", "amount": 6, "currency": "chaos", "indexed": "t"}]}
        try:
            first = EngineFlow.state(self, S.RARE_GLOVES)
            self.eng.search(first)
            self.assertIsNone(first["result"].get("recap"))
            again = EngineFlow.state(self, S.RARE_GLOVES)
            self.eng.search(again)
            other = EngineFlow.state(self, S.RARE_GLOVES)
            next(r for r in other["rows"] if r["kind"] == "stat")["enabled"] ^= True     # a different search
            self.eng.search(other)
        finally:
            trade.search_and_fetch = orig
        self.assertEqual(first["result"]["query_key"], again["result"]["query_key"])
        self.assertEqual(again["result"]["recap"]["n"], 1)
        self.assertNotEqual(other["result"]["query_key"], first["result"]["query_key"])
        self.assertIsNone(other["result"].get("recap"))


class Resp:
    def __init__(self, **headers):
        self.headers = headers


class RateLimit(unittest.TestCase):
    def setUp(self):
        self.t = [1000.0]
        self.L = trade._Limiter(now=lambda: self.t[0])

    def test_busiest_window_is_reported_and_drains(self):
        self.L.observe(Resp(**{"X-Rate-Limit-Policy": "trade-search-request-limit", "X-Rate-Limit-Rules": "Ip",
                               "X-Rate-Limit-Ip": "8:10:60,15:60:300", "X-Rate-Limit-Ip-State": "5:10:0,6:60:0"}))
        st = self.L.status()
        self.assertEqual((st["hits"], st["max"], st["period"]), (5, 8, 10))
        self.assertAlmostEqual(st["usage"], 5 / 8)
        self.t[0] += 11                                   # the 10 s window has passed; the 60 s one still counts
        st = self.L.status()
        self.assertEqual((st["hits"], st["max"], st["period"]), (6, 15, 60))
        self.t[0] += 60
        self.assertEqual(self.L.status()["usage"], 0.0)

    def test_a_full_window_is_waited_out_not_crept_into(self):
        hdr = lambda hits: Resp(**{"X-Rate-Limit-Policy": "search", "X-Rate-Limit-Rules": "Ip",
                                   "X-Rate-Limit-Ip": "5:300:1800", "X-Rate-Limit-Ip-State": f"{hits}:300:0"})
        sends = []
        for i in range(4):                               # four searches, 10 s apart
            self.assertEqual(self.L.delay("search"), 0.0)
            if i:
                self.L.sent["search"].append(self.t[0])  # what wait() records once the policy is known
            sends.append(self.t[0])
            self.L.observe(hdr(i + 1), "search")
            self.t[0] += 10
        # 4 of 5 used, one must stay free: the next one waits until the first search has left the window
        self.assertAlmostEqual(self.L.delay("search"), sends[0] + 300 - self.t[0])
        self.assertEqual(self.L.delay("fetch"), 0.0)     # another endpoint's policy is not held up

    def test_hits_from_the_browser_count_until_their_window_passes(self):
        self.L.observe(Resp(**{"X-Rate-Limit-Policy": "search", "X-Rate-Limit-Rules": "Ip",
                               "X-Rate-Limit-Ip": "5:60:600", "X-Rate-Limit-Ip-State": "4:60:0"}), "search")
        self.assertAlmostEqual(self.L.delay("search"), 60.0)   # 1 ours + 3 others: full
        self.t[0] += 61
        self.assertEqual(self.L.delay("search"), 0.0)

    def test_waiting_for_a_window_leaves_the_lock_free_and_shows_a_countdown(self):
        self.L.observe(Resp(**{"X-Rate-Limit-Policy": "search", "X-Rate-Limit-Rules": "Ip",
                               "X-Rate-Limit-Ip": "5:60:600", "X-Rate-Limit-Ip-State": "4:60:0"}), "search")
        seen = []

        def sleep(d):                                    # what the UI's bar does meanwhile
            got = self.L.lock.acquire(blocking=False)
            if got:
                self.L.lock.release()
            seen.append((got, round(self.L.status()["wait"])))
            self.t[0] += d
        self.L.wait("search", sleep=sleep)
        self.assertEqual(seen, [(True, 60)])
        self.assertEqual(self.L.status()["wait"], 0.0)     # sent: no countdown left
        self.assertEqual(len(self.L.sent["search"]), 2)

    def test_lockout_shows_a_countdown(self):
        self.L.observe(Resp(**{"X-Rate-Limit-Rules": "Ip", "X-Rate-Limit-Ip": "8:10:60",
                               "X-Rate-Limit-Ip-State": "9:10:60"}))
        self.assertGreater(self.L.status()["wait"], 59)

    def test_account_rules_count_too_and_listeners_hear_it(self):
        heard = []
        self.L.on_change = lambda: heard.append(1)
        self.L.observe(Resp(**{"X-Rate-Limit-Rules": "Account,Ip", "X-Rate-Limit-Account": "3:5:60",
                               "X-Rate-Limit-Account-State": "3:5:0", "X-Rate-Limit-Ip": "8:10:60",
                               "X-Rate-Limit-Ip-State": "1:10:0"}))
        self.assertEqual(self.L.status()["max"], 3)
        self.assertTrue(heard)

    def test_bar_text_and_colour(self):
        from shrimp.ui.app import App
        from shrimp.ui import theme as T
        view = App.limit_view
        self.assertEqual(view(None, {"usage": 0, "max": 0, "wait": 0, "hits": 0, "period": 0})[0], False)
        show, frac, col, text = view(None, {"usage": 0.9, "max": 8, "hits": 7, "period": 10, "wait": 0})
        self.assertEqual((show, col, text), (True, T.CORAL, "trade 7/8 per 10s"))
        self.assertEqual(view(None, {"usage": 0.3, "max": 15, "hits": 4, "period": 300, "wait": 0})[3],
                         "trade 4/15 per 5m")
        self.assertIn("wait 13s", view(None, {"usage": 1, "max": 8, "hits": 8, "period": 10, "wait": 12.2})[3])


class Bulb(unittest.TestCase):
    def test_bulb_icon_renders(self):
        im = gfx.bulb_img(14)
        self.assertEqual(im.size, (14, 14))
        self.assertIsNotNone(im.getbbox())


class CheckNeverBlocks(unittest.TestCase):
    def test_a_slow_check_never_swallows_the_next_hotkey(self):
        """A check still searching (or waiting out the rate limit) held the lock for its whole run, so every later
        press did nothing until it finished: now only the copy is locked."""
        import threading
        from shrimp import clipboard, engine

        class UI:
            def post(self, fn, *a): pass
            def __getattr__(self, n): return lambda *a, **k: None
        eng = engine.Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10},
                            UI())
        eng.ready.set()
        texts = iter(["first item", "second item"])
        started, release = [], threading.Event()

        def slow(text, *a, **k):
            started.append(text)
            if text == "first item":
                release.wait(5)                          # the first check hangs in its search
        real_grab = clipboard.grab_item_text
        clipboard.grab_item_text = lambda: next(texts)
        eng._price_text = slow
        try:
            t = threading.Thread(target=eng.check)
            t.start()
            for _ in range(200):
                if started:
                    break
                threading.Event().wait(0.01)
            eng.check()                                    # pressed again while the first still runs
            self.assertEqual(started, ["first item", "second item"])
        finally:
            release.set()
            t.join(5)
            clipboard.grab_item_text = real_grab


class TradeCompanionDefault(unittest.TestCase):
    def test_off_on_a_new_install_and_kept_on_once_turned_on(self):
        from shrimp import config
        with tempfile.TemporaryDirectory() as d:
            real = config.CONFIG_PATH
            config.CONFIG_PATH = os.path.join(d, "config.json")
            try:
                cfg = config.load_config()                      # first start: the defaults are written
                self.assertFalse(cfg["trade_companion"])
                cfg["trade_companion"] = True                   # the user turns it on in Settings
                config.save_config(cfg)
                self.assertTrue(config.load_config()["trade_companion"])
            finally:
                config.CONFIG_PATH = real


if __name__ == "__main__":
    unittest.main()
