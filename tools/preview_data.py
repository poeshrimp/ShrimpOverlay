"""Mock fixtures for ui_preview.py: a priced rare, a card, a history list with stored details."""
import time

from shrimp import itemtext


def populate(app, eng):
    now = time.time()
    mods = [
        {"text": "+92 to maximum Life", "kind": "explicit", "tier": 1},
        {"text": "+46% to Fire Resistance", "kind": "explicit", "tier": 2},
        {"text": "+38% to Cold Resistance", "kind": "fractured", "tier": 3},
        {"text": "18% increased Movement Speed", "kind": "crafted"},
        {"text": "+12% to Chaos Resistance", "kind": "implicit"},
    ]
    detail = {"name": "Doom Weaver", "base_line": "Sorcerer Boots  \u00b7  Boots", "rarity": "rare", "category": "armour",
              "item_level": 84, "props": [["Item Level", "84"], ["Quality", "+20%"]], "flags": ["fractured"],
              "mods": mods, "raw": "Rarity: Rare\nDoom Weaver\nSorcerer Boots\n", "league": "Covens of Umbra",
              "floor": 6, "total": 118, "realistic": 11,
              "listings": [{"amount": 6, "currency": "chaos", "account": "SomeSeller#1234"},
                           {"amount": 8, "currency": "chaos", "account": "Another#9021"},
                           {"amount": 1, "currency": "divine", "account": "Third#4455"}]}
    series = [3, 5, 6, 6, 8, 9, 11, 14, 20]
    eng.history[:] = [
        {"ts": now - 120, "name": "Doom Weaver", "rarity": "rare", "category": "armour", "chaos": 11, "series": series,
         "icon": None, "kind": "spread", "url": "https://example.invalid/search", "detail": detail},
        {"ts": now - 900, "name": "The Doctor", "rarity": "card", "category": "cards", "chaos": 162000,
         "series": [160000, 161000, 158000, 163000, 162000, 164000, 162000], "icon": None, "kind": "trend"},
        {"ts": now - 4000, "name": "Headhunter", "rarity": "unique", "category": "accessory", "chaos": 9400,
         "series": [8800, 9000, 9100, 9400], "icon": None, "kind": "trend"},
        {"ts": now - 7000, "name": "Stormrider Gem", "rarity": "magic", "category": "armour", "chaos": 2,
         "series": None, "icon": None, "kind": "spread"},
        {"ts": now - 8000, "name": "Awakened Added Fire Damage Support", "rarity": "gem", "category": "gems", "chaos": 40,
         "series": None, "icon": None, "kind": "spread"},
    ]
    app.tabs["history"].data_updated()
    app.tabs["history"].table.select(0)


