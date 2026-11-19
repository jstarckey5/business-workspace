"""Record system: opaque ids, schemas, validate (spec 04a). JSON only in slice 1a (ADR 0001).

Error messages name the file and the rule, NEVER the record's values (they may be client text).
"""
import datetime
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

import jsonload
import schemacheck

from . import clock, container, crm

MAX_RECORD_BYTES = 256 * 1024
DATE_FIELDS = ("created", "due", "date", "retrieved", "as_of")
QUOTE_WORD_CAP = 60
QUOTE_SPAN_MAX_LINES = 20   # a personal-data requirement points at 1 to 20 lines of its input

# name -> prefix, directory (relative to the container), container kinds, human-act, allowed provenance verbs
TYPES = {
    "requirement": dict(prefix="rq", dir="records/requirements", kinds=("room",), human_act=False),
    "task": dict(prefix="tk", dir="records/tasks", kinds=("room",), human_act=False),
    "handoff": dict(prefix="ho", dir="records/handoffs", kinds=("room", "crm", "outreach"), human_act=False),
    # an ordinary note about one meeting (who, how captured). CR-4: it has no consent role and no gate reads it; recording
    # consent is noted only at `eng approve` (its record shape is open, specs/NEXT.md N-CR4-1)
    "meeting-prep": dict(prefix="mp", dir="records/meeting-prep", kinds=("room",), human_act=False),
    # the frame playbook's structured output; client text lives in it, so cards and STATUS never print it
    "frame": dict(prefix="fr", dir="records/frames", kinds=("room",), human_act=False),
    "approval": dict(prefix="ap", dir="records/approvals", kinds=("room",), human_act=True,
                     verbs=("eng approve", "eng approve --attest", "eng approve --pack", "eng approve --exception")),
    # DESIGN 2.6: runs/ is a machine-written, terminal-created path (the runner stamps it)
    "run": dict(prefix="rn", dir="records/runs", kinds=("room",), human_act=True, verbs=("runner",)),
    # provenance of filed material: a plain record, NOT a human act; written only by `eng intake` (internal)
    "intake": dict(prefix="in", dir="inputs/provenance", kinds=("room", "outreach"), human_act=False, internal=True),
    # a draft client message at any step (CR-17): typed fields; the body is `messages/<id>.md`. A person reviews and sends it; no
    # record here can say it was sent (the `sent` act is a human-act record, spec 07c)
    "message": dict(prefix="ms", dir="messages", kinds=("room",), human_act=False, body_ext=(".md",)),
    "finding": dict(prefix="fd", dir="records/findings", kinds=("room",), human_act=False),
    "triage": dict(prefix="tr", dir="records/triage", kinds=("room",), human_act=False),
    "contact": dict(prefix="ct", dir="contacts", kinds=("crm",), human_act=False),
    "organisation": dict(prefix="og", dir="organisations", kinds=("crm",), human_act=False),
    "interaction": dict(prefix="ix", dir="interactions", kinds=("crm",), human_act=False),
    "next-action": dict(prefix="na", dir="next-actions", kinds=("crm",), human_act=False),
    "consent": dict(prefix="cs", dir="consent", kinds=("crm",), human_act=True, verbs=("eng approve --consent",)),
    # a claim is a fact about a PROSPECT with its source: it lives under prospect-research/, which is in the outreach B' set (09a)
    "claim": dict(prefix="cl", dir="prospect-research/claims", kinds=("outreach",), human_act=False),
    "draft": dict(prefix="dr", dir="drafts", kinds=("outreach",), human_act=False, body_ext=(".md",)),
    "send-log": dict(prefix="sl", dir="send-log", kinds=("outreach",), human_act=True, verbs=("eng approve --sent",)),
    # spec 07b: the options and price step. A room claim is a SEPARATE type from the prospect `claim` above (one directory per
    # type here); both hold a source and a quote, and the room's class (A to D) is derived by `optionsmodel`, never stored.
    "source-claim": dict(prefix="sc", dir="records/claims", kinds=("room",), human_act=False),
    "option": dict(prefix="op", dir="records/options", kinds=("room",), human_act=False),
    "cost-line": dict(prefix="cx", dir="records/cost-lines", kinds=("room",), human_act=False),
    "criteria": dict(prefix="cr", dir="records/criteria", kinds=("room",), human_act=False),
    "recommendation": dict(prefix="rc", dir="records/recommendations", kinds=("room",), human_act=False),
    # the anonymous pricing history (CR-11): lives in bw-business, filled by hand until the relay verb is built (specs/later.md)
    "pricing": dict(prefix="pr", dir="pricing", kinds=("crm",), human_act=False),
    # the domains a research fetch may reach, confirmed by a person at a terminal (`eng approve --domains`)
    "fetch-allowlist": dict(prefix="fa", dir="records/allowlists", kinds=("room",), human_act=True,
                            verbs=("eng approve --domains",)),
    # spec 07c: the trust step. The package SOURCE (the proposal is rendered from it by eng close), a disagreement between the
    # developers, and the record that a person SENT a client message (CR-17). There is no client-event: the client's decision is
    # not recorded (CR-13).
    "package": dict(prefix="pk", dir="records/packages", kinds=("room",), human_act=False),
    "internal-call": dict(prefix="ic", dir="records/internal-calls", kinds=("room",), human_act=False),
    "sent": dict(prefix="st", dir="records/sent", kinds=("room",), human_act=True, verbs=("eng approve --sent",)),
}
PREFIXES = {t["prefix"] for t in TYPES.values()}
SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas" / "records"


