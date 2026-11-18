"""The client registry: one file per room, INSIDE the sealed repo, the only place names live (spec 07a; DESIGN 2.1, 8.1).

`<sealed>/registry/rooms/<rm_id>.yaml` holds JSON content (ADR 0001): the room id, aliases, domains, canaries, owner,
partner, sensitivity, reuse ceiling, `raw_policy`, storage, tags, `referenceable`, `synthetic` and the optional
`contract_ref` and `letter_ref`. Everything that reads it does so AS THE HUMAN (an unsandboxed terminal verb or hook);
no room profile can read it (policy: the registry is denied to every room session).

G0 ("the setup gate") is a pure function of one entry: `g0` returns (failures, warnings). `contract_ref` and `letter_ref`
are warnings for a synthetic room and while `eng new` creates a room, and a block at the gate for a real room (spec 07d). Messages name fields and rules, NEVER values (a value may be a
client's name).
"""
import json
import os
import re
import secrets
import stat
import unicodedata
from pathlib import Path

import jsonload
import schemacheck

from . import container

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "room.schema.json"
ROOM_ID = container.ROOM_ID
MAX_BYTES = 64 * 1024
# reuse levels L2 and L3 stay disabled until counsel sets k and n (blueprint 9): the schema enum does not list them
SENSITIVITY = ("normal", "high")
REUSE_CEILINGS = ("none", "L0", "L1")
RAW_POLICIES = ("summaries-only", "raw-allowed")
STORAGE = ("in-repo", "sibling-repo")


class RoomError(ValueError):
    pass


def norm(text):
    """Case, width, invisible characters and spacing folded: how aliases are compared everywhere."""
    t = unicodedata.normalize("NFKC", str(text))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", t.casefold()).strip()


_LABEL = re.compile(r"[a-z0-9\u00a1-\uffff](?:[a-z0-9\u00a1-\uffff-]*[a-z0-9\u00a1-\uffff])?")


def normalise_domain(raw):
    """The bare, lower-case domain the client check can match (it looks for the domain anywhere in a header, subdomains
    included). Benign spellings are normalised: a leading `@` or `*.`, a scheme, a path, a query, a port, a user or mail
    local part, a trailing dot, case, width. Anything that could never match (no dot, an empty or over-long label, a
    space, a control or invisible character, an underscore) raises RoomError. Messages never echo the value."""
    t = str(raw).strip(" ")
    if any(unicodedata.category(c) in ("Cc", "Cf") for c in t):
        raise RoomError("a client domain holds a control or invisible character")
    t = unicodedata.normalize("NFKC", t).lower()
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.split(r"[/?#]", t, maxsplit=1)[0]
    t = t.rsplit("@", 1)[-1]
    t = re.sub(r":[0-9]{1,5}$", "", t)
    t = t.lstrip("*").lstrip(".").rstrip(".")
    labels = t.split(".")
    if len(labels) < 2 or any(not _LABEL.fullmatch(lab) or len(lab) > 63 for lab in labels):
        raise RoomError("a client domain must be a bare domain name with at least one dot, such as example.org")
    try:
        ascii_form = t.encode("idna").decode("ascii")
    except UnicodeError:
        raise RoomError("a client domain is not a valid internationalised domain name") from None
    if len(ascii_form) > 253:
        raise RoomError("a client domain is too long")
    return t


def _safe(msg):
    return re.sub(r"unexpected property '.*'", "unexpected property", msg)


def _field(path):
    return path.replace("$", "", 1).lstrip(".") or "(entry)"


def validate_entry(data):
    """Problems (strings that name the field and the rule, never a value) with one parsed registry entry."""
    if not isinstance(data, dict):
        return ["entry: must be a JSON object"]
    out = []
    for e in schemacheck.validate(data, jsonload.load(SCHEMA)):
        where, _, rule = e.partition(": ")
        out.append("%s: %s" % (_field(where), _safe(rule)))
    if out:
        return out
    if not ROOM_ID.fullmatch(data["room"]):
        out.append("room: does not match the required pattern")
    for f in ("aliases", "canaries"):
        vals = data[f]
        if not vals or not all(isinstance(v, str) and v.strip() for v in vals):
            out.append("%s: at least one non-blank value is required" % f)
    for f in ("aliases", "domains", "canaries", "tags"):
        vals = data.get(f, [])
        if any(not isinstance(v, str) or not v.strip() for v in vals):
            out.append("%s: values must be non-blank text" % f)
    seen = set()
    for i, d in enumerate(data.get("domains", [])):
        try:
            canon = normalise_domain(d)
        except RoomError:
            canon = None
        if canon is None or canon != d:
            # a stored domain the client check cannot match silently turns that check off for the room
            out.append("domains[%d]: must be a bare lower-case domain such as example.org (a name the client check can match)" % i)
        elif canon in seen:
            out.append("domains[%d]: duplicate domain" % i)
        else:
            seen.add(canon)
    return out


