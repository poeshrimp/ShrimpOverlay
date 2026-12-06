"""Speed of the price check and of start-up, measured on the real catalogues and real listed items.

    python tools/bench.py            offline: start-up loading + parse / resolve / filters for every fixture item
    python tools/bench.py live [n]   also n live checks (default 8, paced by the overlay's own rate limiter):
                                     search and fetch round trips, valuation, total

Nothing is written; the live part spends ~2 trade requests per item.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)


def ms(s):
    return f"{s * 1000:7.1f} ms"


def spread(name, xs):
    xs = sorted(xs)
    if not xs:
        return
    p = lambda q: xs[min(len(xs) - 1, int(q * len(xs)))]
    print(f"  {name:<22} median {ms(statistics.median(xs))}   p90 {ms(p(0.9))}   max {ms(xs[-1])}   (n={len(xs)})")


def timed(label, fn, *a, **kw):
    t = time.perf_counter()
    out = fn(*a, **kw)
    print(f"  {label:<40} {ms(time.perf_counter() - t)}")
    return out


def startup():
    print("== start-up (cached catalogues)")
    t = time.perf_counter()
    from shrimp import engine, gamedata, items, trade     # noqa: F401
    from shrimp.config import TMP
    from shrimp.statmatch import StatIndex
    print(f"  {'imports (shrimp core)':<40} {ms(time.perf_counter() - t)}")
    db = timed("items_db.json read", items.load_item_db)
    timed("ItemIndex build", items.ItemIndex, db)
    stats = timed("stats_db.json read", trade.load_stat_db)
    idx = timed("StatIndex build", StatIndex, stats)
    timed("pseudo lookup", trade.pseudo_lookup, stats)
    game = timed("game data (compact) read", gamedata.load_game_data)
    timed("aliases into the matcher", idx.set_aliases, game.get("aliases"))
    for name in ("static_db.json",):
        p = os.path.join(TMP, name)
        if os.path.exists(p):
            timed(f"{name} read", lambda: json.load(open(p, encoding="utf-8")))


def offline():
    import item_sweep
    from shrimp import itemtext
    eng = item_sweep.load_engine()
    recs = item_sweep.all_items()
    print(f"== one check, offline parts ({len(recs)} real items)")
    tp, tr, tb, tq, by_kind = [], [], [], [], {}
    from shrimp import trade
    for rec in recs:
        text = item_sweep.game_text(rec)
        t0 = time.perf_counter()
        p = itemtext.parse(text)
        t1 = time.perf_counter()
        entry, how = eng.item_idx.resolve(p) if p["ok"] else (None, None)
        t2 = time.perf_counter()
        if not entry:
            continue
        st = eng.build_state(p, entry, how)
        t3 = time.perf_counter()
        rows = eng._active_rows(st)
        trade.build_query(st["item"], rows, st["chips"], "L", {"status": "any"}, None, st.get("corrupted"))
        t4 = time.perf_counter()
        tp.append(t1 - t0), tr.append(t2 - t1), tb.append(t3 - t2), tq.append(t4 - t3)
        by_kind.setdefault(rec.get("cat", "?").split(".")[0], []).append(t3 - t0)
    spread("parse", tp)
    spread("resolve", tr)
    spread("filters (build_state)", tb)
    spread("query", tq)
    print("  slowest kinds (parse + resolve + filters):")
    for k, xs in sorted(by_kind.items(), key=lambda kv: -statistics.median(kv[1]))[:6]:
        print(f"    {k:<18} median {ms(statistics.median(xs))}   max {ms(max(xs))}")
    return eng, recs


def live(eng, recs, n):
    from shrimp import itemtext, ninja, trade
    from shrimp.config import load_config
    league = load_config().get("league") or "Standard"
    eng.ninja.resolve_league(league)
    eng.league = league
    print(f"== live checks ({n}, league {league})")
    picks, seen = [], set()
    for rec in recs:                                       # one item per kind, rares and uniques first
        k = rec.get("cat", "?").split(".")[0] + str(rec.get("rarity_q"))
        if k not in seen:
            seen.add(k)
            picks.append(rec)
    picks = picks[:n]
    real = trade.request
    times = {"search": [], "fetch": [], "exchange": [], "wait": []}

    def timed_req(method, url, **kw):
        ep = trade._endpoint(url)
        w = trade.LIMITER.delay(ep)
        t = time.perf_counter()
        r = real(method, url, **kw)
        times.setdefault(ep, []).append(time.perf_counter() - t - max(0, w))
        times["wait"].append(max(0, w))
        return r
    tot = []
    trade.request = timed_req
    try:
        for rec in picks:
            p = itemtext.parse(item_sweep_text(rec))
            entry, how = eng.item_idx.resolve(p)
            if not entry:
                continue
            st = eng.build_state(p, entry, how)
            st["league"], st["online"] = league, False
            trade.clear_cache()
            t = time.perf_counter()
            res = eng._search(st)
            dt = time.perf_counter() - t
            tot.append(dt)
            print(f"  {ms(dt)}  {res.get('stage'):<22} {(st.get('display_name') or p.get('base') or '')[:40]}")
    finally:
        trade.request = real
    spread("search round trip", times.get("search", []))
    spread("fetch round trip", times.get("fetch", []))
    spread("exchange round trip", times.get("exchange", []))
    spread("whole search", tot)


def item_sweep_text(rec):
    import item_sweep
    return item_sweep.game_text(rec)


if __name__ == "__main__":
    startup()
    eng, recs = offline()
    if len(sys.argv) > 1 and sys.argv[1] == "live":
        live(eng, recs, int(sys.argv[2]) if len(sys.argv) > 2 else 8)
