"""Record system: opaque ids, schemas, validate (spec 04a). JSON only in slice 1a (ADR 0001).

Error messages name the file and the rule, NEVER the record's values (they may be client text).
"""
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

MAX_RECORD_BYTES = 256 * 1024
QUOTE_WORD_CAP = 60

# name -> prefix, directory (relative to the container), container kinds, human-act, allowed provenance verbs
TYPES = {
    "requirement": dict(prefix="rq", dir="records/requirements", kinds=("room",), human_act=False),
    "task": dict(prefix="tk", dir="records/tasks", kinds=("room",), human_act=False),
    "handoff": dict(prefix="ho", dir="records/handoffs", kinds=("room",), human_act=False),
    "meeting-prep": dict(prefix="mp", dir="records/meeting-prep", kinds=("room",), human_act=False),
    "approval": dict(prefix="ap", dir="records/approvals", kinds=("room",), human_act=True,
                     verbs=("eng approve", "eng approve --attest", "eng approve --pack", "eng approve --exception")),
    "finding": dict(prefix="fd", dir="records/findings", kinds=("room",), human_act=False),
    "triage": dict(prefix="tr", dir="records/triage", kinds=("room",), human_act=False),
    "contact": dict(prefix="ct", dir="contacts", kinds=("crm",), human_act=False),
    "organisation": dict(prefix="og", dir="organisations", kinds=("crm",), human_act=False),
    "interaction": dict(prefix="ix", dir="interactions", kinds=("crm",), human_act=False),
    "next-action": dict(prefix="na", dir="next-actions", kinds=("crm",), human_act=False),
    "consent": dict(prefix="cs", dir="consent", kinds=("crm",), human_act=True, verbs=("eng approve --consent",)),
    "claim": dict(prefix="cl", dir="claims", kinds=("outreach",), human_act=False),
    "draft": dict(prefix="dr", dir="drafts", kinds=("outreach",), human_act=False, body_ext=(".md",)),
    "send-log": dict(prefix="sl", dir="send-log", kinds=("outreach",), human_act=True, verbs=("eng approve --sent",)),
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


def load_all(root, kind):
    """Return ({type: {id: data}}, [Problem]) reading every record of this container kind."""
    out = {name: {} for name, spec in TYPES.items() if kind in spec["kinds"]}
    problems = []
    for name, d in _scan(root, kind):
        spec = TYPES[name]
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
            if p.name == ".gitkeep":
                continue
            if p.suffix in spec.get("body_ext", ()):
                continue
            if p.suffix != ".json":
                problems.append(Problem("error", rel, "unexpected file (records are .json files)"))
                continue
            if st.st_size > MAX_RECORD_BYTES:
                problems.append(Problem("error", rel, "record is too large to read"))
                continue
            try:
                data = jsonload.load(p)
            except jsonload.DuplicateKeyError as e:
                problems.append(Problem("error", rel, "duplicate key in record (%s)" % str(e).split(": ", 1)[-1]))
                continue
            except (ValueError, OSError):
                problems.append(Problem("error", rel, "not a valid JSON record"))
                continue
            errs = schemacheck.validate(data, _schema(name))
            for e in errs:
                problems.append(Problem("error", rel, "%s: %s" % (name, e)))
            stem = p.stem
            if isinstance(data, dict):
                if data.get("id") != stem or not re.fullmatch(r"%s_[0-9a-f]{8}" % spec["prefix"], stem):
                    problems.append(Problem("error", rel, "id must equal the file name and use the %s_ prefix" % spec["prefix"]))
                if not errs:
                    out[name][stem] = data
    return out, problems


def requirements_digest(root):
    recs, _ = load_all(root, "room")
    items = sorted([r["id"], r["kind"], r["statement"], r.get("quote") or r.get("quote_hash") or ""]
                   for r in recs["requirement"].values())
    return "sha256:" + hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()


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


def validate(root, kind, people=None, author_of=None, session_emails=None):
    recs, problems = load_all(root, kind)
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
    if kind == "room":
        for rid, r in recs["requirement"].items():
            words = len((r.get("quote") or "").split())
            if words > QUOTE_WORD_CAP:
                problems.append(Problem("error", rel("requirement", rid), "quote is over the %d-word cap" % QUOTE_WORD_CAP))
            if r.get("personal_data") and (r.get("quote") or not r.get("quote_hash")):
                problems.append(Problem("error", rel("requirement", rid), "personal_data requirements store a quote_hash and no quote"))
        tasks = recs["task"]
        for tid, t in tasks.items():
            for dep in t["depends_on"]:
                if dep not in tasks:
                    problems.append(Problem("error", rel("task", tid), "depends on unknown task %s" % dep))
            if t.get("due") and not t.get("due_confirmed_by"):
                problems.append(Problem("warn", rel("task", tid), "due date is not confirmed by a person"))
        for comp in _cycles(tasks):
            problems.append(Problem("error", rel("task", comp[0]), "dependency cycle among tasks: %s" % ", ".join(comp)))
        digest = requirements_digest(root)
        for tid, t in tasks.items():
            if t.get("requirements_digest") and t["requirements_digest"] != digest:
                problems.append(Problem("stale", rel("task", tid), "plan is stale: the requirements changed since this task was planned"))
        by_finding = {}
        for tid, t in recs["triage"].items():
            if t["finding"] not in recs["finding"]:
                problems.append(Problem("error", rel("triage", tid), "triage of an unknown finding %s" % t["finding"]))
            by_finding.setdefault(t["finding"], []).append(t)
        for fid, ts in sorted(by_finding.items()):
            persons = [t["person"] for t in ts]
            if len(persons) != len(set(persons)):
                problems.append(Problem("error", rel("finding", fid), "two dispositions by one person for this finding"))
            elif {"accepted", "rejected"} <= {t["disposition"] for t in ts}:
                problems.append(Problem("error", rel("finding", fid), "contradictory triage: accepted and rejected"))
    return sorted(problems, key=lambda p: (p.path, p.level, p.message))


def git_author_of(root, env=None):
    """Callable: path -> the author email of the commit that ADDED the file, or None if untracked/unknown."""
    root = Path(root)

    def author_of(path):
        rel = os.path.relpath(path, root)
        r = subprocess.run(["/usr/bin/git", "log", "--diff-filter=A", "--follow", "--format=%ae", "--", rel],
                           cwd=str(root), env=env, capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.strip()]
        return lines[-1] if r.returncode == 0 and lines else None

    return author_of
