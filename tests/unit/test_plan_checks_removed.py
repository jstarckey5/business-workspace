"""WP3 (docs/handoff-lighten-workspace.md): the plan-checking scripts are gone and nothing still points at them.

Removed: the delta-table check (`delta.py`, `delta-checks.json`), the specs-without-tests check (`specs_check.py`) and the
cold-review bundle script (`coldreview.py`, `eng cold-review`) and DESIGN section 14 (the override table); W4 stays, cut down to the plants for the checks that stay. Kept: the
audit's budgets, lessons, contradictions, names and generated-files checks. Each test fails if the removed thing comes back
or if a live file still names it.
"""
import importlib.util
import io
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout

from tests import support
from bwlib import audit, cli

ROOT = support.ROOT
KEPT_CHECKS = ("content", "lessons", "contradictions", "budgets", "names", "generated-files")
REMOVED_MODULES = ("delta", "specs_check", "coldreview")
REMOVED_FILES = ("machinery/lib/bwlib/delta.py", "machinery/lib/bwlib/specs_check.py", "machinery/lib/bwlib/coldreview.py",
                 "machinery/audit/delta-checks.json", "tests/unit/test_delta_table.py", "tests/unit/test_specs_check.py",
                 "tests/integration/test_coldreview_git.py")
# files that state how the workspace works today (history under docs/reviews, docs/progress.md, the handoff and the
# frozen spec status blocks may still tell what happened; they are not scanned)
LIVE = ("machinery", "brain", "AGENTS.md", "CLAUDE.md", "CONTEXT.md", "PLAN.md", "README.md", "design/DESIGN.md",
        "design/reference/README.md", "specs/TESTS.md", "specs/00-index.md", "specs/03-brain.md", "docs/hooks.md")
TEXT = (".py", ".md", ".json", ".yaml", ".txt", ".sh")
STALE = re.compile(r"delta[- _]table|delta-checks|specs_check|specs-check|spec-without-tests|coldreview|cold-review|"
                   r"cold-reviewer protocol|DESIGN (?:section )?14\b|bwlib\.delta|from \. import .*\bdelta\b")
SELF = {"tests/unit/test_plan_checks_removed.py"}


def live_files():
    for rel in LIVE:
        p = ROOT / rel
        if p.is_file():
            yield rel, p
        elif p.is_dir():
            for q in sorted(p.rglob("*")):
                if q.is_file() and q.suffix in TEXT and "__pycache__" not in q.parts and "vendor" not in q.relative_to(ROOT).parts:
                    yield q.relative_to(ROOT).as_posix(), q


class RemovedPiecesTests(unittest.TestCase):
    def test_the_modules_cannot_be_imported(self):
        for name in REMOVED_MODULES:
            self.assertIsNone(importlib.util.find_spec("bwlib." + name), name)

    def test_the_files_are_gone(self):
        for rel in REMOVED_FILES:
            self.assertFalse((ROOT / rel).exists(), rel)

    def test_the_audit_runs_the_reduced_list_and_no_other(self):
        self.assertEqual(audit.CHECKS, KEPT_CHECKS)
        self.assertFalse(hasattr(audit, "delta"))
        self.assertFalse(hasattr(audit, "specs_check"))

    def test_the_summary_names_exactly_the_reduced_list(self):
        self.assertEqual(audit.summary([])["checks"], KEPT_CHECKS)
        self.assertIn("checks: " + ", ".join(KEPT_CHECKS), audit.render([]))

    def test_budgets_stay(self):
        self.assertTrue(callable(audit.budgets.check))
        self.assertTrue((ROOT / "machinery" / "lib" / "bwlib" / "budgets.py").is_file())


class CliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_cold_review_is_an_unknown_verb(self):
        rc, _out, err = self.run_cli("cold-review")
        self.assertEqual(rc, 2)
        self.assertIn("unknown verb", err)
        self.assertIn("Next:", err)

    def test_the_usage_line_does_not_offer_it(self):
        rc, out, _err = self.run_cli("--help")
        self.assertEqual(rc, 0)
        self.assertNotIn("cold-review", out)
        self.assertIn("audit [--budgets|--no-record]", out)

    def test_the_cli_module_does_not_import_or_define_it(self):
        self.assertFalse(hasattr(cli, "coldreview"))
        self.assertFalse(hasattr(cli, "cmd_cold_review"))


class NoDanglingReferenceTests(unittest.TestCase):
    def test_no_live_file_names_a_removed_check_or_the_override_table(self):
        hits = []
        for rel, p in live_files():
            if rel in SELF:
                continue
            for n, line in enumerate(p.read_text(errors="replace").splitlines(), 1):
                if STALE.search(line):
                    hits.append("%s:%d" % (rel, n))
        self.assertEqual(hits, [])

    def test_the_lesson_vocabulary_no_longer_lists_the_verb(self):
        import json
        vocab = json.loads((ROOT / "brain" / "lessons" / "vocab.json").read_text())
        self.assertNotIn("cold-review", vocab["our_verbs"])
        self.assertIn("audit", vocab["our_verbs"])


class DesignIsOneTextTests(unittest.TestCase):
    """DESIGN draft 9: one current text, no override table, no W4, sections numbered without a hole."""

    @classmethod
    def setUpClass(cls):
        cls.text = (ROOT / "design" / "DESIGN.md").read_text()

    def test_it_is_draft_9(self):
        self.assertTrue(self.text.startswith("# Business Workspace: design (draft 9"))

    def test_there_is_no_override_table_and_no_overrides_section(self):
        self.assertNotRegex(self.text, r"(?m)^## \d+\. Overrides")
        self.assertNotIn("| Blueprint rule |", self.text)
        self.assertNotRegex(self.text, r"(?i)this document \*\*overrides\*\*|where specified")

    def test_w4_is_cut_down_to_the_checks_that_stay(self):
        w4 = re.search(r"(?m)^- \*\*W4\*\*.*$", self.text).group(0)
        tests_md = (ROOT / "specs" / "TESTS.md").read_text()
        row = re.search(r"(?m)^\| W4 .*$", tests_md).group(0)
        for line in (w4, row):
            self.assertIn("contradiction", line)
            self.assertIn("map drift", line)
            self.assertNotIn("delta", line)
            self.assertNotIn("without tests", line.replace("(The plants for a spec without tests", ""))
        for w in ("W3", "W5", "W13"):                      # its neighbours stay
            self.assertRegex(self.text, r"(?m)^- \*\*%s\*\*" % w)
            self.assertRegex(tests_md, r"(?m)^\| %s " % w)

    def test_top_level_sections_are_numbered_without_a_hole(self):
        nums = [int(m.group(1)) for m in re.finditer(r"(?m)^## (\d+)\. ", self.text)]
        self.assertEqual(nums, list(range(0, len(nums))))

    def test_codex_stays_a_peer(self):
        self.assertIn("## 5. Agents: Claude Code and Codex", self.text)

    def test_the_budget_statements_the_audit_reads_are_intact(self):
        self.assertIn("**at most 120 lines and 9,000 characters**", self.text)
        self.assertIn("`CONTEXT.md`: at most 6,000 characters", self.text)

    def test_the_reference_folder_says_it_is_background_not_an_override_layer(self):
        readme = (ROOT / "design" / "reference" / "README.md").read_text()
        self.assertIn("background", readme.lower())
        self.assertNotIn("except where", readme)


if __name__ == "__main__":
    unittest.main()
