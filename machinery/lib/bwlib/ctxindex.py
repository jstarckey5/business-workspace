"""Compile the ctx indexes (spec 05a; DESIGN 6.2, 6.4): ONE index per profile class (`free`, `crm`, `drafting`, `room`).

This runs UNSANDBOXED, at `eng open` (and `eng index ctx`), reading trees a sandboxed session can write, so it keeps the
rules DESIGN 2.2 sets for every unsandboxed processor: only VALIDATED records become cards (04a's index builder: a record
with any error is left out), every file is read without following a symlink, every write is atomic and symlink-refusing.

What a class's index holds (the universe of the profile that reads it; DESIGN 6.4):
 - `free`:      the open brain's cards (lenses, symptom notes, maps, lessons, facts) and, when those folders exist (handoff group C,
                D-E: the open work is shopped in every tab), the CRM's and the outreach piece's cards. NEVER a room, the sealed
                repo's registry or rates, or anything else of the sealed repo: only an unsealed registered piece is ever read;
 - `room`:      that ONE room's cards, a COPY of the open cards, and (CR-2: a room reads the open pieces) the CRM's and the
                outreach piece's cards; other rooms are ABSENT, not filtered, so there is nothing to filter wrongly (W7b, W23);
 - `crm`:       the CRM's cards (B') plus the open cards;
 - `drafting`:  the outreach piece's cards plus the CRM's contact, organisation and consent cards (B'), plus the open cards.
Recipe templates (control plane: `machinery/templates/recipes/`) are copied into each index for the pieces of that class (the
`free` class also takes the open pieces' recipes and the brain's everyday ones), so a sandboxed `ctx` needs nothing outside its universe. Cards carry typed fields only; free text (a note's symptom, a lesson's
line, a record's statement) never reaches a card, so an instruction planted in a record cannot ride in on a summary.
"""
import hashlib
import json
import os
import re
import stat
from pathlib import Path

import jsonload

from . import brainfiles, container, ctxcards, index, memory

DRAFTING_CRM_TYPES = ("contact", "organisation", "consent")
RECIPE_DIR = ("machinery", "templates", "recipes")
MAX_RECIPE_BYTES = 16 * 1024
MAX_OPEN_TAGS = 8
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class CompileError(ValueError):
    """A refusal with a message that names the rule and never a value."""


# ------------------------------------------------------------------------------------------------ open brain cards

def _card(cid, atomic, summary, tags, raw, must_know=False):
    tags = [t for t in dict.fromkeys(tags) if ctxcards.TAG.fullmatch(t)][:ctxcards.MAX_TAGS]
    return {"id": cid, "piece": ctxcards.OPEN_PIECE, "scope": ctxcards.OPEN_SCOPE, "summary": index.clip(summary),
            "tags": tags, "tokens": ctxcards.estimate_tokens(len(raw)), "atomic": atomic, "sealed": False,
            "digest": "sha256:" + hashlib.sha256(raw).hexdigest(), "requires": [], "must_know": must_know}


def _read(path, cap=brainfiles.MAX_BYTES):
    """The file's text, or None for anything but a plain, small, UTF-8 file (a symlink makes no card)."""
    try:
        return brainfiles.read_text(path, max_bytes=cap)
    except brainfiles.BrainFileError:
        return None


def _slug_cards(root, atomic, extra_tags):
    prefix, d, suffix, _how = ctxcards.OPEN_TYPES[atomic]
    out = []
    for p in brainfiles.list_files(Path(root) / d, suffix):
        slug = p.name[:-len(suffix)]
        if atomic == "map":
            if slug not in ctxcards.MAP_FILES:
                continue
        elif not ctxcards.SLUG.fullmatch(slug):
            continue
        text = _read(p, 200_000 if atomic == "map" else brainfiles.MAX_BYTES)
        if text is None:
            continue
        name = slug.lower()
        label = {"lens": "Lens", "memory-note": "Symptom note", "map": "Map"}[atomic]
        out.append(_card(ctxcards.derived_id(atomic, slug), atomic, "%s: %s" % (label, name),
                         [atomic, name] + list(extra_tags(text)), text.encode("utf-8")))
    return out


