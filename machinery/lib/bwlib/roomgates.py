"""The first three gates of a client room (spec 07a; blueprint 4.2): G0 setup, G1 capture, G2 frame.

All three are CHEAP gates: pure functions of the room's validated records, its input files and its registry entry,
RECOMPUTED every time `status` runs and stored nowhere (`gates.py`), so they cannot go stale. A gate that needs a person is
a named attestation made through `eng approve --attest` (G1: "nothing else the client mentioned is missing"); it is bound
to the manifest of the room's inputs (`g1_inputs`, registered in `approvals.GATE_INPUTS`), so it goes STALE the moment a new
input or a new consent record appears.

Notes are typed counts and rule names, NEVER a quote, a statement or a name: STATUS.md is a file a session reads.
"""
import hashlib
import json
import os
import re
import stat
import unicodedata

from . import approvals, gates, records, rooms
from .gates import CHEAP, Gate

SOURCE_REF = re.compile(r"(in_[0-9a-f]{8})(?::[0-9]{1,6}|#([A-Za-z0-9_-]{1,40}))?")
STORED_AS = re.compile(r"inputs/(?:diagrams/)?in_[0-9a-f]{8}\.[a-z0-9]{1,8}")
MAX_INPUT_BYTES = 1_000_000
NO_FILE = ("none", "failed")
NODE_LINE = re.compile(r"\s*([A-Za-z0-9_-]{1,40})\s*:\s*\S")
PHASE_GATES = {"frame": ["G0"]}
LATER_GATES = ["G0", "G1", "G2"]
NOTE_MAX = 300


# ------------------------------------------------------------------------------------------------------ input text

def fold(text):
    """The comparison form of a quote or an input: NFKC, invisible characters dropped, case folded, spaces collapsed."""
    t = unicodedata.normalize("NFKC", str(text))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = t.strip().strip("\"'“”‘’….").strip()
    return re.sub(r"\s+", " ", t.casefold())


def read_input_bytes(root, stored_as):
    """The bytes of a filed input, or None if it cannot be read safely: only the pattern the intake record schema allows,
    no symlink in the path, a regular single-link file, at most MAX_INPUT_BYTES."""
    if not isinstance(stored_as, str) or not STORED_AS.fullmatch(stored_as):
        return None
    cur = str(root)
    try:
        for part in stored_as.split("/")[:-1]:
            cur = os.path.join(cur, part)
            if stat.S_ISLNK(os.lstat(cur).st_mode):
                return None
        path = os.path.join(cur, stored_as.split("/")[-1])
        lst = os.lstat(path)
        if not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_INPUT_BYTES:
            return None
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            fst = os.fstat(fd)
            if (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino):
                return None
            data = os.read(fd, MAX_INPUT_BYTES + 1)
        finally:
            os.close(fd)
    except OSError:
        return None
    if len(data) > MAX_INPUT_BYTES:
        return None
    return data


def read_input(root, stored_as):
    data = read_input_bytes(root, stored_as)
    return None if data is None else data.decode("utf-8", errors="replace")


def span_hash_from_text(text, start_line, end_line):
    """`sha256:` of the folded lines start_line..end_line (1-based, inclusive) of `text`, or None when the range is not a
    sane range of this text or the span holds nothing. The ONE definition: the gate recomputes it, `engctl quote-hash` prints it."""
    lines = text.split("\n")
    if not (isinstance(start_line, int) and isinstance(end_line, int)) or isinstance(start_line, bool):
        return None
    if start_line < 1 or end_line < start_line or end_line > len(lines) \
            or end_line - start_line + 1 > records.QUOTE_SPAN_MAX_LINES:
        return None
    folded = fold("\n".join(lines[start_line - 1:end_line]))
    return "sha256:" + hashlib.sha256(folded.encode("utf-8")).hexdigest() if folded else None


