"""The shop engine (spec 05a; DESIGN 6): needs -> cards -> a capped basket, a receipt, everything inside a nonce fence.

This module is what `ctx` runs INSIDE the caller's sandbox, so it keeps to the rules of DESIGN 6.4:
 - it reads ONE compiled index (the caller's universe) and treats that file as untrusted: every card and recipe is
   re-validated, the class and the seal are re-checked, and a single fault refuses the whole index (fail closed);
 - it answers from that index only: an id that is not in it (unknown, sealed in another room, B' in another profile)
   gets ONE identical answer, reached by the same code path, so the answer cannot say which it was;
 - the receipt, the unfilled needs, the pointers and the counts are functions of the caller's universe alone (W7b);
 - atomic units are never split; the cap is hard (items and tokens) and the overflow is listed as pointers;
 - dependency closure is depth 2, cycle-safe, and SEAL BEATS CLOSURE: an open card never pulls a sealed one, and a
   dependency that is not in the universe is one generic unfilled line that names nothing;
 - item text is read from the record file the card's id and type name (never from a path in the index), under a base
   directory, symlink-refusing, and checked against the card's content digest: a changed file delivers nothing.
Nothing here prints a value that came from outside its fence, and the fence is the last thing applied (bwlib/ctxfence.py).
"""
import hashlib
import json
import os
import stat
from dataclasses import dataclass, field

import jsonload

from . import ctxcards, ctxfence

HARD_ITEMS = 12
HARD_TOKENS = 4000
PER_NEED = 3
MAX_POINTERS = 20
MAX_ITEM_TOKENS = 8000
CLOSURE_DEPTH = 2
MAX_NEEDS = ctxcards.MAX_NEEDS
MAX_INDEX_BYTES = 16 * 1024 * 1024
MAX_CARDS = 20000
MAX_RECIPES = 200
MAX_ITEM_BYTES = 256 * 1024
MODES = ("plan", "fetch", "more", "receipt")
BY_ID = "requested by id"
# Latency targets in milliseconds (DESIGN 6.5: "targets stay targets until measured"). MEASURED on a 3,026-card room index
# on the build machine: the whole request in process about 20 ms, the whole `ctx` process about 65 ms; the targets leave
# a wide margin (5 to 6 times) for a loaded machine. tests/unit/test_ctx_perf.py enforces them on a 3,000-card fixture.
TARGET_PLAN_MS = 100
TARGET_CLI_MS = 400
TARGET_HOOK_MS = 300

WHY_COVERS = "covers need"
WHY_UNFILLED = "nothing in this universe covers it"
WHY_AISLE = "also in this aisle"
WHY_DEPENDENCY = "a dependency is not available here"
WHY_CYCLE = "dependency cycle: not followed again"
WHY_UNAVAILABLE = "no item with that id is available here"
WHY_CHANGED = "changed since the index was built, or cannot be read here"
WHY_TOO_LARGE = "too large for one request"
WHY_WITHHELD = "text withheld: too long for this channel (fetch it by id)"
INDEX_KEYS = {"version", "class", "universe", "cards", "recipes"}


class ShopError(Exception):
    """A refusal with a message that is safe to print (it never carries a value from an index or a record)."""


class IndexRefused(ShopError):
    pass


@dataclass
class Index:
    cls: str
    universe: str
    cards: dict
    recipes: dict


class Budget:
    """The cap of one request. A caller may lower it and never raise it above the hard cap."""

    def __init__(self, items=None, tokens=None):
        for v in (items, tokens):
            if v is not None and (type(v) is not int or v < 1):
                raise ShopError("a budget is a whole number of at least 1")
        self.items = HARD_ITEMS if items is None else min(items, HARD_ITEMS)
        self.tokens = HARD_TOKENS if tokens is None else min(tokens, HARD_TOKENS)


@dataclass
class Plan:
    lines: list
    deliver: list
    needs: int
    budget: Budget
    held_count: int = 0
    omitted: int = 0
    epoch: object = None
    tokens: int = 0
    info: dict = field(default_factory=dict)       # id -> (summary, tokens) of every card the plan touched

    @property
    def unfilled(self):
        return sum(1 for l in self.lines if l["unfilled"])


# ------------------------------------------------------------------------------------------------ safe reading

