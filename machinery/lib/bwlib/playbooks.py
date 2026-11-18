"""The playbook shape lint (spec 07a; blueprint 5; analysis BH-PB-01 to BH-PB-05).

A PLAYBOOK is a skill in `brain/skills/<name>/SKILL.md` that is explicit-only and piece-scoped (the clients piece
carries them; `roomkit` places them into a room's `.claude/skills/`). Every playbook has the same nine sections in the
same order, at most 150 lines, a `Lens passes` section whose bullets name lenses that exist in `brain/lenses` and have
the answer field the `frame` record uses (`lens_answers.<name>`), and ends with the one learning-hook line addressed to
the operator. A playbook never carries a trap list of its own (lessons arrive by tag injection, spec 10) and is never
model-invocable (`skills.check` enforces that; a model-invocable skill is simply not a playbook here).

This module only reads and reports (`brainfiles.Issue`); `eng brain check` and `eng audit` run it.
"""
import re
from pathlib import Path

from . import brainfiles, lenses
from .brainfiles import Issue

REQUIRED_SECTIONS = ("Purpose", "Inputs", "Procedure", "Lens passes", "Output contract", "Falsification output", "Gate",
                     "Stop conditions", "Learning hook")
MAX_LINES = 150
LEARNING_LINE = "If this step produced a surprise or a defect, run `eng close --trap`."
TRAP_HEADING = re.compile(r"(?i)\btraps?\b|known issues?|gotchas?|pitfalls?")
LENS_BULLET = re.compile(r"- ([a-z][a-z0-9-]{1,40})")
HEADING = re.compile(r"## (.+?)\s*")


def _where(name):
    return "brain/skills/%s/SKILL.md" % name


def _load(root):
    """[(name, fields, text, body)] for every explicit-only, piece-scoped skill that can be read."""
    base = Path(root) / "brain" / "skills"
    out = []
    try:
        names = sorted(p.name for p in base.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith("."))
    except OSError:
        return out
    for name in names:
        try:
            text = brainfiles.read_text(base / name / "SKILL.md")
            fields, body = brainfiles.parse_frontmatter(text)
        except brainfiles.BrainFileError:
            continue
        if fields.get("invocation") == "explicit" and fields.get("scope") == "piece":
            out.append((name, fields, text, body))
    return out


def playbook_names(root):
    return [name for name, _f, _t, _b in _load(root)]


def sections(body):
    """[(heading, [lines])] in file order."""
    out = []
    for line in body.split("\n"):
        m = HEADING.fullmatch(line) if line.startswith("## ") else None
        if m:
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
    return out


def declared_lenses(root, name):
    """The lens names a playbook declares: the `- <lens>` bullets of its `Lens passes` section, in order."""
    for pname, _f, _t, body in _load(root):
        if pname != name:
            continue
        for heading, lines in sections(body):
            if heading == "Lens passes":
                return [m.group(1) for m in (LENS_BULLET.fullmatch(l.rstrip()) for l in lines) if m]
    return []


def lens_fields(root, slug):
    """The parsed lens (slug, question, output_field, ...) or None when `brain/lenses/<slug>.md` is absent or unreadable."""
    for lens in lenses.load(root):
        if lens["slug"] == slug:
            return lens
    return None


def check(root):
    issues = []
    for name, _fields, text, body in _load(root):
        where = _where(name)
        n = len(text.rstrip("\n").split("\n"))
        if n > MAX_LINES:
            issues.append(Issue("playbook", where, "has %d lines (at most %d, blueprint 5)" % (n, MAX_LINES)))
        secs = sections(body)
        heads = [h for h, _l in secs]
        for req in REQUIRED_SECTIONS:
            if req not in heads:
                issues.append(Issue("playbook", where, "missing section '%s' (every playbook has the same nine)" % req))
        present = [h for h in heads if h in REQUIRED_SECTIONS]
        if present != [h for h in REQUIRED_SECTIONS if h in present]:
            issues.append(Issue("playbook", where, "the sections are not in the standard order (%s)"
                                % ", ".join(REQUIRED_SECTIONS)))
        for h in heads:
            if h not in REQUIRED_SECTIONS and TRAP_HEADING.search(h):
                issues.append(Issue("playbook", where, "a per-playbook trap list ('%s'): known traps arrive as injected "
                                                       "lessons, never in a playbook (BN-PB-04)" % h))
        last = [l for l in text.rstrip("\n").split("\n") if l.strip()]
        if not last or last[-1].strip() != LEARNING_LINE:
            issues.append(Issue("playbook", where, "the learning-hook line is missing or not exact: the file must end with "
                                                   "the same line every playbook ends with"))
        declared = declared_lenses(root, name)
        if not declared:
            issues.append(Issue("playbook", where, "declares no lens (the `Lens passes` section needs at least one "
                                                   "`- <lens>` bullet)"))
        seen = set()
        for slug in declared:
            if slug in seen:
                issues.append(Issue("playbook", where, "declares lens '%s' twice" % slug))
                continue
            seen.add(slug)
            lens = lens_fields(root, slug)
            if lens is None:
                issues.append(Issue("playbook", where, "declares lens '%s', which does not exist in brain/lenses" % slug))
            elif lens["output_field"] != "lens_answers.%s" % slug:
                issues.append(Issue("playbook", where, "declares lens '%s', whose file has no 'Output field: lens_answers.%s' "
                                                       "(a declared lens needs its answer field)" % (slug, slug)))
    return issues
