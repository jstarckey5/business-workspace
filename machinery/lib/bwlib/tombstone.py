"""Tombstones and their per-machine salt (spec 08a; DESIGN 8.2).

A tombstone says "this was erased here" without keeping the data: a record in `brain/tombstones/` of the MAIN repo with
SALTED HASHES only (HMAC-SHA256, the key being a per-machine secret). The salt lives in the per-machine config directory,
OUTSIDE every repository and denied to every model profile (a salt kept in a repo makes a dictionary attack on a hash of a
name or an address trivial). It is created once at first use, mode 0600, and never overwritten.

Honest limits, reported as design findings in the 08a status block (and specs/NEXT.md N-08a-1):
- the salt is PER MACHINE, so a tombstone can be recognised only on the machine that made it (the second operator's
  machine holds a different salt: `foreign` counts those, and `eng doctor`, `eng status`, `eng open`, the board and the
  verbs that create a salt or import mail all SAY so); suppression across two operators needs the salt shared by hand
  (copy the file, mode 600, never through a repository). A salt-independent key was NOT built: anything that survives the
  loss of a per-machine secret is either a stored name or address or a hash under a key kept next to the data;
- what the erased contact WAS (`suppression`: none, unsubscribe or do-not-contact) is recorded in the tombstone, so a
  re-added contact comes back suppressed; a tombstone that does not say is treated as do-not-contact (fail safe);
- a hash of a low-entropy value (a name, an address) is only as safe as the salt: anyone holding the salt can test guesses;
- whether keeping such a hash after an erasure is lawful is for counsel (O-4).

Nothing here prints a value. Messages name the rule and end with `Next:`.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import unicodedata
from pathlib import Path

import jsonload
import schemacheck

from . import clock, paths, records

SALT_NAME = "tombstone-salt"
MIN_SALT = 16
SALT_HEX = re.compile(r"[0-9a-f]{64}")
KINDS = ("name", "address", "thread", "title")        # what a digest is OF (also the domain separator of the HMAC)
RECORD_KINDS = ("contact", "thread")                   # what a tombstone is FOR
SUBJECT = {"contact": re.compile(r"ct_[0-9a-f]{8}"), "thread": re.compile(r"ix_[0-9a-f]{8}")}
DIGEST = re.compile(r"hmac-sha256:[0-9a-f]{64}")
PERSON = re.compile(r"[a-z][a-z0-9-]{1,31}")
FILE = re.compile(r"ts_[0-9a-f]{8}\.json")
REL_DIR = "brain/tombstones"
SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "tombstone.schema.json"
MAX_BYTES = 64 * 1024
IGNORED = ("README.md", ".gitkeep")


class TombstoneError(ValueError):
    pass


def _err(msg, nxt):
    return TombstoneError("%s. Next: %s" % (msg, nxt))


# ------------------------------------------------------------------------------------------------------- the salt

def _dir(config_dir):
    return Path(config_dir) if config_dir else paths.config_dir()


def read_salt(config_dir=None):
    """The salt (bytes), or None when there is none. Refuses a symlink, a file other users can read, or a malformed one:
    a salt that others can read is not a secret."""
    f = _dir(config_dir) / SALT_NAME
    try:
        fd = os.open(str(f), os.O_RDONLY | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    except OSError:
        raise _err("the tombstone salt cannot be opened (a symlink, or no permission)",
                   "remove the %s file in the per-machine config directory yourself and run the verb again" % SALT_NAME) from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise _err("the tombstone salt is not a regular file", "remove it yourself and run the verb again")
        if st.st_mode & 0o077:
            raise _err("the tombstone salt can be read by other users, so it is not a secret",
                       "chmod 600 on the %s file in the per-machine config directory" % SALT_NAME)
        raw = os.read(fd, 256).decode("ascii", "replace").strip()
    finally:
        os.close(fd)
    if not SALT_HEX.fullmatch(raw):
        raise _err("the tombstone salt is malformed", "remove the file yourself (tombstones made with it can then no longer "
                   "be recognised) and run the verb again")
    return bytes.fromhex(raw)


def ensure_salt(config_dir=None):
    """The salt, created (0600, exclusive, never overwriting) when missing. Only a terminal verb calls this."""
    d = _dir(config_dir)
    existing = read_salt(d)
    if existing is not None:
        return existing
    os.makedirs(d, mode=0o700, exist_ok=True)
    f = d / SALT_NAME
    try:
        fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        again = read_salt(d)                                  # a parallel run made it first
        if again is None:
            raise _err("the tombstone salt could not be created", "run ./setup.sh to repair the install") from None
        return again
    with os.fdopen(fd, "w") as fh:
        fh.write(secrets.token_hex(32) + "\n")
    return read_salt(d)


# ---------------------------------------------------------------------------------------------------- the digests

def normalize(kind, value):
    if kind not in KINDS:
        raise _err("not a known digest kind", "use one of %s" % ", ".join(KINDS))
    t = unicodedata.normalize("NFKC", str(value))
    if kind in ("name", "title"):
        t = re.sub(r"\s+", " ", t.casefold()).strip()
    elif kind == "address":
        t = t.strip().lower()
    else:
        t = t.strip()
    if not t:
        raise _err("there is nothing to hash (the value is empty)", "check the value")
    return t


def _check_salt(salt):
    if not isinstance(salt, (bytes, bytearray)) or len(salt) < MIN_SALT:
        raise _err("the salt is too short to be a secret", "run the verb again (it creates a proper one)")


def digest(salt, kind, value):
    """`hmac-sha256:<hex>`: keyed by the salt, separated by kind, over the normalised value."""
    _check_salt(salt)
    msg = kind.encode("ascii") + b"\0" + normalize(kind, value).encode("utf-8")
    return "hmac-sha256:" + hmac.new(bytes(salt), msg, hashlib.sha256).hexdigest()


def salt_id(salt):
    """Eight hex characters that say WHICH salt made a tombstone without revealing it."""
    _check_salt(salt)
    return hashlib.sha256(b"bw-salt-id\0" + bytes(salt)).hexdigest()[:8]


# ----------------------------------------------------------------------------------------------------- the files

def _schema():
    return jsonload.load(SCHEMA)


SUPPRESSIONS = ("none", "unsubscribe", "do-not-contact")


def write(root, kind, subject, digests, salt, person, suppression=None):
    """Write `<root>/brain/tombstones/ts_<8 hex>.json`; validated BEFORE anything is created. Returns its Path.
    `suppression` (contact tombstones): what the erased contact was, so a re-added one comes back suppressed."""
    if suppression is not None and (kind != "contact" or suppression not in SUPPRESSIONS):
        raise _err("a suppression is recorded for a contact tombstone and is one of %s" % ", ".join(SUPPRESSIONS),
                   "check the arguments")
    if kind not in RECORD_KINDS:
        raise _err("a tombstone is for a contact or a thread", "use kind contact or thread")
    if not (isinstance(subject, str) and SUBJECT[kind].fullmatch(subject)):
        raise _err("the subject is not an opaque id of that kind", "check the id")
    if not (isinstance(digests, list) and digests and all(isinstance(x, str) and DIGEST.fullmatch(x) for x in digests)):
        raise _err("a tombstone needs one or more salted digests", "build them with tombstone.digest")
    if not (isinstance(person, str) and PERSON.fullmatch(person)):
        raise _err("the person is not a person id", "run the verb from a clone with a registered identity")
    rec = {"created": clock.today_iso(), "kind": kind, "subject": subject, "digests": sorted(set(digests)),
           "salt_id": salt_id(salt), "person": person}
    if suppression is not None:
        rec["suppression"] = suppression
    try:
        d = records.ensure_plain_dir(root, REL_DIR)
    except (records.RecordError, OSError) as e:
        raise _err("the tombstone folder is not a plain directory (%s)" % type(e).__name__,
                   "restore brain/tombstones from version control; a link is never followed") from None
    for _ in range(100):
        rid = "ts_%s" % secrets.token_hex(4)
        probe = dict(rec, id=rid)
        errs = schemacheck.validate(probe, _schema())
        if errs:
            raise _err("the tombstone is invalid (%s)" % "; ".join(re.sub(r"unexpected property '.*'", "unexpected property", e)
                                                                    for e in errs), "check the arguments")
        final = d / (rid + ".json")
        try:
            fd = os.open(str(final), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        except FileExistsError:
            continue
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(json.dumps(probe, indent=1, sort_keys=True) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        except BaseException:
            try:
                os.unlink(final)
            except OSError:
                pass
            raise
        return final
    raise _err("could not allocate a free tombstone id", "run the verb again")


def load_all(root):
    """([validated tombstones sorted by id], [problems as strings naming the file and the rule, never a value])."""
    root = Path(root)
    d = root / REL_DIR
    out, problems = [], []
    try:
        lst = os.lstat(d)
    except FileNotFoundError:
        return out, problems
    except OSError:
        return out, ["%s: cannot be read" % REL_DIR]
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISDIR(lst.st_mode):
        return out, ["%s: must be a plain directory (a link is never followed)" % REL_DIR]
    schema = _schema()
    for p in sorted(d.iterdir(), key=lambda x: x.name):
        if p.name in IGNORED:
            continue
        rel = "%s/%s" % (REL_DIR, p.name)
        if not FILE.fullmatch(p.name):
            problems.append("%s: unexpected file" % rel)
            continue
        try:
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1 or st.st_size > MAX_BYTES:
                problems.append("%s: not a plain tombstone file (no link, no hardlink, small)" % rel)
                continue
            fd = os.open(str(p), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                data = jsonload.loads(os.read(fd, MAX_BYTES + 1))
            finally:
                os.close(fd)
        except (OSError, ValueError):
            problems.append("%s: not a valid JSON tombstone" % rel)
            continue
        errs = schemacheck.validate(data, schema)
        if errs or data.get("id") != p.stem:
            problems.append("%s: %s" % (rel, "; ".join(re.sub(r"unexpected property '.*'", "unexpected property", e)
                                                         for e in errs) or "id must equal the file name"))
            continue
        out.append(data)
    return out, problems


def hits(root, salt, kind, value):
    """Ids of the tombstones made with THIS salt that hold the digest of `value`."""
    want, sid = digest(salt, kind, value), salt_id(salt)
    return [t["id"] for t in load_all(root)[0] if t["salt_id"] == sid and want in t["digests"]]


def foreign(root, salt):
    """How many tombstones were made with another machine's salt (this machine cannot recognise them)."""
    sid = salt_id(salt)
    return sum(1 for t in load_all(root)[0] if t["salt_id"] != sid)