def g0(entry, people=None, creating=False):
    """(failures, warnings) of the setup gate for one entry (None = no readable entry). `creating` is `eng new` checking its
    own answers: the engagement letter may not exist yet, so the two references only warn then (07d blocks at the gate, later)."""
    if entry is None:
        return (["registry: no readable registry entry for this room (the sealed repo's registry/rooms folder)"], [])
    fail = validate_entry(entry)
    if fail:
        return fail, []
    owner, partner = entry["owner"], entry["partner"]
    if owner == partner:
        fail.append("partner: must be a different person from the owner")
    if people is not None:
        for f in ("owner", "partner"):
            if entry[f] not in people:
                fail.append("%s: is not a registered person" % f)
    if not entry["tags"]:
        fail.append("tags: at least one tag is required")
    warn = []
    for f in ("contract_ref", "letter_ref"):
        if not str(entry.get(f, "")).strip():
            if entry.get("synthetic") is True or creating:
                warn.append("%s is not set yet (a warning for a synthetic room and while a room is being created; a block for a real room at the gate, spec 07d)" % f)
            else:   # a room that is not marked synthetic holds real work: no engagement letter on file, no setup (07d)
                fail.append("%s: is not set. A real room needs its contract and its engagement letter on file. Next: set it "
                            "in the room's registry entry in the sealed repo (a reference, never the document)" % f)
    return fail, warn


# ------------------------------------------------------------------------------------------------ files

def entry_path(sealed, room):
    if not isinstance(room, str) or not ROOM_ID.fullmatch(room):
        raise RoomError("not a room id")
    return Path(sealed) / "registry" / "rooms" / ("%s.yaml" % room)


def _plain_file(path):
    try:
        lst = os.lstat(path)
    except OSError:
        raise RoomError("the registry entry cannot be read") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_BYTES:
        raise RoomError("the registry entry must be a plain file of reasonable size (no symlink, no hardlink)")


def load_entry(sealed, room):
    """The parsed entry. Refuses a symlink, a hardlink, a duplicate key and an entry whose `room` is not its file name.
    It does NOT require the entry to be complete (G0 judges that)."""
    path = entry_path(sealed, room)
    _plain_file(path)
    try:
        data = jsonload.load(path)
    except (OSError, ValueError):
        raise RoomError("the registry entry is not valid JSON (or has a duplicate key)") from None
    if not isinstance(data, dict) or data.get("room") != room:
        raise RoomError("the registry entry does not match its file name")
    return data


def entry_for_room(room_dir):
    """The entry beside a room folder (`<sealed>/registry/rooms/<room>.yaml`), None when the folder has no registry next to
    it (a loose fixture), RoomError when it has one that is unreadable."""
    room_dir = Path(room_dir)
    registry = room_dir.parent / "registry" / "rooms"
    if not os.path.lexists(registry):
        return None
    if not ROOM_ID.fullmatch(room_dir.name):
        return None
    if not os.path.lexists(entry_path(room_dir.parent, room_dir.name)):
        raise RoomError("the registry has no entry for this room")
    return load_entry(room_dir.parent, room_dir.name)


def _registry_dir(sealed):
    d = Path(sealed) / "registry" / "rooms"
    for part in (Path(sealed) / "registry", d):
        try:
            st = os.lstat(part)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise RoomError("the registry folder must be a real directory (no symlink)")
    return d


def write_entry(sealed, entry):
    """Validate, then create `registry/rooms/<id>.yaml` exclusively (never overwrites). Leaves nothing on failure."""
    problems = validate_entry(entry)
    if problems:
        raise RoomError("the registry entry is invalid: %s" % "; ".join(problems))
    d = _registry_dir(sealed)
    d.mkdir(parents=True, exist_ok=True)
    _registry_dir(sealed)
    final = d / ("%s.yaml" % entry["room"])
    try:
        fd = os.open(str(final), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except FileExistsError:
        raise RoomError("a registry entry for this room already exists (never overwritten)") from None
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps(entry, indent=1, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        try:
            os.unlink(final)
        except OSError:
            pass
        raise
    return final


def all_entries(sealed):
    """{room: parsed entry} for every registry file (fails closed on anything odd)."""
    d = Path(sealed) / "registry" / "rooms"
    out = {}
    if not os.path.lexists(d):
        return out
    _registry_dir(sealed)
    for f in sorted(d.iterdir(), key=lambda p: p.name):
        if f.name.startswith("."):
            continue
        m = re.fullmatch(r"(rm_[0-9a-f]{4,8})\.yaml", f.name)
        if not m:
            raise RoomError("an entry in the registry is not a plain rm_<id>.yaml file")
        out[m.group(1)] = load_entry(sealed, m.group(1))
    return out


def _domain_key(text):
    """A domain compared in its canonical form when it has one (so a dead spelling still collides with the live one)."""
    try:
        return normalise_domain(text)
    except RoomError:
        return norm(text)


def collisions(sealed, aliases, domains=(), canaries=(), exclude=None):
    """Rooms (sorted ids) that already use one of these aliases, domains or canaries, compared folded. An alias that two
    rooms share would make `eng open` ambiguous and the misfile guard wrong."""
    want = {"aliases": {norm(a) for a in aliases if norm(a)}, "domains": {_domain_key(a) for a in domains if _domain_key(a)},
            "canaries": {norm(a) for a in canaries if norm(a)}}
    hits = set()
    for room, e in all_entries(sealed).items():
        if room == exclude:
            continue
        for key, wanted in want.items():
            keyf = _domain_key if key == "domains" else norm
            if wanted & {keyf(v) for v in e.get(key, []) if isinstance(v, str)}:
                hits.add(room)
    return sorted(hits)


def new_room_id(sealed, hexgen=None, attempts=100):
    """`rm_<8 hex>`, opaque and random, free as a folder and as a registry entry."""
    hexgen = hexgen or (lambda: secrets.token_hex(4))
    for _ in range(attempts):
        rid = "rm_%s" % hexgen()
        if not ROOM_ID.fullmatch(rid):
            continue
        if os.path.lexists(Path(sealed) / rid) or os.path.lexists(entry_path(sealed, rid)):
            continue
        return rid
    raise RoomError("could not allocate a free room id")
