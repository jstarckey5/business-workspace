"""W13: always-loaded text per agent, per working directory (spec 03; DESIGN 3.1: 'budgets are measured by a script that
lists the files each agent loads for each working directory').

What each agent loads is DATA (`machinery/audit/agent-loading.json`), because it is a fact about the agent, not about
us: Claude walks CLAUDE.md up from the working folder and follows an `@AGENTS.md` import [V]; Codex reads AGENTS.md from
the repo root down to the working folder and, in a nested repo, not the main repo's [V-local, UNVERIFIED: no agent
session was run]. The report lists the files with their sizes; the check enforces the numeric budgets (AGENTS.md at most
120 lines and 9,000 characters, CONTEXT.md at most 6,000 characters, one total per working directory) and that the
standing orders reach the agent byte-equal to design/standing-orders.txt.
"""
import os
import stat
from dataclasses import dataclass, field
from pathlib import Path

import jsonload

from . import agentsmd, brainfiles, pieces as pieces_mod, runner
from .brainfiles import Issue

TOTAL_MAX_CHARS = runner.AGENTS_MAX_CHARS + runner.CONTEXT_MAX_CHARS + runner.AGENTS_MAX_CHARS   # root + context + one nested
BUDGETS = {"AGENTS.md": (runner.AGENTS_MAX_CHARS, runner.AGENTS_MAX_LINES), "CONTEXT.md": (runner.CONTEXT_MAX_CHARS, None)}
WALKS = ("ancestors", "repo-root-down")
CONTEXT_MODES = ("root-and-below", "root-only")
MAX_READ = 400_000
ROOM_PLACEHOLDER = "<room>"


class BudgetError(ValueError):
    pass


@dataclass
class LoadedFile:
    path: str
    present: bool
    chars: int = 0
    lines: int = 0
    max_chars: object = None
    max_lines: object = None
    note: str = ""


@dataclass
class Load:
    agent: str
    cwd: str
    verified: bool
    source: str
    files: list = field(default_factory=list)

    @property
    def total_chars(self):
        return sum(f.chars for f in self.files if f.present)


def parse_data(d):
    if not isinstance(d, dict) or not isinstance(d.get("agents"), dict) or not d["agents"]:
        raise BudgetError("agent-loading.json must hold an 'agents' object")
    for name, a in d["agents"].items():
        ok = (isinstance(a, dict) and isinstance(a.get("verified"), bool) and isinstance(a.get("source"), str) and a["source"]
              and a.get("walk") in WALKS and a.get("context_md") in CONTEXT_MODES
              and isinstance(a.get("instruction_files"), list) and a["instruction_files"]
              and all(isinstance(x, str) for x in a["instruction_files"]) and isinstance(a.get("imports"), dict))
        if not ok:
            raise BudgetError("agent-loading.json: agent %r is malformed (verified, source, walk, instruction_files, "
                              "imports and context_md are required)" % name)
    return d


def load_data(root):
    try:
        return parse_data(jsonload.loads(brainfiles.read_text(Path(root) / "machinery" / "audit" / "agent-loading.json")))
    except (brainfiles.BrainFileError, ValueError) as e:
        if isinstance(e, BudgetError):
            raise
        raise BudgetError("machinery/audit/agent-loading.json is missing or unreadable") from None


def _read(root, rel):
    """(text, note): a plain file only. A symlink or oversize file is not read."""
    p = Path(root) / rel
    try:
        lst = os.lstat(p)
    except OSError:
        return None, "not present"
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        return None, "not present (a symlink or special file is ignored)"
    if lst.st_size > MAX_READ:
        return None, "not read (larger than %d bytes)" % MAX_READ
    try:
        return p.read_bytes().decode("utf-8", "replace"), ""
    except OSError:
        return None, "not present"


def _row(root, rel):
    """(LoadedFile, text or None)."""
    text, note = _read(root, rel)
    mc, ml = BUDGETS.get(os.path.basename(rel), (None, None))
    if text is None:
        return LoadedFile(path=rel, present=False, max_chars=mc, max_lines=ml, note=note), None
    return LoadedFile(path=rel, present=True, chars=len(text), lines=len(text.splitlines()), max_chars=mc, max_lines=ml), text


def _join(d, name):
    return name if d == "." else d + "/" + name


def _chain(cwd, start="."):
    """['.', 'pieces', 'pieces/x'] for cwd 'pieces/x' (from `start` down to cwd, each prefix once)."""
    if cwd == start:
        return [start]
    rest = cwd[len(start):].lstrip("/") if start != "." else cwd
    parts, out = rest.split("/"), [start]
    for i in range(len(parts)):
        out.append(_join(start, "/".join(parts[:i + 1])))
    return out


def _git_root(cwd, pcs):
    for p in pcs:
        if cwd == p["path"] or cwd.startswith(p["path"] + "/"):
            return p["path"]
    return "."


