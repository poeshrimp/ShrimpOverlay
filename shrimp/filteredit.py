"""Retier / hide items in your loot filter from the overlay (the idea Scalpel made popular; our own design).

How it works
  * Your filter is never edited in its online form. An online (FilterBlade) filter - the copy the game keeps in
    OnlineFilters - is copied once to a local file "<name> (Shrimp).filter" in the game's filter folder, with its
    "#name:" header renamed so the game lists it as a separate filter. A local filter of your own is edited in place
    (a one-time backup is kept next to it).
  * Every change is one small record per item ("The Doctor -> tier t2", "Rain of Chaos -> hidden"), stored in
    %LOCALAPPDATA%/ShrimpOverlay-POE1/filter_edits.json.
  * The records become a marked section of override blocks at the very top of the filter. A block for "move to t2"
    copies the t2 block's look (colours, sound, minimap icon, beam) and its other conditions; "hide" is a Hide block
    for that base. First match wins in the game, so these decide.
  * When FilterBlade updates your online filter, the local copy is rebuilt from the new version with the same section
    on top - nothing to merge, nothing lost. Reset an item to drop its record.
After a change the game is told to switch to / reload the filter through chat (/itemfilter, /reloaditemfilter).
"""
from __future__ import annotations

import json
import os
import re
import threading

from . import lootfilter as LF
from .config import TMP, log

STORE = os.path.join(TMP, "filter_edits.json")
START = "# ===== Shrimp Overlay edits: start (made in the overlay, rebuilt on every change - edit there) ====="
END = "# ===== Shrimp Overlay edits: end ====="
SUFFIX = " (Shrimp)"
CONDITION_SKIP = {"BaseType"}
TIER_RX = re.compile(r"^t\d|^restex$")         # the numbered tiers a base can be moved between (t1, t2, t5c, t1exalted)
_LOCK = threading.Lock()


# -- store ---------------------------------------------------------------------------------------------------------------
def load_store(path=None):
    try:
        with open(path or STORE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_store(d, path=None):
    path = path or STORE
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, path)


def edit_key(ctx):
    return f"{(ctx.get('class') or '').lower()}|{(ctx.get('base') or '').lower()}|{(ctx.get('rarity') or '').lower()}"


# -- what the item can be moved to --------------------------------------------------------------------------------------
def tier_options(blocks, ctx):
    """-> {"current": block | None, "tier", "type", "hidden", "options": [{"tier", "show", "style"}]}.
    Options are the tiers of the same NeverSink type ($type->...) that list base types - the places a base can go."""
    _, cur = LF.first_match(blocks, ctx)
    out = {"current": cur, "tier": (cur or {}).get("tier", ""), "type": (cur or {}).get("type", ""),
           "hidden": bool(cur and not cur["show"]), "options": []}
    if not cur or not cur.get("type"):
        return out
    seen = set()
    for b in blocks:
        if b.get("type") != cur["type"] or not b.get("tier") or b["tier"] in seen or b["tier"].startswith("shrimp"):
            continue
        if not any(c[0] == "BaseType" for c in b["conds"]):
            continue
        if not TIER_RX.match(b["tier"]) and b["tier"] != cur["tier"]:      # NeverSink's one-off "ex..." blocks
            continue
        others_ok = all(LF.judge(n, op, v, ctx) is not False for n, op, v in b["conds"] if n not in CONDITION_SKIP)
        if not others_ok:                                  # e.g. an item-level band the item is not in
            continue
        seen.add(b["tier"])
        out["options"].append({"tier": b["tier"], "show": b["show"], "style": {**LF.DEFAULT_STYLE, **b["style"]}})
    return out


def _target(blocks, typ, tier):
    for b in blocks:
        if b.get("type") == typ and b.get("tier") == tier and any(c[0] == "BaseType" for c in b["conds"]):
            return b
    return None


def _q(v):
    return '"' + v.replace('"', "") + '"'


def _cond_line(name, op, values):
    return f"\t{name} {op} " + " ".join(_q(v) if not re.fullmatch(r"-?\d+|True|False", v) else v for v in values)


