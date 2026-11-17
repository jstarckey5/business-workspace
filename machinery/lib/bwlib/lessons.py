"""Lessons: schema, validator, scanner, per-agent expiry, and the candidate and promote stubs (spec 03; DESIGN 3.2, 2.1).

`brain/lessons/ls_<8 hex>.yaml` (JSON content, ADR 0001), one lesson per file:
  id, line (ONE imperative sentence), cost_note, piece (any or a registered piece id), phase, scope, when, tags
  (closed vocabularies in `brain/lessons/vocab.json`), evidence_id (an opaque record id), failing_case (one sentence),
  applies_to (any | claude | codex), tested_on ([{agent, model, date, verdict}]: a verdict expires when the pinned model
  id changes), expires (a date), derived_into (check:, hook: or impact: entries a lesson was hardened into).

THE SCANNER is an accident catcher, not a boundary (door 1, DESIGN 2.1): the real control is the other operator's step.
Free text is `line`, `cost_note` and `failing_case`; in them digits are refused (digits live only in typed fields),
capitalised words must come from a public list of proper nouns, only our own verbs may appear in code spans, URLs,
emails, paths and handles are refused, secrets are refused, and no client identifier from the provider seam may occur.
Messages name the field and the rule, never the value.

PROMOTE (stub for spec 10's `eng admin promote`): copies only fixed fields from a human-written proposal, runs the
scanner, writes the lesson file exclusively, and says which review branch and which approver command come next. It never
copies the candidate's note, and it creates no branch (the launcher and `eng approve` are spec 04b and 10).
"""
import datetime as dt
import json
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

import jsonload

from . import brainfiles, clock, identifiers as ids, pieces, scan
from .brainfiles import Issue

REQUIRED = ("id", "line", "cost_note", "piece", "phase", "scope", "when", "tags", "evidence_id", "failing_case",
            "applies_to", "tested_on", "expires", "derived_into")
HUMAN_FIELDS = ("line", "cost_note", "piece", "phase", "scope", "when", "tags", "failing_case", "applies_to", "expires")
FREE_TEXT = ("line", "cost_note", "failing_case")
LINE_MAX = 160
TEXT_MAX = 200
MAX_DAYS = 366
AGENTS = ("claude", "codex")
ID = re.compile(r"ls_[0-9a-f]{8}")
RECORD_ID = re.compile(r"[a-z]{2}_[0-9a-f]{8}")
PIECE_ID = re.compile(r"pc_[a-z][a-z0-9_]{1,23}")
PERSON = re.compile(r"[a-z][a-z0-9-]{1,31}")
MODEL = re.compile(r"[a-z0-9][a-z0-9._-]{2,60}")
DERIVED = re.compile(r"(?:check|hook|impact):[a-z][a-z0-9-]{1,40}")
SPAN = re.compile(r"`([^`]*)`")
WORD = re.compile(r"[A-Za-z][A-Za-z']*")
VERB_SPAN = re.compile(r"(?:eng|ctx|engctl)(?: [a-z][a-z-]*)*(?: --[a-z][a-z-]*)*")
SOURCES = ("gate-failure", "finding", "retro", "incident", "trap")
FILE = re.compile(r"ls_[0-9a-f]{8}\.yaml")
WHERE_DIR = "brain/lessons"


class LessonError(ValueError):
    pass


def _date(v):
    try:
        return dt.date.fromisoformat(v) if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None
    except ValueError:
        return None


def load_vocab(root):
    path = Path(root) / "brain" / "lessons" / "vocab.json"
    try:
        v = jsonload.loads(brainfiles.read_text(path))
    except (brainfiles.BrainFileError, ValueError):
        raise LessonError("brain/lessons/vocab.json is missing or unreadable") from None
    keys = ("phases", "scopes", "when", "tags", "verdicts", "public_nouns", "our_verbs")
    if not isinstance(v, dict) or any(not (isinstance(v.get(k), list) and v[k] and all(isinstance(x, str) for x in v[k]))
                                      for k in keys):
        raise LessonError("brain/lessons/vocab.json must hold a non-empty list of strings for each of: " + ", ".join(keys))
    return v


# ------------------------------------------------------------------------------------------------------- the scanner

