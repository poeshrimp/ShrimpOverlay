"""The atlas passive tree (assets/data/atlas_tree.json, built from GGG's atlastree-export by tools/build_atlas_tree.py):
nodes, positions, links, and the points a set of wanted nodes costs.

`allocate(tree, wanted)` connects the wanted nodes to the start with the fewest extra nodes (greedy: repeatedly add the
cheapest path from what is allocated to the nearest wanted node - not always the true minimum, but close, and it
never leaves a wanted node unconnected). Points = allocated nodes, the free start node excluded.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import deque

_TREE = None


def data_path():
    base = getattr(sys, "_MEIPASS", None) or os.path.join(os.path.dirname(__file__), "..")
    return os.path.join(base, "assets", "data", "atlas_tree.json")


def load(path=None):
    """-> {"nodes": {id: {"n", "s", "k", "x", "y", "l"}}, "start": [...], "points", "bounds", "labels"} (cached)."""
    global _TREE
    if _TREE is None or path:
        try:
            with open(path or data_path(), encoding="utf-8") as f:
                t = json.load(f)
        except (OSError, ValueError):
            t = {"nodes": {}, "start": [], "points": 0, "bounds": [0, 0, 1, 1], "labels": []}
        if path:
            return t
        _TREE = t
    return _TREE


def by_name(tree, names):
    """Node ids for names (notables / keystones are unique by name; unknown names are skipped)."""
    want = {n.lower() for n in names}
    return [i for i, n in tree["nodes"].items() if n["n"].lower() in want and n["k"] != "s"]


def matching(tree, pattern, kinds=("n", "k")):
    """Notables / keystones whose name or stats match a regex (e.g. r"\\bBreach")."""
    rx = re.compile(pattern, re.I)
    out = []
    for i, n in tree["nodes"].items():
        if n["k"] in kinds and (rx.search(n["n"]) or any(rx.search(s) for s in n["s"])):
            out.append(i)
    return out


def _path(tree, sources, target):
    """Shortest node path from any source to target (BFS over links), excluding the source node itself."""
    nodes = tree["nodes"]
    prev = {s: None for s in sources}
    q = deque(sources)
    while q:
        c = q.popleft()
        if c == target:
            break
        for nb in nodes[c]["l"]:
            if nb not in prev:
                prev[nb] = c
                q.append(nb)
    if target not in prev:
        return None
    path = []
    c = target
    while prev[c] is not None:
        path.append(c)
        c = prev[c]
    return path[::-1]


def allocate(tree, wanted, base=()):
    """-> set of allocated node ids reaching every wanted node from the start (plus `base`, already allocated and
    connected). Wanted ids not in the tree are ignored."""
    nodes = tree["nodes"]
    alloc = set(tree["start"]) | {b for b in base if b in nodes}
    todo = [w for w in dict.fromkeys(wanted) if w in nodes and w not in alloc]
    while todo:
        best = None
        for w in todo:
            p = _path(tree, list(alloc), w)
            if p is not None and (best is None or len(p) < len(best[1])):
                best = (w, p)
        if best is None:
            break
        alloc.update(best[1])
        todo = [w for w in todo if w not in alloc]
    return alloc


def points(tree, alloc):
    return len(set(alloc) - set(tree["start"]))


def connected(tree, alloc):
    """The part of `alloc` still linked to the start (used after a node is taken away by hand)."""
    nodes = tree["nodes"]
    alloc = set(alloc)
    seen = {s for s in tree["start"] if s in alloc} or set(tree["start"])
    q = deque(seen)
    while q:
        c = q.popleft()
        for nb in nodes[c]["l"]:
            if nb in alloc and nb not in seen:
                seen.add(nb)
                q.append(nb)
    return seen | set(tree["start"])
