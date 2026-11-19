"""The compiled JSON index (spec 04a; DESIGN 4.2, 6.2): one card per validated record, built at `eng open` and
`eng close` and written to `<container>/.derived/index.json` (gitignored).

Rules this module keeps:
- DETERMINISTIC: no timestamp, no clock, no environment; cards sorted by id; compact JSON; same records give the
  same bytes on any clone.
- TYPED FIELDS ONLY: a card's summary, tags and flags are built from closed enums, dates, ids, booleans and counts
  (`TYPED_FIELDS`). Free prose (a statement, an outcome, a name, evidence, a quote) NEVER reaches a card, because
  an instruction-like line in a card is obeyed by a model unless fenced (DESIGN 6.9).
  NOTE: the formats.md example card ("Requirement: monthly invoice export (need)") puts the free-text statement in
  the summary; this module deliberately does not, and the status block proposes fixing the example.
- ONLY VALIDATED RECORDS: a record with any error-level problem (schema, id, duplicate key, symlink, hardlink,
  forged human-act stamp, a session author) is excluded and reported by path and rule, never by value.
- ATOMIC and SYMLINK-REFUSING write: temp file in the same directory, fsync, rename; `.derived` and `index.json`
  are opened relative to a directory file descriptor with O_NOFOLLOW; an existing symlink or hardlink is refused.
  `.derived/.gitignore` (`*`) keeps derived views out of any repo, whatever that repo's own .gitignore says.
"""
import json
import os
import re
import secrets
import stat
from pathlib import Path

from . import container, records

INDEX_VERSION = 1
SUMMARY_MAX = 140
DERIVED_DIR = ".derived"
INDEX_NAME = "index.json"
CARD_KEYS = ("id", "piece", "scope", "summary", "tags", "tokens", "atomic", "sealed", "digest", "requires",
             "must_know")


class IndexWriteError(ValueError):
    pass


# The ONLY record fields a summary or a tag may read: each is an enum, a date, an id pattern, a boolean or an integer
# in its schema (a test checks this against the schemas). Counts of list fields are derived separately (COUNTED).
TYPED_FIELDS = {
    "requirement": ("kind", "source"),
    "task": ("status", "due"),
    "handoff": (),
    "meeting-prep": ("capture_method",),
    "approval": ("kind",),
    "finding": ("severity",),
    "triage": ("finding", "disposition"),
    "run": ("result",),
    "intake": ("kind", "size", "source"),
    "message": ("step", "purpose", "state"),
    "frame": (),
    "contact": ("stage", "org"),
    "organisation": ("stage",),
    "interaction": ("direction", "channel", "date", "reply_kind"),
    "next-action": ("kind", "due", "done"),
    "consent": ("kind", "basis", "date"),
    "claim": ("source_type", "retrieved"),
    "draft": ("state", "unsubscribe_line"),
    "send-log": ("draft", "date"),
    # spec 07b: typed fields only (the statement, label, summary, reasons and notes never reach a card)
    "source-claim": ("source_type", "retrieved"),
    "option": ("kind",),
    "cost-line": ("line", "payee", "unit", "kind", "as_of"),
    "criteria": ("revision",),
    "recommendation": ("revision", "criteria_revision"),
    "pricing": ("task_class", "quarter"),
    "fetch-allowlist": (),
    # spec 07c: typed fields only (the summary, sentences, reasons and positions never reach a card)
    "package": ("revision", "recommendation_revision"),
    "internal-call": ("needed_by", "blocks_build"),
    "sent": ("kind", "message", "date"),
}
COUNTED = {"handoff": ("human_lines",), "meeting-prep": ("participants",), "draft": ("claims",), "message": ("gaps",),
           "frame": ("stakeholders", "dimensions", "assumptions"), "fetch-allowlist": ("domains",),
           "criteria": ("criteria",), "package": ("facts", "judgements"), "internal-call": ("positions",)}
TAG_FIELDS = {
    "requirement": ("kind",), "task": ("status",), "meeting-prep": ("capture_method",), "approval": ("kind",),
    "finding": ("severity",), "triage": ("disposition",), "run": ("result",), "intake": ("kind",),
    "contact": ("stage",), "organisation": ("stage",), "interaction": ("direction", "channel"),
    "next-action": ("kind",), "consent": ("kind",), "claim": ("source_type",), "draft": ("state",),
    "message": ("purpose", "state"), "source-claim": ("source_type",), "option": ("kind",),
    "cost-line": ("line", "payee", "kind"), "pricing": ("task_class",), "sent": ("kind",),
}
# fields that hold ids of other records (arrays of id patterns, or one id pattern)
REQUIRES = {
    "task": ("depends_on",), "triage": ("finding",), "handoff": ("based_on_handoffs",), "contact": ("org",),
    "interaction": ("contact",), "next-action": ("contact",), "consent": ("contact",),
    "draft": ("contact", "claims"), "send-log": ("draft",), "claim": ("source_input",),
    "source-claim": ("snapshot", "depends_on"), "option": ("claims",), "cost-line": ("option", "claim"),
    "recommendation": ("option", "depends_on"), "package": ("recommendation",), "sent": ("message",),
}
_SAFE_TOKEN = re.compile(r"[A-Za-z0-9_.:+-]{1,40}")
_ID = re.compile(r"[a-z]{2}_[0-9a-f]{8}")


