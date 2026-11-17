import unittest

from tests import support
from bwlib import agentsmd, runner

BEGIN = "<!-- standing-orders:begin -->"
END = "<!-- standing-orders:end -->"


class RepoAgentsMdTests(unittest.TestCase):
    """First W13 checks against the real repo files."""

    def test_marked_block_equals_standing_orders_file(self):
        self.assertEqual(agentsmd.check_agents_md(support.ROOT), [])

    def test_within_numeric_budgets(self):
        self.assertEqual(runner.check_budgets(support.ROOT), [])

    def test_claude_md_is_import_of_agents_md(self):
        self.assertEqual((support.ROOT / "CLAUDE.md").read_text(), "@AGENTS.md\n")

    def test_standing_orders_file_has_both_orders_and_trailing_newline(self):
        text = (support.ROOT / "design" / "standing-orders.txt").read_text()
        self.assertTrue(text.endswith("\n"))
        self.assertIn("adversarial self-review", text)
        self.assertIn("maximum thoroughness", text)


class CheckAgentsMdTests(support.TempCase):
    ORDERS = "Order one.\nOrder two.\n"

    def setup_files(self, agents, claude="@AGENTS.md\n", orders=None):
        (self.tmp / "design").mkdir()
        (self.tmp / "design" / "standing-orders.txt").write_text(self.ORDERS if orders is None else orders)
        (self.tmp / "AGENTS.md").write_text(agents)
        (self.tmp / "CLAUDE.md").write_text(claude)

    def good(self):
        return "# A\n%s\n%s%s\nrest\n" % (BEGIN, self.ORDERS, END)

    def test_good(self):
        self.setup_files(self.good())
        self.assertEqual(agentsmd.check_agents_md(self.tmp), [])

    def test_one_byte_difference_fails(self):
        self.setup_files(self.good().replace("Order two.", "Order two!"))
        self.assertEqual(len(agentsmd.check_agents_md(self.tmp)), 1)

    def test_missing_trailing_newline_fails(self):
        self.setup_files("%s\n%sOrder one.\nOrder two.%s\n" % (BEGIN, "", END))
        self.assertTrue(agentsmd.check_agents_md(self.tmp))

    def test_missing_markers_fail(self):
        self.setup_files("no markers\n")
        self.assertTrue(any("marker" in p for p in agentsmd.check_agents_md(self.tmp)))

    def test_duplicate_markers_fail(self):
        self.setup_files(self.good() + self.good())
        self.assertTrue(any("marker" in p for p in agentsmd.check_agents_md(self.tmp)))

    def test_end_before_begin_fails(self):
        self.setup_files("%s\n%s\n%s" % (END, self.ORDERS, BEGIN))
        self.assertTrue(agentsmd.check_agents_md(self.tmp))

    def test_claude_md_wrong_content_fails(self):
        self.setup_files(self.good(), claude="@AGENTS.md\nextra\n")
        self.assertEqual(len(agentsmd.check_agents_md(self.tmp)), 1)

    def test_claude_md_missing_fails(self):
        self.setup_files(self.good())
        (self.tmp / "CLAUDE.md").unlink()
        self.assertEqual(len(agentsmd.check_agents_md(self.tmp)), 1)


if __name__ == "__main__":
    unittest.main()
