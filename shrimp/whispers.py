"""Trade companion: read the game's chat log (logs/Client.txt) for trade whispers and keep the open trades.

The game appends every chat line to Client.txt, e.g.
  2026/12/05 13:22:11 123456789 cff94598 [INFO Client 12345] @From <GUILD> Name: Hi, I would like to buy your
      Headhunter Leather Belt listed for 20 divine in Covens (stash tab "Sale"; position: left 5, top 3)
  ... [INFO Client 12345] : Name has joined the area.
The trade site writes those whispers itself, so their shape is fixed (English client). Nothing here sends anything:
the pop-up's buttons and the chat macros type commands with clipboard.chat_command - one command per click / key
press, and only when the user clicks or presses (reacting to the log by itself would break GGG's macro rules).
"""
from __future__ import annotations

import os
import re
import threading
import time

from .config import log

LINE = re.compile(r"^(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \d+ \S+ \[[A-Z]+ Client \d+\] (.*)$")
WHISPER = re.compile(r"^@(From|To) (?:<[^>]*> )?([^:]+): (.*)$")
JOINED = re.compile(r"^: (\S+) has (joined|left) the area\.$")
TRADE_STATE = re.compile(r"^: Trade (accepted|cancelled)\.$")

# "Hi, I would like to buy your <item> listed for <n> <currency> in <league> (stash tab "<tab>"; position: left <x>, top <y>)"
ITEM_BUY = re.compile(
    r"^Hi, I would like to buy your (?P<item>.+?)(?: listed for (?P<amount>[\d.,]+) (?P<currency>.+?))? in (?P<league>.+?)"
    r"(?: \(stash tab \"(?P<tab>.*?)\"; position: left (?P<left>\d+), top (?P<top>\d+)\)(?P<rest>.*)|\.?$)")
# "Hi, I'd like to buy your <n> <item> for my <m> <currency> in <league>."
BULK_BUY = re.compile(
    r"^Hi, I'd like to buy your (?P<count>[\d.,]+) (?P<item>.+?) for my (?P<amount>[\d.,]+) (?P<currency>.+?) "
    r"in (?P<league>[^.]+)\.(?P<rest>.*)$")


def _num(s):
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def parse_trade(text):
    """Trade-site whisper text -> {"item", "amount", "currency", "league", "tab", "left", "top", "count", "note"} or None."""
    text = (text or "").strip()
    m = ITEM_BUY.match(text)
    if m:
        d = m.groupdict()
        return {"item": d["item"], "amount": _num(d["amount"]), "currency": (d["currency"] or "").strip(),
                "league": d["league"].strip(), "tab": d["tab"], "left": int(d["left"]) if d["left"] else None,
                "top": int(d["top"]) if d["top"] else None, "count": None, "note": (d["rest"] or "").strip()}
    m = BULK_BUY.match(text)
    if m:
        d = m.groupdict()
        return {"item": d["item"], "amount": _num(d["amount"]), "currency": d["currency"].strip(),
                "league": d["league"].strip(), "tab": None, "left": None, "top": None, "count": _num(d["count"]),
                "note": (d["rest"] or "").strip()}
    return None


def parse_line(line):
    """One Client.txt line -> event dict or None.
    {"kind": "from"|"to", "name", "text", "trade"} / {"kind": "joined"|"left", "name"} / {"kind": "accepted"|"cancelled"}"""
    m = LINE.match((line or "").rstrip("\r\n"))
    if not m:
        return None
    stamp, msg = m.groups()
    w = WHISPER.match(msg)
    if w:
        way, name, text = w.groups()
        return {"kind": way.lower(), "name": name.strip(), "text": text, "trade": parse_trade(text), "stamp": stamp}
    j = JOINED.match(msg)
    if j:
        return {"kind": j.group(2), "name": j.group(1), "stamp": stamp}
    t = TRADE_STATE.match(msg)
    if t:
        return {"kind": t.group(1), "stamp": stamp}
    return None


# -- finding Client.txt --------------------------------------------------------------------------------------------
CANDIDATES = (r"C:\Program Files (x86)\Grinding Gear Games\Path of Exile\logs\Client.txt",
              r"C:\Program Files\Grinding Gear Games\Path of Exile\logs\Client.txt",
              r"C:\Program Files (x86)\Steam\steamapps\common\Path of Exile\logs\Client.txt",
              r"C:\Program Files\Steam\steamapps\common\Path of Exile\logs\Client.txt")


