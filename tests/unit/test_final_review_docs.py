"""Spec 12, the preparation part: the documents that make the final review possible are present, honest and not stale.

Static checks only (no agent session, no network, nothing run for real):
- `specs/TESTS.md` carries an implementation map: every test id of the ownership table has a row saying `built`, `partial`,
  `deferred` (with the `specs/later.md` pointer), `superseded` or `missing` (with its owner spec); every file a row cites exists;
  the list of missing tests equals the rows marked `missing`;
- every spec has a Tests section and a Status block heading (whether the block is filled is a human reading, not a script);
- `docs/honest-limits.md`: exists, dated count, the sections the spec names, and no bare claim of "verified";
- `docs/checklists/12.md`: the timed cold open for a new person, owner-run, nothing marked done, every `eng` verb real;
- `docs/reviews/round-4-brief.md`: what the final reviewers are given and told to report.
The cold open and the reviews themselves are owner-run or reviewer-run: they are never faked here."""
import re
import unittest
from pathlib import Path

from tests import support  # noqa: F401

REPO = Path(__file__).resolve().parents[2]
TESTS_MD = REPO / "specs" / "TESTS.md"
LIMITS = REPO / "docs" / "honest-limits.md"
CHECKLIST = REPO / "docs" / "checklists" / "12.md"
BRIEF = REPO / "docs" / "reviews" / "round-4-brief.md"
STATUSES = {"built", "partial", "deferred", "superseded", "missing", "pending"}


def text(p):
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def ownership_tokens(md):
    """The ids of the ownership table (the first table of TESTS.md): T1, T6a, W1-core, W7b ..."""
    head = md.split("## Implementation map")[0]
    toks = set()
    for line in head.splitlines():
        m = re.match(r"\| ((?:T|W)\d+[a-c]?(?:-core|-B')?)(?=[\s|])", line)
        if m:
            toks.add(m.group(1))
    return toks


def map_rows(md):
    """(token, status, implemented-by, notes) for every row of the implementation map."""
    if "## Implementation map" not in md:
        return []
    body = md.split("## Implementation map", 1)[1]
    rows = []
    for line in body.splitlines():
        m = re.match(r"\| `((?:T|W)\d+[a-c]?(?:-core|-B')?)`[^|]*\| ([a-z]+) \| ([^|]*)\| (.*)\|\s*$", line)
        if m:
            rows.append((m.group(1), m.group(2), m.group(3), m.group(4)))
    return rows


def cited_paths(cell):
    return [p.split("::")[0] for p in re.findall(r"`((?:tests|machinery|docs|specs)/[^`\s]+)`", cell)]


def real_verbs():
    src = (REPO / "machinery" / "lib" / "bwlib" / "cli.py").read_text(encoding="utf-8")
    block = src[src.index("verbs = {"):src.index("if argv[0] not in verbs")]
    return set(re.findall(r'"([a-z-]+)":', block))


