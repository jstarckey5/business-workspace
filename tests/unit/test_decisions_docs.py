"""Spec 01d tests: the decision and external-question documents are complete and honest."""
import re
import unittest

from tests import support

DOCS = support.ROOT / "docs"


def sections(text, level="### "):
    parts = re.split(r"(?m)^%s" % re.escape(level), text)
    return parts[1:]


class DecisionsTests(unittest.TestCase):
    def setUp(self):
        self.text = (DOCS / "decisions.md").read_text()

    def test_override_recorded_with_date(self):
        self.assertIn("OWNER OVERRIDE", self.text)
        self.assertIn("2026-11-17", self.text.split("## 2.")[0])

    def test_every_day_one_question_has_a_value(self):
        for n in range(1, 11):
            m = re.search(r"(?m)^\| D%d \|(.*)\|(.*)\|(.*)\|\s*$" % n, self.text)
            self.assertIsNotNone(m, "D%d missing" % n)
            self.assertTrue(m.group(2).strip(), "D%d has no value" % n)

    def test_every_open_design_item_listed_with_a_default(self):
        for n in range(1, 15):
            m = re.search(r"(?m)^\| O-%d \|(.*)\|(.*)\|\s*$" % n, self.text)
            self.assertIsNotNone(m, "O-%d missing" % n)
            self.assertTrue(m.group(2).strip(), "O-%d has no default" % n)

    def test_design_section_13_items_all_covered(self):
        design = (support.ROOT / "design" / "DESIGN.md").read_text()
        wanted = set(re.findall(r"\*\*O-(\d+)\*\*", design.split("## 13.")[1].split("## 14.")[0]))
        self.assertEqual(wanted, {str(n) for n in range(1, 15)})

    def test_limits_not_lifted_are_recorded(self):
        for needle in ("No real client data", "collaborator", "150", "unvalidated"):
            self.assertIn(needle, self.text)

    def test_github_facts_recorded(self):
        facts = self.text.split("## 5.")[1] if "## 5." in self.text else ""
        for needle in ("jstarckey5", "jstarcke5", "branch protection", "approval"):
            self.assertIn(needle, facts)


class ExternalQuestionsTests(unittest.TestCase):
    def setUp(self):
        self.text = (DOCS / "external-questions.md").read_text()
        self.questions = sections(self.text)

    def test_has_the_vendor_and_counsel_questions(self):
        titles = " ".join(q.splitlines()[0] for q in self.questions)
        self.assertIn("Anthropic", titles)
        self.assertIn("OpenAI", titles)
        self.assertGreaterEqual(len(self.questions), 10)

    def test_every_question_states_what_it_gates_and_its_default(self):
        for q in self.questions:
            title = q.splitlines()[0]
            self.assertRegex(q, r"(?m)^- \*\*Gates:\*\* \S", title)
            self.assertRegex(q, r"(?m)^- \*\*Default if unanswered:\*\* \S", title)
            self.assertRegex(q, r"(?m)^- \*\*Question:\*\* \S", title)

    def test_no_question_is_marked_sent(self):
        for q in self.questions:
            m = re.search(r"(?m)^- \*\*Status:\*\* (.*)$", q)
            self.assertIsNotNone(m, q.splitlines()[0])
            self.assertEqual(m.group(1).strip(), "drafted (not sent)")
        self.assertNotRegex(self.text.lower(), r"status:\*\* sent")

    def test_states_that_nothing_is_sent_by_the_builder(self):
        self.assertIn("never sent by the builder", self.text.lower())

    def test_every_o3_o4_item_is_covered(self):
        for tag in ("O-3", "O-4"):
            self.assertIn(tag, self.text)
        for topic in ("recording", "consumer", "opt-out", "outreach", "retention", "hash", "second opinion",
                      "subprocessor"):
            self.assertIn(topic, self.text.lower(), topic)


if __name__ == "__main__":
    unittest.main()