def _note_tags(text):
    try:
        _title, fields = brainfiles.parse_labelled(text)
    except brainfiles.BrainFileError:
        return []
    tags = [t.strip() for t in fields.get("Tags", "").split(",") if t.strip()]
    return [t for t in tags if memory.SLUG.fullmatch(t)][:MAX_OPEN_TAGS]


def _token(value):
    return value if isinstance(value, str) and ctxcards.TAG.fullmatch(value) else "?"


def _listed_tags(rec):
    tags = rec.get("tags")
    return [t for t in tags if isinstance(t, str)][:MAX_OPEN_TAGS] if isinstance(tags, list) else []


def _lesson_cards(root):
    out = []
    for p in brainfiles.list_files(Path(root) / "brain" / "lessons", ".yaml"):
        stem = p.name[:-5]
        text = _read(p)
        if text is None or not ctxcards.ID.fullmatch(stem) or stem[:2] != "ls":
            continue
        try:
            rec = jsonload.loads(text)
        except ValueError:
            continue
        if not isinstance(rec, dict) or rec.get("id") != stem:
            continue
        tags = ["lesson"] + [_token(rec.get(k)) for k in ("phase", "scope")] + _listed_tags(rec)
        out.append(_card(stem, "lesson", "Lesson: phase %s, scope %s" % (_token(rec.get("phase")), _token(rec.get("scope"))),
                         [t for t in tags if t != "?"], text.encode("utf-8"), must_know=True))
    return out


def _fact_cards(root):
    out = []
    for p in brainfiles.list_files(Path(root) / "brain" / "facts", ".json"):
        stem = p.name[:-5]
        if not (ctxcards.ID.fullmatch(stem) and stem[:2] == "ft"):
            continue
        text = _read(p)
        if text is None:
            continue
        try:
            rec = jsonload.loads(text)
        except ValueError:
            continue
        subject = rec.get("subject") if isinstance(rec, dict) else None
        if not isinstance(rec, dict) or rec.get("id") != stem or not (isinstance(subject, str) and ctxcards.SLUG.fullmatch(subject)):
            continue
        expires = rec.get("expires") if isinstance(rec.get("expires"), str) and DATE.fullmatch(rec["expires"]) else "?"
        tags = ["fact", subject] + _listed_tags(rec)
        out.append(_card(stem, "fact", "Fact: %s, expires %s" % (subject, expires), tags, text.encode("utf-8")))
    return out


def open_cards(root):
    """The open brain's cards, sorted by id: lenses, symptom notes, maps, lessons, facts. Deterministic."""
    cards = (_slug_cards(root, "lens", lambda t: ()) + _slug_cards(root, "memory-note", _note_tags)
             + _slug_cards(root, "map", lambda t: ()) + _lesson_cards(root) + _fact_cards(root))
    cards.sort(key=lambda c: c["id"])
    if len({c["id"] for c in cards}) != len(cards):
        raise CompileError("two brain files derive the same card id; rename one")
    return cards


# ------------------------------------------------------------------------------------------------ recipes

def recipes_for(root, cls):
    """The validated recipe templates for the pieces of `cls` (and `any`), sorted by id. A malformed template stops the
    compile (the templates are control plane: a bad one is a bug to fix, not to skip)."""
    d = Path(root).joinpath(*RECIPE_DIR)
    out = []
    for p in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        try:
            st = os.lstat(p)
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_RECIPE_BYTES:
                raise ValueError("size")
            rec = jsonload.loads(p.read_bytes())
        except (OSError, ValueError):
            raise CompileError("%s is not a readable recipe template" % p.name) from None
        if ctxcards.recipe_problem(rec) or rec["id"] != p.stem:
            raise CompileError("%s is not a valid recipe template (its file name must equal its id)" % p.name)
        if (rec["piece"] == "any" or ctxcards.CLASS_OF_PIECE.get(rec["piece"]) == cls
                or (cls == "free" and rec["piece"] in ctxcards.FREE_RECIPE_PIECES)):
            out.append(rec)
    out.sort(key=lambda r: r["id"])
    ids = [r["id"] for r in out]
    if len(set(ids)) != len(ids):
        raise CompileError("two recipe templates share an id")
    return out


# ------------------------------------------------------------------------------------------------ the universes

