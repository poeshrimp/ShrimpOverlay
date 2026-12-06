"""pathofexile.com trade API client (search, fetch, bulk exchange) + valuation."""
from __future__ import annotations

import copy
import json
import os
import re
import statistics
import threading
import time
import urllib.parse

from .config import TMP, log
from .items import HTTP

API = "https://www.pathofexile.com/api/trade"
SITE = "https://www.pathofexile.com/trade/search"
STATS_PATH = os.path.join(TMP, "stats_db.json")
FILTERS_PATH = os.path.join(TMP, "filters_db.json")
STATIC_PATH = os.path.join(TMP, "static_db.json")


class TradeError(RuntimeError):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


# -- rate limiting ---------------------------------------------------------------
class _Limiter:
    """Polite pacing: min gap between calls + honour Retry-After / rate headers. Also remembers how close each trade
    endpoint is to its limit, for the bar in the footer (status())."""

    def __init__(self, now=time.time):
        self.lock = threading.Lock()
        self.now = now
        self.next_ok = 0.0
        self.windows = {}             # (policy, rule, period) -> [max hits, hits seen, when seen]
        self.sent = {}                # policy -> times of our own requests
        self.policy_of = {}           # endpoint ('search', 'fetch', 'exchange') -> the policy its answers name
        self.on_change = None         # called after every request / penalty (the UI refreshes its bar)
        self.waiting_until = 0.0      # a request is waiting for its window until then (shown as a countdown)

    def delay(self, endpoint=None):
        """Seconds to wait before the next request to `endpoint`: the gap after a penalty, and in every window of
        its policy one hit must stay free. A full window is waited out until enough of our own requests have left
        it (going on at the cap is what turns a 60 s penalty into a 30-minute one)."""
        now = self.now()
        d = max(0.0, self.next_ok - now)
        policy = self.policy_of.get(endpoint)
        if policy is None:
            return d
        sent = self.sent.get(policy, ())
        for (pol, _rule, per), (mx, hits, seen) in self.windows.items():
            if pol != policy or mx <= 1:
                continue
            mine = sorted(t for t in sent if now - t < per)
            # hits the server counted that were not ours (the browser, another tool) stay until the window passes
            ours_then = sum(1 for t in sent if seen - per < t <= seen)
            others = max(0, hits - ours_then) if now - seen < per else 0
            over = len(mine) + others - (mx - 2)          # requests that must leave the window first
            if over > 0:
                d = max(d, (mine[over - 1] + per - now) if over <= len(mine) else (seen + per - now))
        return max(0.0, d)

    def wait(self, endpoint=None, sleep=time.sleep):
        """Sleep until `endpoint` may be asked, then count the request. The sleep is outside the lock: the UI's
        trade-limit bar reads status() meanwhile (it froze the window for the whole wait before) and shows the
        countdown."""
        while True:
            with self.lock:
                d = self.delay(endpoint)
                if d <= 0:
                    self.waiting_until = 0.0
                    self.next_ok = self.now() + 0.28
                    if endpoint in self.policy_of:    # counted when sent, so parallel callers see it at once
                        self.sent.setdefault(self.policy_of[endpoint], []).append(self.now())
                    break
                self.waiting_until = self.now() + d
            self._changed()
            sleep(d)
        self._changed()

    def penalise(self, seconds):
        with self.lock:
            self.next_ok = max(self.next_ok, self.now() + seconds)
        self._changed()

    def _changed(self):
        cb = self.on_change
        if cb:
            try:
                cb()
            except Exception:
                pass

    def observe(self, resp, endpoint=None):
        """X-Rate-Limit-Rules: Ip,Account; X-Rate-Limit-<rule>: max:period:penalty,...;
        X-Rate-Limit-<rule>-State: hits:period:restricted,... -> remember the state (`delay` keeps under the cap)."""
        try:
            h = resp.headers
            policy = h.get("X-Rate-Limit-Policy", "") or "trade"
            rules = [r.strip() for r in (h.get("X-Rate-Limit-Rules", "") or "Ip").split(",") if r.strip()]
            now = self.now()
            with self.lock:
                if self.policy_of.get(endpoint) != policy:   # not yet counted by wait()
                    self.sent.setdefault(policy, []).append(now)
                if endpoint:
                    self.policy_of[endpoint] = policy
                self.sent[policy] = [t for t in self.sent[policy] if now - t < 1800]
            for rule in rules:
                lim = h.get(f"X-Rate-Limit-{rule}", "")
                st = h.get(f"X-Rate-Limit-{rule}-State", "")
                for a, b in zip(lim.split(","), st.split(",")):
                    if not a or not b:
                        continue
                    mx, per, _ = (int(x) for x in a.split(":"))
                    hits, _, restricted = (int(x) for x in b.split(":"))
                    with self.lock:
                        self.windows[(policy, rule, per)] = [mx, hits, now]
                    if restricted > 0:
                        self.penalise(restricted + 0.5)
        except Exception:
            pass
        self._changed()

    def status(self):
        """-> {"usage": 0..1 of the busiest window, "hits", "max", "period", "policy", "wait": seconds locked out}.
        The server's count stays until its window has passed (it may include other tools / the browser); our own
        requests are counted too, so the bar never under-reports."""
        now = self.now()
        best = {"usage": 0.0, "hits": 0, "max": 0, "period": 0, "policy": ""}
        with self.lock:
            for (policy, rule, per), (mx, hits, seen) in self.windows.items():
                own = sum(1 for t in self.sent.get(policy, ()) if now - t < per)
                h = max(hits, own) if now - seen < per else own
                u = h / mx if mx else 0.0
                if u > best["usage"]:
                    best = {"usage": min(u, 1.0), "hits": h, "max": mx, "period": per, "policy": policy}
            w = max(self.next_ok, self.waiting_until) - now
            best["wait"] = w if w > 1.0 else 0.0
        return best