class RecordError(ValueError):
    pass


@dataclass(frozen=True)
class Problem:
    level: str  # error | warn | stale
    path: str
    message: str
    # True: the record named by `path` is itself untrustworthy, so derived views (index, status) leave it out.
    # False: a relation between records is wrong (a cycle, a dangling reference, contradictory triage); the records
    # stay visible so the board can show the problem instead of hiding the records that cause it.
    blocks: bool = True


def new_id(directory, prefix, hexgen=None, attempts=100):
    """Allocate `<prefix>_<8 hex>` by exclusive-creating `<directory>/<id>.json`; retry on collision."""
    if prefix not in PREFIXES:
        raise RecordError("unknown record prefix")
    hexgen = hexgen or (lambda: secrets.token_hex(4))
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for _ in range(attempts):
        rid = "%s_%s" % (prefix, hexgen())
        try:
            fd = os.open(str(directory / (rid + ".json")), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except FileExistsError:
            continue
        os.close(fd)
        return rid
    raise RecordError("could not allocate a free id")


_schemas = {}


def _schema(name):
    if name not in _schemas:
        _schemas[name] = jsonload.load(SCHEMA_DIR / ("%s.schema.json" % name))
    return _schemas[name]


def _scan(root, kind):
    """Yield (type, dir) for this container kind."""
    for name, spec in TYPES.items():
        if kind in spec["kinds"]:
            yield name, Path(root) / spec["dir"]


def _read_snapshot(path, lst):
    """Read one record file once: O_NOFOLLOW, regular, single link, same inode as the lstat, size-capped."""
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fst = os.fstat(fd)
        if (not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino)
                or fst.st_nlink > 1 or fst.st_size > MAX_RECORD_BYTES):
            raise OSError("record file changed while it was being read")
        data = b""
        while len(data) <= MAX_RECORD_BYTES:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            data += chunk
        if len(data) > MAX_RECORD_BYTES:
            raise OSError("record file grew while it was being read")
        return data
    finally:
        os.close(fd)