def _text_problems(field, text, vocab, names):
    out = []
    if not isinstance(text, str) or not text.strip():
        return ["%s must be one sentence" % field]
    if "\n" in text or "\r" in text:
        return ["%s must be a single line" % field]
    cap = LINE_MAX if field == "line" else TEXT_MAX
    if len(text) > cap:
        out.append("%s is longer than %d characters" % (field, cap))
    spans = SPAN.findall(text)
    bare = SPAN.sub(" ", text)
    if "`" in bare:
        out.append("%s has an unbalanced code span" % field)
    verbs = set(vocab["our_verbs"])
    for sp in spans:
        parts = sp.split()
        if not VERB_SPAN.fullmatch(sp) or (len(parts) > 1 and parts[1] not in verbs):
            out.append("%s: a code span may only name one of our own verbs (eng, ctx, engctl)" % field)
            break
    if re.search(r"\d", text):
        out.append("%s has a digit (digits are only allowed in typed numeric fields)" % field)
    if re.search(r"://|@|\\|/|\bwww\.", bare):
        out.append("%s has a URL, email, path or handle (not allowed in a lesson)" % field)
    body = text.strip()
    if not body.endswith("."):
        out.append("%s must end with a full stop (one sentence)" % field)
    elif re.search(r"[.!?]\s+\S", body[:-1]):
        out.append("%s must be one sentence" % field)
    public = set(vocab["public_nouns"])
    seen_first = False
    for m in WORD.finditer(bare):
        w = m.group(0)
        first = not seen_first
        seen_first = True
        low = w.lower()
        mixed = w != low and w != low.capitalize() and not w.isupper()
        allcaps = w.isupper() and len(w) > 1
        capital = w[0].isupper()
        if w in public:
            continue
        if allcaps or mixed or (capital and not first):
            out.append("%s has a capitalised word that is not on the public list of proper nouns" % field)
            break
    if names is not None and ids.contains_name(text, names):
        out.append("%s contains a client identifier (the value is not shown)" % field)
    if scan.scan_secrets("lesson", text.encode("utf-8", "replace")):
        out.append("%s looks like it holds a secret" % field)
    return out


def _is_list_of(v, allowed):
    return isinstance(v, list) and v and len(set(v)) == len(v) and all(isinstance(x, str) and x in allowed for x in v)


def validate(rec, vocab, *, identifiers, today=None, piece_ids=(), stored=False):
    """Problems (strings; never values) with one lesson. `stored=True` skips the rules that only apply when a lesson is
    written (a future expiry within a year); the audit then reports an expired lesson as its own finding."""
    today = today or clock.today()
    if not isinstance(rec, dict):
        return ["a lesson must be a JSON object"]
    out = ["missing field %r" % k for k in REQUIRED if k not in rec]
    out += ["unexpected field" for k in rec if k not in REQUIRED]
    if out:
        return out
    if not (isinstance(rec["id"], str) and ID.fullmatch(rec["id"])):
        out.append("id must look like ls_<8 hex>")
    if not (isinstance(rec["evidence_id"], str) and RECORD_ID.fullmatch(rec["evidence_id"])):
        out.append("evidence_id must be an opaque record id like lc_<8 hex>")
    if not (rec["piece"] == "any" or (isinstance(rec["piece"], str) and PIECE_ID.fullmatch(rec["piece"])
                                      and rec["piece"] in set(piece_ids))):
        out.append("piece must be 'any' or a registered piece id")
    for k, allowed in (("phase", vocab["phases"]), ("scope", vocab["scopes"]), ("when", vocab["when"])):
        if rec[k] not in allowed:
            out.append("%s must be one of the closed vocabulary in brain/lessons/vocab.json" % k)
    if not _is_list_of(rec["tags"], vocab["tags"]):
        out.append("tags must be a non-empty list of distinct tags from the closed vocabulary")
    aa = rec["applies_to"]
    if not _is_list_of(aa, ("any",) + AGENTS) or ("any" in aa and len(aa) > 1):
        out.append("applies_to must be ['any'] or a list of claude and codex")
    exp = _date(rec["expires"])
    if exp is None:
        out.append("expires must be a date (YYYY-MM-DD)")
    elif not stored and not today < exp <= today + dt.timedelta(days=MAX_DAYS):
        out.append("expires must be a future date within a year of writing (a lesson is pruned, not kept for ever)")
    out += _tested_on_problems(rec["tested_on"], today)
    di = rec["derived_into"]
    if not (isinstance(di, list) and all(isinstance(x, str) and DERIVED.fullmatch(x) for x in di)):
        out.append("derived_into entries must look like check:<name>, hook:<name> or impact:<name>")
    names, why = ids.load_names(identifiers)
    if why:
        out.append("identifier scan unavailable (%s), so the lesson cannot be accepted" % why)
    for k in FREE_TEXT:
        out += _text_problems(k, rec[k], vocab, names)
    return out


