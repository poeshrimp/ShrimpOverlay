"""Real items of every trade category through the whole price check, with the trade site's own answer to compare.

    python tools/item_sweep.py fetch [out.json]   # a few listed items per category (and rarity): their copied text
    python tools/item_sweep.py check [in.json]    # parse -> resolve -> read modifiers -> query, report what fails

`fetch` keeps only the item itself (no seller): the text the game copies (`extended.text`) and which trade stat
each modifier line is (`extended.hashes`). It goes through the client's own rate limiter, so it takes a while
(about 30 searches per 5 minutes); it resumes where it stopped. `check` needs no network: it uses the catalogues
the overlay keeps in %LOCALAPPDATA%\\ShrimpOverlay-POE1 (run the overlay once first).
"""
from __future__ import annotations

import base64
import collections
import json
import os
import re
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DEFAULT = os.path.join(ROOT, "tests", "fixtures", "trade_items.json")

GEAR = ("unique", "rare", "magic")
SKIP = {None, "weapon", "weapon.one", "weapon.onemelee", "weapon.twomelee", "weapon.dagger", "weapon.onesword",
        "weapon.onemace", "weapon.staff", "armour", "accessory", "gem", "jewel", "heistequipment", "heistmission",
        "viscera", "monster.beast"}
RARITIES = {"flask": ("unique", "magic"), "map": ("unique", "rare", "normal"), "tincture": ("unique", "magic"),
            "jewel.base": GEAR, "jewel.abyss": GEAR, "jewel.cluster": GEAR}
PER_SEARCH = 6


def plan(categories):
    out = []
    for cid in categories:
        if cid in SKIP:
            continue
        rs = RARITIES.get(cid) or (GEAR if cid.split(".")[0] in ("weapon", "armour", "accessory") else (None,))
        out += [(cid, r) for r in rs]
    return out


def fetch(path):
    from shrimp import trade
    from shrimp.config import load_config
    league = load_config().get("league") or "Standard"
    have = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {"league": league, "items": []}
    done = {(i["cat"], i["rarity_q"]) for i in have["items"]}
    data = trade.request("GET", "https://www.pathofexile.com/api/trade/data/filters").json()
    cats = [o.get("id") for g in data["result"] for f in g.get("filters", []) if f.get("id") == "category"
            for o in f["option"]["options"]]
    todo = [p for p in plan(cats) if p not in done]
    print(f"{len(todo)} searches to go", flush=True)
    queue = list(todo)
    while queue:
        cid, rar = queue.pop(0)
        tf = {"category": {"option": cid}}
        if rar:
            tf["rarity"] = {"option": rar}
        body = {"query": {"status": {"option": "online"}, "filters": {"type_filters": {"filters": tf}}},
                "sort": {"price": "asc"}}
        try:
            r = trade.request("POST", f"{trade.API}/search/{urllib.parse.quote(league)}", data=json.dumps(body))
            res = trade._json_or_error(r, "search")
            ids = (res.get("result") or [])[:PER_SEARCH]
            got = []
            if ids:
                rr = trade.request("GET", f"{trade.API}/fetch/{','.join(ids)}?query={res['id']}")
                for ent in trade._json_or_error(rr, "fetch").get("result") or ():
                    it = (ent or {}).get("item") or {}
                    txt = (it.get("extended") or {}).get("text")
                    if txt:
                        got.append({"cat": cid, "rarity_q": rar,
                                    "text": base64.b64decode(txt).decode("utf-8", "replace"),
                                    "hashes": (it.get("extended") or {}).get("hashes") or {},
                                    "mods": {k: [m if isinstance(m, str) else m.get("description", "")
                                                 for m in it.get(k) or ()]
                                             for k in ("implicitMods", "explicitMods", "craftedMods",
                                                       "fracturedMods", "enchantMods")
                                             if it.get(k)}})
            if not got:
                got = [{"cat": cid, "rarity_q": rar, "text": None}]   # nothing listed: remember, do not ask again
            have["items"] += got
            print(f"{cid} {rar or ''}: {len([g for g in got if g['text']])}", flush=True)
        except Exception as exc:
            print(f"{cid} {rar or ''}: {exc}", flush=True)
            m = re.search(r"retry in (\d+)s", str(exc))
            if m:                                        # wait the penalty out, then ask again
                time.sleep(int(m.group(1)) + 5)
                queue.insert(0, (cid, rar))
                continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(have, f, ensure_ascii=False, indent=0)


