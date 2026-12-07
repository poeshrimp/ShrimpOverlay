"""Price-check pipeline, clipboard edition:  hotkey -> game copies the item -> parse -> price.

The engine knows nothing about Tk. It talks to the UI through a small duck-typed `ui` object whose
methods are always invoked on the Tk thread via `ui.post`.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time

from . import clipboard, gameicons, historydb, itemtext, items, learning, pace, trade, winutil
from .config import TMP, log
from .filters import build_chips, build_filters, compute_equipment_filters, is_originator_row, item_rules, or_ids
from .icons import card_art_url, card_icon, is_card_icon, normalize, set_card_icon
from .ninja import NinjaStore
from .statmatch import (MatchCtx, StatIndex, clean_line, extract_numbers, merge_hybrids, resolve_duplicates,
                        strip_alt_range)

HISTORY_PATH = os.path.join(TMP, "history.json")
SEARCHDB_PATH = os.path.join(TMP, "searches.sqlite")
RARITY_KEY = {"divination card": "card", "quest item": "normal"}
# priced as a whole: their lines are what the item is, not rolls to search for
WHOLE_ITEM = ("gems", "cards", "currency", "itemised monsters", "itemised corpse")
UNDER_NINJA = 0.5
# item categories whose white (Normal) copies are crafting bases, searched as white items only
WHITE_BASES = ("weapons", "armour", "accessories", "jewels")        # whisper-only listings under this much of poe.ninja: price-fixing, poe.ninja's price is shown
KIND_BLOCK = {"implicit": "implicit", "enchant": "enchant", "crafted": "crafted", "fractured": "fractured",
              "veiled": "veiled"}


class Engine:
    def __init__(self, cfg, ui):
        self.cfg, self.ui = cfg, ui
        self.ninja = NinjaStore(cfg.get("ninja_refresh_minutes", 60))
        from .watch import WatchStore
        self.watch = WatchStore()                 # poe.watch prices for the Items tab
        self.item_idx = None
        self.stat_idx = None
        self.pseudo = {}
        self.filter_ids = None
        self.static = {}
        self.game = None
        self._base_icons = {}                # base type -> a listing's picture of it (bases the art table lacks)
        self.league = cfg.get("league")
        self.ready = threading.Event()
        self.state = None
        self._busy = threading.Lock()
        self.history = self._load_history()
        self.learner = learning.Learner()        # which filters you keep ticked, per kind of item
        self.last_text = ""
        self.last_parsed = None
        self.timings = {}
        self.drops = {}                  # card -> sources (poewiki)
        self.drops_error = None
        self.divcards, self.divcards_error = None, None   # explorer model (divcards.py)
        self.lootfilter = None                            # (blocks, source label) for card chip styles
        self._drops_busy = False
        self.drops_error = None

    # -- startup ---------------------------------------------------------------------------------
    def init_async(self):
        def run():
            try:
                self.ui.status("Loading item database...", "busy")
                self.league = trade.detect_league(self.cfg.get("league"))
                self.ui.set_league(self.league)
                self.item_idx = items.ItemIndex(items.load_item_db())
                self.ui.status("Loading mod catalogue...", "busy")
                stat_db = trade.load_stat_db()
                self.stat_idx = StatIndex(stat_db)
                self._link_aliases()
                self.pseudo = trade.pseudo_lookup(stat_db)
                for name, loader in (("filters", trade.load_filter_ids), ("static", trade.load_static)):
                    try:
                        res = loader()
                        if name == "filters":
                            self.filter_ids = res
                        else:
                            self.static = res
                            self._learn_card_icon()
                    except Exception as exc:
                        log.info("%s catalogue unavailable: %s", name, exc)
                self.ready.set()
                hk = self.cfg["hotkeys"]
                self.ui.status(f"Ready - {hk['check'].upper()} over an item", "ok")
                self._load_game_data_async()
                self.ninja.listeners.append(lambda: self.ui.post(self.ui.economy_updated))
                self.ninja.listeners.append(self.record_market)
                self.ninja.start(self.league)
            except Exception as exc:
                log.exception("init failed")
                self.ui.status(f"Startup failed: {exc}", "error")
        threading.Thread(target=run, daemon=True, name="init").start()

    def _learn_card_icon(self):
        """The trade site's static data holds the exact URL of the divination-card inventory icon."""
        for ent in (self.static or {}).values():
            img = ent.get("image") if isinstance(ent, dict) else None
            if img and is_card_icon(normalize(img)):
                set_card_icon(img)
                return

    def card_icon(self):
        return card_icon()

    def _load_game_data_async(self):
        """RePoE ranges: load the small cache, or build it in a SEPARATE low-priority process the first
        time (parsing ~40 MB of JSON would otherwise freeze the overlay for seconds)."""
        def run():
            try:
                from . import gamedata
                if not gamedata.compact_ready():
                    self.ui.status("Preparing modifier ranges (first run only)...", "busy")
                    gamedata.build_in_subprocess()
                self.game = gamedata.load_game_data()
                self._link_aliases()
                self.ui.status("Ready", "ok")
            except Exception as exc:
                log.info("RePoE data unavailable (tier info off): %s", exc)
        threading.Thread(target=run, daemon=True, name="gamedata").start()

    def _link_aliases(self):
        """The game's own wordings (RePoE) into the stat matcher, once both are loaded (either may come first)."""
        if self.stat_idx is not None and self.game:
            self.stat_idx.set_aliases(self.game.get("aliases"))

    def reload_catalogues(self):
        def run():
            try:
                self.ui.status("Refreshing catalogues...", "busy")
                self.item_idx = items.ItemIndex(items.load_item_db(force=True))
                stat_db = trade.load_stat_db(force=True)
                self.stat_idx = StatIndex(stat_db)
                self._link_aliases()
                self.pseudo = trade.pseudo_lookup(stat_db)
                self.ninja.refresh_core(force=True)
                self.ui.status("Catalogues refreshed", "ok")
            except Exception as exc:
                self.ui.status(f"Refresh failed: {exc}", "error")
        threading.Thread(target=run, daemon=True).start()

    # -- the price check -------------------------------------------------------------------------------
    def check(self, locked: bool = False, quick: bool = False):
        """Hotkey entry point (runs on its own thread). quick=True: the same check, shown in the small bubble at the
        cursor (ui/quick.py) instead of the window."""
        cursor = winutil.cursor_pos()
        show = (lambda: self.ui.post(self.ui.quick_start, cursor)) if quick else \
            (lambda: self.ui.post(self.ui.wake, cursor, winutil.monitor_rect(*cursor), locked))
        if not self.ready.is_set():
            show()
            self.ui.post(self.ui.price_error, "Still loading catalogues - try again in a moment.")
            return
        # the lock covers the copy only: a check still searching (or waiting out the trade site's rate limit) must
        # never swallow the next hotkey - that check's results are simply dropped (the UI shows the newest state)
        if not self._busy.acquire(blocking=False):
            return
        t0 = time.time()
        try:
            text = clipboard.grab_item_text()
        except Exception as exc:
            text, copy_error = None, exc
        else:
            copy_error = None
        finally:
            self._busy.release()
        try:
            t_clip = time.time() - t0
            show()
            if copy_error is not None:
                raise copy_error
            self.last_text = text or ""
            if not text:
                self.ui.post(self.ui.price_error,
                             "The game did not copy anything.\nHover an item in the game window and press the "
                             "hotkey again. (If the game runs in a cloud-gaming client that does not share the "
                             "clipboard, copying cannot work.)")
                return
            self._price_text(text, locked, t0, t_clip, quick)
        except Exception as exc:
            log.exception("price check failed")
            self.ui.post(self.ui.price_error, f"Unexpected error: {exc}")

    def recheck(self, text: str):
        """Price an item again from its stored text (History > Re-check). Runs on its own thread."""
        def run():
            if not self.ready.is_set() or not self._busy.acquire(blocking=False):
                return
            try:
                self._price_text(text, False, time.time(), 0.0)
            except Exception as exc:
                log.exception("re-check failed")
                self.ui.post(self.ui.price_error, f"Unexpected error: {exc}")
            finally:
                self._busy.release()
        threading.Thread(target=run, daemon=True, name="recheck").start()

    def _price_text(self, text, locked, t0, t_clip, quick=False):
        """Parse the item text, build the filters and run the pricing pipeline."""
        if self.learner.commit():                # the previous check's final ticks become one observation
            self.learner.save()
        parsed = itemtext.parse(text)
        self.last_parsed = parsed
        if not parsed["ok"]:
            self.ui.post(self.ui.price_error, f"That was not item text ({parsed['error']}).")
            return
        item, how = self.item_idx.resolve(parsed)
        if item is None:
            nm = parsed["name"] or parsed["base"]
            self.ui.post(self.ui.price_error, f"'{nm}' is not in the trade site's item list, so it cannot be "
                         "priced.")
            return
        t_p = time.time()
        state = self.build_state(parsed, item, how, locked)
        state["t0"] = t0
        state["quick"] = quick
        state["raw"] = text
        state["timing"] = f"copy {t_clip * 1000:.0f} ms \u00b7 parse {(time.time() - t_p) * 1000:.0f} ms"
        self.state = state
        self.ui.post(self.ui.price_show_item, state)
        self.price_state(state)

    # -- wiki / poedb lookups (hotkeys) -----------------------------------------------------------------------
    def lookup_name(self, text: str):
        """The page name to look an item up by: a unique's / gem's / card's / currency's own name, else its base type."""
        p = itemtext.parse(text)
        if not p["ok"]:
            return None
        rar = (p["rarity"] or "").lower()
        if rar == "magic":                                   # "Stout Axe of the Gods" -> "Stout Axe"
            ent = self.item_idx.resolve(p)[0] if self.item_idx else None
            return (ent or {}).get("type") or p["base"]
        if rar in ("normal", "rare"):
            return p["base"]
        return p["name"] or p["base"]

    def open_reference(self, site: str = "wiki"):
        """Alt+W / Alt+G: copy the hovered item and open its wiki / poedb page. Runs on its own thread."""
        text = clipboard.grab_item_text()
        name = self.lookup_name(text) if text else None
        if not name:
            self.ui.status("Nothing to look up - hover an item first", "error")
            return
        import webbrowser
        from . import scry
        if site == "poedb":
            webbrowser.open("https://poedb.tw/us/" + name.replace(" ", "_").replace("'", "%27"))
        else:
            webbrowser.open(scry.wiki_url(name))

    # -- building the state --------------------------------------------------------------------------------
    def build_state(self, p, item, how, locked=False):
        rarity = RARITY_KEY.get(p["rarity"].lower(), p["rarity"].lower())
        cat = (item.get("category") or items.category_for_class(p["item_class"])).lower()
        item = {**item, "category": cat}
        ctx = itemtext.to_ctx(p)

        matched, unmatched, unsearchable = [], [], []
        # a gem's, a card's or a currency item's lines describe what it does (a gem's stats at its level, what a card
        # gives, an essence's modifier per slot, a beast's or a corpse's fixed abilities): they are the item, not rolls
        mods = [] if cat in WHOLE_ITEM else p["mods"]
        skip, in_reminder = 0, False
        for i, mod in enumerate(mods):
            if skip:
                skip -= 1
                continue
            t = mod["text"].strip()
            if in_reminder or (t.startswith("(") and not t.endswith(")")):   # reminder text over several lines
                in_reminder = not t.endswith(")")
                continue
            if mod["kind"] == "crucible" or is_reminder(t):
                continue
            c = MatchCtx(p["is_weapon"], p["is_armour"], KIND_BLOCK.get(mod["kind"], "explicit"), p["item_class"] or "")
            m = None
            for k in (3, 2):                     # a stat that wraps over lines (Asenath's explode line ...)
                grp = mods[i:i + k]
                if len(grp) == k and all(g["kind"] == mod["kind"] for g in grp):
                    m = self.stat_idx.match("\n".join(g["text"] for g in grp), c, fuzzy=False, multiline=True)
                    if m:
                        skip = k - 1
                        break
            if not m and self.stat_idx.not_on_trade(mod["text"]):
                unsearchable.append(mod["text"])
                continue
            m = m or self.stat_idx.match(mod["text"], c)
            if m:
                m["line_index"] = i
                m["kind"] = mod["kind"]
                if mod.get("tier") or mod.get("mod_name"):
                    nm = f' "{mod["mod_name"]}"' if mod.get("mod_name") else ""
                    m["tier_shown"] = (f"T{mod['tier']}" if mod.get("tier") else "") + nm
                m["affix_shown"] = mod.get("affix")
                m["tier"], m["rolls"] = mod.get("tier"), mod.get("rolls") or []
                if m.get("negated"):             # '6(10-5)% reduced' searched as -6 on 'increased': rolls follow
                    m["rolls"] = [(-v, -hi, -lo) for v, lo, hi in m["rolls"]]
                matched.append(m)
            elif _looks_like_mod(mod["text"]):
                unmatched.append(mod["text"])
        matched = merge_hybrids(resolve_duplicates(matched))

        equip = compute_equipment_filters(p["prop_lines"]) if cat in ("weapons", "armour") else []
        rows = build_filters(item, matched, self.pseudo, equip, self.game, rarity, "corrupted" in p["flags"], parsed=p)
        for r in rows:
            r["min"] = r.get("min_default")
            r["max"] = None
        item_rules(rows, item, p, rarity)
        chips = build_chips(item, ctx, self.filter_ids)
        unmatched_info = []
        for t in unmatched[:8]:
            sug = self.stat_idx.suggest(t, 3)
            if sug and sug[0]["score"] >= 0.6:
                unmatched_info.append({"text": t, "suggestions": sug, "nums": extract_numbers(strip_alt_range(clean_line(t))[0])})   # "12(10-15)" is 12

        display = p["name"] or p["base"]
        base_line = p["base"] if display != p["base"] else (p["item_class"] or rarity.title())
        state = {"item": item, "parsed": p, "rarity": rarity, "display_name": display, "base_line": base_line,
                "ctx": ctx, "props": itemtext.display_props(p), "rows": rows, "chips": chips,
                "matched": matched, "unmatched": unmatched, "unmatched_info": unmatched_info,
                "unsearchable": unsearchable,
                "category": cat, "ninja": None, "result": None, "league": self.league,
                "corrupted": True if "corrupted" in p["flags"] else (False if cat == "gems" else None),
                "online": True,
                # merchant-tab listings only (the site's "securable" status): whisper prices can be price-fixed
                "instant": bool(self.cfg.get("instant_only", True)),
                "trade_category": None if item.get("unique") else items.trade_category(p["item_class"], p["base"]),
                # a white base is worth what that exact base sells for, not what its category does
                "exact_base": rarity == "normal" and cat in ("weapons", "armour", "accessories", "jewels"),
                "time": time.time(), "locked": locked, "icon_url": None, "art_url": None, "how": how}
        state["learned"] = self.learner.apply(state, self.cfg.get("learn_filters", "normal"))
        state["learned_min"] = self.learner.apply_minimums(state, self.cfg.get("learn_filters", "normal"))
        return state

    # -- pricing ---------------------------------------------------------------------------------------------
    # -- unidentified uniques: the clipboard shows only the base, so the user picks which unique it is ------------
    def unid_candidates(self, state):
        """The uniques an unidentified unique can be (same base), dearest on poe.ninja first:
        [{"item", "name", "chaos", "icon"}]. [] if this is not an unidentified unique we could not name."""
        p = state.get("parsed") or {}
        if state.get("rarity") != "unique" or not p.get("unidentified") or state["item"].get("unique")                 or not self.item_idx:
            return []
        out = []
        for e in self.item_idx.uniques_on(p.get("base") or ""):
            try:
                hit = self.ninja.lookup_item({**e, "category": state["category"]}, state["ctx"])
            except Exception as exc:
                log.info("ninja lookup failed for %s: %s", e.get("name"), exc)
                hit = None
            out.append({"item": e, "name": e["name"], "chaos": (hit or {}).get("chaos"),
                        "icon": ((hit or {}).get("icon") or self.ninja.icon_for(e["name"])
                                 or gameicons.unique_icon(e["name"])), "ninja": hit})
        out.sort(key=lambda c: (-(c["chaos"] or 0), c["name"]))
        return out

    def identify_unid(self, state, cand):
        """Turn the unidentified-unique state into a check of the picked unique (still searched unidentified).
        The state dict is updated in place: the UI holds on to it."""
        keep = {k: state[k] for k in ("t0", "raw", "timing", "unid") if k in state}
        new = self.build_state(state["parsed"], dict(cand["item"]), "unidentified", state.get("locked", False))
        state.clear()
        state.update(new)
        state.update(keep)
        state["unid"]["pick"] = cand["name"]
        state["display_name"] = cand["name"]
        state["base_line"] = state["parsed"].get("base") or state["base_line"]
        return state

    def pick_unid(self, state, name):
        """The user clicked one of the possible uniques: price that one (runs on a worker thread)."""
        cand = next((c for c in (state.get("unid") or {}).get("candidates", ()) if c["name"] == name), None)
        if cand is None:
            return
        self.identify_unid(state, cand)
        self.state = state
        self.ui.post(self.ui.price_show_item, state)
        self.price_state(state)

    def price_state(self, state):
        """poe.ninja baseline (+ real icon) first, then the live trade search."""
        if "unid" not in state:
            cands = self.unid_candidates(state)
            if cands:
                state["unid"] = {"candidates": cands, "pick": None}
                if len(cands) == 1:                      # only one unique drops on this base: no need to ask
                    self.identify_unid(state, cands[0])
                    self.ui.post(self.ui.price_show_item, state)
                else:                                    # never price "any unique on this base": ask which one
                    self.ui.post(self.ui.price_show_unid, state)
                    return
        try:
            hit = self.ninja.lookup_item({**state["item"], "category": state["category"]}, state["ctx"])
        except Exception as exc:
            log.info("ninja lookup failed: %s", exc)
            hit = None
        state["ninja"] = hit
        state["icon_url"] = self._icon_for(state, hit)
        if state["category"] == "cards" or state["rarity"] == "card":
            state["art_url"] = card_art_url(state["display_name"], (hit or {}).get("art"))
        self.ui.post(self.ui.price_show_ninja, state)
        self.search(state)

    def _icon_for(self, state, hit):
        url = self._icon_source(state, hit)
        if url and state.get("category") == "maps" and gameicons.is_originator(url) and not Engine._originator(state):
            # the trade site's and poe.ninja's "Map (Tier N)" pictures are the Originator art: a plain map gets the
            # plain art of its tier (assets/data/map_icons.json); an Originator map keeps it
            url = gameicons.map_tier(None, (state.get("ctx") or {}).get("map_tier"))
        return url

    @staticmethod
    def _originator(state):
        """The map carries the Originator implicit ("Area is Influenced by the Originator's Memories")."""
        return any(is_originator_row(r) for r in state.get("rows") or ())

    def _icon_source(self, state, hit):
        item = state["item"]
        if item.get("unique") and item.get("name"):      # a unique's own art: poe.ninja, else the shipped table
            url = (hit or {}).get("icon") or gameicons.unique_icon(item["name"])
            if url:
                return url
        elif state.get("category") not in WHOLE_ITEM + ("maps",):
            # rare / magic / white equipment, flasks, jewels: the art of its base type (assets/data/base_icons.json)
            url = gameicons.base_icon(item.get("type") or (state.get("parsed") or {}).get("base"))
            if url:
                return url
        if hit and hit.get("icon"):
            return hit["icon"]
        ent = (self.static or {}).get((state["item"].get("text") or "").lower())
        if isinstance(ent, dict) and ent.get("image"):
            return normalize(ent["image"])
        return self.ninja.icon_for(state["display_name"]) or self.ninja.icon_for(state["item"].get("type") or "")

    def _listing_icon(self, state, res):
        """A listing's picture of this item: only of the same base (a category search lists any amulet), and the art
        most of them share (one listing can carry a cosmetic skin), kept per base so the next check shows the same."""
        base = (state["item"].get("type") or (state.get("parsed") or {}).get("base") or "").lower()
        listings = res.get("listings") or ()
        same = [l["icon"] for l in listings if l.get("icon") and base and (l.get("base") or "").lower() == base]
        if same:
            votes = {}
            for url in same:
                votes.setdefault(art_key(url), []).append(url)
            icon = max(votes.values(), key=len)[0]
            if state.get("rarity") != "unique" and (len(votes[art_key(icon)]) >= 2 or base not in self._base_icons):
                self._base_icons[base] = icon
            return self._base_icons.get(base, icon) if state.get("rarity") != "unique" else icon
        if base in self._base_icons:
            return self._base_icons[base]
        if not base or all("base" not in l for l in listings):
            return res.get("icon")                       # bulk / older results: the item itself
        return None

    def currency_icon(self, trade_id):
        """Icon for a trade currency id: poe.ninja first, the trade site's 'static' data as the fallback."""
        url = self.ninja.currency_icon(trade_id)
        if url:
            return url
        for ent in (self.static or {}).values():
            if isinstance(ent, dict) and ent.get("id") == trade_id and ent.get("image"):
                return normalize(ent["image"])
        return None

    def _exchange_id(self, item, state=None):
        key = (item.get("text") or item.get("type") or "").lower()
        p = (state or {}).get("parsed") or {}
        plain = (p.get("rarity") or "").lower() in ("normal", "magic") and \
            not {"blighted", "uberblighted"} & set(p.get("flags") or ())
        if key == "map" and p.get("map_tier") and plain:
            key = f"map (tier {p['map_tier']})"           # plain maps trade in bulk on the exchange
        ent = (self.static or {}).get(key)
        return ent.get("id") if isinstance(ent, dict) else ent

    def search(self, state):
        """Run the (blocking) trade search for `state`; the result goes to the UI."""
        self.ui.post(self.ui.price_searching, state)
        try:
            res = self._search(state)
        except trade.TradeError as exc:
            self.ui.post(self.ui.price_search_error, state, str(exc))
            return
        except Exception as exc:
            log.exception("search failed")
            self.ui.post(self.ui.price_search_error, state, f"{exc}")
            return
        state["result"] = res
        if res.get("stage") != "bulk exchange":
            self.learner.observe(state)
        if not state.get("icon_url"):
            state["icon_url"] = self._listing_icon(state, res)
        self.timings["total"] = round(time.time() - state.get("t0", time.time()), 2)
        self.ui.post(self.ui.set_timing, f"{state.get('timing', '')} \u00b7 total {self.timings['total']:.1f}s")
        db = self.search_db()
        if db:
            try:
                res["recap"] = db.recap(state["league"], res.get("query_key"))
            except Exception:
                log.exception("search history read failed")
        self._pace(state, res, db)
        self.ui.post(self.ui.price_show_results, state, res)
        self._remember(state, res)
        if db:
            try:
                db.record(state["league"], res.get("query_key"), state.get("display_name"), res,
                          lambda l: trade.to_chaos(l, self.ninja.rates))
            except Exception:
                log.exception("search history write failed")

    def _pace(self, state, res, db):
        """Market pace, bait marks and 'gone since your last check' (pace.py) - from this result and the last run of
        the same search; nothing extra is requested."""
        listings = res.get("listings") or []
        if not listings or res.get("stage") == "bulk exchange":
            return
        to_c = lambda l: trade.to_chaos(l, self.ninja.rates)      # noqa: E731
        try:
            res["pace"] = pace.pace(listings)
            for i, why in pace.bait(listings, to_c).items():
                listings[i]["bait"] = why
            if db:
                prev_ts, prev = db.previous(state["league"], res.get("query_key"))
                prices = [c for c in map(to_c, listings) if c is not None]
                every = res.get("total", 0) <= len(listings)       # the whole market was returned
                cmax = float("inf") if every else (max(prices) if prices else None)
                g = pace.gone(prev, [l.get("lid") for l in listings], cmax)
                if g:
                    res["gone"], res["gone_since"] = g, prev_ts
        except Exception:
            log.exception("market pace failed")

    def record_market(self):
        """Keep an hourly copy of poe.ninja's listing counts (Market Radar sees supply shrink or swell from it)."""
        db = self.search_db()
        if not db:
            return
        try:
            from . import radar
            with self.ninja.lock:
                lists = dict(self.ninja.lists)
            db.record_market(self.ninja.league, radar.snapshot_rows(lists))
        except Exception:
            log.exception("market snapshot failed")

    def market_then(self, hours=24.0):
        db = self.search_db()
        try:
            return db.market_then(self.ninja.league, hours) if db else ({}, None)
        except Exception:
            log.exception("market snapshot read failed")
            return {}, None

    def search_db(self):
        """The search history database (opened on first use); None if it cannot be opened."""
        if "_search_db" not in self.__dict__:
            try:
                self._search_db = historydb.HistoryDB(SEARCHDB_PATH)
            except Exception as exc:
                log.info("search history unavailable: %s", exc)
                self._search_db = None
        return self._search_db

    def _active_rows(self, state, relax=1.0, only_equip=False):
        out = []
        for r in state["rows"]:
            if not r["enabled"]:
                continue
            if only_equip and r["kind"] != "equip":
                continue
            rr = dict(r)
            if relax != 1.0 and rr.get("min") is not None:
                rr["min"] = rr["min"] * relax if rr["min"] > 0 else rr["min"]
                rr["min"] = int(rr["min"]) if r["kind"] == "stat" else round(rr["min"], 1)
            out.append(rr)
        return out

    def _search(self, state):
        item, cat = state["item"], state["category"]
        league = state["league"]
        n_fetch = int(self.cfg.get("listings_fetch", 10))
        rates = self.ninja.rates
        xid = None if item.get("unique") else self._exchange_id(item, state)
        if xid:                                                    # bulk exchange: currency, cards, Threads ...
            try:
                hit = state.get("ninja") or {}
                div = rates.get("divine") or 0
                dear = bool(div and (hit.get("chaos") or 0) >= div * 0.5)
                res = trade.exchange_prices(league, xid, rates, dear)
                res["query_key"] = historydb.query_key(exchange_id=xid)
                if res["listings"]:
                    return self._finish(res, rates, "bulk exchange", state)
            except Exception as exc:
                log.info("exchange failed, falling back to search: %s", exc)
        opts = {"status": "securable" if state.get("instant") else ("available" if state["online"] else "any")}
        if self.cfg.get("collapse_listings", True) and self._filter_ok("collapse"):
            opts["collapse"] = True
        listed = self.cfg.get("listed_within")
        if listed and self._filter_ok("indexed"):
            opts["indexed"] = listed
        # Everything that is not a unique / gem / currency / card is searched by category + "non-unique" rarity.
        craftable = cat not in WHOLE_ITEM and not item.get("unique")
        rarity = "nonunique" if craftable and state["rarity"] in ("normal", "magic", "rare") else None
        if craftable and state["rarity"] == "normal" and item.get("category") in WHITE_BASES:
            rarity = "normal"            # a white base is bought to craft on: a rare / fractured one is another item
        chips = state["chips"]
        rows = self._active_rows(state)
        n_mods = len(rows)
        opts["category"] = state.get("trade_category") if craftable else None
        # no modifier filter at all -> this is a "what is the base worth" search, so pin the base type
        opts["exact_base"] = bool(state.get("exact_base")) or n_mods == 0
        if state["rarity"] == "unique" and not item.get("unique"):      # a unique we do not know by name
            rarity, opts["exact_base"] = "unique", True
        scope = "base" if (opts["exact_base"] or not opts["category"]) else "category"
        stage = "exact"
        res = self._run_query(state, rows, chips, league, opts, rarity, n_fetch)
        # Nothing at all for the exact rolls -> try the same modifiers with 20% lower minimum rolls. The modifiers
        # themselves are never dropped: a price for "the base" must not be passed off as a price for this item.
        if res["total"] == 0 and any(r["kind"] == "stat" and r.get("min") for r in rows):
            relaxed = self._run_query(state, self._active_rows(state, 0.8), chips, league, opts, rarity, n_fetch)
            if relaxed["total"] > 0:
                res, stage = relaxed, "rolls relaxed 20%"
        res["scope"] = scope
        res["n_filters"] = n_mods
        res["collapsed"] = bool(opts.get("collapse"))
        res["instant"] = opts["status"] == "securable"
        res["rarity"] = rarity
        res["listed_within"] = opts.get("indexed")
        return self._finish(res, rates, stage, state)

    def _filter_ok(self, fid):
        """A trade filter id the live API knows (or we could not load the list, so trust it)."""
        return self.filter_ids is None or fid in self.filter_ids

    def _run_query(self, state, rows, chips, league, opts, rarity, n_fetch):
        item = state["item"]
        body = trade.build_query(item, rows, chips, league, opts, rarity, state["corrupted"])
        try:
            res = trade.search_and_fetch(league, body, n_fetch)
            res["query_key"] = historydb.query_key(body)
            res["body"] = body                            # the exact search, e.g. for "Live" (livesearch.py)
            return res
        except trade.TradeError as exc:
            if exc.status == 400 and chips and any(c["enabled"] for c in chips):
                log.warning("400 with chips - retrying without them: %s", exc)
                body = trade.build_query(item, rows, [], league, opts, rarity, state["corrupted"])
                res = trade.search_and_fetch(league, body, n_fetch)
                res["query_key"] = historydb.query_key(body)
                res["body"] = body
                res["chips_dropped"] = True
                return res
            raise

    def _finish(self, res, rates, stage, state):
        res["stage"] = stage + (" (item flags dropped)" if res.get("chips_dropped") else "")
        total = res.get("total", 0)
        res["confidence"] = "none" if total == 0 else ("low" if total < 3 else ("medium" if total < 10 else "high"))
        res["valuation"] = trade.valuation(res["listings"], rates, bait=stage != "bulk exchange")
        res["div_rate"] = rates.get("divine")
        nj, val = ((state or {}).get("ninja") or {}).get("chaos"), res["valuation"] or {}
        bulk = stage == "bulk exchange"
        if nj and val.get("realistic") and (bulk or (not val.get("n_instant") and val["realistic"] < UNDER_NINJA * nj)):
            # bulk: the trade site's exchange has whisper offers only, while the game's own Currency Exchange trades
            # instantly - poe.ninja follows that one (91 decks: 4c whispers vs 4.48c instant in the game).
            # an item search: every listing read is a whisper offer, far under poe.ninja - a whisper price can be set
            # low and never honoured (price-fixing aimed at price checks), an instant buyout cannot.
            val["trade_realistic"], val["realistic"], val["ninja_led"] = val["realistic"], nj, True
        if bulk:
            res["depth"] = trade.exchange_depth(res.get("offers") or res["listings"], rates)
            res.pop("offers", None)                       # only the depth summary is kept (history, cache)
        return res

    def make_row(self, state, stat, value):
        """A filter row for a modifier the user picked by hand (suggestion or search box)."""
        same = list(self.stat_idx.exact.get(stat["norm"], []))
        loc = any(x["id"] == stat["id"] and x["local"] for x in same)
        variants = {}
        for e in same:
            if e["group"] not in ("Pseudo", "Monster") and e["local"] == loc:
                variants.setdefault(e["group"], e["id"])
        mn = None if value is None else (math.floor(value * 0.9) if value > 0 else value)
        return {"kind": "stat", "id": stat["id"], "text": stat["text"], "value": value, "pseudo": False,
                "nums": [value] if value is not None else [], "approx": False, "variants": variants,
                "group": stat.get("group", "Explicit"), "roll_pct": None, "local": False, "note": "Added by you",
                "suspect": False, "raw": "", "tier_text": None, "enabled": value is not None,
                "min_default": mn, "min": mn, "max": None, "section": "Added by you",
                "sort": (9, len(state["rows"])), "any_of": None if (state.get("item") or {}).get("unique") else or_ids(stat.get("group", "Explicit"), variants)}

    # -- cards -------------------------------------------------------------------------------------------------------
    def card_info(self, name):
        """Everything the card fly-out shows: price, art, reward and where it drops."""
        hit = self.ninja.card(name) or {}
        src = self.drops.get(name) or {}
        div = self.ninja.chaos_per_div()
        chaos = hit.get("chaos")
        return {"name": name, "chaos": chaos, "divine": (chaos / div) if (chaos and div) else None,
                "change": hit.get("change"), "series": hit.get("series"), "icon": hit.get("icon"),
                "art_url": card_art_url(name, hit.get("art")), "reward": hit.get("reward", ""),
                "stack": src.get("stack") or hit.get("stack"), "areas": src.get("areas", []),
                "monsters": src.get("monsters", []), "text": src.get("text", ""),
                "min_level": src.get("min_level"), "max_level": src.get("max_level"),
                "listings": hit.get("listings")}

    def load_drops_async(self, force=False):
        """Card sources from poewiki (areas, monsters, notes) - cached for a week."""
        if (self.drops and not force) or getattr(self, "_drops_busy", False):
            return
        self._drops_busy = True

        def run():
            try:
                from . import scry
                self.drops, self.drops_error = scry.load_drops(force)
            finally:
                self._drops_busy = False
                self.ui.post(self.ui.economy_updated)
        threading.Thread(target=run, daemon=True, name="drops").start()

    def load_divcards_async(self, force=False):
        """Card drop weights and map pools for the Div card explorer (cached for two days)."""
        if (getattr(self, "divcards", None) and not force) or getattr(self, "_divcards_busy", False):
            return
        self._divcards_busy = True

        def run():
            try:
                from . import divcards
                model, err = divcards.load(force)
                if model:
                    self.divcards = model
                self.divcards_error = err
            finally:
                self._divcards_busy = False
                self.ui.post(self.ui.economy_updated)
        threading.Thread(target=run, daemon=True, name="divcards").start()

    def load_lootfilter_async(self, force=False):
        """Loot filter styles for card chips: your filter if the game's choice is on disk, else NeverSink's."""
        from . import filteredit, lootfilter
        if getattr(self, "_lf_busy", False):
            return
        try:
            filteredit.sync()                               # FilterBlade updated your filter: rebuild our copy
        except Exception as exc:
            log.info("filter sync failed: %s", exc)
        sig = lootfilter.signature(self.cfg.get("loot_filter_path", ""))
        if getattr(self, "lootfilter", None) and not force and sig == getattr(self, "_lf_sig", None):
            return                                          # same file, same version: nothing to do
        self._lf_busy = True

        def run():
            try:
                blocks, source = lootfilter.load(self.cfg.get("loot_filter_path", ""), force)
                self.lootfilter = (blocks, source) if blocks else None
                self._lf_sig = sig
            except Exception as exc:
                log.info("loot filter load failed: %s", exc)
            finally:
                self._lf_busy = False
                self.ui.post(self.ui.economy_updated)
        threading.Thread(target=run, daemon=True, name="lootfilter").start()

    # -- Items tab: corrupted implicits from live listings --------------------------------------------------------------
    CORRUPT_CACHE_S = 3600

    def unique_base(self, name):
        """The base type a unique is on (the trade site's item list), or None."""
        idx = getattr(self, "item_idx", None)
        ent = (idx.by_name.get(items.norm(name)) or [{}])[0] if idx and name else {}
        return ent.get("type")

    DEAR_CAP = 50                                     # dearest scan: asks above 50x the normal price left out

    def cached_corruptions(self, name, mode="cheap"):
        """The last corruption scan of this unique in this mode if it is still fresh: (result, rows) or None.
        Costs no request."""
        hit = self.__dict__.get("_corrupt_cache", {}).get(name if mode == "cheap" else (name, mode))
        if hit and time.time() - hit[0] < self.CORRUPT_CACHE_S:
            return hit[1], hit[2]
        return None

    def scan_corruptions(self, name, normal_implicits, done, force=False, mode="cheap", ref_chaos=None):
        """One trade search for corrupted copies of a unique, grouped by the implicit the corruption added.
        mode: "cheap" (40 cheapest), "dear" (20 dearest under DEAR_CAP x ref_chaos), "double" (20 cheapest with two
        or more implicits, grouped by pair). done(result | None, rows | error text) runs on the UI thread."""
        from . import watch
        cache = self.__dict__.setdefault("_corrupt_cache", {})
        ck = name if mode == "cheap" else (name, mode)
        hit = cache.get(ck)
        if hit and not force and time.time() - hit[0] < self.CORRUPT_CACHE_S:
            self.ui.post(lambda: done(hit[1], hit[2]))
            return

        def run():
            try:
                cap = ref_chaos * self.DEAR_CAP if mode == "dear" and ref_chaos else None
                body = watch.corrupted_query(name, self.unique_base(name), online=True, mode=mode, max_chaos=cap)
                league = self.league or self.ninja.league
                res = trade.search_and_fetch(league, body, n_fetch=40 if mode == "cheap" else 20,
                                             spread=mode == "cheap")
                res["mode"], res["cap"] = mode, cap
                summary = watch.double_summary if mode == "double" else watch.corruption_summary
                rows = summary(res["listings"], normal_implicits, lambda l: trade.to_chaos(l, self.ninja.rates))
                cache[ck] = (time.time(), res, rows)
                self.ui.post(lambda: done(res, rows))
            except Exception as exc:
                log.info("corruption scan (%s) for %s failed: %s", mode, name, exc)
                self.ui.post(lambda: done(None, str(exc)))
        threading.Thread(target=run, daemon=True, name="corrupt-scan").start()

    # -- retier / hide in your loot filter ----------------------------------------------------------------------------
    def filter_editable(self):
        lf = getattr(self, "lootfilter", None)
        return bool(lf and lf[1].startswith("your filter"))

    def filter_options(self, ctx):
        """Tier choices for an item in your filter (filteredit.tier_options), or None when your own filter is not
        loaded (NeverSink's fallback copy cannot be edited)."""
        from . import filteredit
        if not self.filter_editable():
            return None
        info = filteredit.tier_options(self.lootfilter[0], ctx)
        info["edit"] = filteredit.edit_for(ctx)
        return info

    def filter_edit(self, ctx, action, tier=None, info=None, done=None):
        """Save the change, then make the game load it (chat command while the game is in front)."""
        from . import filteredit

        def run():
            try:
                res = filteredit.apply_edit(ctx, action, tier, info, override=self.cfg.get("loot_filter_path", ""))
            except Exception as exc:
                log.exception("filter edit failed")
                res = {"ok": False, "message": f"Filter edit failed: {exc}", "command": None}
            if res.get("ok") and res.get("command"):
                sent = clipboard.chat_command(res["command"])
                res["message"] += " - reloaded in the game" if sent else f" - type {res['command']} in the game"
            self.ui.status(res["message"], "ok" if res.get("ok") else "error")
            if res.get("ok"):
                self._lf_sig = None
                self.load_lootfilter_async(force=False)
            if done:
                self.ui.post(lambda: done(res))
        threading.Thread(target=run, daemon=True, name="filter-edit").start()

    # -- history -------------------------------------------------------------------------------------------------------
    @staticmethod
    def snapshot(state, res):
        """Everything the History tab needs to show an item again without asking the game: what it looked like,
        what it was worth and the cheapest listings seen."""
        p = state.get("parsed") or {}
        val = res.get("valuation") or {}
        ninja = state.get("ninja") or {}
        return {
            "name": state.get("display_name"), "base_line": state.get("base_line"), "rarity": state.get("rarity"),
            "category": state.get("category"), "item_level": p.get("item_level"), "quality": p.get("quality"),
            "sockets": p.get("sockets"), "props": [list(x) for x in (state.get("props") or [])],
            "flags": sorted((state.get("ctx") or {}).get("flags", [])),
            "mods": [{"text": m["text"], "kind": m.get("kind", "explicit"), "tier": m.get("tier"),
                      "name": m.get("mod_name")} for m in (p.get("mods") or []) if m.get("kind") != "crucible"][:30],
            "raw": (state.get("raw") or p.get("raw") or "")[:4000],
            "art_url": state.get("art_url"), "league": state.get("league"),
            "floor": val.get("floor"), "realistic": val.get("realistic"), "total": res.get("total"),
            "stage": res.get("stage"), "div_rate": res.get("div_rate"), "ninja_chaos": ninja.get("chaos"),
            "ninja_change": ninja.get("change"),
            "listings": [{k: l.get(k) for k in ("amount", "currency", "account", "indexed", "status", "stock", "item")}
                         for l in (res.get("listings") or [])[:5]],
        }

    def _remember(self, state, res):
        val = res.get("valuation")
        ninja = state.get("ninja")
        series = (ninja or {}).get("series") or ((val or {}).get("values") if val else None)
        entry = {"ts": time.time(), "name": state["display_name"], "rarity": state["rarity"],
                 "category": state.get("category"),
                 "chaos": (val or {}).get("realistic"), "series": series, "icon": state.get("icon_url"),
                 "kind": "trend" if (ninja or {}).get("series") else "spread",
                 "url": res.get("url"), "stage": res.get("stage"), "total": res.get("total")}
        try:
            entry["detail"] = self.snapshot(state, res)
        except Exception:
            log.exception("history snapshot failed")
        self.history.insert(0, entry)
        del self.history[100:]
        try:
            with open(HISTORY_PATH, "w", encoding="utf-8") as f:
                json.dump(self.history, f)
        except Exception:
            pass
        self.ui.post(self.ui.history_updated)

    def _load_history(self):
        try:
            with open(HISTORY_PATH, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []

    # -- diagnostics -----------------------------------------------------------------------------------------------------
    def clipboard_test(self):
        """What the last price check produced: raw text and how it was understood."""
        if not self.last_text:
            return "Nothing copied yet. Hover an item in the game and press the price-check hotkey."
        p = self.last_parsed or itemtext.parse(self.last_text)
        return "\n".join([
            "--- clipboard text ---", self.last_text[:1500], "--- parsed ---",
            f"ok={p['ok']} class={p['item_class']!r} rarity={p['rarity']!r} name={p['name']!r} base={p['base']!r}",
            f"ilvl={p['item_level']} quality={p['quality']} links={p['links']} flags={sorted(p['flags'])}",
            f"mods: {len(p['mods'])}"])


def art_key(url: str) -> str:
    """The art file an item icon URL draws ('2DItems/Amulets/Onyx'), so skins and sizes of one picture compare."""
    import base64
    try:
        seg = (url or "").split("/gen/image/", 1)[1].split("/", 1)[0]
        data = json.loads(base64.urlsafe_b64decode(seg + "=" * (-len(seg) % 4)))
        return str(next(d["f"] for d in data if isinstance(d, dict) and "f" in d))
    except Exception:
        return url or ""


def is_reminder(text: str) -> bool:
    """'(Maximum Resistances cannot be raised above 90%)': the game's reminder text, not a modifier."""
    t = (text or "").strip()
    return t.startswith("(") and t.endswith(")")


def _looks_like_mod(text: str) -> bool:
    return bool(text) and any(c.isdigit() for c in text) and len(text.split()) >= 3