def _tested_on_problems(tested, today):
    if not isinstance(tested, list):
        return ["tested_on must be a list"]
    out, seen = [], set()
    for e in tested:
        if not (isinstance(e, dict) and set(e) == {"agent", "model", "date", "verdict"}):
            out.append("a tested_on entry needs exactly agent, model, date and verdict")
            continue
        d = _date(e["date"])
        if e["agent"] not in AGENTS:
            out.append("tested_on agent must be claude or codex")
        if not (isinstance(e["model"], str) and MODEL.fullmatch(e["model"])):
            out.append("tested_on model must be the pinned model id")
        if d is None or d > today:
            out.append("tested_on date must be a date that is not in the future")
        if e["verdict"] not in ("followed", "not-followed", "already-handled"):
            out.append("tested_on verdict must be followed, not-followed or already-handled")
        key = (e["agent"], e["model"], e["date"])
        if key in seen:
            out.append("tested_on has a duplicate entry")
        seen.add(key)
    return out


# ------------------------------------------------------------------------------------------- per-agent verdict expiry

def pins_from_config(cfg):
    """{agent: pinned model id} from the per-machine tools file: `model_pin` is Claude's (D5); `model_pins` may add more."""
    out = {}
    if isinstance(cfg.get("model_pin"), str) and cfg["model_pin"]:
        out["claude"] = cfg["model_pin"]
    extra = cfg.get("model_pins")
    if isinstance(extra, dict):
        out.update({a: m for a, m in extra.items() if a in AGENTS and isinstance(m, str) and m})
    return out


def _agents(rec):
    return list(AGENTS) if "any" in rec["applies_to"] else [a for a in AGENTS if a in rec["applies_to"]]


def agent_status(rec, pins):
    """{agent: 'valid' | 'expired' | 'untested'}. A verdict is valid only for the model id it was recorded on, so it
    expires when the pinned model changes; with no pin recorded it cannot be confirmed and counts as expired."""
    out = {}
    for agent in _agents(rec):
        entries = [e for e in rec["tested_on"] if e["agent"] == agent]
        if not entries:
            out[agent] = "untested"
            continue
        latest = max(entries, key=lambda e: e["date"])
        out[agent] = "valid" if pins.get(agent) == latest["model"] else "expired"
    return out


# -------------------------------------------------------------------------------------------------- the stored lessons

def _stance(line):
    s = line.strip().rstrip(".").lower()
    for p in ("do not ", "don't ", "never "):
        if s.startswith(p):
            return "no", s[len(p):]
    if s.startswith("always "):
        s = s[len("always "):]
    return "yes", s


def _overlap(a, b):
    return ((a["piece"] == b["piece"] or "any" in (a["piece"], b["piece"]))
            and (a["phase"] == b["phase"] or "any" in (a["phase"], b["phase"]))
            and set(_agents(a)) & set(_agents(b)))


def contradictions(lessons_list):
    """Pairs of lessons with opposite orders for the same action in overlapping scope: [(lower id, higher id)]."""
    out = []
    ordered = sorted(lessons_list, key=lambda r: r["id"])
    for i, a in enumerate(ordered):
        for b in ordered[i + 1:]:
            (sa, ta), (sb, tb) = _stance(a["line"]), _stance(b["line"])
            if ta == tb and sa != sb and _overlap(a, b):
                out.append((a, b))
    return out


def _piece_ids(root):
    try:
        return {p["id"] for p in pieces.load(root)}
    except (ValueError, OSError):
        return set()


def load(root):
    """[(path, record)] of every lesson file that parses (problems are reported by `check`)."""
    out = []
    for p in brainfiles.list_files(Path(root) / "brain" / "lessons", ".yaml"):
        if FILE.fullmatch(p.name):
            try:
                out.append((p, jsonload.loads(brainfiles.read_text(p, max_bytes=16 * 1024))))
            except (brainfiles.BrainFileError, ValueError):
                continue
    return out


def check(root, *, identifiers, today=None, pins=None):
    today = today or clock.today()
    pins = pins or {}
    issues, live = [], []
    try:
        vocab = load_vocab(root)
    except LessonError as e:
        return [Issue("lesson", WHERE_DIR + "/vocab.json", str(e))]
    piece_ids = _piece_ids(root)
    for p in brainfiles.list_files(Path(root) / "brain" / "lessons", ".yaml"):
        where = "%s/%s" % (WHERE_DIR, p.name)
        if not FILE.fullmatch(p.name):
            issues.append(Issue("lesson", where, "a lesson file must be named ls_<8 hex>.yaml"))
            continue
        try:
            rec = jsonload.loads(brainfiles.read_text(p, max_bytes=16 * 1024))
        except (brainfiles.BrainFileError, ValueError):
            issues.append(Issue("lesson", where, "cannot be read as a JSON lesson"))
            continue
        problems = validate(rec, vocab, identifiers=identifiers, today=today, piece_ids=piece_ids, stored=True)
        issues += [Issue("lesson", where, pr) for pr in problems]
        if problems:
            continue
        if rec["id"] + ".yaml" != p.name:
            issues.append(Issue("lesson", where, "the id does not match the file name"))
            continue
        if _date(rec["expires"]) < today:
            issues.append(Issue("expired-lesson", where, "expired on its expiry date; re-test and renew it, or delete it",
                                next="delete %s on a review branch and ask the other operator to run eng approve" % where))
            continue
        live.append(rec)
        for agent, st in sorted(agent_status(rec, pins).items()):
            if st == "expired":
                issues.append(Issue("stale-verdict", where, "the recorded verdict for %s no longer applies (the pinned model "
                                                           "changed, or none is pinned); re-test it" % agent, level="warn"))
    for a, b in contradictions(live):
        issues.append(Issue("contradiction", WHERE_DIR, "%s and %s give opposite orders for the same action" % (a["id"], b["id"]),
                            next="delete or narrow one of them on a review branch"))
    return issues


