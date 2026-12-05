"""Retier / hide in the loot filter: local copy of an online filter, override section, sync after upstream updates."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import _isolate  # noqa: F401,E402
from shrimp import filteredit as FE, lootfilter as LF

NL = chr(10)
TAB = chr(9)


def block(head, conds, style):
    return NL.join([head] + [TAB + c for c in conds] + [TAB + s for s in style]) + NL + NL


FILTER = ("#name:Shrimp Strict" + NL + "#author: test" + NL + NL
          + block("Show # $type->divination $tier->t1", ['Class == "Divination Cards"', 'BaseType == "The Doctor"'],
                  ["SetTextColor 0 0 255 255", "SetBackgroundColor 255 255 255 255", "PlayAlertSound 6 300",
                   "MinimapIcon 0 Red Star"])
          + block("Show # $type->divination $tier->t2", ['Class == "Divination Cards"', 'BaseType == "The Nurse"'],
                  ["SetTextColor 255 255 255", "SetBackgroundColor 0 20 180"])
          + block("Show # $type->divination $tier->t4", ['Class == "Divination Cards"', 'BaseType == "The Fortunate"'],
                  ["SetTextColor 0 0 0", "SetBackgroundColor 39 141 192"])
          + block("Hide # $type->divination $tier->t5", ['Class == "Divination Cards"', 'BaseType == "Rain of Chaos"'],
                  ["SetTextColor 39 141 192", "SetBackgroundColor 20 20 0"])
          + block("Show # $type->uniques $tier->t1", ["Rarity == Unique", 'BaseType == "Leather Belt"'],
                  ["SetBackgroundColor 175 96 37"])
          + block("Show # $type->uniques $tier->t3", ["Rarity == Unique", 'BaseType == "Studded Belt"'],
                  ["SetBackgroundColor 50 50 50"])
          + block("Show # $type->divination $tier->restex", ['Class == "Divination Cards"'], ["SetTextColor 255 0 255"]))

CARD = {"class": "Divination Cards", "base": "The Fortunate"}


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def write(p, text):
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = os.path.join(self.dir, "edits.json")
        self._orig_store, FE.STORE = FE.STORE, self.store
        os.makedirs(os.path.join(self.dir, "OnlineFilters"))
        self.online = os.path.join(self.dir, "OnlineFilters", "xEN6PZT6")
        write(self.online, FILTER)
        self.select("xEN6PZT6")

    def tearDown(self):
        FE.STORE = self._orig_store

    def select(self, name):
        write(os.path.join(self.dir, "production_Config.ini"), f"[UI]{NL}item_filter={name}{NL}")

    def edit(self, ctx, action, tier=None):
        blocks = LF.parse(rd(LF.find_user_filter(self.dir)))
        info = FE.tier_options(blocks, ctx)
        return FE.apply_edit(ctx, action, tier, info, folder=self.dir, store_path=self.store), info

    def look(self, ctx):
        path = LF.find_user_filter(self.dir)
        return LF.style_for(LF.parse(rd(path)), ctx.get("class"), ctx["base"],
                            **{k: v for k, v in ctx.items() if k not in ("class", "base")})


class Options(Base):
    def test_tiers_of_the_same_type_are_offered(self):
        info = FE.tier_options(LF.parse(FILTER), CARD)
        self.assertEqual((info["tier"], info["type"], info["hidden"]), ("t4", "divination", False))
        self.assertEqual([o["tier"] for o in info["options"]], ["t1", "t2", "t4", "t5"])
        self.assertFalse(info["options"][-1]["show"])                       # t5 is a Hide tier
        uni = FE.tier_options(LF.parse(FILTER), {"base": "Studded Belt", "rarity": "Unique", "class": "Belts"})
        self.assertEqual([o["tier"] for o in uni["options"]], ["t1", "t3"])

    def test_rarity_and_numbers_are_judged_when_known(self):
        self.assertTrue(LF.judge("Rarity", "<=", ["Rare"], {"rarity": "Magic"}))
        self.assertFalse(LF.judge("Rarity", "==", ["Unique"], {"rarity": "Rare"}))
        self.assertTrue(LF.judge("ItemLevel", ">=", ["82"], {"ilvl": 84}))
        self.assertIsNone(LF.judge("ItemLevel", ">=", ["82"], {}))
        self.assertTrue(LF.judge("Corrupted", "", ["True"], {"corrupted": True}))


class OnlineFilter(Base):
    def test_retier_writes_a_local_copy_with_the_section_on_top(self):
        res, _ = self.edit(CARD, "tier", "t1")
        self.assertTrue(res["ok"], res)
        local = os.path.join(self.dir, "Shrimp Strict (Shrimp).filter")
        self.assertEqual(res["local"], local)
        self.assertEqual(res["command"], "/itemfilter Shrimp Strict (Shrimp)")
        text = rd(local)
        self.assertTrue(text.startswith("#name:Shrimp Strict (Shrimp)"))
        self.assertLess(text.index(FE.START), text.index("$tier->t1 !") if "$tier->t1 !" in text else
                        text.index("Show # $type->divination $tier->t1" + NL))
        self.assertEqual(rd(self.online), FILTER)      # the online copy is untouched
        st = self.look(CARD)
        self.assertEqual((st["tier"], st["bg"], st["text"]), ("t1", (255, 255, 255), (0, 0, 255)))
        self.assertIn("PlayAlertSound 6 300", text)                             # the t1 sound came along
        self.assertEqual(LF.find_user_filter(self.dir), local)                  # the overlay reads the copy

    def test_reload_once_the_game_uses_the_copy_and_edits_replace_each_other(self):
        self.edit(CARD, "tier", "t1")
        self.select("Shrimp Strict (Shrimp)")
        res, _ = self.edit(CARD, "tier", "t2")
        self.assertEqual(res["command"], "/reloaditemfilter")
        text = rd(res["local"])
        self.assertEqual(text.count(FE.START), 1)
        self.assertEqual(self.look(CARD)["tier"], "t2")

    def test_hide_show_and_reset(self):
        self.edit(CARD, "hide")
        self.assertTrue(self.look(CARD)["hidden"])
        rain = {"class": "Divination Cards", "base": "Rain of Chaos"}
        self.edit(rain, "show", "t5")
        st = self.look(rain)
        self.assertFalse(st["hidden"])
        self.assertEqual(st["bg"], (20, 20, 0))                                 # shown with its own tier's look
        self.edit(CARD, "reset")
        self.assertEqual(self.look(CARD)["tier"], "t4")
        self.assertIsNone(FE.edit_for(CARD, self.store))
        self.assertEqual(FE.edit_for(rain, self.store)["action"], "show")

    def test_unique_bases_keep_their_rarity_condition(self):
        belt = {"class": "Belts", "base": "Studded Belt", "rarity": "Unique"}
        res, _ = self.edit(belt, "tier", "t1")
        text = rd(res["local"])
        sect = text[text.index(FE.START):text.index(FE.END)]
        self.assertIn("Rarity == Unique", sect)
        self.assertEqual(self.look(belt)["bg"], (175, 96, 37))
        self.assertEqual(self.look({**belt, "rarity": "Rare"}), None)          # a rare Studded Belt is not touched

    def test_upstream_update_is_picked_up_and_edits_survive(self):
        self.edit(CARD, "tier", "t1")
        new = FILTER.replace('BaseType == "The Nurse"', 'BaseType == "The Nurse" "Humility"')
        write(self.online, new)
        st = os.stat(self.online)
        os.utime(self.online, (st.st_atime + 10, st.st_mtime + 10))
        self.assertEqual(FE.sync(self.dir, self.store), 1)
        self.assertEqual(self.look({"class": "Divination Cards", "base": "Humility"})["tier"], "t2")
        self.assertEqual(self.look(CARD)["tier"], "t1")
        self.assertEqual(FE.sync(self.dir, self.store), 0)                     # nothing new: nothing written


class LocalFilter(Base):
    def test_a_local_filter_is_edited_in_place_with_a_backup(self):
        mine = os.path.join(self.dir, "Mine.filter")
        write(mine, FILTER)
        self.select("Mine.filter")
        res, _ = self.edit(CARD, "tier", "t2")
        self.assertEqual(res["local"], mine)
        self.assertEqual(rd(mine + ".shrimp-backup"), FILTER)
        self.assertEqual(res["command"], "/reloaditemfilter")
        self.edit(CARD, "reset")
        self.assertEqual(rd(mine).count(FE.START), 1)
        self.assertEqual(self.look(CARD)["tier"], "t4")

    def test_no_filter_of_yours(self):
        os.remove(self.online)
        res = FE.apply_edit(CARD, "hide", folder=self.dir, store_path=self.store)
        self.assertFalse(res["ok"])
        self.assertIn("No loot filter", res["message"])


if __name__ == "__main__":
    unittest.main()
