"""The gates of a client room's first step (spec 07a; DESIGN 4.2, 8.1): G0 setup, G2 the ONE frame gate, G2P the client-playback gate.

Capture and frame are ONE step (CR-8): one gate, G2, checks the single source of truth the `frame` playbook builds. The
separate capture gate G1 and its attestation are gone (CR-3), and no consent is checked before or after capture (CR-4:
recording consent is noted only at `eng approve`). All gates are CHEAP: pure functions of the room's validated records, its
input files and its registry entry, RECOMPUTED every time `status` runs and stored nowhere (`gates.py`).

Severity (CR-10): G0 and G2 WARN (they say what is missing and never stop saving work or opening a step). G2P BLOCKS: it
guards what the client will see (the render of the `what-we-heard` playback) and fails when a claim in it could not be
checked, the frame no longer matches what the room holds, or (spec 07d) the room is not synthetic and has no `contract_ref`
or `letter_ref` on file. G0 itself FAILS for a real room without those references but only warns (it stops no work); the block
is at the client-facing output.

Late information (CR-7, the room part): the frame records the requirements digest and the manifest of filed inputs it was
built from. An input filed after it, or a changed requirement, makes the frame stale and the output built from it (the
plan, the playback) STALE; `eng status` counts the new inputs and `eng open` offers the frame step first.

Notes are typed counts and rule names, NEVER a quote, a statement or a name: STATUS.md is a file a session reads.
"""
import hashlib
import json
import os
import re
import stat
import unicodedata

from . import records, rooms
from .gates import CHEAP, Gate

SOURCE_REF = re.compile(r"(in_[0-9a-f]{8})(?::[0-9]{1,6}|#([A-Za-z0-9_-]{1,40}))?")
STORED_AS = re.compile(r"inputs/(?:diagrams/)?in_[0-9a-f]{8}\.[a-z0-9]{1,8}")
MAX_INPUT_BYTES = 1_000_000
NODE_LINE = re.compile(r"\s*([A-Za-z0-9_-]{1,40})\s*:\s*\S")
PHASE_GATES = {"frame": ["G0"], "options": ["G0", "G2"], "price": ["G0", "G2", "G3"], "package": ["G0", "G2", "G3", "G5"],
               "attack": ["G0", "G2", "G3", "G5", "G7"], "implement": ["G6", "G7", "G8"]}
LATER_GATES = ["G0", "G2"]
DEPENDENT_OUTPUT = ("plan", "playback")   # what a late input or a changed requirement makes STALE
BUILT_OUTPUT = ("options", "cost lines")  # ... and these too once the options step has produced any (07b)
PACKAGED_OUTPUT = ("package", "signatures")  # ... and these once a package exists (07c)
NOTE_MAX = 300
NOT_CLIENT_INPUT = ("snapshot", "client-approval")   # filed evidence, not something the client told us: never a "new input" (CR-7)


# ------------------------------------------------------------------------------------------------------ input text

def fold(text):
    """The comparison form of a quote or an input: NFKC, invisible characters dropped, case folded, spaces collapsed."""
    t = unicodedata.normalize("NFKC", str(text))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    t = t.strip().strip("\"'“”‘’….").strip()
    return re.sub(r"\s+", " ", t.casefold())


def contains_quote(text, quote):
    """True when `quote`, folded, occurs in `text`, folded, on WORD boundaries: 'Plans start at 20' is not in 'Plans start at 200',
    and '20 a month' is not in '120 a month' (cold review, minor 7). A boundary is only required where the quote itself starts or
    ends with a letter or digit."""
    q = fold(quote)
    if not q:
        return False
    pattern = (r"(?<!\w)" if q[0].isalnum() or q[0] == "_" else "") + re.escape(q) + (r"(?!\w)" if q[-1].isalnum() or q[-1] == "_" else "")
    return re.search(pattern, fold(text)) is not None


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
    if inp is None or "stored_as" not in inp:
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
        if inp is None or "stored_as" not in inp:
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
        elif text is None or not contains_quote(text, q):
            c["quote_missing"] += 1
    return c


