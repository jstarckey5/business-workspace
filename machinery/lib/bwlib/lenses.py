"""brain/lenses: one short file per lens (spec 03; DESIGN 3.5; blueprint 7 'Lens passes').

Each lens states a question, the output field a playbook fills (`lens_answers.<slug>`), a stop condition (what makes
the answer non-empty and done) and a cost note. A declared lens with an empty answer is caught by the playbook's stop
condition; this module only checks that the lens itself is complete.
"""
from pathlib import Path

from . import brainfiles
from .brainfiles import Issue

FIELDS = ("Question", "Output field", "Stop condition", "Cost note")
MAX_LINES = 12
KEYS = {"Question": "question", "Output field": "output_field", "Stop condition": "stop_condition",
        "Cost note": "cost_note"}


def _dir(root):
    return Path(root) / "brain" / "lenses"


def _where(root, path):
    return "brain/lenses/" + Path(path).name


def _parse(root, path):
    """(lens dict or None, [Issue])."""
    where = _where(root, path)
    try:
        text = brainfiles.read_text(path)
        title, fields = brainfiles.parse_labelled(text)
    except brainfiles.BrainFileError as e:
        return None, [Issue("lens", where, str(e))]
    issues = []
    if len([l for l in text.split("\n") if l.strip()]) > MAX_LINES:
        issues.append(Issue("lens", where, "too long: a lens is at most %d non-blank lines" % MAX_LINES))
    for k in fields:
        if k not in FIELDS:
            issues.append(Issue("lens", where, "unknown field %r (allowed: %s)" % (k, ", ".join(FIELDS))))
    for k in FIELDS:
        if not fields.get(k, "").strip():
            issues.append(Issue("lens", where, "missing %r (a lens needs a question, an output field, a stop "
                                               "condition and a cost note)" % k))
    slug = Path(path).stem
    lens = {"slug": slug, "title": title, "path": where, **{KEYS[k]: fields.get(k, "") for k in FIELDS}}
    if fields.get("Question", "").strip() and not fields["Question"].rstrip().endswith("?"):
        issues.append(Issue("lens", where, "the question must end with '?'"))
    if fields.get("Output field", "").strip() and fields["Output field"] != "lens_answers." + slug:
        issues.append(Issue("lens", where, "the output field must be 'lens_answers.%s' (the file name)" % slug))
    return lens, issues


def load(root):
    """Every well-formed lens (problems are reported by `check`)."""
    out = []
    for p in brainfiles.list_files(_dir(root), ".md"):
        lens, _ = _parse(root, p)
        if lens is not None:
            out.append(lens)
    return out


def check(root):
    files = brainfiles.list_files(_dir(root), ".md")
    if not files:
        return [Issue("lens", "brain/lenses", "no lenses found (the playbooks declare lenses from this folder)")]
    issues, seen = [], {}
    for p in files:
        lens, found = _parse(root, p)
        issues += found
        if lens is not None and lens["output_field"]:
            first = seen.setdefault(lens["output_field"], lens["path"])
            if first != lens["path"]:
                issues.append(Issue("lens", lens["path"], "duplicate output field (also used by %s)" % first))
    return issues