LIMITER = _Limiter()


def _endpoint(url):
    """'.../api/trade/search/League' -> 'search' (each trade endpoint has its own rate-limit policy)."""
    m = re.search(r"/api/trade/(\w+)", url or "")
    return m.group(1) if m else None


def request(method, url, **kw):
    ep = _endpoint(url)
    for attempt in range(3):
        LIMITER.wait(ep)
        try:
            r = HTTP.request(method, url, timeout=(8, 20), **kw)
        except Exception as exc:
            if attempt == 2:
                raise TradeError(f"network error: {exc}")
            time.sleep(0.6)
            continue
        LIMITER.observe(r, ep)
        if r.status_code == 429:
            wait = float(r.headers.get("Retry-After", "5") or 5)
            LIMITER.penalise(wait + 0.5)
            if attempt == 2 or wait > 20:
                raise TradeError(f"rate limited - retry in {int(wait)}s", 429)
            continue
        return r
    raise TradeError("request failed")


def _json_or_error(r, what):
    if r.status_code >= 400:
        msg = ""
        try:
            msg = (r.json().get("error") or {}).get("message", "")
        except Exception:
            pass
        raise TradeError(f"{what}: HTTP {r.status_code} {msg}".strip(), r.status_code)
    return r.json()


# -- catalogues -----------------------------------------------------------------------
CATALOGUE_AGE = 3 * 86400      # the trade site's item / stat / filter lists change with patches and leagues


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _cached(path, loader, force=False, max_age=None):
    """The cached copy while it is fresh; else load again - and if that fails, the stale copy beats nothing."""
    have = os.path.exists(path)
    if not force and have and (max_age is None or time.time() - os.path.getmtime(path) < max_age):
        data = _read_json(path)
        if data is not None:
            return data
    try:
        data = loader()
    except Exception as exc:
        stale = _read_json(path) if have else None
        if stale is None:
            raise
        log.info("refreshing %s failed (%s) - using the older copy", os.path.basename(path), exc)
        return stale
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    return data


def load_stat_db(force=False):
    def fetch():
        r = request("GET", f"{API}/data/stats")
        out = []
        for grp in _json_or_error(r, "stats").get("result", []):
            label = grp.get("label") or "Explicit"
            for e in grp.get("entries", []):
                if e.get("id") and e.get("text"):
                    out.append({"id": e["id"], "text": e["text"], "group": label})
        return out
    return _cached(STATS_PATH, fetch, force, max_age=CATALOGUE_AGE)