def container_cards(root, folder, people_ids=None):
    """04a's validated cards for one container folder (room, CRM or outreach)."""
    try:
        idx, _problems = index.build_checked(folder, people=people_ids)
    except (container.ContainerError, ValueError, OSError):
        raise CompileError("a container could not be read (is there a valid .bw-container.json?)") from None
    return idx["cards"], idx["kind"]


def _kind(folder, want):
    try:
        k = container.marker_kind(folder)
    except container.ContainerError:
        raise CompileError("the folder is not a %s container" % want) from None
    if k != want:
        raise CompileError("the folder is not a %s container" % want)


def build(root, cls, room=None, crm=None, outreach=None, people_ids=None):
    """The index dict for one class. The arguments are the container folders the class needs (see the module doc). A room index
    also takes the CRM and outreach folders when they are given (CR-2), and so does the `free` index (D-E); another room's
    folder is never an argument."""
    if cls not in ctxcards.CLASSES:
        raise CompileError("unknown index class")
    cards = list(open_cards(root))
    if cls == "free":
        universe = "workspace"
        for folder, kind in ((crm, "crm"), (outreach, "outreach")):
            if folder is not None:
                _kind(folder, kind)
                theirs, _k = container_cards(root, folder, people_ids)
                cards += theirs
    elif cls == "room":
        if room is None:
            raise CompileError("a room index needs the room's folder")
        _kind(room, "room")
        mine, _k = container_cards(root, room, people_ids)
        info = container.read(room)
        universe, cards = info.scope, cards + mine
        for folder, kind in ((crm, "crm"), (outreach, "outreach")):
            if folder is not None:
                _kind(folder, kind)
                theirs, _k = container_cards(root, folder, people_ids)
                cards += theirs
    elif cls == "crm":
        if crm is None:
            raise CompileError("a crm index needs the CRM folder")
        _kind(crm, "crm")
        mine, _k = container_cards(root, crm, people_ids)
        universe, cards = "pc_business", cards + mine
    else:
        if outreach is None:
            raise CompileError("a drafting index needs the outreach folder")
        _kind(outreach, "outreach")
        mine, _k = container_cards(root, outreach, people_ids)
        universe = "pc_outreach"
        cards += mine
        if crm is not None:
            _kind(crm, "crm")
            theirs, _k = container_cards(root, crm, people_ids)
            cards += [c for c in theirs if c["atomic"] in DRAFTING_CRM_TYPES]
    cards.sort(key=lambda c: c["id"])
    for c in cards:
        if ctxcards.card_problem(c):
            raise CompileError("a card did not pass the card schema")
    if len({c["id"] for c in cards}) != len(cards):
        raise CompileError("two cards share an id")
    return {"version": ctxcards.INDEX_VERSION, "class": cls, "universe": universe, "cards": cards,
            "recipes": recipes_for(root, cls)}