def _symlink_component(root, d):
    """The first path component from `root` down to `d` that is a symlink (else None). A linked record directory
    would make an unsandboxed reader follow a link a sandboxed session could create (DESIGN 2.2)."""
    cur = Path(root)
    for part in Path(os.path.relpath(d, root)).parts:
        cur = cur / part
        try:
            if stat.S_ISLNK(os.lstat(cur).st_mode):
                return cur
        except OSError:
            return None
    return None


def load_all(root, kind, raw=None):
    """Return ({type: {id: data}}, [Problem]) reading every record of this container kind.

    If `raw` is a dict it is filled with {(type, id): (sha256 hex, byte count)} of the very bytes that were parsed,
    so a derived view (the index) digests exactly what was validated."""
    out = {name: {} for name, spec in TYPES.items() if kind in spec["kinds"]}
    problems = []
    for name, d in _scan(root, kind):
        spec = TYPES[name]
        linked = _symlink_component(root, d)
        if linked:
            problems.append(Problem("error", os.path.relpath(linked, root),
                                    "a symlink is not allowed as a record directory (never followed)"))
            continue
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir(), key=lambda x: x.name):
            rel = os.path.relpath(p, root)
            try:
                st = os.lstat(p)
            except OSError:
                problems.append(Problem("error", rel, "cannot be read"))
                continue
            if stat.S_ISLNK(st.st_mode):
                problems.append(Problem("error", rel, "a symlink is not allowed in a record directory"))
                continue
            if stat.S_ISDIR(st.st_mode):
                problems.append(Problem("error", rel, "unexpected directory in a record directory"))
                continue
            if not stat.S_ISREG(st.st_mode):
                problems.append(Problem("error", rel, "not a regular file (a record directory holds plain files only)"))
                continue
            if p.name == ".gitkeep":
                continue
            if p.suffix in spec.get("body_ext", ()):
                continue
            if p.suffix != ".json":
                problems.append(Problem("error", rel, "unexpected file (records are .json files)"))
                continue
            if st.st_nlink > 1:
                problems.append(Problem("error", rel, "a hardlink is not allowed in a record directory"))
                continue
            if st.st_size > MAX_RECORD_BYTES:
                problems.append(Problem("error", rel, "record is too large to read"))
                continue
            try:
                blob = _read_snapshot(p, st)
                data = jsonload.loads(blob)
            except jsonload.DuplicateKeyError as e:
                problems.append(Problem("error", rel, "duplicate key in record (%s)" % str(e).split(": ", 1)[-1]))
                continue
            except RecursionError:
                problems.append(Problem("error", rel, "record is nested too deeply"))
                continue
            except (ValueError, OSError):
                problems.append(Problem("error", rel, "not a valid JSON record"))
                continue
            try:
                errs = schemacheck.validate(data, _schema(name))
            except RecursionError:
                problems.append(Problem("error", rel, "record is nested too deeply"))
                continue
            for e in errs:
                # the validator names an unexpected property by its key; a key is data too, so say only that it exists
                problems.append(Problem("error", rel, "%s: %s" % (name, re.sub(r"unexpected property '.*'",
                                                                              "unexpected property", e))))
            stem = p.stem
            if isinstance(data, dict) and not errs:
                for f in DATE_FIELDS:  # the schema pattern allows 2026-02-30 and a trailing newline
                    v = data.get(f)
                    if isinstance(v, str):
                        try:
                            datetime.date.fromisoformat(v)
                        except ValueError:
                            problems.append(Problem("error", rel, "%s is not a real calendar date" % f))
            if raw is not None and isinstance(data, dict):
                raw[(name, stem)] = (hashlib.sha256(blob).hexdigest(), len(blob))
            if isinstance(data, dict):
                if data.get("id") != stem or not re.fullmatch(r"%s_[0-9a-f]{8}" % spec["prefix"], stem):
                    problems.append(Problem("error", rel, "id must equal the file name and use the %s_ prefix" % spec["prefix"]))
                if not errs:
                    out[name][stem] = data
    return out, problems