def pseudo_lookup(stat_db):
    """normalised pseudo-stat text -> (id, text); see pseudo.py."""
    from .pseudo import pseudo_index
    return pseudo_index(stat_db)


def load_filter_ids(force=False) -> set:
    """Filter ids the live trade API accepts (guards chips against renamed ids)."""
    def fetch():
        r = request("GET", f"{API}/data/filters")
        ids = []
        for grp in _json_or_error(r, "filters").get("result", []):
            for f in grp.get("filters", []):
                ids.append(f.get("id"))
        return [i for i in ids if i]
    return set(_cached(FILTERS_PATH, fetch, force, max_age=CATALOGUE_AGE))


def load_static(force=False) -> dict:
    """lower-case display name -> {"id": trade id, "image": icon path} (bulk exchange + currency icons)."""
    def fetch():
        r = request("GET", f"{API}/data/static")
        out = {}
        for grp in _json_or_error(r, "static").get("result", []):
            for e in grp.get("entries", []):
                if e.get("id") and e.get("text"):
                    out[e["text"].lower()] = {"id": e["id"], "image": e.get("image")}
        return out
    data = _cached(STATIC_PATH, fetch, force, max_age=CATALOGUE_AGE)
    if data and not isinstance(next(iter(data.values())), dict):       # cache from an older version
        data = _cached(STATIC_PATH, fetch, True)
    return data


def detect_league(preferred=None) -> str:
    r = request("GET", f"{API}/data/leagues")
    leagues = [l.get("id") for l in _json_or_error(r, "leagues").get("result", []) if l.get("id")]
    if preferred and preferred in leagues:
        return preferred
    for lid in leagues:
        if not any(x in lid for x in ("Standard", "Hardcore", "SSF", "Ruthless", "Solo")):
            return lid
    return leagues[0] if leagues else "Standard"


def list_leagues() -> list[str]:
    try:
        r = request("GET", f"{API}/data/leagues")
        return [l.get("id") for l in _json_or_error(r, "leagues").get("result", []) if l.get("id")]
    except Exception:
        return []


# -- query building --------------------------------------------------------------------
def stat_filter(sid, val):
    """One stat filter. Option stats come as 'id|option' (an anoint 'Allocates Whispers of Doom', a cluster jewel's
    'Added Small Passive Skills grant: ...'): the trade site wants {"id": id, "value": {"option": option}}."""
    if "|" in sid:
        sid, opt = sid.split("|", 1)
        return {"id": sid, "value": {"option": int(opt) if opt.isdigit() else opt}, "disabled": False}
    return {"id": sid, "value": val, "disabled": False}


# The trade site refuses a search with more than three "count" groups unless you are logged in ("Query is too
# complex"; checked December 2026: three pass, a fourth fails however few filters it holds; plain filters are fine).
MAX_COUNT_GROUPS = 3


def fold_groups(groups, limit=MAX_COUNT_GROUPS):
    """More either-or groups ("this mod as explicit OR fractured") than the trade site allows -> one count group
    holding all their filters, needing as many hits as there were groups: every modifier must still be there in one
    of its forms. (Only an item with the same modifier twice, e.g. fractured and again as explicit, could stand in
    for a missing one - rare enough not to matter, and never a cheaper wrong item in practice.)"""
    if len(groups) <= limit or any(g.get("value", {}).get("min", 1) != 1 for g in groups):
        return groups
    return [{"type": "count", "value": {"min": len(groups)}, "filters": [f for g in groups for f in g["filters"]]}]