def loaded(root, agent, cwd, data, pcs=None):
    """The files `agent` loads when started in `cwd` (relative to the root), in the order it loads them."""
    cfg = data["agents"][agent]
    load = Load(agent=agent, cwd=cwd, verified=cfg["verified"], source=cfg["source"])
    start = "." if cfg["walk"] == "ancestors" else _git_root(cwd, _pieces(root, pcs))
    for d in _chain(cwd, start):
        for inst in cfg["instruction_files"]:
            row, text = _row(root, _join(d, inst))
            if text is None:
                if d == cwd:                       # only the working folder's own missing file is worth listing
                    load.files.append(row)
                continue
            load.files.append(row)
            for imp in cfg["imports"].get(inst, []):
                if "@" + imp in [l.strip() for l in text.split("\n")]:
                    load.files.append(_row(root, _join(d, imp))[0])
        if d == "." and (cfg["context_md"] == "root-and-below" or cwd == "."):
            load.files.append(_row(root, "CONTEXT.md")[0])
    return load


def cwds(root, pcs):
    """Working directories worth measuring: the root, every registered piece, and every room folder of a sealed piece
    (or a pattern when none exists here)."""
    out = ["."]
    for p in pcs:
        out.append(p["path"])
        if p.get("seal"):
            base = Path(root) / p["path"]
            try:
                rooms = sorted(n for n in os.listdir(base) if n.startswith("rm_") and (base / n).is_dir()
                               and not (base / n).is_symlink())[:50]
            except OSError:
                rooms = []
            out += ["%s/%s" % (p["path"], r) for r in rooms] or ["%s/%s" % (p["path"], ROOM_PLACEHOLDER)]
    return out


def _pieces(root, pcs):
    if pcs is not None:
        return pcs
    try:
        return pieces_mod.load(root)
    except (ValueError, OSError):
        return []


def report(root, pcs=None, data=None):
    pcs = _pieces(root, pcs)
    data = data or load_data(root)
    return [loaded(root, agent, cwd, data, pcs) for agent in sorted(data["agents"]) for cwd in cwds(root, pcs)]


def _real(root, load):
    """A working directory that exists here (the room pattern and pieces that are not cloned are not measured)."""
    return load.cwd == "." or (Path(root) / load.cwd).is_dir()


def check(root, pcs=None, data=None):
    root = Path(root)
    try:
        loads = report(root, pcs, data)
        canon = brainfiles.read_text(root / "design" / "standing-orders.txt")
    except (BudgetError, brainfiles.BrainFileError) as e:
        return [Issue("budget", "machinery/audit/agent-loading.json", "the loading data or the canonical standing orders "
                                                                     "could not be read: %s" % e)]
    real = [l for l in loads if _real(root, l)]
    issues, seen = [], {}
    for l in real:
        for f in l.files:
            if f.present and (f.max_chars is not None):
                seen.setdefault(f.path, (f, set()))[1].add(l.agent)
    for path, (f, agents) in sorted(seen.items()):
        who = ", ".join(sorted(agents))
        if f.chars > f.max_chars:
            issues.append(Issue("budget", path, "%s has %d characters (budget %d); loaded by %s" % (path, f.chars, f.max_chars, who)))
        if f.max_lines is not None and f.lines > f.max_lines:
            issues.append(Issue("budget", path, "%s has %d lines (budget %d); loaded by %s" % (path, f.lines, f.max_lines, who)))
    for l in real:
        if l.total_chars > TOTAL_MAX_CHARS:
            issues.append(Issue("budget", "%s @ %s" % (l.agent, l.cwd), "%s at %s: total always-loaded text is %d characters "
                                "(budget %d)" % (l.agent, l.cwd, l.total_chars, TOTAL_MAX_CHARS)))
    bad_paths = set()
    for l in real:
        carriers, markers = 0, 0
        for f in l.files:
            if not (f.present and os.path.basename(f.path) == "AGENTS.md"):
                continue
            text = (root / f.path).read_text(encoding="utf-8", errors="replace")
            try:
                block = agentsmd.extract_block(text)
            except ValueError:
                continue
            markers += 1
            if block == canon:
                carriers += 1
            elif f.path not in bad_paths:
                bad_paths.add(f.path)
                issues.append(Issue("standing-orders", f.path, "the standing-orders block in %s differs from "
                                                              "design/standing-orders.txt" % f.path))
        if not carriers and not markers:
            issues.append(Issue("standing-orders", "%s @ %s" % (l.agent, l.cwd),
                                "no always-loaded file carries the standing orders for %s at %s%s"
                                % (l.agent, l.cwd, "" if l.verified else " (unverified loading data)"),
                                level="fail" if l.verified else "warn",
                                next="spec 02b generates each piece's AGENTS.md; for the root, restore AGENTS.md and CLAUDE.md"))
    return issues


def render(loads):
    out = []
    for l in loads:
        tag = "verified" if l.verified else "UNVERIFIED (documented facts used as data)"
        note = " (no room folder here: shown as a pattern)" if l.cwd.endswith("/" + ROOM_PLACEHOLDER) else ""
        out.append("%s @ %s  [%s]%s" % (l.agent, l.cwd, tag, note))
        for f in l.files:
            if not f.present:
                out.append("  %-44s %s" % (f.path, f.note or "not present"))
                continue
            cap = ""
            if f.max_chars is not None:
                cap = "  budget %d chars%s" % (f.max_chars, " / %d lines" % f.max_lines if f.max_lines else "")
            out.append("  %-44s %6d chars %4d lines%s" % (f.path, f.chars, f.lines, cap))
        out.append("  total %d characters (budget %d)" % (l.total_chars, TOTAL_MAX_CHARS))
    return "\n".join(out)
