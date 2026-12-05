"""Map tracker: div per map and div per hour for each atlas strategy, from the game's own log (no stash access).

Time: the game writes "Generating level 83 area "MapWorldsCitySquare" with seed ..." when it makes a new instance and
"You have entered City Square." on every area change to Client.txt. A new map instance starts a run; time counts
while you are in that map or in side areas entered from it (Mirage, Wildwood, a Delirium / Abyss depth, a trial),
and stops in the hideout or a town. Coming back to the same map instance resumes the same run.

Loot: what you price-check during a run, or within LOOT_GRACE after leaving it (selling from the hideout), is added
to that run (price x stack) when "count price checks" is on - plus anything you add by hand. Items can be removed.
The overlay never reads your stash; GGG's OAuth would be the only allowed way to do that.

Div per hour: loot over map time, and over session time (map time plus the gaps between maps shorter than SESSION_GAP,
i.e. hideout time spent selling / rolling between maps).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

GEN = re.compile(r'Generating level (\d+) area "([^"]+)"(?: with seed (\d+))?')
ENTER = re.compile(r"\] : You have entered (.+?)\.?\s*$")
STAMP = re.compile(r"^(\d{4})/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d)")
TOWNS = {"lioneye's watch", "the forest encampment", "the sarn encampment", "highgate", "overseer's tower",
         "the bridge encampment", "oriath docks", "oriath", "karui shores", "the rogue harbour", "kingsmarch",
         "the menagerie", "aspirants' plaza", "the karui shores"}
LOOT_GRACE = 15 * 60          # price checks this long after leaving a map still count for it
SESSION_GAP = 10 * 60         # longer breaks between maps are not counted as session time
KEEP = 3000                   # runs kept on disk


def area_kind(area_id, level=0):
    """'map' (an atlas / unique map), 'rest' (hideout or town) or 'side' (anything else)."""
    a = area_id or ""
    low = a.lower()
    if "hideout" in low or "_town" in low or low.endswith("town") or low in ("heisthub", "kalguuransettlershub"):
        return "rest"
    if a.startswith("Map") and int(level or 0) >= 68:
        return "map"
    return "side"


def line_time(line, default):
    m = STAMP.match(line)
    if not m:
        return default
    try:
        return time.mktime(tuple(int(x) for x in m.groups()) + (0, 0, -1))
    except (OverflowError, ValueError):
        return default


def map_name(area_id):
    """'MapWorldsCitySquare' -> 'City Square' (used until the "You have entered" line names it)."""
    s = re.sub(r"^Map(?:Worlds|Atlas)?", "", area_id or "")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s).strip() or area_id


class Tracker:
    def __init__(self, path, now=time.time, on_change=None):
        self.path, self.now, self.on_change = path, now, on_change
        self.lock = threading.RLock()
        self.runs, self.strategy, self.log_checks = [], None, True
        self.cur = None             # the run being played (also after leaving it, until the next map)
        self.where = None           # "map" / "side" / "rest" / None
        self.since = None           # when the clock last started (in a counting area)
        self._pending = None        # (kind, area id, level, seed) from the last "Generating" line
        self.load()

    # -- storage ---------------------------------------------------------------------------------------------------
    def load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        self.runs = [r for r in d.get("runs") or [] if isinstance(r, dict) and "start" in r][-KEEP:]
        self.strategy = d.get("strategy")
        self.log_checks = bool(d.get("log_checks", True))
        if self.runs and self.runs[-1].get("open"):
            self.cur = self.runs[-1]

    def save(self):
        with self.lock:
            data = {"runs": self.runs[-KEEP:], "strategy": self.strategy, "log_checks": self.log_checks}
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp, self.path)
        except OSError:
            pass

    def _changed(self):
        self.save()
        if self.on_change:
            self.on_change()

    # -- the log ---------------------------------------------------------------------------------------------------
    def feed(self, line):
        """One Client.txt line (called from the log reader thread)."""
        g = GEN.search(line)
        if g:
            level, aid, seed = int(g.group(1)), g.group(2), g.group(3)
            self._pending = (area_kind(aid, level), aid, level, seed)
            return
        e = ENTER.search(line)
        if e:
            self.entered(e.group(1).strip(), line_time(line, self.now()))

    def entered(self, name, t):
        with self.lock:
            self._stop_clock(t)
            pend, self._pending = self._pending, None
            if pend:                                            # a new instance
                kind, aid, level, seed = pend
                if kind == "map":
                    if self.cur and seed and self.cur.get("seed") == seed:
                        self.cur["open"] = True
                    else:
                        self._close()
                        self.cur = {"id": int(t * 1000), "seed": seed, "area": aid, "name": name or map_name(aid),
                                    "level": level, "strategy": self.strategy, "start": t, "end": t, "secs": 0.0,
                                    "loot": [], "open": True}
                        self.runs.append(self.cur)
                    self.where = "map"
                elif kind == "side" and self.where in ("map", "side"):
                    self.where = "side"
                else:
                    self.where = "rest"
            else:                                               # back into an existing instance
                low = name.lower()
                if self.cur and name == self.cur.get("name") and self.cur.get("open"):
                    self.where = "map"
                elif low.endswith("hideout") or low in TOWNS:
                    self.where = "rest"
                elif self.where in ("map", "side"):
                    self.where = "side"
                else:
                    self.where = "rest"
            if self.where in ("map", "side") and self.cur:
                self.since = t
        self._changed()

    def _stop_clock(self, t):
        if self.since is not None and self.cur is not None:
            self.cur["secs"] += max(0.0, min(t - self.since, 4 * 3600))
            self.cur["end"] = max(self.cur["end"], t)
        self.since = None

    def _close(self):
        if self.cur is not None:
            self.cur.pop("open", None)
        self.cur = None

    def finish(self):
        """'Done with this map' by hand: the next price checks no longer count for it."""
        with self.lock:
            self._stop_clock(self.now())
            self._close()
            self.where = None
        self._changed()

    # -- loot ------------------------------------------------------------------------------------------------------
    def target(self, t=None):
        """The run a price check now would count for, or None."""
        t = self.now() if t is None else t
        r = self.cur
        if r is None:
            return None
        if self.where in ("map", "side") or t - r["end"] <= LOOT_GRACE:
            return r
        return None

    def loot(self, name, chaos, t=None, manual=False):
        """Add an item's value to the current run. -> True when it was counted."""
        if not chaos or chaos <= 0 or (not manual and not self.log_checks):
            return False
        with self.lock:
            r = self.target(t)
            if r is None:
                return False
            r["loot"].append({"name": name, "chaos": round(float(chaos), 2), "t": self.now() if t is None else t,
                              **({"manual": True} if manual else {})})
        self._changed()
        return True

    def remove_loot(self, run_id, index):
        with self.lock:
            for r in self.runs:
                if r["id"] == run_id and 0 <= index < len(r["loot"]):
                    del r["loot"][index]
                    break
            else:
                return
        self._changed()

    def remove_run(self, run_id):
        with self.lock:
            self.runs = [r for r in self.runs if r["id"] != run_id]
            if self.cur is not None and self.cur["id"] == run_id:
                self.cur, self.since, self.where = None, None, None
        self._changed()

    def set_strategy(self, sid):
        """The strategy new runs count for (the open run too, if it has none yet)."""
        with self.lock:
            self.strategy = sid
            if self.cur is not None and self.cur.get("open") and not self.cur.get("strategy"):
                self.cur["strategy"] = sid
        self._changed()

    def set_log_checks(self, on):
        self.log_checks = bool(on)
        self._changed()

    # -- numbers ---------------------------------------------------------------------------------------------------
    def live_secs(self, run=None):
        """Map time of a run including the part still running."""
        r = run or self.cur
        if r is None:
            return 0.0
        extra = (self.now() - self.since) if (r is self.cur and self.since is not None) else 0.0
        return r["secs"] + max(0.0, extra)

    def runs_for(self, sid=None):
        return [r for r in self.runs if sid is None or r.get("strategy") == sid]

    def stats(self, sid=None, cost=0.0, since=None):
        """-> {"maps", "secs" (map time), "session" (map time + short gaps), "chaos", "net", "per_map", "per_hour",
        "per_hour_session"}; chaos figures, the caller converts to divines."""
        runs = sorted((r for r in self.runs_for(sid) if since is None or r["start"] >= since), key=lambda r: r["start"])
        secs = sum(self.live_secs(r) for r in runs)
        session, prev_end = secs, None
        for r in runs:
            if prev_end is not None and 0 < r["start"] - prev_end <= SESSION_GAP:
                session += r["start"] - prev_end
            prev_end = max(prev_end or 0, r["end"])
        chaos = sum(x["chaos"] for r in runs for x in r["loot"])
        net = chaos - cost * len(runs)
        n = len(runs)
        return {"maps": n, "secs": secs, "session": session, "chaos": chaos, "net": net,
                "per_map": net / n if n else 0.0, "per_hour": net / secs * 3600 if secs > 60 else 0.0,
                "per_hour_session": net / session * 3600 if session > 60 else 0.0}

    def by_strategy(self, costs=None):
        """{strategy id: stats} for every strategy with runs (None = runs without a strategy)."""
        costs = costs or {}
        return {sid: self.stats(sid, costs.get(sid) or 0.0) for sid in {r.get("strategy") for r in self.runs}}


def fmt_secs(s):
    s = int(s)
    return f"{s // 3600}h {s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m {s % 60:02d}s"