def build_query(item, rows, chips, league, opts, rarity=None, corrupted=None):
    """rows: active filter rows (dicts with min/max already chosen by the UI).

    Uniques: searched by name. Everything else: by trade *category* with the "non-unique" rarity - or, when
    `opts["exact_base"]` is set (or the item has no category), by its exact base type."""
    query = {"status": {"option": opts.get("status", "available")}, "stats": [], "filters": {}}
    is_u = bool(item.get("unique"))
    category = opts.get("category")
    by_category = bool(category) and not is_u and not opts.get("exact_base")
    if is_u and item.get("name"):
        query["name"] = item["name"]
        query["type"] = item["type"]
    elif by_category:
        pass                                                   # no `type`: the whole category is searched
    elif item.get("type") and item.get("category") not in ("gems",):
        query["type"] = item["type"]
    elif item.get("text"):
        query["type"] = item["text"]
    if item.get("disc") and not by_category:
        query["type"] = {"option": item["type"], "discriminator": item["disc"]}
    tf = query["filters"].setdefault("type_filters", {"filters": {}})["filters"]
    if by_category:
        tf["category"] = {"option": category}
    if rarity in ("normal", "magic", "rare", "unique", "nonunique") and not is_u:
        tf["rarity"] = {"option": rarity}
    if not tf:
        del query["filters"]["type_filters"]
    if corrupted in (True, False):
        query["filters"].setdefault("misc_filters", {"filters": {}})["filters"]["corrupted"] = {
            "option": "true" if corrupted else "false"}

    stat_filters, groups = [], []
    for r in rows:
        if not r.get("enabled"):
            continue
        val = {}
        if r.get("min") is not None:
            val["min"] = r["min"]
        if r.get("max") is not None:
            val["max"] = r["max"]
        if r["kind"] == "equip":
            query["filters"].setdefault("weapon_filters" if r["equip"] in ("dps", "pdps", "edps")
                                        else "armour_filters", {"filters": {}})["filters"][
                r["equip"]] = val
        elif r.get("any_of"):
            # one modifier, several acceptable forms (explicit / fractured / crafted): at least one must be there
            groups.append({"type": "count", "value": {"min": 1},
                           "filters": [stat_filter(i, dict(val)) for i in r["any_of"]]})
        else:
            stat_filters.append(stat_filter(r["id"], val))
    for c in chips:
        if c.get("enabled") and c.get("stat"):                # "Has Crusader Influence" and friends
            stat_filters.append({"id": c["fid"], "value": {}, "disabled": False})
    groups = fold_groups(groups)
    if stat_filters or groups:
        query["stats"] = ([{"type": "and", "filters": stat_filters}] if stat_filters else []) + groups
    for c in chips:
        if c.get("enabled") and not c.get("stat"):
            query["filters"].setdefault(c["group"], {"filters": {}})["filters"][c["fid"]] = c["value"]
    trade_f = query["filters"].setdefault("trade_filters", {"filters": {}})["filters"]
    if opts.get("collapse"):
        trade_f["collapse"] = {"option": "true"}            # one listing per seller: one price-fixer = one row
    if opts.get("indexed"):
        trade_f["indexed"] = {"option": opts["indexed"]}    # listed within (1day, 3days, 1week, ...)
    if not trade_f:
        del query["filters"]["trade_filters"]
    if opts.get("price_max"):
        query["filters"].setdefault("trade_filters", {"filters": {}})["filters"]["price"] = {
            "max": opts["price_max"]}
    return {"query": query, "sort": {"price": "asc"}}


def web_url(league, search_id):
    return f"{SITE}/{urllib.parse.quote(league)}/{search_id}"


_CACHE: dict = {}
CACHE_TTL = 60.0


def _cache_get(key):
    hit = _CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return copy.deepcopy(hit[1])
    _CACHE.pop(key, None)
    return None


def _cache_put(key, value):
    if len(_CACHE) > 64:
        for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:32]:
            _CACHE.pop(k, None)
    _CACHE[key] = (time.time(), copy.deepcopy(value))


def clear_cache():
    _CACHE.clear()


def search_and_fetch(league, body, n_fetch=10, spread=False):
    """-> dict(id, total, listings, url). Listings are normalised dicts.

    The same search within a minute is answered from memory: re-opening an item (or History > Re-check) does not
    spend the trade site's rate limit, and the listings cannot have changed much."""
    key = ("search", league, json.dumps(body, sort_keys=True), n_fetch, spread)
    hit = _cache_get(key)
    if hit is not None:
        hit["cached"] = True
        return hit
    res = _search_and_fetch(league, body, n_fetch, spread)
    _cache_put(key, res)
    return res