def clip(text, limit=SUMMARY_MAX):
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _tok(value):
    """A typed value as text: booleans and integers as such, strings only if they look like an enum, date or id."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and _SAFE_TOKEN.fullmatch(value):
        return value
    return "?"


def _typed(typ, rec):
    return {f: rec[f] for f in TYPED_FIELDS[typ] if f in rec}


def _counts(typ, rec):
    return {f: len(rec.get(f) or []) for f in COUNTED.get(typ, ())}


def summarize(typ, rec):
    """The card summary: typed fields and counts only (<= 140 characters)."""
    t = {k: _tok(v) for k, v in _typed(typ, rec).items()}
    n = _counts(typ, rec)
    if typ == "requirement":
        s = "Requirement: %s, source %s" % (t["kind"], t["source"])
    elif typ == "task":
        s = "Task: %s, due %s" % (t["status"], t["due"]) if "due" in t else "Task: %s, no due date" % t["status"]
    elif typ == "handoff":
        s = "Handoff: %d human line(s)" % n["human_lines"]
    elif typ == "meeting-prep":
        s = "Meeting prep: %s capture, %d participant(s)" % (t["capture_method"], n["participants"])
    elif typ == "approval":
        s = "Approval: %s" % t["kind"]
    elif typ == "finding":
        s = "Finding: %s" % t["severity"]
    elif typ == "triage":
        s = "Triage: %s of %s" % (t["disposition"], t["finding"])
    elif typ == "run":
        s = "Run: %s" % t["result"]
    elif typ == "intake":
        s = "Input: %s, %s bytes" % (t["kind"], t["size"]) if "size" in t else "Input: %s, no file" % t["kind"]
    elif typ == "frame":
        s = "Frame: %d stakeholder(s), %d dimension(s), %d assumption(s)" % (n["stakeholders"], n["dimensions"],
                                                                           n["assumptions"])
    elif typ == "contact":
        s = "Contact: stage %s, org %s" % (t["stage"], t["org"])
    elif typ == "organisation":
        s = "Organisation: stage %s" % t["stage"]
    elif typ == "interaction":
        s = "Interaction: %s %s on %s" % (t["direction"], t["channel"], t["date"])
        if t.get("reply_kind"):
            s += ", reply %s" % t["reply_kind"]
    elif typ == "next-action":
        s = "Next action: %s due %s, %s" % (t["kind"], t["due"], "done" if rec.get("done") is True else "open")
    elif typ == "consent":
        s = "Consent: %s" % t["kind"]
        if t.get("basis"):
            s += ", basis %s" % t["basis"]
        s += ", %s" % t["date"]
    elif typ == "claim":
        s = "Claim: %s source, retrieved %s" % (t["source_type"], t["retrieved"])
    elif typ == "draft":
        s = "Draft: %s, %d claim(s), unsubscribe line %s" % (t["state"], n["claims"], t["unsubscribe_line"])
    elif typ == "message":
        s = "Message: %s for %s, %s, %d gap(s)" % (t["purpose"], t["step"], t["state"], n["gaps"])
    elif typ == "source-claim":
        s = "Source claim: %s, retrieved %s" % (t["source_type"], t.get("retrieved", "no date"))
    elif typ == "option":
        s = "Option: %s" % t["kind"]
    elif typ == "cost-line":
        s = "Cost line: %s, %s, %s, %s" % (t["line"], t["payee"], t["unit"], t.get("kind", "unlabelled"))
    elif typ == "criteria":
        s = "Criteria: revision %s, %d criterion(s)" % (t["revision"], n["criteria"])
    elif typ == "recommendation":
        s = "Recommendation: revision %s, criteria revision %s" % (t["revision"], t["criteria_revision"])
    elif typ == "pricing":
        s = "Pricing history: %s, %s" % (t["task_class"], t["quarter"])
    elif typ == "fetch-allowlist":
        s = "Fetch allowlist: %d domain(s)" % n["domains"]
    elif typ == "package":
        s = "Package: revision %s, %d fact(s), %d judgement(s)" % (t["revision"], n["facts"], n["judgements"])
    elif typ == "internal-call":
        s = "Internal call: needed by %s, %d position(s), %s the build" % (t["needed_by"], n["positions"],
                                                                         "blocks" if rec.get("blocks_build") is True else "does not block")
    elif typ == "sent":
        s = "Sent: %s on %s" % (t["kind"], t["date"])
    else:  # send-log
        s = "Send log: %s on %s" % (t["draft"], t["date"])
    return clip(s)


def tags_of(typ, rec):
    vals = [_tok(rec[f]) for f in TAG_FIELDS.get(typ, ()) if f in rec]
    return sorted({typ, *[v for v in vals if v != "?"]})


def requires_of(typ, rec):
    out = set()
    for f in REQUIRES.get(typ, ()):
        v = rec.get(f)
        for x in (v if isinstance(v, list) else [v]):
            if isinstance(x, str) and _ID.fullmatch(x):
                out.add(x)
    return sorted(out)


def must_know(typ, rec):
    """Derived from typed fields: a constraint, an unsubscribe, a do-not-contact (never deduped by the shop)."""
    if typ == "requirement":
        return rec.get("kind") == "constraint"
    if typ == "consent":
        return rec.get("kind") in ("unsubscribe", "do-not-contact")
    return False


def _card(info, typ, rid, rec, digest, nbytes):
    return {
        "id": rid, "piece": info.piece, "scope": info.scope, "summary": summarize(typ, rec),
        "tags": tags_of(typ, rec), "tokens": max(1, -(-nbytes // 4)), "atomic": typ, "sealed": info.sealed,
        "digest": "sha256:" + digest, "requires": requires_of(typ, rec), "must_know": must_know(typ, rec),
    }


def build_checked(root, kind=None, people=None, author_of=None, session_emails=None):
    """(index dict, [Problem]). Reads each record once; a record with any error-level problem is left out."""
    info = container.read(root, kind)
    raw = {}
    loaded = records.load_all(root, info.kind, raw=raw)
    problems = records.validate(root, info.kind, people=people, author_of=author_of, session_emails=session_emails,
                                loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    cards = []
    for typ, recs in loaded[0].items():
        for rid, rec in recs.items():
            if os.path.join(records.TYPES[typ]["dir"], rid + ".json") in bad or (typ, rid) not in raw:
                continue
            digest, nbytes = raw[(typ, rid)]
            cards.append(_card(info, typ, rid, rec, digest, nbytes))
    cards.sort(key=lambda c: c["id"])
    return ({"version": INDEX_VERSION, "kind": info.kind, "piece": info.piece, "scope": info.scope,
             "cards": cards}, problems)


def build(root, kind=None, **kw):
    return build_checked(root, kind, **kw)[0]


def serialize(idx):
    return (json.dumps(idx, separators=(",", ":"), ensure_ascii=True) + "\n").encode("ascii")


def _ensure_self_ignoring(dfd):
    """A `.gitignore` of `*` inside `.derived`, so derived views are never committed even in a repo (a sub repo, a
    room) whose own .gitignore knows nothing about them. An existing one is kept; a symlinked one is refused."""
    try:
        lst = os.lstat(".gitignore", dir_fd=dfd)
    except FileNotFoundError:
        fd = os.open(".gitignore", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        try:
            os.write(fd, b"*\n")
        finally:
            os.close(fd)
        return
    if not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
        raise IndexWriteError("%s/.gitignore must be a plain file (no symlink, no hardlink)" % DERIVED_DIR)


def write_atomic(root, name, data):
    """Write `<root>/.derived/<name>` atomically; refuse a symlinked or hardlinked directory or target."""
    root = Path(os.path.realpath(root))
    derived = root / DERIVED_DIR
    try:
        os.mkdir(derived, 0o755)
    except FileExistsError:
        pass
    try:
        dfd = os.open(str(derived), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        raise IndexWriteError("%s must be a real directory (not a symlink or a file)" % DERIVED_DIR) from None
    tmp = ".%s.%s.tmp" % (name, secrets.token_hex(4))
    made = False
    try:
        _ensure_self_ignoring(dfd)
        try:
            lst = os.lstat(name, dir_fd=dfd)
        except FileNotFoundError:
            lst = None
        if lst is not None and (not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1):
            raise IndexWriteError("%s/%s must be a plain file (no symlink, no hardlink)" % (DERIVED_DIR, name))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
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
        try:
            os.fsync(dfd)
        except OSError:
            pass  # the rename is already atomic; syncing the directory entry is best effort
    finally:
        if made:
            try:
                os.unlink(tmp, dir_fd=dfd)
            except OSError:
                pass
        os.close(dfd)
    return derived / name


def write_checked(root, kind=None, **kw):
    """Build and write the index; returns (path, problems). Records with errors are excluded, never fatal."""
    idx, problems = build_checked(root, kind, **kw)
    return write_atomic(root, INDEX_NAME, serialize(idx)), problems


def write(root, kind=None, **kw):
    return write_checked(root, kind, **kw)[0]