# -- checking ------------------------------------------------------------------------------------------------------
def load_engine():
    """An Engine on the real cached catalogues (no network)."""
    from shrimp import engine, gamedata, items, trade
    from shrimp.config import TMP
    from shrimp.statmatch import StatIndex

    class UI:
        def post(self, fn, *a): fn(*a)
        def __getattr__(self, n): return lambda *a, **k: None
    rd = lambda n: json.load(open(os.path.join(TMP, n), encoding="utf-8"))
    eng = engine.Engine({"hotkeys": {"check": "ctrl+d"}, "ninja_refresh_minutes": 60, "listings_fetch": 10}, UI())
    stats = rd("stats_db.json")
    eng.stat_idx = StatIndex(stats)
    eng.pseudo = trade.pseudo_lookup(stats)
    eng.item_idx = items.ItemIndex(rd("items_db.json"))
    eng.static = rd("static_db.json")
    if os.path.exists(gamedata.COMPACT):
        eng.game = rd(os.path.basename(gamedata.COMPACT))
        if "aliases" not in eng.game and os.path.exists(os.path.join(TMP, "repoe", "stat_translations.json")):
            eng.game["aliases"] = gamedata.build_compact(
                {"stat_translations": rd(os.path.join("repoe", "stat_translations.json"))})["aliases"]
        eng.stat_idx.set_aliases(eng.game.get("aliases"))
    return eng


def expected_ids(item):
    """{stat suffix} the trade site says this item's modifier lines are (for the lines we search)."""
    out = set()
    for kind, lst in (item.get("hashes") or {}).items():
        if kind in ("implicit", "explicit", "crafted", "fractured", "enchant"):
            for h in lst:
                out.add(h[0].split(".", 1)[-1])
    return out


# the site files this line under another stat than its own text ('Melee Strike Skills deal Splash Damage to
# surrounding targets' listed as the '..., with #% reduced Area of Effect' stat at no value)
SITE_QUIRKS = {"stat_1039536123"}

TAGS = {"implicitMods": "implicit", "craftedMods": "crafted", "fracturedMods": "fractured", "enchantMods": "enchant"}


def game_text(item):
    """The trade site's copy of the text leaves out the tags the game's Ctrl+C puts on lines ('... (implicit)',
    '(crafted)', '(fractured)', '(enchant)'): put them back from the item's own lists of those modifiers."""
    tag_of = {}
    for key, tag in TAGS.items():
        for desc in (item.get("mods") or {}).get(key) or ():
            for ln in desc.splitlines():
                tag_of.setdefault(ln.strip(), tag)
    out = []
    for ln in item["text"].splitlines():
        t = tag_of.get(ln.strip())
        out.append(f"{ln.rstrip()} ({t})" if t and not ln.rstrip().endswith(f"({t})") else ln)
    return "\n".join(out)


def check_item(eng, item):
    """-> list of problem strings for one item."""
    from shrimp import engine, itemtext
    probs = []
    p = itemtext.parse(game_text(item))
    if not p["ok"]:
        return [f"parse: {p['error']}"]
    entry, how = eng.item_idx.resolve(p)
    if not entry:
        probs.append(f"resolve: no trade item for {p.get('name')!r} / {p.get('base')!r} ({how})")
        entry = {}
    st = eng.build_state(p, entry, how)
    for t in st["unmatched"]:
        probs.append(f"unread: {t}")
    full = lambda i: (i or "").split(".", 1)[-1]                  # 'stat_3948993189|34' (an option stat)
    suf = lambda i: full(i).split("|", 1)[0]
    accepted = []                                # per modifier read: every trade id the search would accept
    for m in st["matched"]:
        own = [m.get("id")] + list((m.get("variants") or {}).values())
        own += [t for ts in (m.get("twins") or {}).values() for t in ts]
        accepted.append((suf(m.get("id")), {suf(i) for i in own} | {full(i) for i in own}))
    if st["category"] not in engine.WHOLE_ITEM:
        want = expected_ids(item) - SITE_QUIRKS
        got = set().union(*[ids for _, ids in accepted]) if accepted else set()
        listed = {i.split(".", 1)[-1] for i in eng.stat_idx.by_id}
        blank = {i.split(".", 1)[-1] for i, e in eng.stat_idx.by_id.items() if e["text"].strip() == "#"}
        missing = sorted(w for w in want - got - blank          # ids the site hides from its stat list: not searchable
                         if w in listed and not w.startswith(("pseudo", "indexable")))
        if missing:
            probs.append(f"stats the site has that we did not read: {missing}")
        extra = sorted(own for own, ids in accepted
                       if want and own.startswith("stat_") and not ids & want)
        if expected_ids(item) & SITE_QUIRKS:
            extra = []
        if extra:
            probs.append(f"stats we read that the site does not list: {extra}")
    probs += check_query(eng, st, p)
    return probs