def spread_ids(ids, n):
    """n ids spread evenly over the result list (cheapest to dearest of what the search returned)."""
    if len(ids) <= n:
        return list(ids)
    step = len(ids) / n
    return [ids[int(i * step)] for i in range(n)]


def _search_and_fetch(league, body, n_fetch, spread=False):
    r = request("POST", f"{API}/search/{urllib.parse.quote(league)}", data=json.dumps(body))
    data = _json_or_error(r, "search")
    sid, ids, total = data.get("id"), data.get("result", []), data.get("total", 0)
    if spread:
        ids = spread_ids(ids, n_fetch)
    listings = []
    for i in range(0, min(len(ids), n_fetch), 10):
        chunk = ids[i:i + 10][: n_fetch - i]
        rr = request("GET", f"{API}/fetch/{','.join(chunk)}?query={sid}")
        for ent in _json_or_error(rr, "fetch").get("result", []) or []:
            lst = parse_listing(ent)
            if lst:
                listings.append(lst)
    icon = next((l["icon"] for l in listings if l.get("icon")), None)
    return {"id": sid, "total": total, "listings": listings, "icon": icon,
            "url": web_url(league, sid) if sid else None}


def parse_listing(ent):
    if not ent:
        return None
    lst = ent.get("listing") or {}
    price = lst.get("price") or {}
    if not price.get("amount"):
        return None
    acc = lst.get("account") or {}
    item = ent.get("item") or {}
    status = "online" if lst.get("fee") is not None else (
        ((acc.get("online") or {}).get("status") or "online") if acc.get("online") else "offline")
    out = {"amount": float(price["amount"]), "currency": price.get("currency", "chaos"), "lid": ent.get("id"),
           "account": acc.get("name", ""), "whisper": lst.get("whisper", ""), "status": status,
           "indexed": lst.get("indexed", ""), "stock": None, "icon": item.get("icon"),
           "base": item.get("baseType") or item.get("typeLine") or "",
           # instant buyout: the listing has a fee and no whisper; buying means "Travel to Hideout" on the trade site
           "instant": lst.get("fee") is not None,
           "item": item_details(item)}
    if item.get("mercenarySkills"):
        out["merc"] = warrant_mods(item)
        out["build"] = next((p["values"][0][0] for p in item.get("properties") or ()
                             if p.get("name") == "Build" and p.get("values")), "")
    return out


def warrant_mods(item):
    """A mercenary warrant's skills and their supports as trade stats: [(stat id, text, "skill" / "support")].
    The trade site's ids are mercenary.skill_<hash> and mercenary.support_<hash> (texts "Arc", "Chain (Tier 2)")."""
    out = []
    for sk in item.get("mercenarySkills") or ():
        if sk.get("hash") is not None:
            out.append((f"mercenary.skill_{sk['hash']}", sk.get("name", ""), "skill"))
        for sp in sk.get("supports") or ():
            if sp.get("hash") is not None:
                t = f"{sp.get('name', '')} (Tier {sp['tier']})" if sp.get("tier") else sp.get("name", "")
                out.append((f"mercenary.support_{sp['hash']}", t, "support"))
    return out


FRAME_RARITY = {0: "normal", 1: "magic", 2: "rare", 3: "unique", 4: "gem", 5: "currency", 6: "card"}
MOD_GROUPS = (("enchantMods", "enchant"), ("implicitMods", "implicit"), ("fracturedMods", "fractured"),
              ("explicitMods", "explicit"), ("craftedMods", "crafted"), ("veiledMods", "veiled"))


PROPS_SHOWN = ("Quality", "Armour", "Evasion Rating", "Energy Shield", "Ward", "Chance to Block", "Physical Damage",
               "Elemental Damage", "Chaos Damage", "Critical Strike Chance", "Attacks per Second", "Level",
               "Map Tier", "Stack Size")
KIND_FLAGS = ("fractured", "crafted", "veiled", "enchanted", "scourge")


