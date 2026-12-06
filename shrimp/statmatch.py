"""Match item-text modifier lines to GGG trade-stat ids.

The clipboard text is exact, so matching is a dictionary lookup: numbers become '#', the result is
looked up in the live GGG trade-stat catalogue (the authority for the ids we submit). A guarded fuzzy
search only covers the few mods whose in-game wording differs slightly from the trade wording.
Candidates with the same text (Explicit / Implicit / Fractured / Crafted, and "(Local)" variants) are
chosen by the line's kind (implicit / crafted ...) and the item type.
"""
from __future__ import annotations

import difflib
import heapq
import re
from collections import Counter
from dataclasses import dataclass

_TAGS = re.compile(r"\((?:local|implicit|crafted|fractured|enchant|enchanted|veiled|unique|crucible|scourge)\)", re.I)
_RANGE = re.compile(r"\(\s*\d+(?:[.,]\d+)?\s*[-\u2013]\s*\d+(?:[.,]\d+)?\s*\)")
_ALT_RANGE = re.compile(r"(?<=\d)\s*\(\s*(\d+(?:[.,]\d+)?)\s*[-\u2013]\s*(\d+(?:[.,]\d+)?)\s*\)")
_NUM = re.compile(r"[+-]?\d+(?:[.,]\d+)?")
_STOP = {"to", "of", "the", "a", "an", "in", "your", "and", "per", "on", "as", "by", "for", "with"}


def clean_line(line: str) -> str:
    s = (line or "").replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    s = _TAGS.sub(" ", s)
    return re.sub(r"\s+", " ", s).strip()


_NONWORD = re.compile(r"[^a-z# ]+")


def norm_stat(text: str) -> str:
    s = _TAGS.sub(" ", (text or "").lower())
    s = _RANGE.sub("#", s)
    s = _NUM.sub("#", s)
    return " ".join(_NONWORD.sub(" ", s).split())


_LOCAL = re.compile(r"\s*\(local\)", re.I)
_SITE_TAG = re.compile(r"\s*\((?:shields|staves|maps|legacy)\)\s*$", re.I)


def derived_norms(text: str, n: str | None = None) -> list:
    """Item wordings of a trade stat that differ only in a fixed way: the site's '(Shields)' tag is not on the item,
    a granted skill reads 'Grants Level 20 X Skill', a support 'Supported by Level 3 X' (no 'Support')."""
    n = norm_stat(text) if n is None else n
    out = []
    if _SITE_TAG.search(text or ""):
        out.append(norm_stat(_SITE_TAG.sub("", text)))
    if n.startswith("grants ") and not n.endswith(" skill"):
        out.append(n + " skill")
    if "supported by level #" in n and n.endswith(" support"):
        out.append(n[:-len(" support")])
    return [d for d in out if d and d != n]


def _stems(norm: str) -> set:
    return {w[:5] for w in words(norm) if w not in ("increased", "reduced", "more", "less")}


def _similar(a: set, b: set) -> bool:
    """Same stat in other words: most of the shorter wording's words are in the other one."""
    if not a or not b:
        return not a and not b
    return len(a & b) / min(len(a), len(b)) >= 0.6


_FLIP = (("# reduced ", "# increased "), ("# less ", "# more "))
_LEAD = re.compile(r"^(players have|player has) ")


def _neg_form(norm: str) -> bool:
    return "# reduced " in norm or "# less " in norm


def _flips(norm: str) -> bool:
    return any(a in norm for a, _ in _FLIP)


def _plain(norm: str) -> str:
    """'guards impact # reduced resolve' -> 'guards impact # increased resolve'; 'players have # increased x' -> the
    stat's own text: the same stat in the site's words (the value is negated for a flipped word)."""
    out = _LEAD.sub("", norm)
    for a, b in _FLIP:
        out = out.replace(a, b, 1)
    return _SITE_WORDS.get(out, out)