# --------------------------------------------------------------------------------------------------- the view

class View:
    """The tombstones as THIS machine can read them: `records` (all valid ones), `problems` (files that are not valid
    tombstones, by path and rule), `salt` (or None) and what follows from it. `foreign` counts the tombstones made with
    another salt, or all of them when this machine has none or cannot use its own: they cannot be recognised here."""

    def __init__(self, recs, problems, salt, salt_error=None):
        self.records, self.problems, self.salt, self.salt_error = list(recs), list(problems), salt, salt_error
        self.total = len(self.records)
        sid = salt_id(salt) if salt else None
        self.usable = [t for t in self.records if sid and t["salt_id"] == sid]
        self.foreign = self.total - len(self.usable)

    def match_contact(self, name, addresses):
        """The usable CONTACT tombstones whose digests include this name or any of these addresses."""
        if not self.usable:
            return []
        want = set()
        for kind, value in [("name", name)] + [("address", a) for a in addresses or ()]:
            try:
                want.add(digest(self.salt, kind, value))
            except TombstoneError:
                continue                                    # an empty name or address matches nothing
        return [t for t in self.usable if t["kind"] == "contact" and want & set(t["digests"])]

    def hits(self, kind, value):
        if not self.usable:
            return []
        want = digest(self.salt, kind, value)
        return [t["id"] for t in self.usable if want in t["digests"]]

    def note(self):
        """One loud sentence when some tombstones cannot be recognised here, else None. It ends with `Next:`."""
        if not self.foreign:
            return None
        why = (" (%s)" % self.salt_error) if self.salt_error else ""
        return ("%d of %d tombstone(s) were made with another salt (or this machine has none)%s, so an erased contact "
                "that is re-added and a thread marked as a client cannot be recognised on this machine. Next: copy the "
                "tombstone-salt file from the machine that made them into this machine's per-machine config directory "
                "(mode 600, never through a repository), or accept that they cannot be checked here"
                % (self.foreign, self.total, why))


