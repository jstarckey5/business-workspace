"""The rules register: `brain/facts/rules.json` (spec 03; DESIGN 3.1 'rules are never unconditional: each carries a cost
note and tags'; spec 03 risk 'rule accretion: every rule needs a cost note and a prune path').

Every bullet rule in the root AGENTS.md (working rules, output rules, escalation) has exactly one entry here whose `line`
equals the bullet text; every bullet of the client template (`machinery/templates/room/agents.tmpl`: the twelve starred
client invariants and the client operating rules, CR-25) has one with `"scope": "clients"`. An entry carries: id, kind, line,
tags, cost_note (what obeying it costs, or what it prevents), prune (the condition under which it is deleted) and an optional
scope (`root`, the default, or `clients`). `router.check` compares the files; a bullet with no entry, or an entry with an
empty cost note, prune path or tags, is a finding.
"""
import re
from pathlib import Path

import jsonload

from . import brainfiles
from .brainfiles import Issue

KINDS = ("invariant", "working", "output", "escalation")
FIELDS = ("id", "kind", "line", "tags", "cost_note", "prune", "scope")
SCOPES = ("root", "clients")
SLUG = re.compile(r"[a-z][a-z0-9-]{1,30}")
WHERE = "brain/facts/rules.json"


def path(root):
    return Path(root) / "brain" / "facts" / "rules.json"


def _read(root):
    data = jsonload.loads(brainfiles.read_text(path(root)))
    if not isinstance(data, dict) or set(data) != {"rules"} or not isinstance(data["rules"], list):
        raise ValueError("the register must be {\"rules\": [...]}")
    return data["rules"]


def load(root):
    """The register's entries that are objects; problems are reported by `check`."""
    try:
        return [r for r in _read(root) if isinstance(r, dict)]
    except (brainfiles.BrainFileError, ValueError):
        return []


def _empty(v):
    return not isinstance(v, str) or not v.strip()


def check(root):
    try:
        rows = _read(root)
    except (brainfiles.BrainFileError, ValueError):
        return [Issue("rule-no-cost-note", WHERE, "the rules register is missing or unreadable, so no rule has a cost note",
                      next="restore brain/facts/rules.json")]
    issues, ids, lines = [], set(), set()
    for n, r in enumerate(rows):
        at = "%s[%d]" % (WHERE, n)
        if not isinstance(r, dict):
            issues.append(Issue("rule-register", at, "an entry must be an object"))
            continue
        for k in r:
            if k not in FIELDS:
                issues.append(Issue("rule-register", at, "unexpected field"))
        label = r.get("id") if isinstance(r.get("id"), str) else str(n)
        if _empty(r.get("id")) or _empty(r.get("line")):
            issues.append(Issue("rule-register", at, "an entry needs an id and the rule's line"))
            continue
        if r.get("kind") not in KINDS:
            issues.append(Issue("rule-register", at, "kind must be one of: %s" % ", ".join(KINDS)))
        if "scope" in r and r["scope"] not in SCOPES:
            issues.append(Issue("rule-register", at, "scope must be one of: %s" % ", ".join(SCOPES)))
        if r["id"] in ids:
            issues.append(Issue("rule-register", at, "duplicate id %s" % r["id"]))
        if r["line"] in lines:
            issues.append(Issue("rule-register", at, "duplicate line (%s)" % label))
        ids.add(r["id"])
        lines.add(r["line"])
        if _empty(r.get("cost_note")):
            issues.append(Issue("rule-no-cost-note", at, "rule %s has no cost note" % label))
        if _empty(r.get("prune")):
            issues.append(Issue("rule-no-cost-note", at, "rule %s has no prune path (when is it deleted?)" % label))
        tags = r.get("tags")
        if not (isinstance(tags, list) and tags and all(isinstance(t, str) and SLUG.fullmatch(t) for t in tags)):
            issues.append(Issue("rule-no-cost-note", at, "rule %s has no tags (a rule is never unconditional)" % label))
    return issues
