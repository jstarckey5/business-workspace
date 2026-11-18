"""Spec 07d: the documents a non-builder needs before the first real client: the week-one operator guide (ONE page), the PR review
checklist, "how to run the tests", and the engagement-letter checklist template. Static checks only (no agent session, no network):
the files exist and say the things the spec names; every `eng` command in a fenced block of the guide or the test guide names a
verb the CLI really has, and every `eng admin` task or `eng approve` form is one `approve.USAGE` or the admin dispatcher knows.
The run of the guide on the practice client is owner-run (docs/checklists/07d.md): it is never faked here."""
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401
from bwlib import approve

REPO = Path(__file__).resolve().parents[2]
GUIDE = REPO / "docs" / "week-one-guide.md"
REVIEW = REPO / "docs" / "pr-review-checklist.md"
TESTING = REPO / "docs" / "how-to-run-the-tests.md"
LETTER = REPO / "docs" / "templates" / "engagement-letter-checklist.md"


def text(p):
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def cli_verbs():
    src = (REPO / "machinery" / "lib" / "bwlib" / "cli.py").read_text(encoding="utf-8")
    block = src[src.index("verbs = {"):src.index("if argv[0] not in verbs")]
    return set(re.findall(r'"([a-z-]+)":', block))


def commands(doc):
    """Every `eng ...` command line inside fenced code blocks and inline code spans, as a list of words after `eng`."""
    found = []
    for chunk in re.findall(r"```.*?```|`[^`\n]+`", doc, flags=re.S):
        for line in chunk.strip("`").splitlines():
            m = re.search(r"(?:\./machinery/bin/)?\beng\s+(.+)", line)
            if m and not line.strip().startswith("#"):
                found.append(re.split(r"\s+", m.group(1).strip().split("#")[0].strip()))
    return found


class WeekOneGuideTests(unittest.TestCase):
    def setUp(self):
        self.t = text(GUIDE)
        self.low = self.t.lower()

    def test_it_exists_and_is_one_page(self):
        self.assertTrue(GUIDE.is_file())
        self.assertLessEqual(len(self.t.splitlines()), 75)
        self.assertLessEqual(len(self.t), 6500)
        self.assertGreater(len(self.t), 1800)

    def test_it_has_the_five_parts_the_spec_names(self):
        for heading in ("daily commands", "free work", "entering a piece", "what the seal means", "when something blocks"):
            self.assertIn(heading, self.low, heading)

    def test_the_seal_section_is_honest_about_what_rules_do_not_stop(self):
        self.assertRegex(self.low, r"(accident|not a boundary|tricked)")

    def test_blocks_are_met_by_reading_the_next_line_and_never_by_going_around(self):
        self.assertIn("next:", self.low)
        self.assertRegex(self.low, r"(never|do not)[^.]*(work around|skip|bypass|--no-verify)")

    def test_every_eng_verb_it_names_exists(self):
        verbs = cli_verbs()
        cmds = commands(self.t)
        self.assertGreaterEqual(len(cmds), 6)
        for words in cmds:
            self.assertIn(words[0], verbs | {"--help", "--version"}, words)

    def test_every_admin_task_and_approve_form_it_names_is_known(self):
        usage = approve.USAGE
        for words in commands(self.t):
            if words[0] == "admin" and len(words) > 1:
                self.assertIn("eng admin " + words[1], usage + " eng admin room-baseline", words)
            if words[0] == "approve":
                for w in words[1:]:
                    if w.startswith("--") and w not in ("--to",):
                        self.assertIn(w, usage, words)

    def test_it_never_asks_the_reader_to_paste_a_client_name_into_a_session(self):
        self.assertRegex(self.low, r"(never|do not)[^.]*(client name|names)")

    def test_it_points_at_the_other_documents(self):
        for needle in ("docs/runbooks", "docs/secrets-policy.md", "docs/how-to-run-the-tests.md"):
            self.assertIn(needle, self.low, needle)


class ReviewChecklistTests(unittest.TestCase):
    def setUp(self):
        self.t = text(REVIEW)
        self.low = self.t.lower()

    def test_it_exists_with_checkboxes(self):
        self.assertTrue(REVIEW.is_file())
        self.assertGreaterEqual(self.t.count("- [ ]"), 12)

    def test_it_covers_what_a_reviewer_must_check(self):
        for needle in ("approved-by", "control plane", "tests", "generated", "repin", "synthetic", "client name", "bw-push",
                       "not verified", "specs", "adversarial", "slow"):
            self.assertIn(needle, self.low, needle)

    def test_it_says_the_author_never_approves_their_own_change(self):
        self.assertRegex(self.low, r"(author|your own)[^.]*(never|not)[^.]*approv|second (developer|person)")

    def test_it_keeps_the_review_a_check_of_the_claim_not_of_the_summary(self):
        self.assertRegex(self.low, r"(falsify|try to break|reproduce)")