def view(root, config_dir=None):
    """The tombstones under `root` with this machine's salt (read only: it never creates a salt)."""
    recs, problems = load_all(root)
    try:
        salt, err = read_salt(config_dir), None
    except TombstoneError:
        salt, err = None, "the salt file cannot be used"
    return View(recs, problems, salt, err)


def view_from(root, salt):
    """The same with a salt the caller already holds (or None)."""
    recs, problems = load_all(root)
    return View(recs, problems, salt)


def ensure_salt_noting(config_dir, root):
    """(salt, note): `ensure_salt`, plus a loud note when tombstones exist that this machine's salt cannot check (a salt
    that was just created, regenerated or lost does not silently make earlier tombstones invisible). The note repeats for as
    long as the condition holds; it is empty otherwise."""
    salt = ensure_salt(config_dir)
    v = view_from(root, salt)
    if not v.foreign:
        return salt, ""
    return salt, ("note: %d earlier tombstone(s) were made with another salt and can no longer be checked on this machine: "
                  "a re-added erased contact and a thread marked as a client will not be recognised. Next: restore the "
                  "tombstone-salt file that made them (from a backup, or the other operator's machine; mode 600, never "
                  "through a repository), or accept that they cannot be checked here" % v.foreign)


def existing(root, salt, subject):
    """Ids of the tombstones for this subject made with THIS salt (a re-run of an interrupted erasure reuses it)."""
    sid = salt_id(salt)
    return [t["id"] for t in load_all(root)[0] if t["subject"] == subject and t["salt_id"] == sid]
