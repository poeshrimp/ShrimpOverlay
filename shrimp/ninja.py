"""poe.ninja economy data (PoE1) - current /poe1/api/economy/* endpoints.

Response shapes are parsed defensively: poe.ninja changes them occasionally, and
when a parse yields nothing the raw head of the response is written to the log so it
can be fixed quickly (Settings > Diagnostics shows the log).

Price history: poe.ninja exposes a 7-day *percent-change* sparkline per item. We
rebuild an absolute price series from it:  p_i = base * (1 + pct_i/100)  with
base = current / (1 + pct_last/100).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import requests

from .config import TMP, VERSION, APP_ID, CONTACT, log
from .icons import normalize

BASE = "https://poe.ninja/poe1/api/economy"
LEGACY = "https://poe.ninja/api/data"
CACHE_DIR = os.path.join(TMP, "ninja")
os.makedirs(CACHE_DIR, exist_ok=True)

HTTP = requests.Session()
HTTP.headers.update({"User-Agent": f"{APP_ID}/{VERSION} ({CONTACT})", "Accept": "application/json"})

# Current poe.ninja (2026): the *exchange* overview prices these, in chaos. The old
# /api/data/*overview endpoints were removed, and stash/currency is a different, older measure.
STASH_CURRENCY = ("Currency", "Fragment")       # exchange first, stash-currency only as a fallback
EXCHANGE_TYPES = ("DivinationCard", "Thread", "Essence", "Fossil", "Resonator", "Oil", "DeliriumOrb",
                  "Omen", "Tattoo", "Artifact", "Astrolabe", "AllflameEmber", "Runegraft", "DjinnCoin")
STASH_ITEM = ("UniqueWeapon", "UniqueArmour", "UniqueAccessory", "UniqueFlask", "UniqueJewel", "SkillGem",
              "Map", "BlightedMap", "BlightRavagedMap", "UniqueMap", "ClusterJewel", "Invitation", "Memory", "Vial", "Beast",
              "Incubator")
ALL_TYPES = STASH_CURRENCY + EXCHANGE_TYPES + STASH_ITEM
TYPE_LABELS = {"Currency": "Currency", "Fragment": "Fragments", "DivinationCard": "Divination Cards",
               "Scarab": "Scarabs", "Thread": "Threads", "Essence": "Essences", "Fossil": "Fossils",
               "Resonator": "Resonators", "Oil": "Oils", "DeliriumOrb": "Delirium Orbs",
               "Omen": "Omens", "Invitation": "Invitations", "Vial": "Vials", "Tattoo": "Tattoos",
               "Artifact": "Artifacts", "Astrolabe": "Astrolabes", "AllflameEmber": "Allflame Embers",
               "Runegraft": "Runegrafts", "DjinnCoin": "Djinn Coins", "BlightedMap": "Blighted Maps",
               "BlightRavagedMap": "Blight-ravaged Maps",
               "UniqueMap": "Unique Maps", "Memory": "Memories", "Beast": "Beasts", "Incubator": "Incubators",
               "UniqueWeapon": "Unique Weapons", "UniqueArmour": "Unique Armour",
               "UniqueAccessory": "Unique Jewellery", "UniqueFlask": "Unique Flasks",
               "UniqueJewel": "Unique Jewels", "SkillGem": "Skill Gems", "Map": "Maps",
               "ClusterJewel": "Cluster Jewels"}
CORE_TYPES = ("Currency", "Fragment", "DivinationCard", "Thread")

# Scarabs were removed in 3.30 (Covens of Umbra) and replaced by Threads of Creation. poe.ninja's documented type
# list still names "Scarab", and we could not confirm the name it uses for Threads - so "Thread" is a virtual
# category: the first of these API names that returns prices is used (and remembered for the session).
THREAD_API_NAMES = ("Thread", "ThreadOfCreation", "Threads", "ThreadsOfCreation")   # "Thread" confirmed in 3.30; the rest only if it stops answering
API_NAMES = {"Thread": THREAD_API_NAMES}
# Categories that may legitimately not exist in a league: an empty answer is normal, never reported as an error,
# and the category is hidden from the Economy list until the next refresh finds data.
OPTIONAL_TYPES = frozenset({"Thread", "Resonator", "Astrolabe", "Runegraft", "DjinnCoin", "Artifact", "Omen",
                            "Tattoo", "AllflameEmber", "Invitation", "Memory", "Vial", "Beast", "Incubator",
                            "BlightRavagedMap"})
EMPTY_RETRY = 30 * 60           # seconds before an empty category is asked for again

# trade currency id -> ninja display name (fallback when currencyDetails lacks tradeId)
TRADE_IDS = {"chaos": "Chaos Orb", "divine": "Divine Orb", "exalted": "Exalted Orb",
             "mirror": "Mirror of Kalandra", "alch": "Orb of Alchemy", "alt": "Orb of Alteration",
             "aug": "Orb of Augmentation", "chance": "Orb of Chance", "chisel": "Cartographer's Chisel",
             "fuse": "Orb of Fusing", "jewellers": "Jeweller's Orb", "regal": "Regal Orb",
             "regret": "Orb of Regret", "scour": "Orb of Scouring", "vaal": "Vaal Orb",
             "gcp": "Gemcutter's Prism", "chrom": "Chromatic Orb", "blessed": "Blessed Orb",
             "annul": "Orb of Annulment", "transmute": "Orb of Transmutation",
             "wisdom": "Scroll of Wisdom", "portal": "Portal Scroll"}


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


# -- series reconstruction ---------------------------------------------------------
def build_series(spark, current: float):
    """-> (series[list of absolute prices] | None, change_pct | None)."""
    if spark is None or not current:
        return None, None
    total = None
    data = spark
    if isinstance(spark, dict):
        data = spark.get("data")
        total = spark.get("totalChange")
    if not data:
        return None, (float(total) if isinstance(total, (int, float)) else None)
    vals = [None if (v is None or isinstance(v, bool)) else float(v) for v in data]
    known = [v for v in vals if v is not None]
    if len(known) < 2:
        return None, (float(total) if isinstance(total, (int, float)) else None)
    # fill gaps by carrying neighbours
    for i, v in enumerate(vals):
        if v is None:
            prev = next((x for x in reversed(vals[:i]) if x is not None), None)
            nxt = next((x for x in vals[i + 1:] if x is not None), None)
            vals[i] = prev if prev is not None else nxt
    last = vals[-1]
    pct_mode = (isinstance(total, (int, float)) and abs(last - total) < 0.6) \
        or any(v < 0 for v in vals) or abs(vals[0]) < 0.01
    if pct_mode:
        if last <= -99:
            return None, None
        base = current / (1 + last / 100.0)
        series = [base * (1 + v / 100.0) for v in vals]
    else:
        # absolute samples of a *pair rate* (which can be quoted either way round): make the series
        # agree with the reported totalChange direction, else invert it
        if isinstance(total, (int, float)) and vals[0] and last and (last / vals[0] - 1) * total < 0:
            vals = [1.0 / v if v else 0.0 for v in vals]
            last = vals[-1]
        scale = current / last if last else 1.0
        series = [v * scale for v in vals]
    change = (series[-1] / series[0] - 1) * 100 if series[0] else total
    return series, change


# -- parsers -----------------------------------------------------------------------
def _item(name, chaos, spark, **kw):
    series, change = build_series(spark, chaos)
    d = {"name": name, "chaos": float(chaos or 0), "series": series, "change": change,
         "base": "", "listings": None, "stack": None, "tier": None, "reward": "",
         "trade_id": None, "links": 0, "corrupted": False, "gem_level": None,
         "gem_quality": None, "details_id": "", "kind": "", "icon": "", "art": ""}
    d.update(kw)
    return d


def parse_stash_currency(js):
    details = {}
    for d in js.get("currencyDetails", []) or []:
        details[d.get("name")] = d
    out = []
    for ln in js.get("lines", []) or []:
        name = ln.get("currencyTypeName")
        chaos = ln.get("chaosEquivalent")
        if not name or chaos is None:
            continue
        spark = ln.get("receiveSparkLine") or ln.get("lowConfidenceReceiveSparkLine") \
            or ln.get("paySparkLine")
        det = details.get(name, {})
        out.append(_item(name, chaos, spark, trade_id=det.get("tradeId"),
                         details_id=ln.get("detailsId", ""), icon=normalize(det.get("icon")) or ""))
    return out


def parse_stash_items(js):
    out = []
    for ln in js.get("lines", []) or []:
        name = ln.get("name")
        chaos = ln.get("chaosValue")
        if not name or chaos is None:
            continue
        spark = ln.get("sparkLine")
        if not (isinstance(spark, dict) and spark.get("data")):
            spark = ln.get("lowConfidenceSparkLine") or spark
        mods = ln.get("explicitModifiers") or []
        reward = " / ".join(re.sub(r"<[^>]+>", "", (m or {}).get("text", "")) for m in mods[:2])
        out.append(_item(name, chaos, spark, base=ln.get("baseType", ""),
                         listings=ln.get("listingCount") or ln.get("count"),
                         stack=ln.get("stackSize"), tier=ln.get("mapTier"), reward=reward,
                         links=ln.get("links") or 0, corrupted=bool(ln.get("corrupted")),
                         gem_level=ln.get("gemLevel"), gem_quality=ln.get("gemQuality"),
                         details_id=ln.get("detailsId", ""), icon=normalize(ln.get("icon")) or "",
                         art=ln.get("artFilename") or ""))
    return out


def _chaos_per_primary(core, lines):
    """Chaos value of ONE unit of the response's primary currency, worked out from the response itself.

    Current poe.ninja quotes PoE1 exchange values in chaos (primary = chaos). If it is ever quoted in
    divines instead, the 'chaos' line (divines per chaos) gives the conversion. Never relies on
    another endpoint - mixing sources is what produced a wrong Divine price before."""
    prim = core.get("primary")
    prim = (prim.get("id") or prim.get("name") or "") if isinstance(prim, dict) else str(prim or "")
    prim = prim.lower()
    pv = {str(l.get("id", "")).lower(): l.get("primaryValue") for l in lines}
    if "chaos" in prim:
        return 1.0
    if "divine" in prim and isinstance(pv.get("chaos"), (int, float)) and pv["chaos"] > 0:
        return 1.0 / pv["chaos"]
    div = pv.get("divine") or pv.get("divine-orb")
    if isinstance(div, (int, float)):
        if div > 5:                      # a Divine is worth far more than 5 of the unit -> unit is chaos
            return 1.0
        if abs(div - 1.0) < 0.01 and isinstance(pv.get("chaos"), (int, float)) and pv["chaos"] > 0:
            return 1.0 / pv["chaos"]      # Divine == 1 -> divine-quoted
    return 1.0


def parse_exchange(js, chaos_per_div=None):
    core = js.get("core") or {}
    meta = {}
    items = js.get("items") or core.get("items") or []
    if isinstance(items, dict):
        items = [dict(v, id=k) if isinstance(v, dict) else {"id": k, "name": v} for k, v in items.items()]
    for it in items:
        if isinstance(it, dict) and it.get("id") is not None:
            meta[it["id"]] = it
    lines = js.get("lines", []) or []
    cpp = _chaos_per_primary(core, lines)
    out = []
    for ln in lines:
        lid = ln.get("id")
        pv = ln.get("primaryValue")
        if lid is None or pv is None:
            continue
        m = meta.get(lid, {})
        name = m.get("name") or str(lid).replace("-", " ").title()
        chaos = float(pv) * cpp
        out.append(_item(name, chaos, ln.get("sparkline") or ln.get("sparkLine"),
                         details_id=m.get("detailsId") or lid, listings=ln.get("volumePrimaryValue"), volume=ln.get("volumePrimaryValue"),
                         trade_id=m.get("tradeId"),
                         icon=normalize(m.get("image") or m.get("icon") or m.get("iconUrl") or m.get("imageUrl")) or "",
                         art=m.get("artFilename") or ""))
    return out


# -- store ---------------------------------------------------------------------------
class NinjaStore:
    def __init__(self, interval_minutes: int = 60):
        self.league = None
        self.interval = max(5, int(interval_minutes))
        self.lists = {}                    # type -> [item]
        self.fetched = {}                  # type -> unix ts
        self.sources = {}                  # type -> 'exchange' | 'stash_currency' | 'stash_item' (for diagnostics)
        self.by_name = {}
        self.rates = {"chaos": 1.0}
        self.lock = threading.RLock()
        self.updated_at = 0.0
        self.last_error = ""
        self.listeners = []
        self._stop = threading.Event()
        self._busy = set()
        self.empty = {}                    # type -> time it last came back empty / unavailable
        self.api_name = {}                 # virtual type -> API name that worked (e.g. "Thread" -> "Thread")

    # -- http + disk cache --------------------------------------------------------
    def _cache_path(self, typ):
        return os.path.join(CACHE_DIR, f"{key(self.league)}__{typ}.json")

    def _get(self, url, typ, force):
        path = self._cache_path(typ)
        cached = None
        try:
            with open(path, encoding="utf-8") as f:
                cached = json.load(f)
        except Exception:
            pass
        ttl = 120 if force else self.interval * 60
        if cached and time.time() - cached.get("ts", 0) < ttl and cached.get("url") == url:
            return cached["data"], True
        headers = {}
        if cached and cached.get("etag") and cached.get("url") == url:
            headers["If-None-Match"] = cached["etag"]
        r = HTTP.get(url, headers=headers, timeout=(8, 25))
        if r.status_code == 304 and cached:
            cached["ts"] = time.time()
            self._write_cache(path, cached)
            return cached["data"], True
        r.raise_for_status()
        data = r.json()
        self._write_cache(path, {"ts": time.time(), "etag": r.headers.get("ETag"), "url": url, "data": data})
        return data, False

    @staticmethod
    def _write_cache(path, obj):
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(obj, f)
        except Exception:
            pass

    # -- league ---------------------------------------------------------------------
    def resolve_league(self, preferred=None):
        names = []
        try:
            r = HTTP.get(f"{BASE}/leagues", timeout=(8, 15))
            r.raise_for_status()
            js = r.json()
            seq = js.get("leagues") if isinstance(js, dict) else js
            for e in seq or []:
                names.append(e if isinstance(e, str) else (e.get("name") or e.get("id") or e.get("displayName")))
            names = [n for n in names if n]
        except Exception as exc:
            log.info("ninja leagues failed: %s", exc)
        pick = None
        if preferred:
            pick = next((n for n in names if n.lower() == preferred.lower()), preferred)
        elif names:
            pick = next((n for n in names if not re.search(r"standard|hardcore|ssf|ruthless", n, re.I)),
                        names[0])
        self.league = pick or preferred or "Standard"
        return self.league

    # -- fetch one type -----------------------------------------------------------------
    def _urls(self, typ, api=None):
        api = api or typ
        lg = requests.utils.quote(self.league)
        exch = ("exchange", f"{BASE}/exchange/current/overview?league={lg}&type={api}")
        stash_c = ("stash_currency", f"{BASE}/stash/current/currency/overview?league={lg}&type={api}")
        stash_i = ("stash_item", f"{BASE}/stash/current/item/overview?league={lg}&type={api}")
        if typ in STASH_CURRENCY:
            return [exch, stash_c]
        if typ in EXCHANGE_TYPES:
            return [exch, stash_i]
        return [stash_i]

    def _recently_empty(self, typ):
        return time.time() - self.empty.get(typ, 0) < EMPTY_RETRY

    def available_types(self):
        """Categories worth offering in the Economy list: everything that has data, plus anything not yet known to be empty."""
        return [t for t in ALL_TYPES if t in self.lists or not self._recently_empty(t)]

    def chaos_per_div(self):
        return self.rates.get("divine") or 0.0

    def load_type(self, typ, force=False):
        if not self.league:
            self.resolve_league()
        if not force and typ not in self.lists and self._recently_empty(typ):
            return []
        items, err = [], ""
        names = API_NAMES.get(typ, (typ,))
        known = self.api_name.get(typ)
        if known in names:
            names = (known,) + tuple(n for n in names if n != known)
        for api in names:
            for shape, url in self._urls(typ, api):
                try:
                    js, _ = self._get(url, typ, force)
                    if shape == "stash_currency":
                        items = parse_stash_currency(js)
                    elif shape == "exchange":
                        items = parse_exchange(js)
                    else:
                        items = parse_stash_items(js)
                    if items:
                        self.sources[typ] = shape
                        if typ in API_NAMES:
                            self.api_name[typ] = api
                            log.info("ninja %s -> API type %s", typ, api)
                        break
                    if typ not in OPTIONAL_TYPES:
                        log.warning("ninja %s via %s parsed 0 lines; head: %.400s", typ, shape, json.dumps(js)[:400])
                except Exception as exc:
                    err = f"{typ}/{shape}: {exc}"
                    log.info("ninja %s", err)
            if items:
                break
        for it in items:
            it["kind"] = typ
        with self.lock:
            if items:
                self.lists[typ] = items
                self.fetched[typ] = time.time()
                self.updated_at = time.time()
                self.last_error = ""
                self.empty.pop(typ, None)
                if typ in STASH_CURRENCY:
                    self._update_rates(items)
                if typ == "DivinationCard":
                    self._learn_card_icon(items)
                self._reindex()
            else:
                self.empty[typ] = time.time()
                if typ not in OPTIONAL_TYPES:               # a missing optional category is not an error
                    self.last_error = err or f"no data for {typ}"
        return items

    @staticmethod
    def _learn_card_icon(items):
        from .icons import is_card_icon, set_card_icon
        for it in items:
            if it.get("icon") and is_card_icon(it["icon"]):
                set_card_icon(it["icon"])
                return

    def _update_rates(self, items):
        by = {key(i["name"]): i for i in items}
        for tid, name in TRADE_IDS.items():
            it = by.get(key(name))
            if it and it["chaos"] > 0:
                self.rates[tid] = it["chaos"]
        for it in items:
            if it.get("trade_id") and it["chaos"] > 0:
                self.rates[it["trade_id"]] = it["chaos"]
        self.rates["chaos"] = 1.0

    def _reindex(self):
        idx = {}
        for lst in self.lists.values():
            for it in lst:
                idx.setdefault(key(it["name"]), []).append(it)
        self.by_name = idx

    def ensure(self, typ):
        """Load a type on demand (blocking)."""
        if typ not in self.lists and typ not in self._busy and not self._recently_empty(typ):
            self._busy.add(typ)
            try:
                self.load_type(typ)
            finally:
                self._busy.discard(typ)
        return self.lists.get(typ, [])

    def refresh_core(self, force=False):
        for t in CORE_TYPES:
            if self._stop.is_set():
                break
            self.load_type(t, force)
            time.sleep(0.4)
        self._notify()

    def refresh_all_background(self):
        for t in ALL_TYPES:
            if self._stop.is_set():
                return
            if t not in self.lists:
                self.load_type(t)
                time.sleep(1.2)
        self._notify()

    def _notify(self):
        for cb in list(self.listeners):
            try:
                cb()
            except Exception:
                pass

    def start(self, preferred_league=None):
        def run():
            try:
                self.resolve_league(preferred_league)
                self.refresh_core()
            except Exception as exc:
                log.warning("ninja start failed: %s", exc)
            while not self._stop.wait(self.interval * 60):
                try:
                    self.refresh_core(force=False)
                    for t in list(self.lists):
                        if t not in CORE_TYPES:
                            self.load_type(t)
                            time.sleep(1.0)
                    self._notify()
                except Exception as exc:
                    log.warning("ninja refresh failed: %s", exc)
        threading.Thread(target=run, daemon=True, name="ninja").start()

    def stop(self):
        self._stop.set()

    # -- queries -------------------------------------------------------------------------
    def lookup(self, name, *, tier=None, gem_level=None, corrupted=None, base=None):
        cands = list(self.by_name.get(key(name), []))
        if not cands and name:
            cands = list(self.by_name.get(key(name + " Map"), []))
        if not cands:
            return None
        if tier is not None:
            t = [c for c in cands if c.get("tier") == tier]
            cands = t or cands
        if base:
            b = [c for c in cands if key(c.get("base")) == key(base)]
            cands = b or cands
        if gem_level is not None:
            g = [c for c in cands if c.get("gem_level") == gem_level]
            cands = g or cands
        if corrupted is not None and any(c.get("gem_level") for c in cands):
            g = [c for c in cands if bool(c.get("corrupted")) == bool(corrupted)]
            cands = g or cands
        cands.sort(key=lambda c: (c.get("links", 0) > 4, c.get("links", 0) > 0,
                                  -(c.get("listings") or 0)))
        return cands[0]

    def type_for_category(self, category: str, unique: bool):
        if unique:
            return {"weapons": "UniqueWeapon", "armour": "UniqueArmour", "accessories": "UniqueAccessory",
                    "flasks": "UniqueFlask", "jewels": "UniqueJewel", "maps": "UniqueMap"}.get(category)
        return {"cards": "DivinationCard", "gems": "SkillGem", "maps": "Map", "itemised monsters": "Beast"}.get(category)

    def lookup_item(self, item: dict, ctx: dict | None = None):
        """Find the poe.ninja line for a resolved item, loading its category on demand."""
        ctx = ctx or {}
        cat = (item.get("category") or "").lower()
        names = []
        if item.get("unique") and item.get("name"):
            names.append(item["name"])
        # a unique is never priced as its base ("Acton's Nightmare" is not any "Map (Tier 16)")
        for k in (("text",) if item.get("unique") and item.get("name") else ("text", "type")):
            if item.get(k) and item[k] not in names:
                names.append(item[k])
        if not names:
            return None
        t = self.type_for_category(cat, bool(item.get("unique")))
        types = [t] if t else []
        if cat == "maps" and ctx.get("map_tier") and item.get("type") == "Map" and not item.get("unique"):
            flags = set(ctx.get("flags") or ())
            if "uberblighted" in flags:                            # blighted maps are their own poe.ninja lists
                names, types = [f"Blight-ravaged Map (Tier {ctx['map_tier']})"], ["BlightRavagedMap"]
            elif "blighted" in flags:
                names, types = [f"Blighted Map (Tier {ctx['map_tier']})"], ["BlightedMap"]
            else:
                names.insert(0, f"Map (Tier {ctx['map_tier']})")  # how poe.ninja lists the renamed maps
        if (ctx.get("item_class") or "").lower() in ("map fragments", "misc map items"):
            types = ["Fragment", "Thread", "Invitation"]          # not maps: fragments, Threads, invitations
        if cat in ("currency", "cards") or not types:
            types += [x for x in STASH_CURRENCY + EXCHANGE_TYPES if x not in types]
        for typ in (types if cat == "currency" else types[:3]):
            self.ensure(typ)
            for name in names:
                hit = self.lookup(name, tier=ctx.get("map_tier"), gem_level=ctx.get("gem_level"),
                                  corrupted="corrupted" in ctx.get("flags", ()),
                                  base=item.get("type") if item.get("unique") else None)
                if hit:
                    return hit
        return None

    def icon_for(self, name):
        """Real icon URL of an item / currency by display name (None if poe.ninja has none)."""
        for it in self.by_name.get(key(name), []):
            if it.get("icon"):
                return it["icon"]
        return None

    def currency_icon(self, trade_id):
        """Icon of a trade currency id ('chaos', 'divine', ...)."""
        nm = TRADE_IDS.get(trade_id)
        return self.icon_for(nm) if nm else None

    def card(self, name):
        for it in self.lists.get("DivinationCard", []):
            if key(it["name"]) == key(name):
                return it
        return None

    def ticker(self):
        """Divine / Exalted / Stacked Deck entries for the economy ticker."""
        out = []
        for label, nm in (("Divine", "Divine Orb"), ("Exalted", "Exalted Orb"), ("Stacked Deck", "Stacked Deck")):
            hit = self.lookup(nm)
            if hit:
                out.append({**hit, "label": label})
        return out

    def top(self, typ, n=50, min_chaos=0.0):
        lst = [i for i in self.lists.get(typ, []) if i["chaos"] >= min_chaos]
        lst.sort(key=lambda i: -i["chaos"])
        return lst[:n]
