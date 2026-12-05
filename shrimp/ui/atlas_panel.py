"""The atlas tree beside the overlay (Atlas tab > a strategy > "Atlas tree"): GGG's atlas passive tree with the strategy's
nodes allocated. Wheel zooms at the cursor, drag pans, a click allocates a node (with the path to it) or takes it away
(with whatever no longer connects). Hovering shows the node's text. Picks are kept per strategy in the config."""
from __future__ import annotations

import tkinter as tk

from .. import atlas_guide as G
from .. import atlastree as AT
from . import theme as T
from .fx import Button
from .sidepanel import SidePanel


def _lbl(parent, text="", fg=T.TEXT, size=9, bold=False, **kw):
    return tk.Label(parent, text=text, fg=fg, bg=parent.cget("bg"), font=(T.FONT, size, "bold" if bold else "normal"),
                    **kw)


class TreeCanvas(tk.Canvas):
    """Draws the tree; the app's wheel routing calls on_wheel."""

    def __init__(self, master, panel, **kw):
        super().__init__(master, highlightthickness=0, bd=0, **kw)
        self.panel = panel

    def on_wheel(self, delta):
        self.panel.zoom_at(1.25 if delta > 0 else 0.8)


class AtlasPanel(SidePanel):
    W = 560
    PREFER = "right"
    R = {"k": 9, "n": 6, "s": 3}                          # node radius in tree units x zoom (minimums below)
    HELP = "Wheel zooms, drag moves, click a node to take it (with its path) or drop it."

    def _build(self):
        self.tree = AT.load()
        self.strategy = None
        self.alloc, self.wanted, self.related = set(), set(), set()
        self.scale = 0.04
        self.ox = self.oy = 0.0
        self._drag = None
        self.on_change = None                             # (strategy id, allocated ids) -> None: the tab keeps them
        top = tk.Frame(self.body, bg=T.GLASS)
        top.pack(fill="x", padx=10, pady=(8, 2))
        self.title = _lbl(top, "Atlas tree", T.GOLD, 11, True)
        self.title.pack(side="left")
        x = _lbl(top, "✕", T.MUTED, 11, True, cursor="hand2")
        x.pack(side="right")
        x.bind("<Button-1>", lambda e: self.collapse_quietly())
        Button(top, "Fit", self.fit_button, kind="glass", height=22, size=8, width=40).pack(side="right", padx=4)
        Button(top, "Guide picks", self.reset, kind="glass", height=22, size=8).pack(side="right")
        self.points = _lbl(self.body, "", T.MUTED, 8, anchor="w")
        self.points.pack(fill="x", padx=10)
        self.canvas = TreeCanvas(self.body, self, bg=T.GLASS2)
        self.canvas.pack(fill="both", expand=True, padx=6, pady=4)
        self.info = _lbl(self.body, self.HELP, T.DIM, 8, anchor="nw", justify="left", wraplength=self.W - 30, height=5)
        self.info.pack(fill="x", padx=10, pady=(0, 8))
        c = self.canvas
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._move)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Motion>", self._hover)
        c.bind("<Configure>", self._resized)
        self._auto = True                                 # fit to the view until the user zooms or pans

    # -- model -------------------------------------------------------------------------------------------------
    def show_strategy(self, strategy, mechanic, alloc=None):
        """strategy / mechanic: atlas_guide entries; alloc: the user's saved picks (None = the guide's)."""
        self.strategy, self.mechanic = strategy, mechanic
        self.wanted = set(AT.by_name(self.tree, strategy.get("nodes") or ()))
        self.related = set(AT.matching(self.tree, mechanic["pattern"])) if mechanic.get("pattern") else set()
        self.alloc = set(alloc) if alloc else G.tree_for(dict(strategy, mechanic=mechanic["id"]), self.tree)
        self.title.configure(text=f"{mechanic['name']} - {strategy['name']}")
        self._show_choices()
        self._auto = True
        self.fit()
        try:
            self.canvas.after(60, self._refit)            # the panel slides open: fit again at its real size
            self.canvas.after(400, self._refit)
        except (tk.TclError, AttributeError):
            pass

    def _refit(self):
        if self._auto:
            self.fit()

    def _resized(self, _e=None):
        if self._auto:
            self.fit()
        else:
            self.redraw()

    def _show_choices(self):
        ch = G.choices_for(dict(self.strategy, mechanic=self.mechanic["id"]), self.alloc, self.tree)             if self.strategy else {}
        taken = {self.tree["nodes"][i]["n"] for i in self.alloc if i in self.tree["nodes"]}
        picks = [f"{k}: {v}" for k, v in ch.items() if k in taken]
        self.info.configure(text=("Options to pick: " + ";  ".join(picks) + "\n" if picks else "") + self.HELP,
                            fg=T.DIM)

    def reset(self):
        if self.strategy:
            self.alloc = G.tree_for(dict(self.strategy, mechanic=self.mechanic["id"]), self.tree)
            self._changed()

    def toggle(self, nid):
        nodes = self.tree["nodes"]
        if nid not in nodes or nid in self.tree["start"]:
            return
        if nid in self.alloc:
            self.alloc = AT.connected(self.tree, self.alloc - {nid})
        else:
            self.alloc = AT.allocate(self.tree, [nid], base=self.alloc)
        self._changed()

    def _changed(self):
        self.redraw()
        self._show_choices()
        if self.on_change and self.strategy:
            self.on_change(self.strategy["id"], sorted(self.alloc))

    # -- view --------------------------------------------------------------------------------------------------
    def fit_button(self):
        self._auto = True
        self.fit()

    def fit(self):
        """Zoom to the allocated and highlighted nodes (the whole tree when nothing is picked)."""
        nodes = self.tree["nodes"]
        ids = [i for i in (self.alloc | self.wanted | self.related) if i in nodes] or list(nodes)
        xs, ys = [nodes[i]["x"] for i in ids], [nodes[i]["y"] for i in ids]
        w = max(50, self.canvas.winfo_width() or self.W)
        h = max(50, self.canvas.winfo_height() or 600)
        span = max(max(xs) - min(xs), 1) / (w - 60), max(max(ys) - min(ys), 1) / (h - 60)
        self.scale = min(0.2, 1 / max(span))
        self.ox = (min(xs) + max(xs)) / 2 - w / 2 / self.scale
        self.oy = (min(ys) + max(ys)) / 2 - h / 2 / self.scale
        self.redraw()

    def zoom_at(self, f, px=None, py=None):
        self._auto = False
        c = self.canvas
        if px is None:
            px = c.winfo_pointerx() - c.winfo_rootx()
            py = c.winfo_pointery() - c.winfo_rooty()
        new = max(0.01, min(0.6, self.scale * f))
        wx, wy = self.ox + px / self.scale, self.oy + py / self.scale
        self.scale = new
        self.ox, self.oy = wx - px / new, wy - py / new
        self.redraw()

    def to_screen(self, x, y):
        return (x - self.ox) * self.scale, (y - self.oy) * self.scale

    def redraw(self):
        c = self.canvas
        c.delete("all")
        nodes, s = self.tree["nodes"], self.scale
        dim, on, hint = T.blend(T.MUTED, T.GLASS2, 0.55), T.GOLD, T.blend(T.CYAN, T.GLASS2, 0.35)
        for nid, n in nodes.items():
            x1, y1 = self.to_screen(n["x"], n["y"])
            for j in n["l"]:
                if j > nid:
                    m = nodes[j]
                    both = nid in self.alloc and j in self.alloc
                    x2, y2 = self.to_screen(m["x"], m["y"])
                    c.create_line(x1, y1, x2, y2, fill=on if both else dim, width=3 if both else 1)
        if s >= 0.05:
            for lb in self.tree.get("labels") or ():
                x, y = self.to_screen(lb["x"], lb["y"])
                c.create_text(x, y, text=lb["n"], fill=T.DIM, font=(T.FONT, 7))
        for nid, n in nodes.items():
            x, y = self.to_screen(n["x"], n["y"])
            r = max({"k": 5, "n": 3.5, "s": 2}[n["k"]], self.R[n["k"]] * s * 10)
            taken = nid in self.alloc
            fill = on if taken else (T.GLASS3 if n["k"] != "s" else dim)
            outline = on if (nid in self.wanted or taken) else hint if nid in self.related else dim
            width = 2 if nid in self.wanted or nid in self.related else 1
            c.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline=outline, width=width, tags=("node", f"n{nid}"))
            if n["k"] != "s" and (nid in self.wanted or nid in self.related) and s >= 0.06:
                c.create_text(x, y - r - 7, text=n["n"], fill=on if taken else T.TEXT, font=(T.FONT, 7))
        pts = AT.points(self.tree, self.alloc)
        cap = self.tree.get("points") or 0
        self.points.configure(text=f"{pts} / {cap} points  ·  gold ring = the guide's nodes, blue ring = other "
                                   f"{self.mechanic['name'] if self.strategy else ''} nodes",
                              fg=T.CORAL if cap and pts > cap else T.MUTED)

    # -- mouse -------------------------------------------------------------------------------------------------
    def _node_at(self, x, y):
        for item in self.canvas.find_overlapping(x - 3, y - 3, x + 3, y + 3)[::-1]:
            for t in self.canvas.gettags(item):
                if t.startswith("n") and t[1:] in self.tree["nodes"]:
                    return t[1:]
        return None

    def _press(self, e):
        self._drag = (e.x, e.y, self.ox, self.oy, False)

    def _move(self, e):
        if not self._drag:
            return
        x0, y0, ox, oy, moved = self._drag
        if moved or abs(e.x - x0) + abs(e.y - y0) > 4:
            self._drag = (x0, y0, ox, oy, True)
            self._auto = False
            self.ox, self.oy = ox - (e.x - x0) / self.scale, oy - (e.y - y0) / self.scale
            self.redraw()

    def _release(self, e):
        d, self._drag = self._drag, None
        if d and not d[4]:
            nid = self._node_at(e.x, e.y)
            if nid:
                self.toggle(nid)

    def _hover(self, e):
        nid = self._node_at(e.x, e.y)
        if not nid:
            return
        n = self.tree["nodes"][nid]
        kind = {"k": "Keystone", "n": "Notable", "s": "Small"}[n["k"]]
        self.info.configure(text=f"{n['n'] or kind}  ({kind}{', taken' if nid in self.alloc else ''})\n"
                                 + "\n".join(n["s"][:4]), fg=T.TEXT)
