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
    """Node ids for names (notables / keystones are unique by name; unknown names are skipped), in the order given."""
    want = [n.strip().lower() for n in names]
    found = {}
    for i, n in tree["nodes"].items():
        if n["k"] != "s":
            found.setdefault(n["n"].strip().lower(), i)
    return [found[w] for w in want if w in found]


def matching(tree, pattern, kinds=("n", "k")):
    """Notables / keystones whose name or stats match a regex (e.g. r"\bBreach")."""
    rx = re.compile(pattern, re.I)
    out = []
    for i, n in tree["nodes"].items():
        if n["k"] in kinds and (rx.search(n["n"]) or any(rx.search(s) for s in n["s"])):
            out.append(i)
    return out


def _reach(tree, sources, blocked=frozenset()):
    """BFS from the allocated set: {node: previous node} (sources map to None); blocked nodes are never entered."""
    nodes = tree["nodes"]
    prev = {s: None for s in sources}
    q = deque(sources)
    while q:
        c = q.popleft()
        for nb in nodes[c]["l"]:
            if nb not in prev and nb not in blocked:
                prev[nb] = c
                q.append(nb)
    return prev


def _walk(prev, target):
    path = []
    c = target
    while prev[c] is not None:
        path.append(c)
        c = prev[c]
    return path[::-1]


def _path(tree, sources, target, blocked=frozenset()):
    """Shortest node path from any source to target (BFS over links), excluding the source node itself."""
    prev = _reach(tree, sources, blocked)
    return _walk(prev, target) if target in prev else None


def allocate(tree, wanted, base=(), blocked=frozenset()):
    """-> set of allocated node ids reaching every wanted node from the start (plus `base`, already allocated and
    connected). Wanted ids not in the tree (or only reachable through `blocked`) are ignored."""
    nodes = tree["nodes"]
    alloc = set(tree["start"]) | {b for b in base if b in nodes}
    todo = [w for w in dict.fromkeys(wanted) if w in nodes and w not in alloc]
    while todo:
        prev = _reach(tree, list(alloc), blocked)
        best = min((w for w in todo if w in prev), key=lambda w: (len(_walk(prev, w)), w), default=None)
        if best is None:
            break
        alloc.update(_walk(prev, best))
        todo = [w for w in todo if w not in alloc]
    return alloc


# small passives worth a spare point in any strategy (map drops, pack size, more monsters, modifier effect)
SMALL_FILL = r"Maps found in your Maps|^\d+% increased Pack Size|number of (?:Rare|Magic) Monsters|effect of Explicit Modifiers|1 tier higher"
SMALL_LAST = r"Threads found|Rarity of Items|Surpassing Chance|increased chance"


def plan(tree, core, fill=(), avoid=(), budget=None, max_step=8, small=None):
    """A complete tree for a strategy: the core notables (always, even past the budget), then each `fill` group in
    order - a group is a list of notable names or a regex over notable text - taking the cheapest reachable notable of
    the group while it fits the budget and costs at most `max_step` points; last, single small passives next to the
    tree - first those matching `small` (the strategy's own mechanic), then map drops / pack size / monsters. `avoid` names are never taken nor walked through.
    -> set of allocated ids (start included)."""
    budget = tree.get("points", 150) if budget is None else budget
    nodes = tree["nodes"]
    blocked = set(by_name(tree, avoid))
    alloc = allocate(tree, by_name(tree, core), blocked=blocked)
    used = lambda: points(tree, alloc)                                           # noqa: E731
    for group in fill:
        if isinstance(group, str):
            cand = [i for i in matching(tree, group, kinds=("n",)) if i not in blocked]
        else:
            cand = [i for i in by_name(tree, group) if i not in blocked and nodes[i]["k"] == "n"]
        while True:
            left = budget - used()
            todo = [c for c in cand if c not in alloc]
            if left <= 0 or not todo:
                break
            prev = _reach(tree, list(alloc), blocked)
            costs = [(len(_walk(prev, c)), c) for c in todo if c in prev]
            costs = [x for x in costs if x[0] <= min(left, max_step)]
            if not costs:
                break
            alloc.update(_walk(prev, min(costs)[1]))
    for pat in ([small] if small else []) + [SMALL_FILL, SMALL_LAST]:
        rx = re.compile(pat, re.I)
        while used() < budget:
            edge = sorted(nb for a in alloc for nb in nodes[a]["l"]
                          if nb not in alloc and nb not in blocked and nodes[nb]["k"] == "s"
                          and any(rx.search(t) for t in nodes[nb]["s"]))
            if not edge:
                break
            alloc.add(edge[0])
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