def check_query(eng, st, p):
    """The search the overlay would send for this item (captured, nothing is sent): it must ask for this item."""
    from shrimp import trade
    bodies = []

    def fake_search(league, body, n_fetch=10):
        bodies.append(body)
        return {"id": "x", "total": 1, "listings": [], "icon": None, "url": ""}

    def fake_exchange(league, want, rates=None, dear=False):
        bodies.append({"exchange": want})
        return {"id": "x", "total": 1, "listings": [{"amount": 1.0, "currency": "chaos"}], "offers": [], "url": ""}
    saved = trade.search_and_fetch, trade.exchange_prices
    trade.search_and_fetch, trade.exchange_prices = fake_search, fake_exchange
    try:
        eng._search(dict(st, league="L"))
    finally:
        trade.search_and_fetch, trade.exchange_prices = saved
    if not bodies:
        return ["query: nothing was searched"]
    body = bodies[0]
    if "exchange" in body:
        return []
    q, probs = body.get("query") or {}, []
    rar = (p.get("rarity") or "").lower()
    if rar == "unique" and not p.get("unidentified"):
        name = (p.get("name") or "").replace("Foulborn ", "", 1)
        if q.get("name") != name:
            probs.append(f"query: unique searched as name={q.get('name')!r}, the item is {name!r}")
    elif not q.get("type") and not ((q.get("filters") or {}).get("type_filters") or {}).get("filters", {}).get(
            "category"):
        probs.append("query: neither the base type nor a category is searched")
    known = set(eng.stat_idx.by_id) | {i.split("|", 1)[0] for i in eng.stat_idx.by_id}   # option stats: id + option
    for grp in q.get("stats") or ():
        for f in grp.get("filters") or ():
            sid = (f.get("id") or "").split("|", 1)[0]
            if sid and sid not in known and not sid.startswith(("pseudo.", "mercenary.")):
                probs.append(f"query: unknown stat id {f.get('id')}")
    return probs


def check(path):
    data = json.load(open(path, encoding="utf-8"))
    eng = load_engine()
    by_cat = collections.defaultdict(lambda: [0, 0])
    lines = []
    for it in data["items"]:
        if not it.get("text"):
            continue
        key = f"{it['cat']} {it['rarity_q'] or ''}".strip()
        try:
            probs = check_item(eng, it)
        except Exception as exc:
            probs = [f"crash: {type(exc).__name__}: {exc}"]
        by_cat[key][0] += 1
        if probs:
            by_cat[key][1] += 1
            head = it["text"].splitlines()
            lines.append(f"## {key}: {' / '.join(head[1:4])}\n   " + "\n   ".join(probs))
    print("\n".join(lines))
    print("\n== per category (items, with problems)")
    for k, (n, bad) in sorted(by_cat.items()):
        print(f"{k:40s} {n:3d} {bad:3d}")
    tot = sum(v[0] for v in by_cat.values())
    bad = sum(v[1] for v in by_cat.values())
    print(f"TOTAL {tot} items, {bad} with problems")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    path = sys.argv[2] if len(sys.argv) > 2 else DEFAULT
    fetch(path) if cmd == "fetch" else check(path)