# ------------------------------------------------------------------------------------------ candidate and promote stubs

def _hex(id_hex):
    return (id_hex or (lambda: secrets.token_hex(4)))()


def candidate_new(directory, *, piece, source, source_id, note, id_hex=None, today=None):
    """Write `lc_<8 hex>.json` (exclusive create, mode 0600) into a piece's `lesson-candidates/` folder. The note is the
    operator's own free line and stays in the piece; promote never copies it."""
    if not (isinstance(piece, str) and PIECE_ID.fullmatch(piece)):
        raise LessonError("candidate: piece must be a piece id")
    if source not in SOURCES:
        raise LessonError("candidate: source must be one of: %s" % ", ".join(SOURCES))
    if not (isinstance(source_id, str) and RECORD_ID.fullmatch(source_id)):
        raise LessonError("candidate: source_id must be an opaque record id")
    if not (isinstance(note, str) and note.strip() and "\n" not in note and "\r" not in note and len(note) <= TEXT_MAX):
        raise LessonError("candidate: the note must be one non-empty line")
    rec = {"id": "lc_" + _hex(id_hex), "created": (today or clock.today()).isoformat(), "piece": piece, "source": source,
           "source_id": source_id, "note": note.strip()}
    d = Path(directory)
    d.mkdir(parents=True, exist_ok=True)
    path = d / (rec["id"] + ".json")
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        raise LessonError("candidate: that id already exists") from None
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    return path


@dataclass
class Promoted:
    path: Path
    branch: str
    next: str
    lesson: dict


def _candidate_problems(c):
    ok = (isinstance(c, dict) and set(c) == {"id", "created", "piece", "source", "source_id", "note"}
          and isinstance(c["id"], str) and re.fullmatch(r"lc_[0-9a-f]{8}", c["id"]) and _date(c["created"])
          and isinstance(c["piece"], str) and PIECE_ID.fullmatch(c["piece"]) and c["source"] in SOURCES
          and isinstance(c["source_id"], str) and RECORD_ID.fullmatch(c["source_id"]) and isinstance(c["note"], str))
    return [] if ok else ["the candidate is malformed"]


def promote(root, candidate, fields, *, person, identifiers, today=None, id_hex=None):
    """Turn a candidate plus a human-written one-liner into `brain/lessons/ls_<id>.yaml` for review by the other operator."""
    root = Path(root)
    bad = _candidate_problems(candidate)
    if bad:
        raise LessonError("promote refused: " + bad[0])
    if not (isinstance(person, str) and PERSON.fullmatch(person)):
        raise LessonError("promote refused: person must be a registered person id")
    if not isinstance(fields, dict):
        raise LessonError("promote refused: the lesson fields must be an object")
    extra = [k for k in fields if k not in HUMAN_FIELDS]
    if extra:
        raise LessonError("promote refused: a lesson carries only these fields: %s" % ", ".join(HUMAN_FIELDS))
    missing = [k for k in HUMAN_FIELDS if k not in fields]
    if missing:
        raise LessonError("promote refused: missing field %s" % ", ".join(missing))
    if fields["piece"] not in ("any", candidate["piece"]):
        raise LessonError("promote refused: a candidate can only promote a lesson for its own piece or for any piece")
    today = today or clock.today()
    rec = {"id": "ls_" + _hex(id_hex), **{k: fields[k] for k in HUMAN_FIELDS}, "evidence_id": candidate["id"],
           "tested_on": [], "derived_into": []}
    problems = validate(rec, load_vocab(root), identifiers=identifiers, today=today, piece_ids=_piece_ids(root))
    if problems:
        raise LessonError("promote refused: " + "; ".join(problems))
    path = root / "brain" / "lessons" / (rec["id"] + ".yaml")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    except FileExistsError:
        raise LessonError("promote refused: that lesson already exists") from None
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    branch = "review/%s/lesson-%s" % (person, rec["id"])
    nxt = ("Next: commit the new lesson on branch %s; the other operator reviews the diff against the candidate and runs "
           "eng approve %s" % (branch, branch))
    return Promoted(path=path, branch=branch, next=nxt, lesson=rec)