class ImplementationMapTests(unittest.TestCase):
    def setUp(self):
        self.md = text(TESTS_MD)
        self.rows = map_rows(self.md)

    def test_the_map_exists_and_is_not_empty(self):
        self.assertIn("## Implementation map", self.md)
        self.assertGreaterEqual(len(self.rows), 60)

    def test_every_id_of_the_ownership_table_has_a_row(self):
        have = {r[0] for r in self.rows}
        want = ownership_tokens(self.md)
        self.assertGreaterEqual(len(want), 60)
        self.assertEqual(sorted(want - have), [], "ids with no row in the implementation map")

    def test_no_row_names_an_id_the_ownership_table_does_not_have(self):
        self.assertEqual(sorted({r[0] for r in self.rows} - ownership_tokens(self.md)), [])

    def test_every_status_is_one_of_the_six_words(self):
        for tok, status, _by, _notes in self.rows:
            self.assertIn(status, STATUSES, tok)

    def test_built_and_partial_rows_cite_files_that_exist(self):
        for tok, status, by, notes in self.rows:
            if status in ("built", "partial"):
                paths = cited_paths(by)
                self.assertTrue(paths, f"{tok} ({status}) cites no test file")
                for p in paths:
                    self.assertTrue((REPO / p).exists(), f"{tok}: {p} does not exist")

    def test_every_cited_path_in_the_whole_map_section_exists(self):
        section = self.md.split("## Implementation map", 1)[1]
        paths = cited_paths(section)
        self.assertGreaterEqual(len(paths), 80)
        for p in paths:
            self.assertTrue((REPO / p).exists(), f"{p} does not exist")

    def test_every_class_the_map_names_exists_in_its_file(self):
        section = self.md.split("## Implementation map", 1)[1]
        named = re.findall(r"`(tests/[^`\s:]+)::(\w+)`", section)
        self.assertGreaterEqual(len(named), 20)
        for path, cls in named:
            self.assertRegex(text(REPO / path), r"(?m)^class %s\b" % cls, f"{path}::{cls}")

    def test_the_per_spec_table_has_a_row_for_every_spec_that_has_a_tests_section(self):
        self.assertIn("### Per-spec items", self.md)
        section = self.md.split("### Per-spec items", 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
        listed = set(re.findall(r"(?m)^\| `(\d\d[a-g]?)` ", section))
        want = {p.name.split("-")[0] for p in (REPO / "specs").glob("[0-1][0-9]*.md") if not p.name.startswith("00-index")}
        self.assertEqual(sorted(want - listed), [])
        for line in section.splitlines():
            m = re.match(r"\| `(\d\d[a-g]?)` \| ([^|]*)\| ([a-z]+) \|", line)
            if m:
                self.assertIn(m.group(3), STATUSES, line[:60])

    def test_deferred_rows_point_at_the_deferred_list_and_it_names_the_owner(self):
        later = text(REPO / "specs" / "later.md")
        self.assertIn("Deferred", later)
        for tok, status, by, notes in self.rows:
            if status == "deferred":
                self.assertIn("specs/later.md", by + notes, tok)
                self.assertRegex(by + notes, r"\b(?:0\d[a-g]?|1[0-2])\b", tok)

    def test_pending_rows_name_the_pr_or_branch_and_an_owner_spec(self):
        pend = [r for r in self.rows if r[1] == "pending"]
        # every planned PR is merged: nothing may be pending, and no row may cite a path with a branch prefix
        self.assertEqual(pend, [])
        for tok, _s, by, _n in self.rows:
            self.assertNotRegex(by, r"origin/|spec/\d\d[a-z]?-[a-z-]+:", tok)
        for tok, _s, by, notes in pend:
            self.assertRegex(notes, r"PR #\d+|branch `spec/", tok)
            self.assertRegex(notes, r"owner (?:0\d[a-g]?|1[0-2])\b", tok)
            self.assertNotIn("`tests/", by, tok)  # a pending test is not in this tree: its path carries the branch prefix

    def test_missing_and_partial_rows_name_an_owner_spec(self):
        for tok, status, by, notes in self.rows:
            if status in ("missing", "partial"):
                self.assertRegex(by + notes, r"owner (?:0\d[a-g]?|1[0-2])\b", tok)

    def test_the_missing_list_equals_the_rows_marked_missing(self):
        self.assertIn("### Missing tests", self.md)
        section = self.md.split("### Missing tests", 1)[1].split("\n### ", 1)[0].split("\n## ", 1)[0]
        listed = set(re.findall(r"^- `((?:T|W)\d+[a-c]?(?:-core|-B')?)`", section, flags=re.M))
        marked = {r[0] for r in self.rows if r[1] == "missing"}
        self.assertEqual(sorted(listed ^ marked), [])
        self.assertGreaterEqual(len(marked), 3)

    def test_nothing_is_called_verified_that_the_map_says_runs_only_against_fakes(self):
        low = self.md.split("## Implementation map", 1)[1].lower()
        self.assertNotRegex(low, r"(?<!not )(?<!un)(?<!only )\bverified\b")


class EverySpecHasTestsAndAStatusBlockTests(unittest.TestCase):
    def specs(self):
        out = []
        for p in sorted((REPO / "specs").glob("[0-1][0-9]*.md")):
            if p.name.startswith("00-index"):
                continue
            out.append(p)
        return out

    def test_there_are_specs_to_check(self):
        self.assertGreaterEqual(len(self.specs()), 25)

    def test_each_has_a_tests_heading(self):
        for p in self.specs():
            self.assertRegex(text(p), r"(?im)^#+ .*\btests\b", p.name)

    def test_each_has_a_status_heading(self):
        for p in self.specs():
            self.assertRegex(text(p), r"(?im)^#+ .*\bstatus\b", p.name)

    def test_the_final_review_spec_asks_for_exactly_this_check(self):
        s = text(REPO / "specs" / "12-final-review.md")
        self.assertIn("every spec has a Tests section", s)


class HonestLimitsTests(unittest.TestCase):
    def setUp(self):
        self.t = text(LIMITS)
        self.low = self.t.lower()

    def test_it_exists_and_stays_one_readable_page(self):
        self.assertTrue(LIMITS.is_file())
        self.assertLessEqual(len(self.t.splitlines()), 140)
        self.assertGreater(len(self.t), 3000)

    def test_it_has_the_sections_the_spec_names(self):
        for heading in ("what was tested", "built, but checked only with", "owner-run", "known accepted gaps", "size"):
            self.assertIn(heading, self.low, heading)

    def test_it_gives_the_agent_versions_and_says_n(self):
        self.assertIn("2.1.287", self.t)
        self.assertIn("0.169.0", self.t)
        self.assertRegex(self.t, r"\bn\s*=\s*\d+")

    def test_the_line_count_is_dated_and_reproducible(self):
        self.assertRegex(self.t, r"[Cc]ounted on 20\d\d-\d\d-\d\d")
        self.assertIn("docs/build/count-lines.py", self.t)
        self.assertTrue((REPO / "docs" / "build" / "count-lines.py").is_file())

    def test_the_parts_that_depend_on_the_redesign_are_marked_not_guessed(self):
        # the redesign has landed: the sections that waited for it are refreshed and the placeholder is gone
        self.assertNotIn("to be refreshed after the client-only-security work lands", self.low)
        self.assertIn("client-only-security", self.low)
        for gap in ("T7", "T20", "W24"):
            self.assertIn(gap, self.t)

    def test_it_never_claims_verified_for_what_was_not_tested(self):
        for m in re.finditer(r"(?i)verified", self.t):
            before = self.t[max(0, m.start() - 14):m.start()].lower()
            self.assertRegex(before, r"(not |only |un|never |nor )$", self.t[max(0, m.start() - 40):m.end() + 20])

    def test_it_says_nothing_real_was_run_and_no_headless_call_was_made_by_this_work(self):
        self.assertIn("synthetic", self.low)
        self.assertIn("no real client", self.low)


class ColdOpenChecklistTests(unittest.TestCase):
    def setUp(self):
        self.t = text(CHECKLIST)
        self.low = self.t.lower()

    def test_it_exists_and_is_owner_run_with_nothing_marked_done(self):
        self.assertTrue(CHECKLIST.is_file())
        self.assertIn("owner-run", self.low)
        self.assertRegex(self.low, r"nothing (?:here )?(?:was|has been) run")
        self.assertNotRegex(self.t, r"(?m)^\|[^|\n]*\| *(pass|fail|done) *\|")

    def test_it_has_the_steps_a_new_person_takes_in_order(self):
        order = [self.low.find(k) for k in ("clone", "setup.sh", "eng doctor", "eng open")]
        self.assertTrue(all(i >= 0 for i in order), order)
        self.assertEqual(order, sorted(order))

    def test_it_has_a_time_budget_per_step_and_a_total(self):
        self.assertRegex(self.low, r"time budget")
        self.assertRegex(self.t, r"(?i)total[^\n]*\d+ ?(?:min|minutes)")
        self.assertGreaterEqual(len(re.findall(r"(?i)\*\*budget:\*\* \d+ ?min", self.t)), 4)

    def test_each_step_has_expected_and_stop_lines(self):
        steps = re.split(r"(?m)^## Step ", self.t)[1:]
        self.assertGreaterEqual(len(steps), 5)
        for s in steps:
            self.assertIn("Expected:", s, s[:40])
            self.assertIn("Stop and write down:", s, s[:40])

    def test_it_uses_the_practice_client_never_a_real_one(self):
        self.assertIn("eng new --synthetic", self.t)
        self.assertIn("no real client", self.low)

    def test_every_eng_verb_it_names_exists(self):
        verbs = real_verbs()
        found = 0
        for chunk in re.findall(r"```.*?```|`[^`\n]+`", self.t, flags=re.S):
            for line in chunk.strip("`").splitlines():
                m = re.search(r"(?:\./machinery/bin/)?\beng\s+([a-z-]+)", line)
                if m and not line.strip().startswith("#"):
                    found += 1
                    self.assertIn(m.group(1), verbs, line)
        self.assertGreaterEqual(found, 5)

    def test_it_does_not_run_anything_real_or_send_anything(self):
        self.assertIn("sends nothing", self.low)
        self.assertNotRegex(self.low, r"--install-wall")

    def test_the_account_question_of_a_second_machine_is_written_down_not_assumed(self):
        self.assertIn("jstarckey5", self.t)
        self.assertRegex(self.low, r"before the (?:timed )?run")


class ReviewerBriefTests(unittest.TestCase):
    def setUp(self):
        self.t = text(BRIEF)
        self.low = self.t.lower()

    def test_it_exists_and_names_the_three_reviewers(self):
        self.assertTrue(BRIEF.is_file())
        for kind in ("security and mechanics", "consistency", "buildability"):
            self.assertIn(kind, self.low, kind)

    def test_reviewers_get_only_the_repo_and_the_tests_not_the_builders_notes(self):
        self.assertRegex(self.low, r"only the repo and the tests|the repository and its tests only")
        for held_back in ("docs/progress.md", "docs/reviews/", "specs/next.md", "docs/decisions.md"):
            self.assertIn(held_back, self.low, held_back)

    def test_it_says_what_to_report_and_how_to_disposition(self):
        for word in ("blocker", "major", "minor", "confirmed", "plausible", "not read"):
            self.assertIn(word, self.low, word)
        for d in ("accepted", "deferred", "rejected"):
            self.assertIn(d, self.low, d)

    def test_it_has_a_ready_to_paste_block_per_reviewer(self):
        self.assertGreaterEqual(self.t.count("```text"), 3)

    def test_it_makes_no_claim_about_what_the_redesign_will_become(self):
        self.assertIn("client-only-security", self.low)
        self.assertRegex(self.low, r"(?:refresh|fill in|replace) .*after the redesign|after the client-only-security work lands")

    def test_it_does_not_run_the_review_and_spends_no_model_call_itself(self):
        self.assertRegex(self.low, r"this (?:page|brief) does not run")


class Checklist07aTests(unittest.TestCase):
    def setUp(self):
        self.t = text(REPO / "docs" / "checklists" / "07a.md")

    def test_it_exists_is_owner_run_and_has_no_result_filled_in(self):
        self.assertTrue(self.t)
        self.assertRegex(self.t.lower(), r"nothing here was run")
        self.assertNotRegex(self.t, r"(?m)^\|[^|\n]*\| *(pass|fail|done) *\|")

    def test_it_covers_the_four_owner_run_items_of_the_status_block(self):
        for item in ("`eng new` at a real terminal", "interactive first prompt", "what the client would read", "second operator opens cold"):
            self.assertIn(item.lower(), self.t.lower().replace("`", "`"), item)

    def test_every_eng_verb_it_names_exists(self):
        verbs = real_verbs()
        for chunk in re.findall(r"`[^`\n]+`", self.t):
            m = re.search(r"\beng\s+([a-z-]+)", chunk)
            if m:
                self.assertIn(m.group(1), verbs, chunk)


if __name__ == "__main__":
    unittest.main()