def personal_span_hash(root, input_id, start_line, end_line):
    """The hash a personal-data requirement stores for a span of a filed text input. Refuses (ValueError, naming the rule,
    never the text) an unknown input, a diagram, a bad range, an input that cannot be read or no longer matches the
    digest its intake record holds."""
    recs, _ = records.load_all(root, "room")
    inp = recs["intake"].get(input_id)
    if inp is None or inp["kind"] in NO_FILE or "stored_as" not in inp:
        raise ValueError("no such filed input")
    if inp["kind"] == "diagram":
        raise ValueError("a diagram is cited by node id, not by a span of lines")
    data = read_input_bytes(root, inp["stored_as"])
    if data is None:
        raise ValueError("the input cannot be read")
    if inp.get("sha256") != "sha256:" + hashlib.sha256(data).hexdigest():
        raise ValueError("the input changed after it was filed, so nothing is hashed from it")
    h = span_hash_from_text(data.decode("utf-8", errors="replace"), start_line, end_line)
    if h is None:
        raise ValueError("that is not a range of 1 to %d lines of the input with something in it" % records.QUOTE_SPAN_MAX_LINES)
    return h


def diagram_nodes(text):
    """Node ids of a diagram transcription: the `Nodes` section's `<id>: <label>` lines (see `bwlib.diagram`)."""
    nodes, in_nodes = set(), False
    for line in text.split("\n"):
        h = line.strip().lower()
        if h.startswith("## "):
            in_nodes = h[3:].strip() == "nodes"
            continue
        if in_nodes:
            m = NODE_LINE.match(line)
            if m:
                nodes.add(m.group(1))
    return nodes


# ------------------------------------------------------------------------------------------------------------- G0

def _g0(ctx):
    err = ctx.get("registry_error")
    if err:
        return False, "registry: %s" % err
    fail, warn = rooms.g0(ctx.get("registry"), ctx.get("people"))
    if fail:
        return False, "; ".join(fail)[:NOTE_MAX]
    note = "setup is complete"
    if warn:
        note += "; %s not set yet (warning)" % " and ".join(w.split(" ")[0] for w in warn)
    return True, note


# ------------------------------------------------------------------------------------------------------------- G1

def transcript_consent_ok(prep):
    """A transcript needs the FULL consent record (blueprint 12; T18)."""
    return (prep.get("capture_method") == "transcript" and prep.get("notice_written") is True
            and prep.get("notice_spoken_logged") is True and bool(prep.get("participants"))
            and prep.get("auto_capture_off") is True and prep.get("recording_declined") is not True
            and bool((prep.get("objection_handling") or "").strip()))


def notes_consent_line(inp, prep):
    """Notes need a one-field consent line, on the input itself or in the meeting-prep it points at."""
    return (str(inp.get("consent_line") or "").strip() or str((prep or {}).get("consent_line") or "").strip())


def _g1(ctx):
    recs = ctx["records"]
    intake, preps = recs["intake"], recs["meeting-prep"]
    filed = [r for r in intake.values() if r["kind"] not in NO_FILE]
    gaps = [r for r in intake.values() if r["kind"] in NO_FILE]
    problems = []
    if not filed:
        problems.append("no captured input yet")
    no_consent_t = sum(1 for r in filed if r.get("capture") == "transcript"
                       and not (preps.get(r.get("consent_prep")) and transcript_consent_ok(preps[r["consent_prep"]])))
    no_consent_n = sum(1 for r in filed if r.get("capture") == "notes"
                       and not notes_consent_line(r, preps.get(r.get("consent_prep"))))
    if no_consent_t:
        problems.append("%d transcript(s) have no complete meeting-prep consent record" % no_consent_t)
    if no_consent_n:
        problems.append("%d note(s) have no consent line" % no_consent_n)
    outcomes = {r.get("meeting") for r in intake.values() if r.get("meeting")}
    unexplained = sum(1 for p in preps.values() if p["meeting"] not in outcomes)
    if unexplained:
        problems.append("%d meeting(s) were prepared but have no capture outcome (file notes, or record it as none or failed)"
                        % unexplained)
    if problems:
        return False, "; ".join(problems)[:NOTE_MAX]
    att = [a for a in ctx.get("approvals", []) if a["kind"] == "attest" and a["subject"] == "G1"]
    note = "%d input(s) filed" % len(filed)
    if gaps:
        note += ", %d meeting(s) with no captured material" % len(gaps)
    if any(a["state"] == "CURRENT" for a in att):
        return True, note + ", attested"
    if att:
        return False, note + "; the G1 attestation is STALE (inputs changed). Next: eng approve --attest G1 \"<statement>\""
    return False, note + "; awaiting the G1 attestation. Next: eng approve --attest G1 \"<nothing else is missing>\""