# the site's text for a game wording that differs by more than the sign (seen on listed items: the site's own stat
# for the line, from its 'hashes')
_SITE_WORDS = {"# increased hiring fee": "# increased hiring fee of rogues"}


def words(norm: str):
    return [w for w in norm.replace("#", " ").split() if len(w) >= 3 and w not in _STOP]


def strip_alt_range(s: str):
    """'+82(70-100) to maximum Life' (advanced text) -> ('+82 to maximum Life', (70, 100))."""
    first = None

    def sub(m):
        nonlocal first
        if first is None:
            first = (float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", ".")))
        return ""
    out = _ALT_RANGE.sub(sub, s)
    return out.strip(), (None if first is None else (min(first), max(first)))


def extract_numbers(line: str) -> list[float]:
    s = _RANGE.sub(lambda m: str(_mid(m.group(0))), line)
    out = []
    for m in _NUM.finditer(s):
        tok = m.group(0)
        if tok.startswith("-") and m.start() > 0 and s[m.start() - 1].isdigit():
            tok = tok[1:]                         # '5-10' is a range separator, not a sign
        try:
            out.append(float(tok.replace(",", ".")))
        except ValueError:
            pass
    return out


_SLOT = re.compile(r"#|\d+(?:\.\d+)?")


def rolled_numbers(nums: list[float], site_text: str) -> list[float]:
    """Only the rolled numbers: the site's text keeps the fixed ones ('per 25 Rampage Kills', 'up to a maximum
    of 20%', 'every 50th'), which are no roll. Kept as they are when the counts do not line up."""
    slots = _SLOT.findall(site_text or "")
    if len(slots) != len(nums):
        return nums
    return [x for x, t in zip(nums, slots) if t == "#"]


def _mid(rng: str) -> float:
    nums = [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", rng)]
    return sum(nums[:2]) / 2 if nums else 0.0


@dataclass
class MatchCtx:
    is_weapon: bool = False
    is_armour: bool = False
    block: str | None = None         # implicit | enchant | crafted | fractured | veiled | explicit | None
    item_class: str = ""             # 'Staves', 'Shields' ...: the site's '(Staves)' stats belong to those


_TAG_CLASSES = {"staves": ("staves", "warstaves"), "shields": ("shields",), "maps": ("maps",)}
_LITERAL = re.compile(r"\d+(?:\.\d+)?")


_DEFENCE_RX = re.compile(r"armour|evasion|energy shield|ward|block", re.I)
_PREF = {"implicit": ("Implicit", "Enchant", "Explicit"),
         "enchant": ("Enchant", "Implicit", "Explicit"),
         "crafted": ("Crafted", "Explicit", "Fractured"),
         "fractured": ("Fractured", "Explicit", "Crafted"),
         "veiled": ("Veiled", "Explicit"),
         "explicit": ("Explicit", "Crafted", "Fractured", "Implicit"),
         None: ("Explicit", "Implicit", "Enchant", "Crafted", "Fractured")}
_VARIANT_GROUPS = ("Explicit", "Implicit", "Enchant", "Crafted", "Fractured", "Veiled", "Delve", "Ultimatum",
                   "Scourge", "Sanctum", "Allflame")


class StatIndex:
    def __init__(self, stat_db: list[dict]):
        self.entries = []
        self.exact = {}
        self.by_id = {}
        self.word_index = {}
        self.by_suffix = {}                  # 'stat_123' -> trade entries of every group (explicit, implicit ...)
        self.aliases = {}                    # game wording (normalised) -> [[suffix, negate, multi-line]]
        self.derived = {}                    # how the item words a trade stat when no exact text exists (derived_norms)
        self.word_slot = {}                  # 'unique boss drops # additional rare ' -> stats whose last # is words
        self._vocab = None                   # the catalogue's words, for correcting a line whose every word is unknown
        self._fixed = {}                     # line -> candidates found by those corrections
        per_text = {}                        # a text is shared by its explicit / implicit / fractured ... stats
        for raw in stat_db or []:
            text = raw.get("text") or ""
            if not raw.get("id") or not text:
                continue
            got = per_text.get(text)
            if got is None:
                n = norm_stat(text)
                got = per_text[text] = (n, _LOCAL.sub("", text), bool(_LOCAL.search(text)), "%" in text,
                                        derived_norms(text, n) if n else [], set(words(n)) if n else set())
            n, shown, local, pct, derived, wset = got
            if not n:
                continue
            e = {"id": raw["id"], "text": shown, "norm": n, "group": raw.get("group", "Explicit"), "local": local,
                 "pct": pct}
            self.entries.append(e)
            self.by_id[e["id"]] = e
            self.exact.setdefault(n, []).append(e)
            if n.endswith(" #") and n.count("#") >= 2 and text.rstrip().endswith(" #") and "%" not in text:
                # 'Unique Boss drops # additional Rare #': the last # is words on the item ('Two Hand Axes')
                self.word_slot.setdefault(n[:-1], []).append(e)
            for d in derived:
                self.derived.setdefault(d, []).append(e)
            if "." in e["id"]:
                self.by_suffix.setdefault(e["id"].split(".", 1)[1], []).append(e)
            if e["group"] not in ("Pseudo", "Monster"):
                i = len(self.entries) - 1
                for w in wset:
                    self.word_index.setdefault(w, []).append(i)

    def _word_slot(self, n, multiline=False):
        """A site text whose last # stands for words: the line must start with the same words and end in words only
        ('unique boss drops # additional rare two hand axes')."""
        ws = n.split()
        for k in range(len(ws) - 1, 1, -1):
            hit = self.word_slot.get(" ".join(ws[:k]) + " ")
            if hit and "#" not in ws[k:]:
                return [e for e in hit if not multiline or "\n" in e["text"]] or None
        return None

    # -- candidate choice ---------------------------------------------------------------------
    def _choose(self, entries, line: str, ctx: MatchCtx):
        pref = _PREF.get(ctx.block, _PREF[None])
        has_pct = "%" in line
        best, best_s = None, -1e9
        for e in entries:
            s = 0.0
            if e["group"] in ("Pseudo", "Monster"):
                s -= 100
            elif e["group"] in pref:
                s += (len(pref) - pref.index(e["group"])) * 2.0
            if e["pct"] == has_pct:
                s += 1.5
            lit = _LITERAL.findall(e["text"])     # 'per 10 Dexterity' and 'per 25 Dexterity' are two stats
            if lit:
                s += 2 if all(x in _LITERAL.findall(line) for x in lit) else -2
            tag = _SITE_TAG.search(e["text"])
            if tag:                              # '(Staves)': the staff's own block, not 'while wielding a Staff'
                cls = tag.group(0).strip(" ()").lower()
                s += 3 if (ctx.item_class or "").lower() in _TAG_CLASSES.get(cls, ()) else -2
            if e["text"].startswith("+") == line.lstrip().startswith("+"):
                s += 0.5                        # '6% Chance to Block' and '+6% Chance to Block' are two stats
            # twins with the same text ('Curse Enemies with Flammability on Hit' x2): the one the site uses in
            # more groups (explicit, implicit, fractured ...) is the ordinary one
            s += 0.05 * len(self.by_suffix.get(e["id"].split(".", 1)[-1], ()))
            if e["local"]:
                if ctx.is_weapon and _DEFENCE_RX.search(e["text"]) and "block" not in e["text"].lower():
                    s -= 3                      # a weapon's '+1287 to Evasion Rating' is global (local is armour)
                elif ctx.is_weapon:
                    s += 3
                elif ctx.is_armour and _DEFENCE_RX.search(e["text"]):
                    s += 3
                else:
                    s -= 3
            elif ctx.is_weapon and any(x["local"] and x["norm"] == e["norm"] for x in entries):
                s -= 1
            if s > best_s:
                best, best_s = e, s
        return best

    def _variants(self, chosen, entries):
        out = {}
        suffix = chosen["id"].split(".", 1)[-1]
        for e in entries:                        # the same stat in another group (never a twin with the same text)
            if e["id"].split(".", 1)[-1] == suffix and e["group"] in _VARIANT_GROUPS:
                out.setdefault(e["group"], e["id"])
        return out

    def _twins(self, chosen, entries):
        """{group: [ids]} of other trade stats with exactly this text ('#% chance to Suppress Spell Damage' exists
        twice): the item could be listed under either, so the search accepts both."""
        suffix = chosen["id"].split(".", 1)[-1]
        out = {}
        for e in entries:
            if e["id"].split(".", 1)[-1] != suffix and e["text"] == chosen["text"] and                     (e["group"] in _VARIANT_GROUPS or e["group"] == chosen["group"]):
                out.setdefault(e["group"], []).append(e["id"])
        return out

    # -- fuzzy (wording differences between game text and trade text) ------------------------------------
    def _candidates(self, norm: str, limit: int = 40):
        cnt = Counter()
        for w in words(norm):
            for i in self.word_index.get(w, ()):
                cnt[i] += 1
        if cnt:
            return self._best(cnt, norm, limit)
        # every word is unfamiliar (a typo in each): correct the words against the catalogue's own words, then look
        # up the stats holding them. Text with no near word (flavour text, Latin on a Forbidden Tome) ends here at once;
        # a scan of the whole catalogue took seconds per such line.
        hit = self._fixed.get(norm)
        if hit is None:
            if self._vocab is None:
                self._vocab = [w for w in self.word_index if len(w) > 2]
            fixed = Counter()
            for w in words(norm):
                if len(w) > 2:
                    for c in difflib.get_close_matches(w, self._vocab, n=3, cutoff=0.8):
                        for i in self.word_index[c]:
                            fixed[i] += 1
            hit = self._fixed[norm] = self._best(fixed, norm, 60)
        return hit[:limit]

    def _best(self, cnt, norm, limit):
        """Most shared words first; among equals the stat nearest the line's length (thousands of stats can share
        'maximum life': catalogue order would keep the first 40 and could leave the plain one out)."""
        n = len(norm)
        return heapq.nsmallest(limit, cnt, key=lambda i: (-cnt[i], abs(len(self.entries[i]["norm"]) - n), i))

    def _fuzzy(self, norm: str):
        qwords = words(norm)
        if len(qwords) < 2:
            return None, 0.0
        scored = []
        sm = difflib.SequenceMatcher(None)
        sm.set_seq2(norm)                        # the matcher indexes seq2 once; the bounds skip hopeless candidates
        for i in self._candidates(norm):
            e = self.entries[i]
            sm.set_seq1(e["norm"])
            if sm.real_quick_ratio() < 0.7 or sm.quick_ratio() < 0.7:
                continue
            seq = sm.ratio()
            if seq < 0.7:
                continue
            cw = words(e["norm"])
            if any(max((difflib.SequenceMatcher(None, w, q).ratio() for q in qwords), default=0) < 0.8 for w in cw):
                continue
            scored.append((seq, e))
        if not scored:
            return None, 0.0
        scored.sort(key=lambda t: -t[0])
        sc, best = scored[0]
        second = next((t[0] for t in scored[1:] if t[1]["norm"] != best["norm"]), 0.0)
        return (best, sc) if sc >= 0.88 and sc - second >= 0.04 else (None, sc)

    def suggest(self, line: str, k: int = 3):
        """Closest catalogue stats for a line that did not match (one-tap repair)."""
        n = norm_stat(clean_line(line))
        if not n:
            return []
        seen, out = set(), []
        scored = sorted(((difflib.SequenceMatcher(None, n, self.entries[i]["norm"]).ratio(), i)
                         for i in self._candidates(n, 60)), reverse=True)
        for sc, i in scored:
            e = self.entries[i]
            if sc < 0.5 or e["norm"] in seen or e["group"] in ("Pseudo", "Monster"):
                continue
            seen.add(e["norm"])
            out.append({**{kk: e[kk] for kk in ("id", "text", "group", "norm")}, "score": round(sc, 2)})
            if len(out) >= k:
                break
        return out

    def search(self, query: str, k: int = 8):
        """Type-to-find in the built-in modifier list ('lightning res', 'life regen')."""
        toks = re.findall(r"[a-z]{2,}", (query or "").lower())
        if not toks:
            return []
        rank = {"Explicit": 0, "Pseudo": 1, "Implicit": 2, "Crafted": 3, "Fractured": 4, "Enchant": 5}
        hits, seen = [], set()
        for e in self.entries:
            if e["group"] == "Monster":
                continue
            ws = e["norm"].split()
            if all(any(w.startswith(t) for w in ws) for t in toks):
                key = (e["norm"], e["group"], e["local"])
                if key in seen:
                    continue
                seen.add(key)
                hits.append((rank.get(e["group"], 9), len(e["norm"]), e))
        hits.sort(key=lambda t: t[:2])
        return [{kk: e[kk] for kk in ("id", "text", "group", "norm")} for _, _, e in hits[:k]]

    def set_aliases(self, aliases):
        """The game's own wordings (gamedata 'aliases'): '6% reduced X' is the trade site's 'increased X' at -6,
        '-20% to amount of ...' is 'Prevent +#% of ...', a stat may wrap over several lines."""
        self.aliases = aliases or {}

    def not_on_trade(self, line: str) -> bool:
        """The game's own wording with no trade stat behind it ('Has one socket of each colour'): not searchable,
        so no guess and no 'could not read'."""
        s, _ = strip_alt_range(clean_line(line))
        n = norm_stat(s)
        return bool(n) and self.aliases.get(n) == [] and n not in self.exact and n not in self.derived

    def _alias(self, norm: str, multiline: bool):
        recs = [a for a in self.aliases.get(norm) or () if not multiline or a[2]]
        # one translation entry can hold several stats: keep the trade stats whose text is this wording's
        # (word overlap), so 'Abyss' never becomes 'Onslaught' because the two share an entry
        mine = _stems(norm)
        cands = [e for a in recs for e in self.by_suffix.get(a[0], ()) if _similar(mine, _stems(e["norm"]))]
        keep = {e["id"].split(".", 1)[-1] for e in cands}
        return cands, {a[0]: bool(a[1]) for a in recs if a[0] in keep}

    # -- public --------------------------------------------------------------------------------------------------
    def match(self, line: str, ctx: MatchCtx | None = None, fuzzy: bool = True, multiline: bool = False):
        """multiline=True: `line` is several item lines joined - only a stat that wraps over lines may match."""
        ctx = ctx or MatchCtx()
        s = clean_line(line)
        if len(s) < 5 or not re.search(r"[A-Za-z]{3}", s):
            return None
        s, shown_range = strip_alt_range(s)
        n = norm_stat(s)
        if not n:
            return None
        entries = self.exact.get(n)
        if entries and multiline and not any("\n" in e["text"] for e in entries):
            entries = None
        if entries:                              # the site's '(Staves)' twin of an exact text competes too
            entries = entries + [e for e in self.derived.get(n) or () if _SITE_TAG.search(e["text"])]
        score, approx, negmap, alias = 1.0, False, {}, False
        if not entries:
            entries = [e for e in self.derived.get(n) or () if not multiline or "\n" in e["text"]] or None
        if not entries:
            entries, negmap = self._alias(n, multiline)
            alias = bool(entries)
        flipped = False
        if not entries:                          # wordings the game data has no trade stat for: '4% reduced X' is
            n2 = _plain(n)                       # the site's 'increased X' at -4, 'Players have X' is 'X'
            if n2 != n:
                entries = [e for e in self.exact.get(n2) or () if not multiline or "\n" in e["text"]] or None
                flipped = bool(entries) and _flips(n)
        if not entries and self.word_slot:
            entries = self._word_slot(n, multiline)
        if not entries:
            if not fuzzy:
                return None
            best, sc = self._fuzzy(n)
            if not best:
                return None
            entries = self.exact.get(best["norm"], [best])
            score, approx = sc, True
        chosen = self._choose(entries, s, ctx)
        if not chosen:
            return None
        nums = extract_numbers(s)
        # the game data marks a wording that is its stat negated; a trade stat written the other way round
        # ('#% reduced Flask Charges used') turns that over: '18% increased' there is -18
        negate = flipped or (alias and negmap.get(chosen["id"].split(".", 1)[-1], False) != _neg_form(chosen["norm"]))
        if negate:
            nums = [-x for x in nums]
            shown_range = (-shown_range[1], -shown_range[0]) if shown_range else None
        nums = rolled_numbers(nums, chosen["text"])
        value = None
        if nums:
            value = (nums[0] + nums[1]) / 2 if (chosen["norm"].count("#") >= 2 and len(nums) >= 2) else nums[0]
        if alias:
            entries = [e for e in entries if e["id"].split(".", 1)[-1] == chosen["id"].split(".", 1)[-1]]
        out = {"id": chosen["id"], "text": chosen["text"], "group": chosen["group"], "value": value,
               "nums": nums[:4], "score": round(score, 2), "approx": approx,
               "variants": self._variants(chosen, entries), "local": chosen["local"], "norm": chosen["norm"],
               "twins": self._twins(chosen, entries),
               "raw": s}
        if alias or flipped:
            out["alias"] = True                  # matched by the game's own wording: show the line as the game does
            out["negated"] = negate
        if shown_range:
            out["range_shown"] = shown_range
        return out


def merge_hybrids(matched):
    """'177% increased Physical Damage' (one prefix) + '70% increased Physical Damage' (a hybrid prefix) are one
    stat on the trade site, which searches their total: one row with the summed value (and ranges)."""
    out, by = [], {}
    for m in matched:
        key = (m["id"], m.get("group"))
        first = by.get(key)
        if first is None or m.get("value") is None or first.get("value") is None or "|" in m["id"]:
            by.setdefault(key, m)
            out.append(m)
            continue
        first["value"] += m["value"]
        first["rolls"] = _sum_rolls(first.get("rolls") or [], m.get("rolls") or [])
        tiers = [t for t in (first.get("tier"), m.get("tier")) if t]
        first["tier"] = min(tiers) if tiers else None
        first["tier_shown"] = " + ".join(t for t in (first.get("tier_shown"), m.get("tier_shown")) if t) or None
        first["merged"] = first.get("merged", 1) + 1
    return out


def _sum_rolls(a, b):
    if not a or not b or len(a) != len(b):
        return a or b
    return [(x[0] + y[0], x[1] + y[1], x[2] + y[2]) for x, y in zip(a, b)]


def resolve_duplicates(matched):
    """Two lines with the same stat id: the one nearer the top is the implicit when an Implicit variant
    exists and neither line was explicitly tagged."""
    by = {}
    for m in matched:
        by.setdefault(m["id"], []).append(m)
    for ms in by.values():
        if len(ms) < 2:
            continue
        ms.sort(key=lambda m: m.get("line_index", 0))
        first = ms[0]
        tagged = any(m.get("affix_shown") or m.get("tier") for m in ms)     # the item text named each line's mod
        if first["group"] == "Explicit" and "Implicit" in first["variants"] and not tagged \
                and all(m["group"] == "Explicit" for m in ms):
            first["id"] = first["variants"]["Implicit"]
            first["group"] = "Implicit"
    return matched
