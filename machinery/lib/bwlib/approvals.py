"""Approval digests and staleness (spec 04b; DESIGN 4.2 "human-act records carry an `inputs_digest` and go stale when
inputs change"). Pure reads: nothing here writes.

- attest: the digest of the gate's inputs (`GATE_INPUTS`, default the requirements roll-up of the room); CURRENT while it
  still equals the stored one, STALE as soon as an input changes. Later specs register their gate's own inputs.
- pack: the digest of every file under `deliverables/<slug>/` (names and bytes); a changed, added, renamed or deleted
  file makes it STALE. `PACK_CHECKS` is the seam where 07b/07c register the send-time re-checks (price age, G6/G7).
- exception: ACTIVE for 7 days from its provenance time, then EXPIRED (the absent person's acknowledgement is 07c).
- sign (a review-branch merge): RECORDED; it is history, not a claim about current inputs.
Staleness is computed on every read and never stored.
"""
import datetime as dt
import hashlib
import os
import re
import stat
from pathlib import Path

from . import clock, gates, records

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
EXCEPTION_DAYS = 7
MAX_PACK_FILES = 500
MAX_PACK_BYTES = 50 * 1024 * 1024
PACK_CHECKS = []   # callables (container root, slug) -> [problem strings]; a non-empty answer blocks `--pack`
GATE_INPUTS = {}   # gate id -> callable (container root) -> digest; a gate with no entry uses the requirements digest


class ApprovalError(ValueError):
    pass


def text_digest(*parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(str(p).encode("utf-8"))
        h.update(b"\0")
    return "sha256:" + h.hexdigest()


def gate_inputs_digest(root, gate):
    fn = GATE_INPUTS.get(gate)
    return fn(root) if fn else records.requirements_digest(root)


def _hash_file(path, st):
    if st.st_nlink > 1:
        raise ApprovalError("a pack file is a hardlink (not allowed)")
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fst = os.fstat(fd)
        if (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino) or not stat.S_ISREG(fst.st_mode):
            raise ApprovalError("a pack file changed while it was being read")
        h = hashlib.sha256()
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            h.update(chunk)
        return h.hexdigest(), st.st_size
    finally:
        os.close(fd)


def pack_digest(root, slug):
    """sha256 over the sorted (relative path, file hash) pairs of `deliverables/<slug>`. Refuses a missing or empty
    pack, a symlink, a hardlink, a special file, too many files or too many bytes."""
    if not (isinstance(slug, str) and SLUG.fullmatch(slug)):
        raise ApprovalError("a pack name is lowercase letters, digits and hyphens")
    base = Path(root) / "deliverables" / slug
    try:
        st = os.lstat(base)
    except OSError:
        raise ApprovalError("there is no such pack folder under deliverables/") from None
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise ApprovalError("the pack must be a real folder (no symlink)")
    entries, total = [], 0

    def walk(rel):
        nonlocal total
        for name in sorted(os.listdir(base / rel if rel else base)):
            r = "%s/%s" % (rel, name) if rel else name
            s = os.lstat(base / r)
            if stat.S_ISLNK(s.st_mode):
                raise ApprovalError("a symlink inside a pack is not allowed")
            if stat.S_ISDIR(s.st_mode):
                walk(r)
            elif stat.S_ISREG(s.st_mode):
                if len(entries) >= MAX_PACK_FILES:
                    raise ApprovalError("the pack has too many files")
                digest, size = _hash_file(base / r, s)
                total += size
                if total > MAX_PACK_BYTES:
                    raise ApprovalError("the pack is too large")
                entries.append((r, digest))
            else:
                raise ApprovalError("a special file inside a pack is not allowed")
    walk("")
    if not entries:
        raise ApprovalError("the pack folder is empty")
    h = hashlib.sha256(b"pack-v1\n")
    for r, d in sorted(entries):
        h.update(r.encode("utf-8", "surrogateescape") + b"\0" + d.encode() + b"\n")
    return "sha256:" + h.hexdigest()


def _at(rec):
    try:
        return dt.datetime.strptime(rec["provenance"]["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except (KeyError, ValueError):
        return None


def state_of(root, rec, now):
    kind, subject = rec["kind"], rec["subject"]
    if kind == "attest":
        if not gates.GATE_ID.fullmatch(subject):
            return "UNKNOWN"
        return "CURRENT" if gate_inputs_digest(root, subject) == rec["inputs_digest"] else "STALE"
    if kind == "pack":
        try:
            return "CURRENT" if pack_digest(root, subject) == rec["inputs_digest"] else "STALE"
        except (ApprovalError, OSError):
            return "STALE"
    if kind == "exception":
        at = _at(rec)
        if at is None:
            return "UNKNOWN"
        return "ACTIVE" if now < at + dt.timedelta(days=EXCEPTION_DAYS) else "EXPIRED"
    return "RECORDED"


def evaluate(root, recs=None, now=None):
    """[{id, kind, subject, state}] for the room's approvals, oldest first. `recs` is an optional {id: record} of
    VALIDATED approvals (the caller already read them); otherwise they are read here."""
    if recs is None:
        recs = records.load_all(root, "room")[0]["approval"]
    now = now or clock.now()
    out = []
    for rid, r in sorted(recs.items(), key=lambda kv: (kv[1]["created"], kv[0])):
        out.append({"id": rid, "kind": r["kind"], "subject": r["subject"], "state": state_of(root, r, now)})
    return out