def _style_lines(block):
    """The block's look and sound lines (colours, font size, alert sound, minimap icon, beam)."""
    out = []
    for ln in block["lines"][1:]:
        toks = LF._tokens(ln.split("#", 1)[0])
        if toks and toks[0] in _STYLE_HEADS:
            out.append("\t" + ln)
    return out


_STYLE_HEADS = {"SetTextColor", "SetBackgroundColor", "SetBorderColor", "SetFontSize", "PlayAlertSound",
                "PlayAlertSoundPositional", "CustomAlertSound", "CustomAlertSoundOptional", "MinimapIcon", "PlayEffect",
                "DisableDropSound", "EnableDropSound", "DisableDropSoundIfAlertSound", "EnableDropSoundIfAlertSound"}


def render(edits, blocks):
    """The override section for these edit records, built against the upstream filter's blocks."""
    out = [START]
    for e in edits.values():
        base = e.get("base")
        if not base:
            continue
        ident = [f'\tBaseType == {_q(base)}']
        if e.get("class"):
            ident.insert(0, f"\tClass == {_q(e['class'])}")
        if e.get("rarity") in ("Unique", "unique"):
            ident.append("\tRarity == Unique")
        if e["action"] == "hide":
            out += ["", f"Hide # $type->{e.get('type') or 'shrimp'} $tier->shrimp_hidden", *ident]
            src = _target(blocks, e.get("type"), e.get("from_tier")) if e.get("from_tier") else None
            out += [ln for ln in (_style_lines(src) if src else []) if "Sound" not in ln and "Effect" not in ln
                    and "MinimapIcon" not in ln]
            out.append("\tDisableDropSound")
            continue
        tb = _target(blocks, e.get("type"), e.get("tier"))
        if not tb:
            log.info("filter edit for %s: tier %s/%s no longer exists", base, e.get("type"), e.get("tier"))
            continue
        head = "Show" if e["action"] == "show" or tb["show"] else "Hide"
        extra = [_cond_line(n, op, v) for n, op, v in tb["conds"] if n not in CONDITION_SKIP | {"Class", "Rarity"}]
        out += ["", f"{head} # $type->{tb['type']} $tier->{tb['tier']} (Shrimp)", *ident, *extra, *_style_lines(tb)]
    out += ["", END, ""]
    return "\n".join(out)


def strip_section(text):
    a, b = text.find(START), text.find(END)
    if a == -1 or b == -1 or b < a:
        return text
    tail = text[b + len(END):]
    return text[:a] + tail.lstrip("\r\n")


def insert_section(text, section):
    """Put the section after the filter's leading comment lines (its header), before the first block."""
    text = strip_section(text)
    lines = text.splitlines(keepends=True)
    i = 0
    while i < len(lines) and (not lines[i].strip() or lines[i].lstrip().startswith("#")):
        i += 1
    return "".join(lines[:i]) + section + "\n" + "".join(lines[i:])


def rename_header(text, new_name):
    return re.sub(r"^#name:.*$", lambda m: f"#name:{new_name}", text, count=1, flags=re.M)


# -- files ------------------------------------------------------------------------------------------------------------------
def _is_online(path, folder):
    return os.path.dirname(os.path.abspath(path)).lower() == os.path.abspath(os.path.join(folder, "OnlineFilters")).lower()


def safe_name(name):
    return re.sub(r'[<>:"/\\|?*]+', "", name).strip() or "Filter"


def plan(folder=None, override="", store=None):
    """Where edits go: {"source": upstream path or "", "local": path we write, "name": the name the game knows it by}
    or None when there is no filter of yours (the NeverSink fallback cannot be edited)."""
    folder = folder or LF.game_dir()
    path = LF.find_user_filter(folder, override, redirect=False)
    if not path:
        return None
    store = store if store is not None else load_store()
    for rec in store.get("filters", {}).values():               # the game already uses our local copy
        if os.path.abspath(rec.get("local", "")).lower() == os.path.abspath(path).lower():
            return {"source": rec.get("source", ""), "local": rec["local"], "name": rec["name"]}
    if _is_online(path, folder):
        name = safe_name(LF.filter_name(path)) + SUFFIX
        return {"source": path, "local": os.path.join(folder, name + ".filter"), "name": name}
    base = os.path.basename(path)
    return {"source": "", "local": path, "name": base[:-7] if base.lower().endswith(".filter") else base}