def serialize(idx):
    return (json.dumps(idx, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


# ------------------------------------------------------------------------------------------------ writing

def write(root, cls, base, data):
    """Write `data` to this class's place under `base` (atomically, mode 600, a self-ignoring `.gitignore` beside it); every
    directory on the way is created or opened without following a symlink, and an existing symlink, hardlink or special
    file at the target is refused. Returns the path."""
    if cls not in ctxcards.INDEX_DIRS:
        raise CompileError("unknown index class")
    parts, name = ctxcards.INDEX_DIRS[cls], ctxcards.index_name(cls)
    base = os.path.realpath(str(base))
    try:
        dfd = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        raise CompileError("the folder the index belongs in cannot be opened") from None
    tmp = ".%s.%s.tmp" % (name, os.urandom(4).hex())
    made = False
    try:
        for part in parts:
            try:
                os.mkdir(part, 0o755, dir_fd=dfd)
            except FileExistsError:
                pass
            try:
                nfd = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dfd)
            except OSError:
                raise CompileError("%s must be a real directory (not a symlink or a file)" % part) from None
            os.close(dfd)
            dfd = nfd
        try:
            index._ensure_self_ignoring(dfd)
        except index.IndexWriteError as e:
            raise CompileError(str(e)) from None
        try:
            lst = os.lstat(name, dir_fd=dfd)
        except FileNotFoundError:
            lst = None
        if lst is not None and (not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1):
            raise CompileError("%s must be a plain file (no symlink, no hardlink)" % name)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dfd)
        made = True
        try:
            view = memoryview(data)
            while view:
                view = view[os.write(fd, view):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
        made = False
    except OSError:
        raise CompileError("the index could not be written") from None
    finally:
        if made:
            try:
                os.unlink(tmp, dir_fd=dfd)
            except OSError:
                pass
        os.close(dfd)
    return Path(base).joinpath(*parts, name)


def _piece_dir(root, piece_id):
    """The folder of an OPEN registered piece when it is cloned, else None."""
    from . import pieces
    try:
        for p in pieces.load(root):
            if p["id"] == piece_id and not p["seal"]:
                d = Path(root) / p["path"]
                return d if d.is_dir() and not d.is_symlink() else None
    except (ValueError, OSError):
        return None
    return None


def open_pieces(root):
    """{"crm": folder, "outreach": folder} for the open pieces that are cloned AND set up as the right kind of container; a piece
    that is missing, not set up yet, a symlink, or sealed is simply absent (never an error). Only a registered piece with
    `seal: false` is ever returned, so the sealed repo cannot be reached through here."""
    out = {}
    for key, pid, kind in (("crm", "pc_business", "crm"), ("outreach", "pc_outreach", "outreach")):
        d = _piece_dir(root, pid)
        try:
            if d is not None:
                _kind(d, kind)
                out[key] = d
        except CompileError:
            pass                               # a piece that is not set up yet has no cards to add
    return out


def ensure_free(root, people_ids=None):
    """The `free` index, rebuilt in memory and written only when it differs from the stored one (a plain tab has no `eng open`
    to compile it, so the prompt hook calls this when a request is about the workspace). Never raises for a write problem: the
    caller still has the stored index; a compile problem raises CompileError."""
    data = serialize(build(root, "free", people_ids=people_ids, **open_pieces(root)))
    path = Path(root).joinpath(*ctxcards.INDEX_DIRS["free"], ctxcards.index_name("free"))
    try:
        if path.is_file() and not path.is_symlink() and path.read_bytes() == data:
            return path
    except OSError:
        pass
    try:
        return write(root, "free", root, data)
    except CompileError:
        return None


def refresh(root, profile, target, people_ids=None):
    """Rebuild the index of the profile's class and write it where only that profile can read it (`eng open` calls this).
    Returns the path, or None for a profile that has no ctx (research, admin, anything unknown)."""
    if profile not in ctxcards.CLASSES:
        return None
    root, target = Path(root), Path(target)
    if profile == "free":
        return write(root, "free", root, serialize(build(root, "free", people_ids=people_ids, **open_pieces(root))))
    if profile == "room":
        idx = build(root, "room", room=target, people_ids=people_ids, **open_pieces(root))
    elif profile == "crm":
        idx = build(root, "crm", crm=target, people_ids=people_ids)
    else:
        crm = _piece_dir(root, "pc_business")
        try:
            if crm is not None:
                _kind(crm, "crm")
        except CompileError:
            crm = None                         # a CRM that is not set up yet: drafting is blocked on it elsewhere
        idx = build(root, "drafting", outreach=target, crm=crm, people_ids=people_ids)
    return write(root, profile, target, serialize(idx))


def cmd(argv, root, cwd):
    """`eng index ctx [<folder>]`: compile the ctx index of the profile class the folder belongs to (a room, the CRM, the
    outreach piece, or the workspace root for `free`) and write it where only that profile can read it."""
    import sys
    from . import people
    if len(argv) > 1 or any(a.startswith("-") for a in argv):
        print("usage: eng index ctx [<container folder, or the workspace root>]", file=sys.stderr)
        return 2
    target = Path(argv[0] if argv else cwd)
    try:
        try:
            profile = ctxcards.CLASS_OF_KIND[container.marker_kind(target)]
        except container.ContainerError:
            if os.path.realpath(target) != os.path.realpath(root):
                raise CompileError("the folder is not a container (no .bw-container.json) and not the workspace root") from None
            profile = "free"
        path = refresh(root, profile, target, people_ids=people.ids(root))
    except (CompileError, people.PeopleError, ValueError, OSError) as e:
        msg = str(e)
        print("eng index ctx: %s%s" % (msg, "" if "Next:" in msg else ". Next: run it in a container folder or the "
                                       "workspace root"), file=sys.stderr)
        return 1
    print("ctx index (%s) written to %s" % (profile, os.path.relpath(path, target)))
    return 0
