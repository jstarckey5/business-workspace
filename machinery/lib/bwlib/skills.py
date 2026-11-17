"""brain/skills: the one source of skills, generated per agent by spec 02b (spec 03; DESIGN 5, 14).

`brain/skills/<name>/SKILL.md` with a flat front matter:
  name (the folder name), description (one short line), invocation (model | explicit), read_only (true | false),
  scope (root | piece), tags ([...]), cost_note (every rule carries one).
Only a read-only ROOT skill may be model-invocable (the router and the index). Playbooks and every action-taking skill
(`new-piece`) are explicit-only on both agents.
"""
import re
from pathlib import Path

from . import brainfiles
from .brainfiles import Issue

NAME = re.compile(r"[a-z][a-z0-9-]{1,40}")
INVOCATION = ("model", "explicit")
SCOPES = ("root", "piece")
FIELDS = ("name", "description", "invocation", "read_only", "scope", "tags", "cost_note")
MAX_DESCRIPTION = 200


def _dir(root):
    return Path(root) / "brain" / "skills"


def _folders(root):
    d = _dir(root)
    try:
        return sorted(p for p in d.iterdir() if p.is_dir() and not p.is_symlink() and not p.name.startswith("."))
    except OSError:
        return []


def _parse(folder):
    where = "brain/skills/%s/SKILL.md" % folder.name
    f = folder / "SKILL.md"
    try:
        fields, _body = brainfiles.parse_frontmatter(brainfiles.read_text(f))
    except brainfiles.BrainFileError as e:
        return None, [Issue("skill", where, str(e))]
    issues = []
    for k in FIELDS:
        v = fields.get(k)
        if k not in fields or v == "" or v == []:
            issues.append(Issue("rule-no-cost-note" if k == "cost_note" else "skill", where,
                                "missing %r%s" % (k, " (every rule needs a cost note)" if k == "cost_note" else "")))
    for k in fields:
        if k not in FIELDS:
            issues.append(Issue("skill", where, "unknown front matter key %r" % k))
    name = fields.get("name")
    if name is not None and (not isinstance(name, str) or name != folder.name or not NAME.fullmatch(name)):
        issues.append(Issue("skill", where, "name must equal the folder name (a lower-case slug)"))
    desc = fields.get("description")
    if desc is not None and (not isinstance(desc, str) or len(desc) > MAX_DESCRIPTION):
        issues.append(Issue("skill", where, "description must be one line of at most %d characters" % MAX_DESCRIPTION))
    inv = fields.get("invocation")
    if inv is not None and inv not in INVOCATION:
        issues.append(Issue("skill", where, "invocation must be one of: %s" % ", ".join(INVOCATION)))
    if fields.get("scope") is not None and fields["scope"] not in SCOPES:
        issues.append(Issue("skill", where, "scope must be one of: %s" % ", ".join(SCOPES)))
    if "read_only" in fields and not isinstance(fields["read_only"], bool):
        issues.append(Issue("skill", where, "read_only must be true or false"))
    if "tags" in fields and not isinstance(fields["tags"], list):
        issues.append(Issue("skill", where, "tags must be a list like [a, b]"))
    if inv == "model" and (fields.get("read_only") is not True or fields.get("scope") != "root"):
        issues.append(Issue("skill-invocation", where, "only a read-only root skill may be model-invocable; make this "
                                                       "skill explicit-only (DESIGN 5)"))
    skill = {k: fields.get(k) for k in FIELDS}
    skill["name"] = folder.name
    skill["path"] = where
    return skill, issues


def load(root):
    out = []
    for folder in _folders(root):
        s, _ = _parse(folder)
        if s is not None:
            out.append(s)
    return out


def check(root):
    issues = []
    for folder in _folders(root):
        _, found = _parse(folder)
        issues += found
    return issues


def model_invocable(root):
    return sorted(s["name"] for s in load(root) if s["invocation"] == "model")