class HowToRunTheTestsTests(unittest.TestCase):
    def setUp(self):
        self.t = text(TESTING)
        self.low = self.t.lower()

    def test_it_exists_and_names_every_tier_and_option(self):
        self.assertTrue(TESTING.is_file())
        for needle in ("--unit", "--integration", "--slow", "--all", "--durations", "-k", "--agent", "bw_kernel_tests=1"):
            self.assertIn(needle, self.low, needle)

    def test_it_explains_the_slow_tier_and_why_it_is_skipped_by_default(self):
        self.assertRegex(self.low, r"slow[^.]*(skipp|default)")
        self.assertIn("tests/slow-tests.json", self.low)

    def test_it_explains_the_cpu_limiter_and_the_rule_of_one_full_tier_at_a_time(self):
        self.assertIn("limit-run.sh", self.low)
        self.assertRegex(self.low, r"(60 ?%|under 60)")
        self.assertRegex(self.low, r"one (full )?(tier|run) at a time|one after the other")

    def test_it_says_which_tier_costs_usage_and_that_it_is_not_part_of_all(self):
        self.assertRegex(self.low, r"agent[^.]*(usage|budget|cost)")
        self.assertRegex(self.low, r"agent[^.]*not[^.]*(--all|all)")

    def test_it_warns_against_running_the_wrapper_of_another_tree(self):
        self.assertRegex(self.low, r"worktree")

    def test_every_eng_verb_it_names_exists_and_every_test_option_is_real(self):
        verbs = cli_verbs()
        for words in commands(self.t):
            self.assertIn(words[0], verbs | {"--help", "--version"}, words)
        src = (REPO / "machinery" / "lib" / "bwlib" / "runner.py").read_text(encoding="utf-8")
        for opt in ("--unit", "--integration", "--slow", "--all", "--durations", "--agent"):
            self.assertIn('"%s"' % opt, src, opt)

    def test_it_says_what_a_pass_looks_like_and_what_to_do_with_a_failure(self):
        self.assertRegex(self.low, r"0 failure")
        self.assertIn("next:", self.low)


class EngagementLetterChecklistTests(unittest.TestCase):
    def setUp(self):
        self.t = text(LETTER)
        self.low = self.t.lower()

    def test_it_exists_with_checkboxes_and_is_not_legal_advice(self):
        self.assertTrue(LETTER.is_file())
        self.assertGreaterEqual(self.t.count("- [ ]"), 15)
        self.assertRegex(self.low, r"not legal advice|counsel")

    def test_it_covers_the_items_the_specs_and_the_open_questions_name(self):
        for needle in ("disclosure schedule", "eng subprocessors --schedule", "recording", "notice", "reuse", "retention",
                       "erasure", "delete", "letter_ref", "contract_ref", "how sure we are", "agent vendor", "who signs",
                       "conflict", "approval"):
            self.assertIn(needle, self.low, needle)

    def test_it_records_references_never_the_documents_or_names(self):
        self.assertRegex(self.low, r"(reference|ref)[^.]*(never|not)[^.]*(document|name)")
        self.assertIsNone(re.search(r"[A-Za-z0-9._-]+@[A-Za-z0-9-]+\.[a-z]{2,}", self.t))

    def test_it_says_the_g0_gate_needs_both_refs_for_a_real_room(self):
        self.assertIn("g0", self.low)

    def test_the_command_it_names_exists(self):
        for words in commands(self.t):
            self.assertIn(words[0], cli_verbs(), words)


class OwnerChecklistTests(unittest.TestCase):
    """docs/checklists/07d.md: the owner-run half. Never faked: every Result cell is blank, and what is NOT built says so."""

    def setUp(self):
        self.t = text(REPO / "docs" / "checklists" / "07d.md")

    def test_it_exists_and_no_result_cell_is_filled_in(self):
        self.assertGreater(len(self.t), 3000)
        rows = [l for l in self.t.splitlines() if l.startswith("|") and not l.startswith("|---") and "Step" not in l]
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            cells = [c.strip() for c in row.strip("|").split("|")]
            self.assertEqual(cells[1:], [""] * (len(cells) - 1), row)

    def test_every_eng_command_in_it_names_a_real_verb(self):
        for words in commands(self.t):
            self.assertIn(words[0], cli_verbs(), words)

    def test_what_is_not_built_is_said_and_matches_the_code(self):
        self.assertIn("install-wall", self.t)
        self.assertNotIn("install-wall", approve.UNBUILT_ADMIN)       # built (bwlib/wallinstall.py): the checklist asks the owner to run it
        self.assertIn("not built", self.t.lower())
        self.assertIn("02c", self.t)

    def test_it_says_the_builder_ran_none_of_it(self):
        self.assertRegex(self.t.lower(), r"builder ran none")


if __name__ == "__main__":
    unittest.main()
