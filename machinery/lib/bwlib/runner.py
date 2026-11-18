"""Test runner with three tiers and the always-loaded-text budget check (PLAN rule 3, 9).

  unit         every commit
  integration  end of a spec (real git, real files)
  agent        launches a real agent; only when asked, counted against the owner's budget
`--all` means unit + integration. The agent tier is never part of `--all`.
"""
import argparse
import os
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
_LIB = Path(__file__).resolve().parents[1]
for _p in (_LIB, _LIB.parent / "vendor"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

AGENTS_MAX_LINES = 120
AGENTS_MAX_CHARS = 9000
CONTEXT_MAX_CHARS = 6000
TIERS = ("unit", "integration", "agent")


def check_budgets(root):
    """Return a list of problems with the always-loaded files (DESIGN 3.1). Counts characters."""
    root = Path(root)
    problems = []
    agents = root / "AGENTS.md"
    if not agents.is_file():
        problems.append("AGENTS.md is missing")
    else:
        text = agents.read_text(encoding="utf-8")
        lines = len(text.splitlines())
        if lines > AGENTS_MAX_LINES:
            problems.append("AGENTS.md has %d lines (budget %d)" % (lines, AGENTS_MAX_LINES))
        if len(text) > AGENTS_MAX_CHARS:
            problems.append("AGENTS.md has %d characters (budget %d)" % (len(text), AGENTS_MAX_CHARS))
    ctx = root / "CONTEXT.md"
    if ctx.is_file():
        n = len(ctx.read_text(encoding="utf-8"))
        if n > CONTEXT_MAX_CHARS:
            problems.append("CONTEXT.md has %d characters (budget %d)" % (n, CONTEXT_MAX_CHARS))
    return problems


def _flatten(suite):
    for t in suite:
        if isinstance(t, unittest.TestSuite):
            yield from _flatten(t)
        else:
            yield t


def _root_last(root):
    """Put the repo root on sys.path AFTER the standard library. The runner runs unsandboxed as the person, and a model
    session can create a new top-level module in the root (`colorsys.py`): a root that came first would import it in place of
    the standard library (cold review B1, found beyond the reviewer's repro). `unittest` inserts a top-level directory at the
    front unless it is already on the path, so it is added here first."""
    r = os.path.abspath(str(root))                  # the spelling `unittest` compares with
    if r not in sys.path:
        sys.path.append(r)


def discover(root, tier):
    d = Path(root) / "tests" / tier
    if not d.is_dir():
        return unittest.TestSuite()
    _root_last(root)
    return unittest.TestLoader().discover(str(d), pattern="test_*.py", top_level_dir=str(root))


def main(argv=None, default_root=None):
    ap = argparse.ArgumentParser(prog="run-tests", description=__doc__.split("\n")[0])
    ap.add_argument("--unit", action="store_true")
    ap.add_argument("--integration", action="store_true")
    ap.add_argument("--agent", action="store_true", help="agent-driven tests: spends the owner's usage")
    ap.add_argument("--all", action="store_true", help="unit and integration (never the agent tier)")
    ap.add_argument("--root", default=None)
    ap.add_argument("--list", action="store_true", help="list test ids without running")
    ap.add_argument("-k", dest="pattern", default=None, help="only tests whose id contains this text")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root or default_root or Path(__file__).resolve().parents[3]).resolve()
    tiers = []
    if args.unit or args.all or not (args.integration or args.agent):
        tiers.append("unit")
    if args.integration or args.all:
        tiers.append("integration")
    if args.agent:
        tiers.append("agent")
    _root_last(root)

    failed = False
    if not args.list:
        for p in check_budgets(root):
            print("BUDGET: " + p)
            failed = True
    for tier in tiers:
        suite = discover(root, tier)
        tests = [t for t in _flatten(suite)]
        if args.pattern:
            tests = [t for t in tests if args.pattern in t.id()]
            suite = unittest.TestSuite(tests)
        if args.list:
            for t in tests:
                print(t.id())
            continue
        if not tests:
            if tier == "agent":
                print("agent: no tests (allowed)")
                continue
            print("%s: no tests found; an empty tier is a failure" % tier)
            failed = True
            continue
        result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2 if args.verbose else 1).run(suite)
        ok = result.wasSuccessful()
        print("%s: %d test(s), %d failure(s), %d error(s) -> %s"
              % (tier, result.testsRun, len(result.failures), len(result.errors), "ok" if ok else "FAILED"))
        failed = failed or not ok
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