def find_log(override="", game_exe=None, candidates=CANDIDATES, exists=os.path.isfile):
    """The chat log to read: the user's path, else next to the running game, else the usual install folders."""
    if override:
        return override if exists(override) else None
    if game_exe:
        p = os.path.join(os.path.dirname(game_exe), "logs", "Client.txt")
        if exists(p):
            return p
    for p in candidates:
        if exists(p):
            return p
    return None


class LogTail:
    """Follows a growing text file from its current end; survives truncation (the game can trim Client.txt)."""

    def __init__(self, path, on_line, interval=0.4):
        self.path, self.on_line, self.interval = path, on_line, interval
        self.pos = None
        self._stop = threading.Event()
        self._buf = b""

    def poll(self):
        """Read what was appended since the last call; returns the number of complete lines handed on."""
        try:
            size = os.path.getsize(self.path)
        except OSError:
            return 0
        if self.pos is None or size < self.pos:          # first look: start at the end; shrunk: start again
            self.pos = size if self.pos is None else 0
            self._buf = b""
            if size == self.pos:
                return 0
        if size == self.pos:
            return 0
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = f.read(min(size - self.pos, 1 << 20))
        self.pos += len(data)
        self._buf += data
        *lines, self._buf = self._buf.split(b"\n")
        for raw in lines:
            try:
                self.on_line(raw.decode("utf-8", "replace").rstrip(chr(13)))
            except Exception:
                log.exception("chat log line handler failed")
        return len(lines)

    def run(self):
        while not self._stop.is_set():
            self.poll()
            self._stop.wait(self.interval)

    def start(self):
        threading.Thread(target=self.run, daemon=True, name="chat-log").start()
        return self

    def stop(self):
        self._stop.set()


# -- open trades ---------------------------------------------------------------------------------------------------
class Companion:
    """Open trades from the chat log. on_change() is called (from the reader thread) after every change."""
    MAX = 8
    EXPIRE = 15 * 60

    def __init__(self, on_change=None, clock=time.time):
        self.trades = []                 # newest first: {"id", "way": "in"|"out", "name", "text", "trade", "time", "here"}
        self.last_whisper = None         # the name of whoever whispered you last (for the {last} macro)
        self.on_change = on_change or (lambda: None)
        self.clock = clock
        self._n = 0
        self.lock = threading.Lock()

    def feed(self, line):
        ev = parse_line(line)
        if ev:
            self.handle(ev)
        return ev

    def handle(self, ev):
        changed = False
        with self.lock:
            now = self.clock()
            kind = ev["kind"]
            if kind == "from":
                self.last_whisper = ev["name"]
            if kind in ("from", "to") and ev.get("trade"):
                way = "in" if kind == "from" else "out"
                same = [t for t in self.trades if t["way"] == way and t["name"] == ev["name"]
                        and t["trade"]["item"] == ev["trade"]["item"]]
                for t in same:                       # a repeated whisper refreshes the card instead of adding one
                    self.trades.remove(t)
                self._n += 1
                self.trades.insert(0, {"id": self._n, "way": way, "name": ev["name"], "text": ev["text"],
                                       "trade": ev["trade"], "time": now, "here": False,
                                       "repeats": same[0].get("repeats", 1) + 1 if same else 1})
                del self.trades[self.MAX:]
                changed = True
            elif kind in ("joined", "left"):
                for t in self.trades:
                    if t["name"] == ev["name"] and t["here"] != (kind == "joined"):
                        t["here"] = kind == "joined"
                        changed = True
            before = len(self.trades)
            self.trades = [t for t in self.trades if now - t["time"] < self.EXPIRE]
            changed = changed or len(self.trades) != before
        if changed:
            self.on_change()

    def dismiss(self, tid):
        with self.lock:
            before = len(self.trades)
            self.trades = [t for t in self.trades if t["id"] != tid]
            changed = len(self.trades) != before
        if changed:
            self.on_change()

    def snapshot(self):
        with self.lock:
            return [dict(t) for t in self.trades]


def expand(template, companion=None, name=None):
    """Fill a macro / reply: {last} = last whisperer, {name} = the trade's player. None when a needed name is missing
    (better to send nothing than '/invite ')."""
    out = template or ""
    if "{name}" in out:
        if not name:
            return None
        out = out.replace("{name}", name)
    if "{last}" in out:
        last = companion.last_whisper if companion else None
        if not last:
            return None
        out = out.replace("{last}", last)
    return out.strip() or None


def commands(text):
    """The command(s) one key press or button click sends: always at most ONE. GGG's third-party policy allows a macro
    invocation to perform only one action that interacts with the game, so there is no way to chain commands."""
    text = (text or "").strip()
    return [text] if text else []