# ------------------------------------------------------------------------------------------------- late information

def latest_frame(frames):
    """The newest frame record by (created, id), or None. The one definition: the gates, the status line and the renderer all use it."""
    return frames[max(frames, key=lambda i: (frames[i]["created"], i))] if frames else None


def late_info(frames, intake, requirements_digest, built=False, packaged=False):
    """What arrived after the newest frame (CR-7): {frame, new_inputs, frame_stale, stale}.

    `new_inputs` counts filed CLIENT inputs the frame's manifest does not list (an id the frame lists that is not filed hides
    nothing; a research snapshot is evidence, not something the client gave us, so it never counts); `frame_stale` is true when
    the requirements digest the frame recorded is not the current one; `stale` names the output built from the frame that is STALE
    for either reason (`built`: the options step has options or cost lines, which are then named too, spec 07b). With no frame
    yet, nothing is "since the frame"."""
    frame = latest_frame(frames)
    if frame is None:
        return {"frame": None, "new_inputs": 0, "frame_stale": False, "stale": []}
    listed = set(frame["inputs"])
    new = sorted(i for i, r in intake.items() if "stored_as" in r and r["kind"] not in NOT_CLIENT_INPUT and i not in listed)
    changed = frame["requirements_digest"] != requirements_digest
    stale = (list(DEPENDENT_OUTPUT) + (list(BUILT_OUTPUT) if built else []) + (list(PACKAGED_OUTPUT) if packaged else [])) \
        if (new or changed) else []
    return {"frame": frame["id"], "new_inputs": len(new), "frame_stale": changed, "stale": stale}


def _evidence_problems(ctx):
    """What makes a claim in the room unchecked: a requirement whose source or quote cannot be shown (counts, never text)."""
    c = _source_problems(ctx["root"], ctx["records"]["requirement"], ctx["records"]["intake"])
    out = []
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
            out.append(msg % c[key])
    return out


def _late_problems(ctx):
    recs = ctx["records"]
    late = late_info(recs["frame"], recs["intake"], ctx["requirements_digest"])
    out = []
    if late["frame_stale"]:
        out.append("the frame is STALE: the requirements changed since it was written")
    if late["new_inputs"]:
        out.append("%d new input(s) since the frame" % late["new_inputs"])
    return out


def _gap_problems(ctx):
    """CR-8, T30: every gap is tagged (the schema's closed vocabulary); an unresolved gap is a labelled assumption with a
    default; every unresolved `ask-client` gap is in ONE batched `questions` message draft."""
    recs = ctx["records"]
    frame = latest_frame(recs["frame"])
    out = []
    if frame is None:
        return out
    openg = [g for g in frame["gaps"] if g["state"] == "open"]
    undefaulted = sum(1 for g in openg if not g["default"].strip())
    if undefaulted:
        out.append("%d open gap(s) have no default (an unresolved gap becomes a labelled assumption with a default)" % undefaulted)
    ask = {g["id"] for g in openg if g["tag"] == "ask-client"}
    if ask:
        drafts = [set(m.get("gaps", [])) for m in recs["message"].values() if m["purpose"] == "questions"]
        missing = ask - set().union(*drafts)
        if missing:
            out.append("%d ask-client gap(s) are in no batched question draft" % len(missing))
        touching = [d for d in drafts if d & ask]
        if len(touching) > 1:
            out.append("the ask-client gaps are spread over %d drafts: they belong in one batched draft" % len(touching))
    return out


def _g2(ctx):
    recs = ctx["records"]
    reqs, intake, frames, tasks = recs["requirement"], recs["intake"], recs["frame"], recs["task"]
    people = ctx.get("people")
    problems = []
    if not any("stored_as" in r for r in intake.values()):
        problems.append("no input filed yet (nothing to frame)")
    if not reqs:
        problems.append("no requirements yet")
    problems += _evidence_problems(ctx)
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
        problems += _late_problems(ctx)
        problems += _gap_problems(ctx)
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