def _read(p):
    with open(p, encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def _write(p, text):
    tmp = p + ".shrimp-tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, p)


def rebuild(pl, rec):
    """Write the local filter: upstream (or the file itself, minus our old section) + the override section."""
    if pl["source"]:
        base = rename_header(_read(pl["source"]), pl["name"])
        rec["source_mtime"] = os.path.getmtime(pl["source"])
    else:
        base = _read(pl["local"])
        backup = pl["local"] + ".shrimp-backup"
        if not os.path.exists(backup):
            _write(backup, base)
    base = strip_section(base)
    _write(pl["local"], insert_section(base, render(rec.get("edits", {}), LF.parse(base))))


def apply_edit(ctx, action, tier=None, info=None, folder=None, override="", store_path=None):
    """action: 'tier' (move to `tier`), 'hide', 'show' (unhide with the current look) or 'reset'.
    info: tier_options() result for the item. -> {"ok", "message", "command"} - command is the chat command that makes
    the game load the result (switch on first use, else reload)."""
    with _LOCK:
        folder = folder or LF.game_dir()
        store = load_store(store_path)
        pl = plan(folder, override, store)
        if not pl:
            return {"ok": False, "message": "No loot filter of yours was found - load your filter in the game once "
                                            "(Options > Game > Item Filter) and try again.", "command": None}
        filters = store.setdefault("filters", {})
        rec = filters.setdefault(pl["local"].lower(), {"local": pl["local"], "source": pl["source"],
                                                      "name": pl["name"], "edits": {}})
        key = edit_key(ctx)
        info = info or {}
        if action == "reset":
            rec["edits"].pop(key, None)
        else:
            rec["edits"][key] = {"class": ctx.get("class"), "base": ctx.get("base"), "rarity": ctx.get("rarity"),
                                 "action": action, "type": info.get("type"), "tier": tier,
                                 "from_tier": info.get("tier")}
        try:
            rebuild(pl, rec)
        except OSError as exc:
            return {"ok": False, "message": f"Could not write the filter: {exc}", "command": None}
        save_store(store, store_path)
        selected = (LF.selected_filter_name(folder) or "").lower()
        switch = selected not in (pl["name"].lower(), (pl["name"] + ".filter").lower())
        what = {"tier": f"moved to {tier}", "hide": "hidden", "show": "shown", "reset": "back to your filter's tier"}
        return {"ok": True, "message": f"{ctx.get('base')} {what[action]} in {pl['name']}",
                "command": f"/itemfilter {pl['name']}" if switch else "/reloaditemfilter", "local": pl["local"]}


def sync(folder=None, store_path=None):
    """Rebuild local copies whose online filter changed (FilterBlade update). -> number rebuilt."""
    n = 0
    with _LOCK:
        store = load_store(store_path)
        for rec in store.get("filters", {}).values():
            src = rec.get("source")
            if not src or not os.path.isfile(src):
                continue
            if os.path.getmtime(src) > rec.get("source_mtime", 0) + 0.5 or not os.path.isfile(rec["local"]):
                try:
                    rebuild({"source": src, "local": rec["local"], "name": rec["name"]}, rec)
                    n += 1
                except OSError as exc:
                    log.info("filter sync failed: %s", exc)
        if n:
            save_store(store, store_path)
    return n


def local_for(path, store_path=None):
    """Our local copy of the online filter at `path`, if there is one (the overlay reads that, so your edits show
    even before the game switched to it)."""
    if not path:
        return None
    for rec in load_store(store_path).get("filters", {}).values():
        if rec.get("source") and os.path.abspath(rec["source"]).lower() == os.path.abspath(path).lower() \
                and os.path.isfile(rec.get("local", "")):
            return rec["local"]
    return None


def edit_for(ctx, store_path=None):
    """The record for this item in any of your filters, or None."""
    key = edit_key(ctx)
    for rec in load_store(store_path).get("filters", {}).values():
        if key in rec.get("edits", {}):
            return rec["edits"][key]
    return None