def _mod_entries(item):
    """Every modifier of a fetched item as {kind, text, tier, affix, name, ranges}. The trade site sends either plain
    lines (old) or objects with description / domain / mods[{name, tier, magnitudes}] (current)."""
    out = []
    for key, kind in MOD_GROUPS:
        for m in item.get(key) or []:
            if isinstance(m, str):
                if m:
                    out.append({"kind": kind, "text": m, "tier": "", "affix": "", "name": "", "ranges": ""})
                continue
            if not isinstance(m, dict) or not m.get("description"):
                continue
            k = kind
            dom, flags = str(m.get("domain") or ""), m.get("flags") or {}
            for f in KIND_FLAGS:
                if flags.get(f) or dom == f:
                    k = "enchant" if f == "enchanted" else f
            mm = [x for x in (m.get("mods") or []) if isinstance(x, dict)]
            first = mm[0] if mm else {}
            tier = str(first.get("tier") or "")
            ranges = []
            for x in mm:
                for g in x.get("magnitudes") or []:
                    lo, hi = g.get("min"), g.get("max")
                    if lo is None:
                        continue
                    ranges.append(str(lo) if lo == hi else f"{lo}–{hi}")
            gid = len(out)
            for line in str(m["description"]).split("\n"):
                out.append({"kind": k, "text": line, "tier": tier, "group": gid,
                            "affix": {"P": "prefix", "S": "suffix"}.get(tier[:1], ""),
                            "name": str(first.get("name") or ""), "ranges": ", ".join(ranges)})
                ranges = []                      # a hybrid mod's rolls are shown once, on its first line
    return out


def _props(item):
    out = []
    for pr in item.get("properties") or []:
        name, vals = pr.get("name") or "", pr.get("values") or []
        if name in PROPS_SHOWN and vals:
            out.append((name, ", ".join(str(v[0]) for v in vals if v)))
    ext = item.get("extended") or {}
    for key, label in (("dps", "DPS"), ("pdps", "Physical DPS"), ("edps", "Elemental DPS")):
        if ext.get(key):
            out.append((label, f"{ext[key]:.0f}" if isinstance(ext[key], (int, float)) else str(ext[key])))
    return out


def item_details(item):
    """What the listing panel shows about the listed item itself: why THIS one costs what it costs."""
    if not item:
        return None
    mods = _mod_entries(item)
    groups = {}
    for sk in item.get("sockets") or []:
        groups.setdefault(sk.get("group", 0), []).append((sk.get("sColour") or "?")[:1])
    links = max((len(g) for g in groups.values()), default=0)
    sockets = " ".join("-".join(g) for _, g in sorted(groups.items()))
    flags = [f for f in ("corrupted", "mirrored", "fractured", "synthesised", "split") if item.get(f)]
    flags += sorted(k for k, v in (item.get("influences") or {}).items() if v)
    seen_affix = set()
    for m in mods:                                # count each affix once, even when it spans two lines
        if m["affix"] and m["kind"] != "implicit":
            seen_affix.add((m["affix"], m.get("group")))
    affixes = {"prefix": sum(1 for a in seen_affix if a[0] == "prefix"),
               "suffix": sum(1 for a in seen_affix if a[0] == "suffix")}
    rarity = FRAME_RARITY.get(item.get("frameType")) or str(item.get("rarity") or "").lower()
    return {"name": item.get("name") or "", "type": item.get("typeLine") or item.get("baseType") or "",
            "rarity": rarity, "ilvl": item.get("ilvl"), "identified": item.get("identified", True),
            "sockets": sockets, "links": links, "flags": flags, "mods": mods, "props": _props(item),
            "affixes": affixes if seen_affix else None, "note": item.get("note") or ""}


# -- bulk exchange (currency, cards, Threads, fragments ...) ----------------------------
def _exchange_offers(league, want_id, have):
    body = {"query": {"status": {"option": "online"}, "have": [have], "want": [want_id]}, "sort": {"have": "asc"}}
    r = request("POST", f"{API}/exchange/{urllib.parse.quote(league)}", data=json.dumps(body))
    data = _json_or_error(r, "exchange")
    out = []
    for ent in (data.get("result") or {}).values():
        lst = (ent or {}).get("listing") or {}
        acc = lst.get("account") or {}
        for off in lst.get("offers", []) or []:
            ex, it = off.get("exchange") or {}, off.get("item") or {}
            if not ex.get("amount") or not it.get("amount"):
                continue
            out.append({"amount": round(ex["amount"] / it["amount"], 4),
                        "currency": ex.get("currency", have),
                        "account": acc.get("name", ""), "whisper": off.get("whisper") or lst.get("whisper", ""),
                        "status": (acc.get("online") or {}).get("status", ""),
                        "indexed": lst.get("indexed", ""), "stock": it.get("stock")})
    return data, out