def g1_inputs(root):
    """The digest an attestation of G1 is bound to: every input's and every consent record's own file digest, and the
    CURRENT bytes of every filed input (so an in-place rewrite of a filed input makes the attestation stale)."""
    raw = {}
    recs, _ = records.load_all(root, "room", raw=raw)
    items = []
    for t in ("intake", "meeting-prep"):
        for i in recs[t]:
            if (t, i) not in raw:
                continue
            cur = ""
            if t == "intake" and "stored_as" in recs[t][i]:
                # the record's own sha256 is the ORIGINAL; the file's bytes now are what an attestation must be bound to
                data = read_input_bytes(root, recs[t][i]["stored_as"])
                cur = "unreadable" if data is None else "sha256:" + hashlib.sha256(data).hexdigest()
            items.append([t, i, raw[(t, i)][0], cur])
    return "sha256:" + hashlib.sha256(json.dumps(sorted(items)).encode()).hexdigest()


approvals.GATE_INPUTS["G1"] = g1_inputs


# ------------------------------------------------------------------------------------------------------------- G2

def _source_problems(root, reqs, intake):
    """Counts of the ways a requirement's source can fail (never the text)."""
    c = {"no_source": 0, "no_quote": 0, "quote_missing": 0, "diagram_node": 0, "diagram_quote": 0, "diagram_nonode": 0,
         "input_changed": 0, "personal_unverified": 0}
    cache = {}

    def text_of(inp):
        """The input's text, or None when it cannot be trusted: unreadable, or its bytes no longer hash to the digest the
        intake record holds (a session may write the room's files; the provenance records it may not)."""
        if inp["id"] not in cache:
            data = read_input_bytes(root, inp.get("stored_as"))
            ok = data is not None and inp.get("sha256") == "sha256:" + hashlib.sha256(data).hexdigest()
            cache[inp["id"]] = data.decode("utf-8", errors="replace") if ok else None
            if data is not None and not ok:
                cache[inp["id"] + "!"] = True
        return cache[inp["id"]]

    for r in reqs.values():
        m = SOURCE_REF.fullmatch(str(r["source_ref"]).strip())
        inp = intake.get(m.group(1)) if m else None
        if inp is None or inp["kind"] in NO_FILE or "stored_as" not in inp:
            c["no_source"] += 1
            continue
        node = m.group(2)
        if inp["kind"] == "diagram" or node:
            if inp["kind"] != "diagram" or not node:
                c["diagram_nonode"] += 1          # a diagram is cited by node id; a node id belongs to a diagram
                continue
            text = text_of(inp)
            if text is None or node not in diagram_nodes(text):
                c["diagram_node"] += 1
            if (r.get("quote") or "").strip():
                c["diagram_quote"] += 1           # BN-FR-03: never an invented text quote for a diagram-derived requirement
            continue
        if r.get("personal_data"):
            # the words are not stored, but the gate still recomputes: the hash must be that of the span the record points at,
            # taken from the input's VERIFIED bytes (a hash the model invented matches no span, cold review M2)
            span, text = r.get("quote_span"), text_of(inp)
            if cache.get(inp["id"] + "!"):
                c["input_changed"] += 1
            elif not r.get("quote_hash") or not span or text is None or \
                    span_hash_from_text(text, span["start_line"], span["end_line"]) != r["quote_hash"]:
                c["personal_unverified"] += 1
            continue
        q = (r.get("quote") or "").strip()
        if not q:
            c["no_quote"] += 1
            continue
        text = text_of(inp)
        if cache.get(inp["id"] + "!"):
            c["input_changed"] += 1
        elif text is None or fold(q) not in fold(text):
            c["quote_missing"] += 1
    return c


