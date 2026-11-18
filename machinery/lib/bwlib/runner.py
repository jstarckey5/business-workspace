"""Test runner with three tiers and the always-loaded-text budget check (PLAN rule 3, 9).

  unit         every commit
  integration  end of a spec (real git, real files)
  agent        launches a real agent; only when asked, counted against the owner's budget
`--all` means unit + integration, slow tests included. The agent tier is never part of `--all`.

Slow tests (about 3 seconds or more each: kernel sandbox, pty, real git) are listed in `tests/slow-tests.json`, a JSON list
of test ids. `--unit` and `--integration` skip them with a one-line notice; `--slow` runs only them; `--all` runs
everything. A listed id that no longer exists fails the run. `--durations [N]` prints the N slowest tests (default 20).
"""
import argparse
import json
import os
import sys
import time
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
SLOW_FILE = Path("tests") / "slow-tests.json"
DEFAULT_DURATIONS = 20


class SlowListError(Exception):
    """tests/slow-tests.json is unreadable or not a JSON list of strings."""


def load_slow(root):
    """The slow test ids (a list, in file order, duplicates removed). A missing file means none."""
    path = Path(root) / SLOW_FILE
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SlowListError("%s cannot be read as JSON (%s)" % (SLOW_FILE.as_posix(), e.__class__.__name__))
    if not isinstance(data, list) or not all(isinstance(i, str) for i in data):
        raise SlowListError("%s must be a JSON list of test id strings" % SLOW_FILE.as_posix())
    return list(dict.fromkeys(data))


def _tier_of(test_id):
    for tier in TIERS:
        if test_id.startswith("tests.%s." % tier):
            return tier
    return None


def slow_list_problems(root, tiers):
    """Problems in the slow list for the given tiers: unreadable file, ids of no known tier, ids that no longer exist."""
    try:
        ids = load_slow(root)
    except SlowListError as e:
        return [str(e)]
    existing = {}
    for tier in tiers:
        existing[tier] = {t.id() for t in _flatten(discover(root, tier))}
    problems = []
    for i in ids:
        tier = _tier_of(i)
        if tier is None:
            problems.append("%s lists %s, which is not a test id of any tier (tests.<tier>.<module>.<class>.<test>)"
                            % (SLOW_FILE.as_posix(), i))
        elif tier in existing and i not in existing[tier]:
            problems.append("%s lists %s, which no longer exists" % (SLOW_FILE.as_posix(), i))
    return problems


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


class _TimedResult(unittest.TextTestResult):
    """A text result that also records how long each test took."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.durations = []
        self._t0 = 0.0

    def startTest(self, test):
        super().startTest(test)
        self._t0 = time.perf_counter()

    def stopTest(self, test):
        self.durations.append((time.perf_counter() - self._t0, test.id()))
        super().stopTest(test)


def print_durations(durations, n, tier):
    rows = sorted(durations, key=lambda d: (-d[0], d[1]))[:n]
    print("slowest %d test(s) in %s:" % (len(rows), tier))
    for secs, tid in rows:
        print("  %7.3fs  %s" % (secs, tid))


def _positive(text):
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("%r is not a whole number" % text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return n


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
    ap.add_argument("--slow", action="store_true", help="only the tests listed in tests/slow-tests.json (both tiers "
                    "unless one is named)")
    ap.add_argument("--durations", nargs="?", type=_positive, const=DEFAULT_DURATIONS, default=None, metavar="N",
                    help="after each tier, print the N slowest tests (default %d)" % DEFAULT_DURATIONS)
    ap.add_argument("--root", default=None)
    ap.add_argument("--list", action="store_true", help="list test ids without running")
    ap.add_argument("-k", dest="pattern", default=None, help="only tests whose id contains this text")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root or default_root or Path(__file__).resolve().parents[3]).resolve()
    tiers = []
    if args.unit or args.all or not (args.integration or args.agent):
        tiers.append("unit")
    if args.integration or args.all or (args.slow and not (args.unit or args.agent)):
        tiers.append("integration")
    if args.agent:
        tiers.append("agent")
    _root_last(root)

    failed = False
    if not args.list:
        for p in check_budgets(root):
            print("BUDGET: " + p)
            failed = True
        for p in slow_list_problems(root, tiers):
            print("SLOW LIST: " + p)
            failed = True
    try:
        slow_ids = set(load_slow(root))
    except SlowListError:
        slow_ids = set()  # already reported above (a --list run reports nothing and lists everything)
    for tier in tiers:
        suite = discover(root, tier)
        tests = [t for t in _flatten(suite)]
        if args.pattern:
            tests = [t for t in tests if args.pattern in t.id()]
        skipped = 0
        if args.slow:
            tests = [t for t in tests if t.id() in slow_ids]
        elif not args.all and tier != "agent":
            kept = [t for t in tests if t.id() not in slow_ids]
            skipped = len(tests) - len(kept)
            tests = kept
        suite = unittest.TestSuite(tests)
        if skipped:
            print("%s: skipped %d slow test(s) listed in %s; run --slow for only those or --all for everything"
                  % (tier, skipped, SLOW_FILE.as_posix()), file=sys.stderr if args.list else sys.stdout)
        if args.list:
            for t in tests:
                print(t.id())
            continue
        if not tests and args.slow:
            print("%s: no slow tests to run" % tier)
            continue
        if not tests and skipped:
            continue
        if not tests:
            if tier == "agent":
                print("agent: no tests (allowed)")
                continue
            print("%s: no tests found; an empty tier is a failure" % tier)
            failed = True
            continue
        runner = unittest.TextTestRunner(stream=sys.stderr, verbosity=2 if args.verbose else 1, resultclass=_TimedResult)
        result = runner.run(suite)
        ok = result.wasSuccessful()
        print("%s: %d test(s), %d failure(s), %d error(s) -> %s"
              % (tier, result.testsRun, len(result.failures), len(result.errors), "ok" if ok else "FAILED"))
        failed = failed or not ok
        if args.durations:
            print_durations(result.durations, args.durations, tier)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