def exchange_prices(league, want_id, rates=None, dear=False):
    """Cheapest bulk offers for `want_id`. -> dict like search_and_fetch.
    One currency per query: the site sorts by the raw number, so asking for chaos and divine together puts
    '1 divine' ahead of '3 chaos' and the cheap offers fall off the list (oils and catalysts at "1 div each").
    Divine offers are asked for as well when the item is dear (`dear`) or nobody sells it for chaos."""
    rates = rates or {"chaos": 1.0}
    data, out = _exchange_offers(league, want_id, "chaos")
    total = data.get("total", len(out)) or 0
    sid = data.get("id")
    if dear or not out:
        d2, o2 = _exchange_offers(league, want_id, "divine")
        out += o2
        total += d2.get("total", len(o2)) or 0
        sid = sid if (data.get("result") or not d2.get("id")) else d2.get("id")
    out.sort(key=lambda o: (to_chaos(o, rates) is None, to_chaos(o, rates) or 0))
    url = f"https://www.pathofexile.com/trade/exchange/{urllib.parse.quote(league)}/{sid}" if sid else None
    return {"id": sid, "total": total, "listings": out[:20], "offers": out, "url": url}


DEPTH_BANDS = (0.0, 0.05, 0.10, 0.25)


def exchange_depth(offers, rates: dict, bands=DEPTH_BANDS):
    """How much is for sale near the best price, from the exchange offers that state their stock.
    -> {"best", "levels": [{"pct", "max", "stock", "sellers"}], "book": [(chaos each, stock)], "offers", "stocked"}
    or None. Only the offers the exchange returned are counted (the cheapest ones), so deeper levels are lower bounds."""
    pts = []
    for o in offers or ():
        c = to_chaos(o, rates)
        if c is None or c <= 0:
            continue
        pts.append((c, o.get("stock"), o.get("account") or ""))
    stocked = [p for p in pts if isinstance(p[1], (int, float)) and p[1] > 0]
    if not stocked:
        return None
    stocked.sort(key=lambda p: p[0])
    best = stocked[0][0]
    levels = []
    for b in bands:
        lim = best * (1 + b) * (1 + 1e-9)
        inside = [p for p in stocked if p[0] <= lim]
        levels.append({"pct": b, "max": max(p[0] for p in inside), "stock": int(sum(p[1] for p in inside)),
                       "sellers": len({p[2] for p in inside})})
    return {"best": best, "levels": levels, "book": [(p[0], int(p[1])) for p in stocked], "offers": len(pts),
            "stocked": len(stocked)}


def cost_to_buy(depth, qty):
    """Buying `qty` from the cheapest offers up -> (average chaos each, how many the offers cover)."""
    left, spent = qty, 0.0
    for c, n in (depth or {}).get("book", ()):
        take = min(left, n)
        spent += take * c
        left -= take
        if left <= 0:
            break
    got = qty - left
    return (spent / got if got else None), got


def depth_text(depth, fmt=lambda c: f"{c:g}c", qty=None):
    """'Depth: 1,240 at the best price (3 sellers) · 4,800 within 5% · 9,100 within 10% · 100 cost ≈ 1.02c each'."""
    if not depth:
        return ""
    lv = depth["levels"]
    parts = [f"{lv[0]['stock']:,} at the best price ({lv[0]['sellers']} seller{'s' if lv[0]['sellers'] != 1 else ''})"]
    last = lv[0]["stock"]
    for l in lv[1:]:
        if l["stock"] > last:
            parts.append(f"{l['stock']:,} within {l['pct'] * 100:.0f}%")
            last = l["stock"]
    for q in [q for q in (qty, 10, 100) if q][:2]:
        avg, got = cost_to_buy(depth, q)
        if avg is not None and got >= q and q > lv[0]["stock"]:
            parts.append(f"{q:,} cost ≈ {fmt(avg)} each")
            break
    return "Depth: " + "  ·  ".join(parts) + f"  (in the {depth['offers']} cheapest offers)"


