"""Spec 11 (trimmed): the operating documents are present, honest and consistent with the code. Static checks only: the update and
quarterly-drill runbooks exist and name real verbs and real files; the week-one guide says how rooms run in the VS Code extension
and that its test is still owner-run; every deferred item of the full spec is written down in specs/later.md with a trigger; the
owner-only steps (sharing the repositories with the second operator, the first real drills) are in the owner checklist and are never
claimed as done; the spec's status block says what was and was not built."""
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401
from tests.unit.test_operator_docs import cli_verbs, commands
from bwlib import ops

REPO = Path(__file__).resolve().parents[2]


def text(rel):
    p = REPO / rel
    return p.read_text(encoding="utf-8") if p.is_file() else ""


class Runbooks(unittest.TestCase):
    def test_both_runbooks_exist_and_every_eng_verb_in_them_is_real(self):
        for rel in ("docs/runbooks/update-tools.md", "docs/runbooks/quarterly-drills.md"):
            t = text(rel)
            self.assertGreater(len(t), 1500, rel)
            cmds = commands(t)
            self.assertGreaterEqual(len(cmds), 3, rel)
            for words in cmds:
                self.assertIn(words[0], cli_verbs() | {"--help", "--version"}, (rel, words))

    def test_the_update_runbook_names_the_pin_the_range_file_and_the_checks(self):
        t = text("docs/runbooks/update-tools.md")
        for needle in ("registry/tool-versions.yaml", "./setup.sh", "eng doctor", "sha256", "tested range", "eng agents check codex",
                       "docs/checklists/CR-6.md", "specs/NEXT.md", "eng repin", "VERIFIED_BUILD"):
            self.assertIn(needle, t, needle)
        self.assertRegex(t.lower(), r"(do not|never)[^.]*(widen|skip)")             # a failing check is never worked around
        self.assertRegex(t.lower(), r"same day")                                       # the other machine

    def test_the_quarterly_runbook_names_the_three_drills_and_what_a_record_proves(self):
        t = text("docs/runbooks/quarterly-drills.md")
        for name in ops.DRILLS:
            self.assertIn("eng drills record %s" % name if name in ops.RECORDABLE else "eng backup restore", t, name)
        self.assertIn("eng test -k deletion_drill", t)
        self.assertRegex(t, r"(?i)proves nothing")
        self.assertIn("Do not record a drill that did not pass", t)

    def test_the_drills_verb_text_points_at_files_that_exist(self):
        for rel in (ops.RUNBOOK_UPDATE, ops.RUNBOOK_DRILLS):
            self.assertTrue((REPO / rel).is_file(), rel)

    def test_the_other_runbooks_point_here_and_the_pointers_resolve(self):
        self.assertIn("eng drills", text("docs/runbooks/delete-room.md"))
        for rel in re.findall(r"docs/runbooks/[a-z-]+\.md", text("docs/week-one-guide.md")):
            self.assertTrue((REPO / rel).is_file(), rel)


class WeekOneGuide(unittest.TestCase):
    def test_it_says_how_rooms_run_in_vs_code_and_that_the_test_is_not_done(self):
        t = text("docs/week-one-guide.md")
        self.assertIn("VS Code", t)
        self.assertIn("docs/checklists/CR-6.md", t)
        low = t.lower()
        self.assertIn("has not been done", low)
        self.assertRegex(low, r"until it passes[^.]*terminal")
        self.assertIn("accidents", low)

    def test_it_stays_one_page_and_names_the_reminders(self):
        t = text("docs/week-one-guide.md")
        self.assertLessEqual(len(t.splitlines()), 75)
        self.assertLessEqual(len(t), 6500)
        for needle in ("eng drills", "update-tools.md", "quarterly-drills.md"):
            self.assertIn(needle, t, needle)


class Deferred(unittest.TestCase):
    def test_each_deferred_part_of_the_full_spec_is_in_later_with_a_trigger(self):
        t = text("specs/later.md")
        rows = [r for r in t.splitlines() if r.startswith("| Spec 11:")]
        want = ("eng admin archive", "eng admin migrate", "export copy", "local-data purge", "history-purge script",
                "behavioural isolation self-test")
        for w in want:
            row = [r for r in rows if w in r]
            self.assertEqual(len(row), 1, w)
            self.assertRegex(row[0], r"trigger:", w)


class OwnerOnly(unittest.TestCase):
    def test_sharing_the_repositories_is_owner_only_and_never_marked_done(self):
        t = text("docs/checklists/11.md")
        self.assertIn("OWNER ONLY", t)
        self.assertRegex(t, r"(?i)share[^\n]*repositories")
        self.assertIn("setup.sh", t)
        self.assertIn("eng doctor", t)
        self.assertIn("eng open", t)
        for row in re.findall(r"(?m)^\|[^|\n]*\|[^|\n]*\|\s*(pass|fail|deferred)\s*\|", t):
            self.fail("the builder recorded a result: " + row)
        self.assertIn("11.md", text("docs/checklists/OWNER-TODO.md"))

    def test_the_checklist_never_asks_for_a_real_credential_or_a_real_client(self):
        t = text("docs/checklists/11.md").lower()
        self.assertIn("throwaway", t)
        self.assertNotIn("password", t.replace("password manager", ""))


class SpecStatus(unittest.TestCase):
    def test_the_status_block_is_filled_and_does_not_overclaim(self):
        t = text("specs/11-hardening-and-ops.md")
        self.assertNotIn("(fill at the end)", t)
        for needle in ("**Status:** built", "**Deferred", "**Not verified", "blocked: owner", "OWNER ONLY"):
            self.assertTrue(needle in t, needle)
        self.assertNotRegex(t, r"(?i)\bverified\b[^.\n]*\b(sharing|second operator)\b[^.\n]*\bpass")


if __name__ == "__main__":
    unittest.main()