def _open_under(under, parts):
    """An fd for `under/<parts...>` opened one component at a time with O_NOFOLLOW from a directory fd, so a symlink
    anywhere below `under` (a session can create one wherever it can write) is refused, with no race between a check and
    the open. Raises OSError."""
    dfd = os.open(str(under), os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)
            os.close(dfd)
            dfd = nfd
        return os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    finally:
        os.close(dfd)


def read_under(under, parts, cap):
    """The bytes of the plain file `under/<parts>`: no symlink on the way, a regular file, one link, at most `cap` bytes."""
    if not parts or any(p in ("", ".", "..") or "/" in p or "\0" in p for p in parts):
        raise OSError("bad path")
    fd = _open_under(under, parts)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink > 1 or st.st_size > cap:
            raise OSError("not a plain file within the size cap")
        data = b""
        while len(data) <= cap:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            data += chunk
        if len(data) > cap:
            raise OSError("the file grew while it was read")
        return data
    finally:
        os.close(fd)


# ------------------------------------------------------------------------------------------------ the index

def _refuse():
    return IndexRefused("the context index here is missing or cannot be trusted. Next: ask the person to run eng open "
                        "(it rebuilds the index)")


def parse_index(raw, expect_class=None):
    """The `Index` in `raw`, or IndexRefused. Any fault refuses the WHOLE index: a card is never repaired or skipped."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_INDEX_BYTES:
        raise _refuse()
    try:
        data = jsonload.loads(bytes(raw))
    except Exception:
        raise _refuse() from None
    if not isinstance(data, dict) or set(data) != INDEX_KEYS or data["version"] != ctxcards.INDEX_VERSION \
            or isinstance(data["version"], bool):
        raise _refuse()
    cls, universe, cards, recipes = data["class"], data["universe"], data["cards"], data["recipes"]
    if cls not in ctxcards.CLASSES or (expect_class is not None and cls != expect_class):
        raise _refuse()
    if not (isinstance(universe, str) and ctxcards.SCOPE.fullmatch(universe)):
        raise _refuse()
    if not isinstance(cards, list) or len(cards) > MAX_CARDS or not isinstance(recipes, list) or len(recipes) > MAX_RECIPES:
        raise _refuse()
    by_id = {}
    for c in cards:
        if ctxcards.card_problem(c) or c["id"] in by_id:
            raise _refuse()
        # DESIGN 6.4: other rooms are ABSENT from a room's index (not filtered), and no other class holds a sealed card
        if c["sealed"] and (cls != "room" or c["scope"] != universe):
            raise _refuse()
        by_id[c["id"]] = c
    recs = {}
    for r in recipes:
        if ctxcards.recipe_problem(r) or r["id"] in recs:
            raise _refuse()
        recs[r["id"]] = r
    return Index(cls=cls, universe=universe, cards=by_id, recipes=recs)


def load_index_file(path, expect_class=None, under=None):
    """Read and parse an index file. `under` (default: the file's own folder) is the directory below which no symlink
    is followed."""
    path = os.path.abspath(str(path))
    base = os.path.abspath(str(under)) if under is not None else os.path.dirname(path)
    rel = os.path.relpath(path, base)
    if rel.startswith(".."):
        raise _refuse()
    try:
        raw = read_under(base, rel.split(os.sep), MAX_INDEX_BYTES)
    except OSError:
        raise _refuse() from None
    return parse_index(raw, expect_class)


# ------------------------------------------------------------------------------------------------ item text

class FileReader:
    """`reader(card) -> bytes`: the text of the record or brain file a card stands for. The location comes from the card's
    TYPE and ID and the caller's base directories, never from a path stored in the index."""

    def __init__(self, bases, root):
        self.bases = bases or {}
        self.root = root

    def _where(self, card):
        atomic, cid = card["atomic"], card["id"]
        if atomic in ctxcards.OPEN_TYPES:
            prefix, d, suffix, how = ctxcards.OPEN_TYPES[atomic]
            if cid[:2] != prefix:
                raise OSError("id and type disagree")
            parts = d.split("/")
            if how == "id":
                return self.root, parts + [cid + suffix]
            for name in sorted(os.listdir(os.path.join(str(self.root), *parts))):
                if not name.endswith(suffix) or name.startswith(".") or name == "README.md":
                    continue
                slug = name[:-len(suffix)]
                if atomic == "map" and slug not in ctxcards.MAP_FILES:
                    continue
                if ctxcards.derived_id(atomic, slug) == cid:
                    return self.root, parts + [name]
            raise OSError("no such brain file")
        if atomic in ctxcards.RECORD_DIRS:
            prefix, d = ctxcards.RECORD_DIRS[atomic]
            base = self.bases.get(card["piece"])
            if base is None or cid[:2] != prefix:
                raise OSError("no base for this card")
            return base, d.split("/") + [cid + ".json"]
        raise OSError("unknown card type")

    def __call__(self, card):
        under, parts = self._where(card)
        return read_under(under, parts, MAX_ITEM_BYTES)


# ------------------------------------------------------------------------------------------------ selection

def _matches(card, need):
    return (need["type"] is None or card["atomic"] == need["type"]) and all(t in card["tags"] for t in need["tags"])


def _check_needs(needs):
    if not isinstance(needs, list) or not 1 <= len(needs) <= MAX_NEEDS:
        raise ShopError("give between 1 and %d needs (each names a record type or a tag)" % MAX_NEEDS)
    for n in needs:
        if ctxcards.need_problem(n):
            raise ShopError("a need must name a record type or a tag (type=<type>,tag=<tag>)")


def _line(need, item, why, held):
    return {"need": need, "item": item, "why": why, "held": held, "unfilled": False}


class _State:
    """The basket under construction. Receipt lines are kept with (need index, sequence) so they print grouped by need."""

    def __init__(self, index, budget, held, epoch, labels):
        self.index, self.budget, self.held, self.epoch, self.labels = index, budget, set(held), epoch, labels
        self.chosen = {}               # id -> held?
        self.deliver = []
        self.items = 0
        self.tokens = 0
        self.lines = []
        self.seq = 0
        self.pointed = set()
        self.pointer_lines = 0
        self.omitted = 0
        self.held_count = 0
        self.missing = set()           # need indexes with a dependency that is not available here
        self.info = {}

    def add(self, nidx, line):
        self.seq += 1
        self.lines.append((nidx, self.seq, line))

    def _held_why(self):
        return "held by you (epoch %s)" % self.epoch if self.epoch is not None else "held by you"

    def take(self, card, nidx, why, allow_large=False):
        """True when the card is in the basket (delivered or held) for this need."""
        cid, label = card["id"], self.labels[nidx]
        self.info[cid] = (card["summary"], card["tokens"])
        if cid in self.chosen:
            held = self.chosen[cid]
            self.add(nidx, _line(label, cid, self._held_why() if held else why, held))
            return True
        if cid in self.held and not card["must_know"]:
            self.chosen[cid] = True
            self.held_count += 1
            self.add(nidx, _line(label, cid, self._held_why(), True))
            return True
        fits = self.items < self.budget.items and self.tokens + card["tokens"] <= self.budget.tokens
        if not fits and allow_large and self.tokens == 0 and card["tokens"] <= MAX_ITEM_TOKENS:
            fits = True
        if not fits:
            return False
        self.chosen[cid] = False
        self.deliver.append(cid)
        self.items += 1
        self.tokens += card["tokens"]
        self.add(nidx, _line(label, cid, why, False))
        return True

    def point(self, card, nidx):
        cid = card["id"]
        if cid in self.chosen or (nidx, cid) in self.pointed:
            return
        self.pointed.add((nidx, cid))
        self.info[cid] = (card["summary"], card["tokens"])
        if self.pointer_lines >= MAX_POINTERS:
            self.omitted += 1
            return
        self.pointer_lines += 1
        line = _line(self.labels[nidx], cid, WHY_AISLE, False)
        line.update({"pointer": True, "summary": card["summary"], "tokens": card["tokens"]})
        self.add(nidx, line)

    def close(self, card, nidx, depth, path):
        """Dependency closure: depth 2, cycle-safe, SEAL BEATS CLOSURE (a dependency outside this universe, or a sealed one
        under an open card, is one generic unfilled line that names nothing)."""
        for dep_id in card["requires"]:
            if dep_id in path:
                self.add(nidx, _line(self.labels[nidx], dep_id, WHY_CYCLE, False))
                continue
            dep = self.index.cards.get(dep_id)
            if dep is None or (dep["sealed"] and (not card["sealed"] or dep["scope"] != card["scope"])):
                self.missing.add(nidx)
                continue
            if dep_id in self.chosen:
                continue
            if not self.take(dep, nidx, "required by %s" % card["id"]):
                self.point(dep, nidx)
                continue
            if depth < CLOSURE_DEPTH:
                self.close(dep, nidx, depth + 1, path | {dep_id})

    def close_all(self, owner):
        for cid in list(self.chosen):
            nidx = owner.get(cid, 0)
            self.close(self.index.cards[cid], nidx, 1, {cid})

    def finish(self):
        for nidx in sorted(self.missing):
            self.add(nidx, {"need": self.labels[nidx], "item": None, "why": WHY_DEPENDENCY, "held": False,
                            "unfilled": True})
        ordered = [l for _n, _s, l in sorted(self.lines, key=lambda t: (t[0], t[1]))]
        plan_ = Plan(lines=ordered, deliver=list(self.deliver), needs=len(self.labels), budget=self.budget,
                     held_count=self.held_count, omitted=self.omitted, epoch=self.epoch, tokens=self.tokens)
        plan_.info = self.info
        return plan_


def plan(index, needs, budget, held=frozenset(), epoch=None):
    """Fill `needs` (dicts of need, type, tags, required) from the index. Required needs first; within a need must_know cards
    first; every need gets one card if any fits, then up to PER_NEED; whatever the cap leaves out is a pointer; then the
    closure of what was chosen. Atomic units: a card is delivered whole or not at all."""
    _check_needs(needs)
    order = sorted(range(len(needs)), key=lambda i: (not needs[i]["required"], i))
    st = _State(index, budget, held, epoch, [n["need"] for n in needs])
    cards = sorted(index.cards.values(), key=lambda c: (not c["must_know"], c["id"]))
    found, taken = {}, {}
    for i in order:
        found[i] = [c for c in cards if _matches(c, needs[i])]
        taken[i] = []
        if not found[i]:
            st.add(i, {"need": needs[i]["need"], "item": None, "why": WHY_UNFILLED, "held": False, "unfilled": True})
    # `found` lists must_know cards first, so what a person must know is taken before anything else of its need
    for i in order:                                    # pass 1: every need gets one card if any card fits
        for c in found[i]:
            if st.take(c, i, WHY_COVERS):
                taken[i].append(c["id"])
                break
    for i in order:                                    # pass 2: up to PER_NEED per need
        for c in found[i]:
            if len(taken[i]) >= PER_NEED:
                break
            if c["id"] not in taken[i] and st.take(c, i, WHY_COVERS):
                taken[i].append(c["id"])
    for i in order:
        for c in found[i]:
            if c["id"] not in taken[i]:
                st.point(c, i)
    owner = {}
    for i in order:
        for cid in taken[i]:
            owner.setdefault(cid, i)
    st.close_all(owner)
    return st.finish()


def fill_ids(index, ids, budget, closure, held=frozenset(), epoch=None):
    """`fetch` (exactly these ids) and `more` (these ids and their closure). An id that is not in the universe gets the one
    uniform unavailable answer, whatever the reason."""
    if not isinstance(ids, list) or not 1 <= len(ids) <= HARD_ITEMS:
        raise ShopError("give between 1 and %d ids" % HARD_ITEMS)
    for i in ids:
        if not (isinstance(i, str) and ctxcards.ID.fullmatch(i)):
            raise ShopError("an id looks like rq_0a1b2c3d")
    st = _State(index, budget, held, epoch, [BY_ID])
    seen = []
    for cid in ids:
        if cid in seen:
            continue
        seen.append(cid)
        card = index.cards.get(cid)
        if card is None:
            st.add(0, {"need": BY_ID, "item": cid, "why": WHY_UNAVAILABLE, "held": False, "unfilled": True})
        elif card["tokens"] > MAX_ITEM_TOKENS:
            st.add(0, {"need": BY_ID, "item": cid, "why": WHY_TOO_LARGE, "held": False, "unfilled": True})
        elif not st.take(card, 0, BY_ID, allow_large=True):
            st.point(card, 0)
    if closure:
        st.close_all({})
    return st.finish()


def recipe_needs(index, recipe_id):
    """The needs of a recipe template in this universe's index, as the dicts `plan` takes."""
    r = index.recipes.get(recipe_id) if isinstance(recipe_id, str) and ctxcards.SLUG.fullmatch(recipe_id) else None
    if r is None:
        raise ShopError("no recipe with that id here. Next: ctx plan --need type=<record type>")
    return [dict(n) for n in r["needs"]]


# ------------------------------------------------------------------------------------------------ deliver and render

def deliver(plan_, index, reader):
    """[(card, text)] for the planned ids, read through `reader` and checked against each card's content digest. A card whose
    file changed, vanished or cannot be read here delivers NOTHING and its receipt line says so generically."""
    out, failed = [], set()
    for cid in plan_.deliver:
        card = index.cards[cid]
        try:
            raw = reader(card)
            if not isinstance(raw, (bytes, bytearray)) or len(raw) > MAX_ITEM_BYTES:
                raise ValueError("size")
            if "sha256:" + hashlib.sha256(bytes(raw)).hexdigest() != card["digest"]:
                raise ValueError("digest")
            if ctxcards.estimate_tokens(len(raw)) > card["tokens"]:
                raise ValueError("tokens")          # a tampered index cannot make the budget lie
            out.append((card, bytes(raw).decode("utf-8")))
        except Exception:
            failed.add(cid)
    if failed:
        for line in plan_.lines:
            if line["item"] in failed and not line["held"] and not line.get("pointer") and not line["unfilled"]:
                line["unfilled"], line["why"] = True, WHY_CHANGED
        plan_.deliver = [c for c in plan_.deliver if c not in failed]
        plan_.tokens = sum(index.cards[c]["tokens"] for c in plan_.deliver)
    return out


def _json(obj):
    return json.dumps(obj, ensure_ascii=True, separators=(",", ":"))


def render(mode, plan_, delivered, nonce_fn=None, max_chars=None):
    """The whole output: one fence holding a header, the receipt lines and (unless `receipt`) the quoted item blocks. With
    `max_chars`, an output that would be longer withholds the item text (the receipt stays) and then trims pointers."""
    if mode not in MODES:
        raise ShopError("unknown mode")
    lines = [dict(l) for l in plan_.lines]
    if mode == "receipt":
        delivered = []
        for l in lines:
            if l["item"] and "summary" not in l and not l["unfilled"] and l["item"] in plan_.info:
                l["summary"], l["tokens"] = plan_.info[l["item"]]

    def build(items, ls):
        unfilled = sum(1 for l in ls if l["unfilled"])
        head = {"ctx": mode, "needs": plan_.needs, "items": len(items), "held": plan_.held_count,
                "pointers": sum(1 for l in ls if l.get("pointer")), "unfilled": unfilled,
                "tokens": sum(c["tokens"] for c, _t in items), "cap_items": plan_.budget.items,
                "cap_tokens": plan_.budget.tokens}
        if plan_.epoch is not None:
            head["epoch"] = plan_.epoch
        if plan_.omitted:
            head["omitted"] = plan_.omitted
        body = [_json(head)] + [_json(l) for l in ls]
        for card, text in items:
            body.append("ITEM %s %s %d" % (card["id"], card["atomic"], card["tokens"]))
            body += ctxfence.quote(text)
            body.append("END ITEM %s" % card["id"])
        return ctxfence.fence(body, nonce_fn)

    out = build(delivered, lines)
    if max_chars is not None and len(out) > max_chars:
        ids = {c["id"] for c, _t in delivered}
        for l in lines:
            if l["item"] in ids and not l["held"] and not l["unfilled"] and not l.get("pointer"):
                l["why"] = WHY_WITHHELD
        out = build([], lines)
        while len(out) > max_chars and len(lines) > 1:
            drop = next((k for k in range(len(lines) - 1, -1, -1) if lines[k].get("pointer")), len(lines) - 1)
            lines.pop(drop)
            out = build([], lines)
    return out


def answer(index, reader, mode, needs=None, ids=None, budget=None, held=frozenset(), epoch=None, nonce_fn=None,
           max_chars=None):
    """(output text, plan) for one request: `plan` and `receipt` take needs, `fetch` and `more` take ids. Shared by the
    `ctx` command and the prompt hook, so both print exactly the same thing for the same request."""
    budget = budget or Budget()
    if mode in ("plan", "receipt"):
        p = plan(index, needs, budget, held, epoch)
    elif mode in ("fetch", "more"):
        p = fill_ids(index, ids, budget, closure=(mode == "more"), held=held, epoch=epoch)
    else:
        raise ShopError("unknown mode")
    got = deliver(p, index, reader) if mode != "receipt" else []
    return render(mode, p, got, nonce_fn=nonce_fn, max_chars=max_chars), p