def price_rare(app, eng):
    """Load a priced rare (gloves) into the Price tab, with mock listings."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
    import samples as S
    from shrimp import items, trade
    from shrimp.statmatch import StatIndex
    stats = [
        {"id": "explicit.dex", "text": "+# to Dexterity", "group": "Explicit"},
        {"id": "explicit.es", "text": "+# to maximum Energy Shield", "group": "Explicit"},
        {"id": "explicit.life", "text": "+# to maximum Life", "group": "Explicit"},
        {"id": "explicit.lit", "text": "+#% to Lightning Resistance", "group": "Explicit"},
        {"id": "explicit.chaos", "text": "+#% to Chaos Resistance", "group": "Explicit"},
        {"id": "explicit.aes", "text": "#% increased Armour and Energy Shield", "group": "Explicit"},
        {"id": "implicit.dotm", "text": "+#% to Chaos Damage over Time Multiplier", "group": "Implicit"},
        {"id": "implicit.psn", "text": "#% chance to Poison on Hit", "group": "Implicit"},
        {"id": "fractured.life", "text": "+# to maximum Life", "group": "Fractured"},
        {"id": "pseudo.ele", "text": "+#% total Elemental Resistance", "group": "Pseudo"},
        {"id": "pseudo.chaos", "text": "+#% total to Chaos Resistance", "group": "Pseudo"},
        {"id": "pseudo.life", "text": "+# total maximum Life", "group": "Pseudo"},
        {"id": "pseudo.dex", "text": "+# total to Dexterity", "group": "Pseudo"},
        {"id": "pseudo.pseudo_number_of_empty_prefix_mods", "text": "# Empty Prefix Modifiers", "group": "Pseudo"},
        {"id": "pseudo.pseudo_number_of_empty_suffix_mods", "text": "# Empty Suffix Modifiers", "group": "Pseudo"}]
    eng.stat_idx = StatIndex(stats)
    eng.pseudo = trade.pseudo_lookup(stats)
    eng.item_idx = items.ItemIndex([{"text": "Apothecary's Gloves", "type": "Apothecary's Gloves", "unique": False,
                                     "category": "armour", "disc": None}])
    p = itemtext.parse(S.RARE_GLOVES_ADV)
    item, how = eng.item_idx.resolve(p)
    st = eng.build_state(p, item, how)
    st["raw"] = S.RARE_GLOVES_ADV
    eng.state = st
    pt = app.tabs["price"]
    pt.show_item(st)
    res = {"listings": [{"amount": a, "currency": c, "account": f"Seller{i}#10{i}", "whisper": "@x hi",
                         "status": "online" if i % 2 else "afk", "indexed": "2026-12-01T10:00:00Z", "stock": None,
                         "icon": None, "instant": i == 1} for i, (a, c) in enumerate(((6, "chaos"), (8, "chaos"), (1, "divine"), (12, "chaos")))],
           "total": 118, "url": "http://x", "stage": "all filters", "div_rate": 122.0, "icon": None}
    res["listings"][0]["item"] = trade.item_details({'name': 'Rune Grip', 'typeLine': "Apothecary's Gloves", 'frameType': 2, 'ilvl': 84, 'identified': True, 'influences': {'hunter': True}, 'note': '~price 6 chaos', 'sockets': [{'group': 0, 'sColour': 'B'}, {'group': 0, 'sColour': 'G'}, {'group': 1, 'sColour': 'B'}, {'group': 1, 'sColour': 'R'}], 'properties': [{'name': 'Quality', 'values': [['+20%', 1]]}, {'name': 'Armour', 'values': [['232', 1]]}, {'name': 'Energy Shield', 'values': [['88', 1]]}], 'implicitMods': [{'description': '+18% to Chaos Damage over Time Multiplier', 'domain': 'implicit', 'mods': [{'magnitudes': [{'min': '14', 'max': '18'}]}]}], 'explicitMods': [{'description': '+38 to Dexterity', 'domain': 'explicit', 'mods': [{'name': 'of the Falcon', 'tier': 'S4', 'magnitudes': [{'min': '33', 'max': '37'}]}]}, {'description': '+71 to maximum Life', 'domain': 'explicit', 'mods': [{'name': 'Rotund', 'tier': 'P3', 'magnitudes': [{'min': '70', 'max': '79'}]}]}, {'description': '+44% to Lightning Resistance', 'domain': 'explicit', 'mods': [{'name': 'of Ephij', 'tier': 'S1', 'magnitudes': [{'min': '46', 'max': '48'}]}]}, {'description': '+21% to Chaos Resistance', 'domain': 'explicit', 'mods': [{'name': 'of the Lost', 'tier': 'S4', 'magnitudes': [{'min': '21', 'max': '25'}]}]}, {'description': '+16% to Cold Resistance', 'domain': 'crafted', 'flags': {'crafted': True}, 'mods': [{'name': 'Upgraded', 'tier': 'R3', 'magnitudes': [{'min': '16', 'max': '20'}]}]}]})
    import time as _t
    from shrimp import pace
    now = _t.time()
    for l, h in zip(res["listings"], (30 * 24, 5, 2, 20)):          # sample ages: the cheapest one sat for a month
        l["indexed"] = _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(now - h * 3600))
    res["listings"].insert(0, dict(res["listings"][0], amount=2, item=None, account="LongGone#1", status="afk",
                                   indexed=_t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime(now - 26 * 86400))))
    rates = {"chaos": 1, "divine": 122.0}
    for i, why in pace.bait(res["listings"], lambda l: trade.to_chaos(l, rates)).items():
        res["listings"][i]["bait"] = why
    res["pace"] = pace.pace(res["listings"])
    res["gone"], res["gone_since"] = {"seen": 7, "gone": [6.0, 7.0, 9.0]}, now - 2 * 86400
    res["valuation"] = trade.valuation(res["listings"], rates)
    for r in st["rows"]:                           # one filter ticked by the user's habits (bulb)
        if r["kind"] == "stat" and r["text"] == "+# to maximum Energy Shield":
            r["enabled"], r["learned"] = True, True
        elif r["kind"] == "pseudo" and r.get("value") and r["text"].endswith("total maximum Life"):
            r["min"] = r["min_default"] = float(int(r["value"] * 0.75))       # a minimum learned from habit
            r["learned_min"] = True
    st["learned"], st["learned_min"] = 1, 1
    pt.show_item(st)
    pt.show_results(st, res)
    app.root.update()
    for w in [w for w in pt.results.winfo_children() if not getattr(w, "_discarded", False)]:   # the first listing
        if hasattr(w, "toggle_detail"):
            w.toggle_detail()
            break


def price_unique(app, eng):
    """An uncorrupted unique (Kaom's Heart) with a cached corruption scan, so the Vaal EV line shows."""
    import os
    import sys
    import time
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
    import samples as S
    from shrimp import items, trade, watch
    from shrimp.statmatch import StatIndex
    eng.stat_idx = StatIndex([])
    eng.item_idx = items.ItemIndex([{"text": "Kaom's Heart Glorious Plate", "name": "Kaom's Heart", "type": "Glorious Plate",
                                     "unique": True, "category": "armour", "disc": None}])
    p = itemtext.parse(S.UNIQUE)
    st = eng.build_state(p, *eng.item_idx.resolve(p))
    st["raw"] = S.UNIQUE
    eng.state = st
    corrupt = [(55, None), (60, None), (64, None), (190, "+1 to Level of Socketed Gems"), (240, "+1 to Level of Socketed Gems"),
               (70, "+1 to maximum Endurance Charges"), (48, "5% increased maximum Life"), (52, "5% increased maximum Life")]
    ls = [{"id": f"c{i}", "c": c, "item": {"mods": [{"kind": "implicit", "text": t}] if t else []}}
          for i, (c, t) in enumerate(corrupt)]
    eng.__dict__.setdefault("_corrupt_cache", {})["Kaom's Heart"] = (
        time.time(), {"total": 31, "listings": ls}, watch.corruption_summary(ls, [], lambda l: l["c"]))
    pt = app.tabs["price"]
    pt.show_item(st)
    res = {"listings": [{"amount": a, "currency": "chaos", "account": f"Seller{i}#20{i}", "whisper": "@x hi",
                         "status": "online", "indexed": "2026-12-01T10:00:00Z", "stock": None, "icon": None}
                        for i, a in enumerate((68, 70, 72, 75, 80))],
           "total": 64, "url": "http://x", "stage": "all filters", "div_rate": 122.0, "icon": None}
    res["valuation"] = trade.valuation(res["listings"], {"chaos": 1, "divine": 122.0})
    pt.show_results(st, res)
    app.root.update()


def price_unid(app, eng):
    """An unidentified Leather Belt: the 'which unique is it?' tiles (poe.ninja values, unpriced last)."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
    from test_unid import BELT
    from shrimp import items
    from shrimp.statmatch import StatIndex
    eng.stat_idx = StatIndex([])
    eng.item_idx = items.ItemIndex([{"text": "Leather Belt", "name": "", "type": "Leather Belt", "unique": False,
                                     "category": "accessories", "disc": None}])
    p = itemtext.parse(BELT)
    st = eng.build_state(p, *eng.item_idx.resolve(p))
    st["unid"] = {"pick": None, "candidates": [
        {"name": n, "chaos": c, "icon": None, "item": {}} for n, c in
        (("Headhunter", 5300.0), ("Replica Headhunter", 410.0), ("Wurm's Molt", 1.0), ("Umbilicus Immortalis", 2.0),
         ("Perseverance", None))]}
    st["unid"]["candidates"].sort(key=lambda c: -(c["chaos"] or 0))
    eng.state = st
    pt = app.tabs["price"]
    pt.show_item(st)
    pt.show_unid(st)
    app.root.update()



def price_currency(app, eng):
    """A stack of currency priced on the bulk exchange, with the depth line."""
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tests"))
    import samples as S
    from shrimp import items, trade
    eng.item_idx = items.ItemIndex([{"text": "Divine Orb", "name": "", "type": "Divine Orb", "category": "currency",
                                     "disc": None}])
    p = itemtext.parse(S.CURRENCY)
    st = eng.build_state(p, *eng.item_idx.resolve(p))
    st["raw"] = S.CURRENCY
    eng.state = st
    pt = app.tabs["price"]
    pt.show_item(st)
    offers = [{"amount": a, "currency": "chaos", "account": f"Seller{i}#1{i}", "whisper": "@x hi", "status": "online",
               "indexed": "", "stock": n} for i, (a, n) in enumerate(((120, 40), (120, 25), (121, 90),
                                                                      (122, 300), (126, 800)))]
    rates = {"chaos": 1, "divine": 122.0}
    res = {"listings": offers, "total": 140, "url": "http://x", "stage": "bulk exchange", "div_rate": 122.0,
           "icon": None, "valuation": trade.valuation(offers, rates), "depth": trade.exchange_depth(offers, rates)}
    pt.show_results(st, res)
    app.root.update()


def items_doubles(app, eng):
    """Items > Corruptions with a cached double-corruption scan of Kaom's Heart."""
    import time
    from shrimp import watch
    eng.watch = watch.WatchStore(fetch=lambda url: (_ for _ in ()).throw(OSError("offline preview")))
    eng.watch.data = {"armour": [watch.norm({"id": 1, "name": "Kaom's Heart", "group": "chest", "mean": 180,
                                             "history": [170, 175, 180, 182, 178, 180, 180], "activeListingCount": 64},
                                            "armour")],
                      "accessory": [], "weapon": [], "jewel": [], "flask": [], "bases": [], "vestigial": []}
    pairs = [(2400, "+1 to Level of Socketed Gems", "+1% to all maximum Resistances"),
             (900, "+1 to Level of Socketed Gems", "8% increased maximum Life"),
             (1100, "+1 to Level of Socketed Gems", "6% increased maximum Life"),
             (420, "+1 to maximum Endurance Charges", "5% reduced Chaos Damage taken"),
             (380, "+1 to maximum Endurance Charges", "Grants Level 22 Determination Skill")]
    ls = [{"id": f"d{i}", "c": c, "item": {"mods": [{"kind": "implicit", "text": a}, {"kind": "implicit", "text": b}]}}
          for i, (c, a, b) in enumerate(pairs)]
    eng.__dict__.setdefault("_corrupt_cache", {})[("Kaom's Heart", "double")] = (
        time.time(), {"total": 23, "listings": ls, "url": "http://x"}, watch.double_summary(ls, [], lambda l: l["c"]))
    it = app.tabs["items"]
    it._set_view("corrupted")
    app.root.update()
    it.__dict__["_scan_mode"] = "double"
    it._selected(0, it.table.rows[0])
    app.root.update()
