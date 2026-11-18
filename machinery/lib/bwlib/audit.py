"""The weekly audit (spec 03; DESIGN 3.4, W4): `eng audit`.

Runs, and before any control-plane change merges: contradictions, dangling references, map drift (versus what is
cloned), always-loaded budgets per agent per working directory, rules without a cost note, expired lessons, specs without
tests, the delta table of DESIGN section 14, and client names in the brain. Every check returns Issues (fail | warn | info,
each naming the rule and the place, never a value, and ending with the next command). A check that crashes is a failure
(`audit-error`), never a silent pass. The identifier provider is a seam and fails closed.
"""
import os
import re
import stat
from pathlib import Path

from . import (brain, brainfiles, budgets, clock, controlfiles, delta, facts, identifiers as ids, lessons, runner,
               specs_check)
from .brainfiles import Issue

CHECKS = ("content", "lessons", "contradictions", "budgets", "specs", "delta-table", "names", "generated-files")
BUDGET_LINES = re.compile(r"(?:at most|≤)\s*(\d[\d,]*)\s*lines and (\d[\d,]*)\s*characters")
BUDGET_CONTEXT = re.compile(r"CONTEXT\.md.{0,60}?(?:at most|≤)\s*(\d[\d,]*)\s*characters")
STATEMENT_FILES = ("AGENTS.md", "PLAN.md", "design/DESIGN.md")
NAME_SCAN_ROOTS = ("brain", "docs/adr")
NAME_SCAN_FILES = ("AGENTS.md", "CLAUDE.md", "CONTEXT.md", "registry/pieces.yaml")
TEXT_SUFFIXES = (".md", ".json", ".yaml", ".txt")
MAX_NAME_FINDINGS_PER_FILE = 20
ORDER = {"fail": 0, "warn": 1, "info": 2}


def _int(text):
    return int(text.replace(",", ""))


def contradictions(root, today=None):
    """Statements that cannot all be true: two live facts with one subject and two values, and a stated budget for
    AGENTS.md or CONTEXT.md that differs from the enforced one. (Opposite lessons are reported by `lessons.check`.)"""
    root = Path(root)
    today = today or clock.today()
    issues = []
    recs = [r for _p, r in facts.load(root) if isinstance(r, dict)]
    for a, b in facts.contradictions(recs, today):
        issues.append(Issue("contradiction", "brain/facts", "%s and %s state different values for the same subject"
                            % (a["id"], b["id"]), next="re-verify both against their sources; delete the wrong one"))
    spec_files = [p.relative_to(root).as_posix() for p in sorted((root / "specs").glob("*.md"))] if (root / "specs").is_dir() else []
    for rel in list(STATEMENT_FILES) + spec_files:
        try:
            text = brainfiles.read_text(root / rel, max_bytes=2_000_000)
        except brainfiles.BrainFileError:
            continue
        for n, line in enumerate(text.split("\n"), 1):
            for m in BUDGET_LINES.finditer(line):
                got = (_int(m.group(1)), _int(m.group(2)))
                if got != (runner.AGENTS_MAX_LINES, runner.AGENTS_MAX_CHARS):
                    issues.append(Issue("contradiction", "%s:%d" % (rel, n),
                                        "states a budget of %d lines and %d characters for AGENTS.md; the enforced budget is "
                                        "%d lines and %d characters (bwlib/runner.py)"
                                        % (got + (runner.AGENTS_MAX_LINES, runner.AGENTS_MAX_CHARS)),
                                        next="make the statement and bwlib/runner.py agree"))
            for m in BUDGET_CONTEXT.finditer(line):
                if _int(m.group(1)) != runner.CONTEXT_MAX_CHARS:
                    issues.append(Issue("contradiction", "%s:%d" % (rel, n),
                                        "states a budget of %d characters for CONTEXT.md; the enforced budget is %d (bwlib/runner.py)"
                                        % (_int(m.group(1)), runner.CONTEXT_MAX_CHARS),
                                        next="make the statement and bwlib/runner.py agree"))
    return issues