# ------------------------------------------------------------------------------------------------------------ G2P

def playback_problems(ctx):
    """Why the `what-we-heard` playback may not be shown to the client yet (CR-10: this BLOCKS). Counts and rule names only.
    Not here: tasks, due dates, people (internal), a missing assumption (the document says "no working assumption yet")."""
    problems = []
    if not ctx["records"]["frame"]:
        problems.append("no frame record yet")
    problems += _evidence_problems(ctx)
    problems += _late_problems(ctx)
    problems += _reference_problems(ctx.get("registry"))
    return problems


def _reference_problems(registry):
    """07d x CR-10: a room that is not synthetic holds real work, so before anything the client will see its contract and its
    engagement letter must be on file (references in the registry entry, never the documents). Field names only. An entry that
    cannot be read is G0's finding, not a second block here."""
    if not isinstance(registry, dict) or registry.get("synthetic") is True:
        return []
    return ["no %s on file for a real room" % f for f in ("contract_ref", "letter_ref") if not str(registry.get(f, "")).strip()]


def _g2p(ctx):
    problems = playback_problems(ctx)
    if problems:
        return False, "the playback is held back: " + "; ".join(problems)[:NOTE_MAX]
    return True, "every claim in the playback can be checked against its input"


def playback_blockers(root, valid, requirements_digest, registry=None, look_up_registry=True):
    """For the renderer: the reasons the playback may not be rendered, from the room's VALIDATED records (empty list: it may).
    The registry entry beside the room is looked up unless the caller passes one; a loose room with no registry beside it, or an
    entry that cannot be read, adds no reference problem here."""
    if registry is None and look_up_registry:
        try:
            registry = rooms.entry_for_room(root)
        except rooms.RoomError:
            registry = None
    return playback_problems({"root": root, "records": valid, "requirements_digest": requirements_digest, "registry": registry})


# ------------------------------------------------------------------------------------------------------------ API

def room_gates():
    from . import attack, optionsgates, packagedoc, signoff      # options and price (07b); attack, package, build-ready (07c)
    return [Gate("G0", "setup", CHEAP, check=_g0), Gate("G2", "frame", CHEAP, check=_g2),
            Gate("G2P", "client-playback", CHEAP, check=_g2p, severity="block")] + optionsgates.gates() \
        + [Gate("G6", "attack", CHEAP, check=optionsgates._safe(attack.g6))] + packagedoc.gates() + [signoff.gate()]


def phase_needs(phase):
    """The gates a phase is expected to have passed (an unpassed one is a WARNING when the phase is opened, CR-10)."""
    return list(PHASE_GATES.get(phase, LATER_GATES))


def default_phase(states, late=None):
    """(phase, reason): the first step whose work is not done. Always a phase: a failing gate warns and never refuses (CR-10).
    A new input after the frame, or a changed requirement, offers the frame step first (CR-7). The reason is a plain note
    (G0 first when it has not passed, then what arrived late)."""
    late = late or {}
    reasons = []
    if states.get("G0") != "PASS":
        reasons.append("G0 (setup) has not passed")
    if late.get("new_inputs"):
        reasons.append("%d new input(s) since the frame" % late["new_inputs"])
    elif late.get("frame_stale"):
        reasons.append("the requirements changed since the frame was written")
    reason = "; ".join(reasons)
    if late.get("new_inputs") or late.get("frame_stale") or states.get("G2") != "PASS":
        return "frame", reason
    if states.get("G3") != "PASS":        # CR-9: research and options are ONE step, opened as `options`
        return "options", reason
    if states.get("G5") != "PASS":
        return "price", reason
    if states.get("G7") != "PASS":        # the package is written and rendered first; the panel reviews what was rendered (07c)
        return "package", reason
    if states.get("G6") != "PASS":
        return "attack", reason
    if states.get("G8") != "PASS":        # both developers sign
        return "package", reason
    return "implement", reason