def _g2(ctx):
    root, recs = ctx["root"], ctx["records"]
    reqs, intake, frames, tasks = recs["requirement"], recs["intake"], recs["frame"], recs["task"]
    people = ctx.get("people")
    problems = []
    if not reqs:
        problems.append("no requirements yet")
    c = _source_problems(root, reqs, intake)
    for key, msg in (("no_source", "%d requirement(s) cite no filed input"),
                     ("no_quote", "%d requirement(s) have no quote"),
                     ("quote_missing", "%d quote(s) do not appear in the input they cite"),
                     ("personal_unverified", "%d personal-data requirement(s) whose hash does not match the span of the input "
                                             "it points at"),
                     ("input_changed", "%d requirement(s) cite an input that changed after it was filed"),
                     ("diagram_node", "%d diagram node(s) cited do not exist in the diagram"),
                     ("diagram_quote", "%d diagram-derived requirement(s) carry a text quote (cite the node id only)"),
                     ("diagram_nonode", "%d diagram citation(s) are not a diagram input with a node id")):
        if c[key]:
            problems.append(msg % c[key])
    kinds = {r["kind"] for r in reqs.values()}
    if reqs and "need" not in kinds:
        problems.append("no need recorded")
    if reqs and "constraint" not in kinds:
        problems.append("no must-never (constraint) recorded")
    if not frames:
        problems.append("no frame record (stakeholders, dimensions with a stopping rule, assumptions)")
    else:
        complete = [f for f in frames.values()
                    if f["stakeholders"] and f["dimensions"] and f["stopping_rule"].strip()]
        if not complete:
            problems.append("the frame has no stakeholders, no dimensions or no stopping rule")
    labelled = {a["question"] for f in frames.values() for a in f["assumptions"] if a["default"].strip()}
    open_q = [i for i, r in reqs.items() if r["kind"] == "open-question"]
    unlabelled = sum(1 for i in open_q if i not in labelled)
    if unlabelled:
        problems.append("%d open question(s) have no labelled assumption with a default" % unlabelled)
    live = [t for t in tasks.values() if t["status"] != "done"]
    if not tasks:
        problems.append("no tasks produced for the next phase")
    else:
        unconfirmed = sum(1 for t in live if not t.get("due") or not t.get("due_confirmed_by")
                          or (people is not None and t["due_confirmed_by"] not in people))
        if unconfirmed:
            problems.append("%d task(s) have no due date or no person who confirmed it" % unconfirmed)
        if people is not None:
            stranger = sum(1 for t in live if t["assignee"] not in people)
            if stranger:
                problems.append("%d task(s) are assigned to someone who is not a registered person" % stranger)
        digest = ctx["requirements_digest"]
        stale = sum(1 for t in live if t.get("requirements_digest") != digest)
        if stale:
            problems.append("the plan is stale: %d task(s) were planned against other requirements (or carry no "
                            "requirements digest)" % stale)
    if problems:
        return False, "; ".join(problems)[:NOTE_MAX]
    return True, "%d requirement(s) quoted, %d task(s) planned" % (len(reqs), len(tasks))


# ------------------------------------------------------------------------------------------------------------ API

def room_gates():
    return [Gate("G0", "setup", CHEAP, check=_g0), Gate("G1", "capture", CHEAP, check=_g1),
            Gate("G2", "frame", CHEAP, check=_g2)]


def phase_needs(phase):
    """The gates that must have passed before this phase opens (a failing gate blocks the NEXT phase, never saving work)."""
    return list(PHASE_GATES.get(phase, LATER_GATES))


def default_phase(states):
    """(phase, reason): the first phase whose gate has not passed. None with a reason when G0 itself has not passed."""
    if states.get("G0") != "PASS":
        return None, "G0 (setup) has not passed"
    if states.get("G1") != "PASS" or states.get("G2") != "PASS":
        return "frame", ""
    return "research", ""
