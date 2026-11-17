"""W4 (spec without tests): every numbered spec has a non-empty Tests section, and TESTS.md owners exist."""
import unittest

from tests import brainfix, support
from bwlib import specs_check


class PlantedTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)

    def spec(self, name):
        return self.root / "specs" / name

    def check(self):
        return specs_check.check(self.root)

    def test_baseline_is_clean(self):
        self.assertEqual([i.line() for i in self.check() if i.level == "fail"], [])

    def test_a_spec_without_a_tests_section(self):
        brainfix.edit(self.spec("03-brain.md"), "## Tests (write first)", "## Checks (write first)")
        got = [i for i in self.check() if i.level == "fail"]
        self.assertEqual([i.code for i in got], ["spec-without-tests"])
        self.assertIn("specs/03-brain.md", got[0].where)

    def test_a_spec_with_an_empty_tests_section(self):
        p = self.spec("03-brain.md")
        text = p.read_text()
        head, _, rest = text.partition("## Tests (write first)")
        _, _, tail = rest.partition("## Done when")
        p.write_text(head + "## Tests (write first)\n\n## Done when" + tail)
        got = [i for i in self.check() if i.level == "fail"]
        self.assertEqual([i.code for i in got], ["spec-without-tests"])
        self.assertIn("empty", got[0].message)

    def test_a_placeholder_is_not_a_test(self):
        p = self.spec("03-brain.md")
        text = p.read_text()
        head, _, rest = text.partition("## Tests (write first)")
        _, _, tail = rest.partition("## Done when")
        p.write_text(head + "## Tests (write first)\nTBD\n\n## Done when" + tail)
        self.assertTrue([i for i in self.check() if i.code == "spec-without-tests"])

    def test_a_combined_heading_counts(self):
        brainfix.edit(self.spec("01b-spikes-codex.md"), "## Deliverables / Tests / Done when", "## Deliverables / Tests / Done when")
        self.assertEqual([i for i in self.check() if i.code == "spec-without-tests"], [])

    def test_a_new_spec_file_with_no_tests_is_found(self):
        brainfix.write(self.spec("13-new-thing.md"), "# Spec 13\n\n## Goal\nSomething.\n\n## Status block\n(fill at the end)\n")
        got = [i for i in self.check() if i.code == "spec-without-tests"]
        self.assertEqual([i.where for i in got], ["specs/13-new-thing.md"])

    def test_non_spec_files_in_the_folder_are_ignored(self):
        brainfix.write(self.spec("notes.md"), "# notes\nno tests here\n")
        self.assertEqual([i for i in self.check() if i.code == "spec-without-tests"], [])

    def test_the_index_and_tests_table_are_not_specs(self):
        self.assertTrue(self.spec("00-index.md").is_file())
        self.assertEqual([i for i in self.check() if i.where.endswith("00-index.md")], [])

    def test_an_owner_in_the_tests_table_with_no_spec_file(self):
        brainfix.edit(self.spec("TESTS.md"), "| W4 audit finds plants | 03 |", "| W4 audit finds plants | 99 |")
        got = [i for i in self.check() if i.code == "dangling-reference"]
        self.assertTrue(got)
        self.assertIn("99", got[0].message)

    def test_a_test_id_cited_by_a_spec_that_the_table_does_not_list_is_a_warning(self):
        brainfix.edit(self.spec("03-brain.md"), "W3, W4 (", "W3, W4, W97 (")
        got = [i for i in self.check() if "W97" in i.message]
        self.assertEqual([i.level for i in got], ["warn"])

    def test_the_table_owner_spec_should_cite_the_test(self):
        brainfix.edit(self.spec("03-brain.md"), "W3, W4 (", "W3, W9 (")
        got = [i for i in self.check() if "W4" in i.message and "03" in i.message]
        self.assertTrue(got)
        self.assertEqual({i.level for i in got}, {"warn"})

    def test_unreadable_spec_is_a_finding_not_a_crash(self):
        self.spec("03-brain.md").write_bytes(b"\xff\xfe\x00")
        self.assertTrue([i for i in self.check() if "03-brain.md" in i.where])


class RealSpecsTests(unittest.TestCase):
    def test_every_real_spec_has_tests(self):
        got = [i for i in specs_check.check(support.ROOT) if i.level == "fail"]
        self.assertEqual([i.line() for i in got], [])


if __name__ == "__main__":
    unittest.main()