def digest_requirements(requirements):
    """The roll-up digest of a {id: requirement} mapping (what tasks stamp as `requirements_digest`)."""
    items = sorted([r["id"], r["kind"], r["statement"], r.get("quote") or r.get("quote_hash") or ""]
                   for r in requirements.values())
    return "sha256:" + hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


def requirements_digest(root):
    recs, _ = load_all(root, "room")
    return digest_requirements(recs["requirement"])


def ensure_plain_dir(root, rel):
    """Create `<root>/<rel>` (and parents) if missing; refuse a symlink or a non-directory at any component."""
    cur = Path(os.path.realpath(root))
    for part in Path(rel).parts:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            os.mkdir(cur, 0o755)
            continue
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise RecordError("%s must be a real directory (no symlink, no file in the way)" % rel)
    return cur


def _cycles(tasks):
    """Strongly connected components with more than one node, plus self loops (Tarjan, iterative)."""
    index, low, on, stack, out, counter = {}, {}, set(), [], [], [0]
    graph = {t: [d for d in rec.get("depends_on", []) if d in tasks] for t, rec in tasks.items()}
    for root in sorted(graph):
        if root in index:
            continue
        work = [(root, iter(graph[root]))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            node, it = work[-1]
            advanced = False
            for nxt in it:
                if nxt not in index:
                    index[nxt] = low[nxt] = counter[0]
                    counter[0] += 1
                    stack.append(nxt)
                    on.add(nxt)
                    work.append((nxt, iter(graph[nxt])))
                    advanced = True
                    break
                if nxt in on:
                    low[node] = min(low[node], index[nxt])
            if advanced:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == node:
                        break
                if len(comp) > 1 or node in graph[node]:
                    out.append(sorted(comp))
    return out


def validate(root, kind, people=None, author_of=None, session_emails=None, loaded=None, crm_root=None):
    """`loaded` is an optional (recs, problems) from `load_all`, so a caller that also digests the files judges the
    very snapshot it read instead of a second, possibly different, read. `crm_root` (an outreach container only) is the CRM
    folder the drafts' contacts resolve against: None finds it beside the outreach folder, False says there is none."""
    recs, problems = loaded if loaded is not None else load_all(root, kind)
    problems = list(problems)
    rel = lambda name, rid: os.path.join(TYPES[name]["dir"], rid + ".json")
    for name, spec in TYPES.items():
        if kind not in spec["kinds"]:
            continue
        for rid, r in recs[name].items():
            if spec["human_act"]:
                prov = r.get("provenance", {})
                if prov.get("verb") not in spec["verbs"]:
                    problems.append(Problem("error", rel(name, rid), "provenance verb is not a terminal verb that creates this record"))
                if people is not None and prov.get("person") not in people:
                    problems.append(Problem("error", rel(name, rid), "provenance person is not a registered person"))
                if author_of is not None and session_emails:
                    if author_of(Path(root) / rel(name, rid)) in session_emails:
                        problems.append(Problem("error", rel(name, rid), "created by a model session; human-act records come only from terminal verbs"))
    if "intake" in recs:
        for rid, r in recs["intake"].items():
            where = rel("intake", rid)
            for f in ("sha256", "size", "original_name", "stored_as"):
                if f not in r:
                    problems.append(Problem("error", where, "a filed input needs %s" % f))
            if r.get("size", 0) < 0:
                problems.append(Problem("error", where, "size must not be negative"))
            if "stored_as" in r:
                head = "inputs/diagrams/%s." if r["kind"] == "diagram" else "inputs/%s."
                if not r["stored_as"].startswith(head % rid):
                    problems.append(Problem("error", where, "stored_as must be inputs/<this id>.<ext> (inputs/diagrams/ for a diagram)"))
    if kind == "crm":
        problems += _crm_problems(recs, problems, rel, root)
        from . import optionsrec        # the anonymous pricing history (spec 07b)
        problems += optionsrec.pricing_problems(recs, rel)
    if kind == "outreach":
        from . import outreach          # imported here: outreach reads the CRM through this module
        problems += outreach.assess(root, recs, people=people, crm_root=crm_root).problems
    if kind == "room":
        from . import optionsrec, trustrec        # the options and price records (07b), the trust records (07c)
        problems += optionsrec.room_problems(recs, rel)
        problems += trustrec.room_problems(recs, rel, people)
        for rid, r in recs["requirement"].items():
            words = len((r.get("quote") or "").split())
            if words > QUOTE_WORD_CAP:
                problems.append(Problem("error", rel("requirement", rid), "quote is over the %d-word cap" % QUOTE_WORD_CAP))
            if r.get("personal_data"):
                if r.get("quote") or not r.get("quote_hash") or not r.get("quote_span"):
                    problems.append(Problem("error", rel("requirement", rid),
                                            "personal_data requirements store a quote_hash and a quote_span and no quote"))
                else:
                    sp = r["quote_span"]
                    if sp["start_line"] < 1 or sp["end_line"] < sp["start_line"] or \
                            sp["end_line"] - sp["start_line"] + 1 > QUOTE_SPAN_MAX_LINES:
                        problems.append(Problem("error", rel("requirement", rid),
                                                "quote_span must be a range of 1 to %d lines" % QUOTE_SPAN_MAX_LINES))
            elif "quote_span" in r:
                problems.append(Problem("error", rel("requirement", rid), "quote_span belongs only to personal_data requirements"))
        tasks = recs["task"]
        for tid, t in tasks.items():
            for dep in t["depends_on"]:
                if dep not in tasks:
                    problems.append(Problem("error", rel("task", tid), "depends on unknown task %s" % dep, blocks=False))
            if t.get("due") and not t.get("due_confirmed_by"):
                problems.append(Problem("warn", rel("task", tid), "due date is not confirmed by a person"))
        for comp in _cycles(tasks):
            problems.append(Problem("error", rel("task", comp[0]), "dependency cycle among tasks: %s" % ", ".join(comp),
                                    blocks=False))
        digest = digest_requirements(recs["requirement"])  # from the same snapshot that was validated
        for tid, t in tasks.items():
            if t.get("requirements_digest") and t["requirements_digest"] != digest:
                problems.append(Problem("stale", rel("task", tid), "plan is stale: the requirements changed since this task was planned"))
        for fid, fr in recs["frame"].items():
            where = rel("frame", fid)
            if not fr["falsification"]:
                problems.append(Problem("warn", where, "the falsification list is empty (an obligation of every playbook)"))
            answers = {la["lens"]: la["answer"] for la in fr["lens_answers"]}
            for lens in fr["declared_lenses"]:
                if not answers.get(lens, "").strip():
                    problems.append(Problem("warn", where, "a declared lens has no answer"))
            if set(answers) - set(fr["declared_lenses"]):
                problems.append(Problem("warn", where, "a lens answer exists for a lens that was not declared"))
            ids = [g["id"] for g in fr["gaps"]]
            if len(ids) != len(set(ids)):
                problems.append(Problem("error", where, "two gaps in one frame share an id", blocks=False))
            if any(i not in recs["intake"] for i in fr["inputs"]):
                problems.append(Problem("warn", where, "the frame's input manifest lists an input that is not filed", blocks=False))
            for a in fr["assumptions"]:
                q = recs["requirement"].get(a["question"])
                if q is None:
                    problems.append(Problem("error", where, "an assumption points at a requirement that does not exist",
                                            blocks=False))
                elif q["kind"] != "open-question":
                    problems.append(Problem("error", where, "an assumption must point at an open-question requirement",
                                            blocks=False))
        gap_ids = {g["id"] for fr in recs["frame"].values() for g in fr["gaps"]}
        for mid, m in recs["message"].items():
            where = rel("message", mid)
            if m["body_file"] != "messages/%s.md" % mid:
                problems.append(Problem("error", where, "body_file must be messages/<this id>.md"))
            elif not (Path(root) / m["body_file"]).is_file():
                problems.append(Problem("warn", where, "the draft message has no body file yet", blocks=False))
            if any(g not in gap_ids for g in m.get("gaps", [])):
                problems.append(Problem("error", where, "a message names a gap that no frame holds", blocks=False))
        by_finding = {}
        for tid, t in recs["triage"].items():
            if t["finding"] not in recs["finding"]:
                problems.append(Problem("error", rel("triage", tid), "triage of an unknown finding %s" % t["finding"],
                                        blocks=False))
            by_finding.setdefault(t["finding"], []).append(t)
        for fid, ts in sorted(by_finding.items()):
            persons = [t["person"] for t in ts]
            if len(persons) != len(set(persons)):
                problems.append(Problem("error", rel("finding", fid), "two dispositions by one person for this finding",
                                        blocks=False))
            elif {"accepted", "rejected"} <= {t["disposition"] for t in ts}:
                problems.append(Problem("error", rel("finding", fid), "contradictory triage: accepted and rejected",
                                        blocks=False))
    return sorted(problems, key=lambda p: (p.path, p.level, p.message))


def _crm_problems(recs, so_far, rel, root):
    """CRM relations and the consent flag (spec 08a). Everything here is a WARNING except a consent entry whose own
    fields contradict each other: a dangling reference or a missing basis is something a person must act on, not a
    record that is itself untrustworthy (and a suppression for an erased contact is meant to dangle)."""
    out = []
    contacts, orgs, consents = recs["contact"], recs["organisation"], recs["consent"]
    for cid, c in contacts.items():
        if c["org"] not in orgs:
            out.append(Problem("warn", rel("contact", cid), "refers to an unknown organisation", blocks=False))
    for typ in ("interaction", "next-action"):
        for rid, r in recs[typ].items():
            if r["contact"] not in contacts:
                out.append(Problem("warn", rel(typ, rid), "refers to an unknown contact", blocks=False))
    for rid, r in recs["interaction"].items():          # the vendored schema checker has no minimum or maximum
        if "attendees_count" in r and not 0 <= r["attendees_count"] <= 10000:
            out.append(Problem("error", rel("interaction", rid), "attendees_count must be between 0 and 10000"))
    untrusted = crm.untrusted_consents(so_far)
    for sid, s in consents.items():
        if s["kind"] == "basis":
            if not s.get("basis"):
                out.append(Problem("error", rel("consent", sid), "a basis entry needs a basis"))
                untrusted.add(sid)
            if s["contact"] not in contacts:
                out.append(Problem("warn", rel("consent", sid), "refers to an unknown contact", blocks=False))
        elif s.get("basis"):
            # a warning, not an error: a suppression with a stray field must still suppress and still be indexed
            out.append(Problem("warn", rel("consent", sid), "only a basis entry carries a basis (the entry still counts "
                               "as a suppression)", blocks=False))
    lenient, unreadable = crm.lenient_suppressions(root, set(consents))     # a damaged suppression still suppresses
    states = crm.consent_states(dict(consents, **lenient), contacts, untrusted, unreadable)
    for cid in contacts:
        if states[cid]["state"] == "none":
            out.append(Problem("warn", rel("contact", cid), "no consent basis is recorded for this contact. %s"
                               % (crm.NO_BASIS_NEXT % cid), blocks=False))
    return out


PERSON_ID = re.compile(r"[a-z][a-z0-9-]{1,31}")


def create_human_act(root, typ, fields, *, verb, person):
    """The ONE writer of human-act records (approval, consent, send-log), called only by the terminal verbs.

    It stamps `id`, `created` and the provenance (verb, person, UTC time) itself, validates the finished record
    against its schema BEFORE creating anything (a refusal leaves no file and no directory), refuses a linked
    record directory, and writes atomically (exclusive id, temporary file, fsync, rename). The stamp is not a
    security boundary (any process that may write the directory could forge one): the control is the OS write-deny
    of the record paths for every model profile (DESIGN 2.6, policy.human_act_dirs). Returns the file's Path.
    Messages name the rule, never a value."""
    spec = TYPES.get(typ)
    if spec is None or not spec["human_act"]:
        raise RecordError("that is not a human-act record type")
    if verb not in spec["verbs"]:
        raise RecordError("that verb does not create this record type")
    if not (isinstance(person, str) and PERSON_ID.fullmatch(person)):
        raise RecordError("provenance person is not a person id")
    for key in ("id", "created", "provenance"):
        if key in fields:
            raise RecordError("%s is stamped by the writer and cannot be given" % key)
    try:
        kind = container.read(root).kind
    except container.ContainerError as e:
        raise RecordError(str(e)) from None
    if kind not in spec["kinds"]:
        raise RecordError("%s records do not belong in a %s container" % (typ, kind))
    rec = dict(fields)
    rec["created"] = clock.today_iso()
    rec["provenance"] = {"verb": verb, "person": person, "at": clock.now_iso()}
    return _store(root, typ, spec, rec)


def create_record(root, typ, fields):
    """Write one PLAIN record (not human-act, not internal) for an unsandboxed processor such as `eng close` (the
    handoff). Stamps `id` and `created`, validates before creating anything, refuses a linked directory, atomic."""
    spec = TYPES.get(typ)
    if spec is None or spec["human_act"] or spec.get("internal"):
        raise RecordError("that is not a record type a processor may create here")
    for key in ("id", "created"):
        if key in fields:
            raise RecordError("%s is stamped by the writer and cannot be given" % key)
    try:
        kind = container.read(root).kind
    except container.ContainerError as e:
        raise RecordError(str(e)) from None
    if kind not in spec["kinds"]:
        raise RecordError("%s records do not belong in a %s container" % (typ, kind))
    rec = dict(fields)
    rec["created"] = clock.today_iso()
    return _store(root, typ, spec, rec)


def _store(root, typ, spec, rec):
    probe = dict(rec, id="%s_00000000" % spec["prefix"])
    errs = [re.sub(r"unexpected property '.*'", "unexpected property", e)
            for e in schemacheck.validate(probe, _schema(typ))]
    for f in DATE_FIELDS:
        v = probe.get(f)
        if isinstance(v, str) and not errs:
            try:
                datetime.date.fromisoformat(v)
            except ValueError:
                errs.append("%s is not a real calendar date" % f)
    if errs:
        raise RecordError("the %s record is invalid: %s" % (typ, "; ".join(errs)))
    directory = ensure_plain_dir(root, spec["dir"])
    rid = new_id(directory, spec["prefix"])
    rec["id"] = rid
    final = directory / (rid + ".json")
    tmp = directory / ("." + rid + ".tmp")
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps(rec, indent=1, sort_keys=True) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, final)
    except BaseException:
        for leftover in (tmp, final):
            try:
                os.unlink(leftover)
            except OSError:
                pass
        raise
    return final


def git_author_of(root, env=None):
    """Callable: path -> the author email of the commit that ADDED the file, or None if untracked/unknown."""
    root = Path(root)

    def author_of(path):
        rel = os.path.relpath(path, root)
        # no --follow: with it git attributes a NEW file to the author of a SIMILAR earlier one (rename and copy detection), so
        # a session could forge a record that resembles a person's and borrow their authorship (found by 08a's tests)
        r = subprocess.run(["/usr/bin/git", "log", "--diff-filter=A", "--no-renames", "--format=%ae", "--", rel],
                           cwd=str(root), env=env, capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        return lines[-1] if r.returncode == 0 and lines else None

    return author_of
