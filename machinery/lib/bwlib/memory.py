"""brain/memory: symptom notes shared by both operators, with a deterministic lookup (spec 03).

`brain/memory/<slug>.md`:
  # <title: the symptom in a few words>
  Symptom / Cause / Fix: one line each      Tags: comma-separated slugs
  Source: a path inside this repo (an ADR or a spec) that shows the evidence      Cost note: what the note costs
No client information and no credentials ever go in a note. Lookup scores a query by how many of its words appear in a
note's title, symptom, fix and tags; no model, no network, the same answer every time.
"""
import re
from pathlib import Path

from . import brainfiles
from .brainfiles import Issue

FIELDS = ("Symptom", "Cause", "Fix", "Tags", "Source", "Cost note")
SLUG = re.compile(r"[a-z][a-z0-9-]{1,40}")
STOP = frozenset("the and for with that this from but are was were not has have had its into onto out over than then "
                 "them they you your can will would should could when what why how all any one two also only just "
                 "yet who whom".split())
WORD = re.compile(r"[a-z0-9]+")


def _dir(root):
    return Path(root) / "brain" / "memory"


def _tokens(text):
    out = set()
    for w in WORD.findall(text.lower()):
        if len(w) < 3 or w in STOP:
            continue
        if len(w) > 4 and w.endswith("es") and not w.endswith("ses"):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.add(w)
    return out


def _parse(path):
    where = "brain/memory/" + Path(path).name
    try:
        title, fields = brainfiles.parse_labelled(brainfiles.read_text(path))
    except brainfiles.BrainFileError as e:
        return None, [Issue("memory", where, str(e))]
    issues = []
    for k in fields:
        if k not in FIELDS:
            issues.append(Issue("memory", where, "unknown field %r (allowed: %s)" % (k, ", ".join(FIELDS))))
    for k in FIELDS:
        if not fields.get(k, "").strip():
            issues.append(Issue("memory", where, "missing %r" % k))
    tags = [t.strip() for t in fields.get("Tags", "").split(",") if t.strip()]
    if any(not SLUG.fullmatch(t) for t in tags):
        issues.append(Issue("memory", where, "tags must be lower-case slugs separated by commas"))
    note = {"slug": Path(path).stem, "title": title, "symptom": fields.get("Symptom", ""),
            "cause": fields.get("Cause", ""), "fix": fields.get("Fix", ""), "tags": tags,
            "source": fields.get("Source", ""), "cost_note": fields.get("Cost note", ""), "path": where}
    return note, issues


def load(root):
    out = []
    for p in brainfiles.list_files(_dir(root), ".md"):
        n, _ = _parse(p)
        if n is not None:
            out.append(n)
    return out


def _source_problem(root, source):
    if not source or source.startswith("/") or ".." in Path(source).parts or "\\" in source:
        return "Source must be a relative path inside this repo"
    return None


def check(root):
    issues = []
    for p in brainfiles.list_files(_dir(root), ".md"):
        note, found = _parse(p)
        issues += found
        if note is None or not note["source"]:
            continue
        bad = _source_problem(root, note["source"])
        if bad:
            issues.append(Issue("memory", note["path"], bad))
        elif not (Path(root) / note["source"]).is_file():
            issues.append(Issue("dangling-reference", note["path"], "Source names a file that does not exist: %s"
                                % note["source"]))
    return issues


def lookup(root, query, limit=5):
    """[(score, note)] best first; notes that share no word with the query are left out."""
    q = _tokens(query or "")
    if not q:
        return []
    scored = []
    for n in load(root):
        have = _tokens(" ".join([n["title"], n["symptom"], n["fix"], " ".join(n["tags"])]))
        score = len(q & have)
        if score:
            scored.append((score, n))
    scored.sort(key=lambda sn: (-sn[0], sn[1]["slug"]))
    return scored[:limit]


def render(note):
    return "\n".join(["# " + note["title"], "Symptom: " + note["symptom"], "Cause: " + note["cause"],
                      "Fix: " + note["fix"], "Source: " + note["source"], "Note: brain/memory/%s.md" % note["slug"]]) + "\n"