def _name_files(root):
    out = []
    for rel in NAME_SCAN_FILES:
        out.append(rel)
    for top in NAME_SCAN_ROOTS:
        base = root / top
        if not base.is_dir() or base.is_symlink():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and not (Path(dirpath) / d).is_symlink())
            for fn in sorted(filenames):
                if fn.endswith(TEXT_SUFFIXES):
                    out.append((Path(dirpath) / fn).relative_to(root).as_posix())
    return out


def names_in_brain(root, identifiers):
    """Client names anywhere in the brain, the always-loaded files, the registry or the ADRs. Fails closed."""
    root = Path(root)
    names, why = ids.load_names(identifiers)
    if why:
        return [Issue("identifier-scan-unavailable", "audit", "the client identifiers could not be read (%s), so the name check "
                      "cannot run" % why, next="./machinery/bin/eng doctor (the sealed registry must be readable here)")]
    issues = []
    for rel in _name_files(root):
        p = root / rel
        try:
            lst = os.lstat(p)
            if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > 400_000:
                continue
            text = p.read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        hits = 0
        for n, line in enumerate(text.split("\n"), 1):
            if ids.contains_name(line, names):
                issues.append(Issue("names-in-brain", "%s:%d" % (rel, n), "contains a client identifier (the value is not shown)",
                                    next="remove it; only the sealed registry may hold client names"))
                hits += 1
                if hits >= MAX_NAME_FINDINGS_PER_FILE:
                    break
    return issues


def _guard(name, fn):
    try:
        return list(fn())
    except Exception as e:                                           # a crashed check must never read as a pass
        return [Issue("audit-error", name, "the %s check crashed (%s), so it did not run" % (name, type(e).__name__),
                      next="run it again with ./machinery/bin/eng audit and report the failure")]


def _key(i):
    if i.code == "identifier-scan-unavailable":
        return (i.code,)
    if i.code == "standing-orders":
        return (i.code, i.where)
    return (i.code, i.level, i.where, i.message)


def run(root, *, identifiers, today=None, clones=None, cfg=None, pins=None):
    """Every audit finding for the tree at `root`."""
    root = Path(root)
    today = today or clock.today()
    cfg = cfg or {}
    pins = lessons.pins_from_config(cfg) if pins is None else pins
    issues = []
    issues += [i for i in _guard("content", lambda: brain.content_issues(root, identifiers=identifiers, today=today, clones=clones,
                                                                         cfg=cfg)) if i.code != "budget"]
    issues += _guard("lessons", lambda: lessons.check(root, identifiers=identifiers, today=today, pins=pins))
    issues += _guard("contradictions", lambda: contradictions(root, today))
    issues += _guard("budgets", lambda: budgets.check(root))
    issues += _guard("specs", lambda: specs_check.check(root))
    issues += _guard("delta-table", lambda: delta.check(root))
    issues += _guard("names", lambda: names_in_brain(root, identifiers))
    issues += _guard("generated-files", lambda: controlfiles.check(root, cfg) + controlfiles.check_hashlist(root))
    seen, out = set(), []
    for i in issues:
        k = _key(i)
        if k not in seen:
            seen.add(k)
            out.append(i)
    return sorted(out, key=lambda i: (ORDER.get(i.level, 3), i.code, i.where, i.message))


def summary(issues):
    return {"fail": sum(1 for i in issues if i.level == "fail"), "warn": sum(1 for i in issues if i.level == "warn"),
            "info": sum(1 for i in issues if i.level == "info"), "checks": CHECKS}


def render(issues):
    s = summary(issues)
    lines = [i.line() for i in issues]
    lines.append("audit: %d fail, %d warn, %d info (checks: %s)" % (s["fail"], s["warn"], s["info"], ", ".join(CHECKS)))
    return "\n".join(lines)