# -- valuation ---------------------------------------------------------------------------
def to_chaos(lst, rates: dict) -> float | None:
    r = rates.get(lst["currency"])
    return lst["amount"] * r if r else (lst["amount"] if lst["currency"] == "chaos" else None)


def valuation(listings, rates: dict, bait: bool = True):
    """Outlier-filtered price estimate in chaos.

    Drops bait / price-fixer listings (< 45 % of the median of the rest) and troll
    listings (> 4x median). 'realistic' = median of the cheapest five that remain.
    bait=False (bulk exchange offers: real stock, and many sit at the 1c floor): only trolls are dropped.
    Returns None when listings can't be converted to chaos."""
    pts = []
    for l in listings:
        c = to_chaos(l, rates)
        if c is not None and c > 0:
            pts.append((c, l))
    if not pts:
        return None
    pts.sort(key=lambda p: p[0])
    vals = [p[0] for p in pts]
    kept, low, high = vals, 0, 0
    if len(vals) >= 4:
        med = statistics.median(vals)
        lo = 0 if not bait else (0.45 * statistics.median(vals[1:]) if len(vals) > 4 else 0.45 * med)
        # a cheap instant buyout is no bait: anyone can buy it on the spot without the seller (only trolls go)
        keep = [(lo <= c or bool(l.get("instant"))) and c <= 4 * med for c, l in pts]
        kept = [c for (c, _), k in zip(pts, keep) if k] or vals
        if len(kept) < len(vals):
            low = sum(1 for c, l in pts if c < lo and not l.get("instant"))
            high = sum(1 for c, _ in pts if c > 4 * med)
    short = False
    # instant buyouts (merchant tabs: no whisper, bought on the spot) are offers that can really be had; cheap
    # whisper-only listings are often stale or AFK. With INSTANT_MIN of them kept, the price is theirs.
    lo_k, hi_k = kept[0], kept[-1]
    inst = [c for c, l in pts if l.get("instant") and lo_k <= c <= hi_k] if bait else []
    instant_led = len(inst) >= INSTANT_MIN
    if instant_led:
        realistic = statistics.median(inst[:5])
    elif bait:
        realistic = statistics.median(kept[:5])
    else:                                          # bulk: the cheapest price at which BULK_QTY can be had
        realistic, have, short = kept[-1], 0, True
        for c, l in pts:
            if c in kept:
                have += max(int(l.get("stock") or 1), 1)
                if have >= BULK_QTY:
                    realistic, short = c, False
                    break
    return {"floor": kept[0], "realistic": realistic, "high": kept[-1],
            "n": len(vals), "dropped": len(vals) - len(kept), "values": vals,
            # why: bait = too cheap to be real, troll = over 4x the median; basis = listings the median is of
            "low_dropped": low, "high_dropped": high,
            "basis": (min(5, len(inst)) if instant_led else min(5, len(kept))) if bait else None,
            "bulk": not bait, "stock_short": short,
            # instant buyouts among the kept listings: their cheapest, how many, and whether they set the price
            "instant_floor": inst[0] if inst else None, "n_instant": len(inst), "instant_led": instant_led}


BULK_QTY = 10            # bulk price: the cheapest price at which this many can be bought
INSTANT_MIN = 3          # this many instant buyouts among the listings read: the price is the middle of theirs


def fmt_price(chaos: float, div_rate: float | None) -> str:
    if div_rate and chaos >= div_rate * 0.9:
        return f"{chaos / div_rate:.1f} div"
    return f"{chaos:.0f}c" if chaos >= 10 else f"{chaos:.1f}c"


def listing_label(l) -> str:
    a = l["amount"]
    return f"{a:g} {l['currency']}"


def whisper_text(l) -> str:
    return re.sub(r"\s+", " ", l.get("whisper") or "").strip()
