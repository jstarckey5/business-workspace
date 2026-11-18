"""Spec 04b: `docs/hooks.md` is the hook inventory: event, agent, owning spec, crash policy, and the marker the doctor checks.
The table, the generator (`claude_adapter.HOOK_EVENTS`), the committed git hooks and the doctor's marker list must agree."""
import re
import unittest

from tests import support
from bwlib import claude_adapter, doctor

DOC = support.ROOT / "docs" / "hooks.md"
HEADER = ["Event", "Agent", "Owning spec", "What it does", "Crash policy", "Marker `eng doctor` checks"]


def rows():
    out = {}
    for line in DOC.read_text().splitlines():
        if line.startswith("|") and not line.startswith("|---") and not line.startswith("| Event"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            out[cells[0]] = cells
    return out


class InventoryTests(unittest.TestCase):
    def test_the_table_has_the_five_columns_the_spec_names(self):
        header = next(l for l in DOC.read_text().splitlines() if l.startswith("| Event"))
        self.assertEqual([c.strip() for c in header.strip().strip("|").split("|")], HEADER)
        for name, cells in rows().items():
            self.assertEqual(len(cells), len(HEADER), name)
            self.assertTrue(all(cells), name)

    def test_every_installed_hook_has_a_row_with_its_owner_a_crash_policy_and_a_marker(self):
        r = rows()
        for event in claude_adapter.HOOK_EVENTS:
            self.assertIn(event, r)
            self.assertTrue("04b" in r[event][2] or "05a" in r[event][2], event)
        for name in doctor.GIT_HOOKS:
            self.assertIn("git " + name, r)
        for marker in doctor.HOOK_MARKERS:
            self.assertTrue(any("`%s fired`" % marker in cells[5] for cells in r.values()), marker)

    def test_the_four_hooks_of_spec_04b_and_the_fence_that_is_not_built_here(self):
        r = rows()
        self.assertIn("07a", r["PostToolUse (every `Read` and read-only shell command in a room)"][2])
        self.assertIn("not built", r["PostToolUse (every `Read` and read-only shell command in a room)"][2])
        self.assertIn("Log and continue", r["UserPromptSubmit"][4])
        self.assertIn("Exit 0 and write a BLOCKED record", r["Stop"][4].replace("**", ""))
        self.assertIn("Block", r["git pre-push"][4])
        self.assertIn("every push", r["git pre-push"][3].replace("**", ""))

    def test_the_committed_git_hooks_are_exactly_the_documented_ones(self):
        names = sorted(p.name for p in (support.ROOT / ".githooks").iterdir() if p.is_file())
        self.assertEqual(names, sorted(doctor.GIT_HOOKS))
        for n in names:
            self.assertTrue((support.ROOT / ".githooks" / n).stat().st_mode & 0o111, n)
            self.assertIn("%s fired" % n, (support.ROOT / ".githooks" / n).read_text())

    def test_the_agent_hook_scripts_exist_and_never_exit_with_a_variable_status(self):
        for event, (script, _timeout) in claude_adapter.HOOK_EVENTS.items():
            text = (support.ROOT / "machinery" / "hooks" / script).read_text()
            self.assertIn("sys.exit(0)", text, event)

    def test_the_rules_section_states_the_adr_0003_rules(self):
        text = DOC.read_text()
        for needle in ("Never print `allow`", "catches everything", "never a boundary", "Quote every path",
                       "|| exit 0", "per-launch settings file", "No hook entry is committed"):
            self.assertIn(needle, text)

    def test_the_document_names_no_machine_path_client_or_secret(self):
        text = DOC.read_text()
        self.assertNotRegex(text, r"/Users/|/home/|ghp_|sk-ant")


if __name__ == "__main__":
    unittest.main()
