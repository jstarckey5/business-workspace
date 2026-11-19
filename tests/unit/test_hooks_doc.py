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

    def test_the_document_says_which_hooks_an_open_session_gets_and_that_the_blocking_one_is_for_a_room(self):
        """CR-23: the Stop hook blocks, so it is a client room's alone; every launched session gets the warn-only prompt hook."""
        r = rows()
        self.assertEqual(claude_adapter.OPEN_HOOK_EVENTS, ("UserPromptSubmit",))
        self.assertIn("client room only", r["Stop"][1])
        self.assertIn("every launched session", r["UserPromptSubmit"][1])
        self.assertIn("client room", r["UserPromptSubmit"][3])          # the permission-mode warning is a room's too
        self.assertNotIn("client room only", r["UserPromptSubmit"][1])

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

    def test_the_scan_section_says_exactly_what_is_and_is_not_scanned(self):
        """Cold review minor 3: the document and the pre-push docstring said the commit and push hooks scan "identifiers", but
        `scan.identifier_scan_stub` compares NO name. State what is and is not scanned, exactly."""
        text = DOC.read_text()
        flat = " ".join(text.split())
        self.assertIn("## What the commit, merge and push hooks scan, and what they do not", text)
        for needle in ("secret patterns", "UTF-16", "in any directory", "1,000,000 bytes",
                       "The identifier check is a stub", "compares no client name, alias, domain or canary",
                       "fails closed only when the sealed repo is expected but is not readable",
                       "caught by no hook today"):
            self.assertIn(needle, flat)
        # where names ARE compared, so nobody assumes the hooks do it
        for needle in ("`UserPromptSubmit`", "warn only", "`eng brain check`", "`eng audit`", "`eng intake`", "misfile guard"):
            self.assertIn(needle, flat)

    def test_no_row_for_a_commit_or_push_hook_claims_names_are_scanned(self):
        r = rows()
        for hook in ("git pre-commit", "git pre-merge-commit", "git pre-push"):
            cell = r[hook][3]
            self.assertIn("client names are NOT compared", cell, hook)
            self.assertNotRegex(cell, r"size budget, identifiers", hook)
        self.assertNotIn("size budget, identifiers.", DOC.read_text())
        self.assertNotIn("an identifier)", DOC.read_text())

    def test_the_document_states_how_agent_processes_are_recognised_and_the_residual_limit(self):
        """Cold review minor 12: by process name AND by executable identity; a renamed copy is still invisible."""
        flat = " ".join(DOC.read_text().split())
        for needle in ("process name", "executable path", "argv[0]", "resolved path", "interpreter runs",
                       "p_comm", "a copy of an agent binary under another name", "KERN_PROCARGS2"):
            self.assertIn(needle, flat)

    def test_the_document_states_the_approval_rule_for_control_plane_changes(self):
        """Cold review M1: judge the merge, not the commits; the approver made the merge and wrote none of the branch."""
        flat = " ".join(DOC.read_text().split())
        for needle in ("reviewed merge", "`eng approve <review-branch>`", "made the merge",
                       "wrote none of the reviewed commits", "a trailer on a plain commit proves nothing",
                       "sync merge", "evil merge"):
            self.assertIn(needle, flat)

    def test_the_pre_push_docstring_does_not_claim_an_identifier_scan_either(self):
        from bwlib import prepush
        doc = " ".join(prepush.__doc__.split())
        self.assertIn("identifier check is a stub", doc)
        self.assertIn("compares no client name", doc)
        self.assertNotIn("an identifier) run over", doc)

    def test_the_honest_limits_do_not_say_the_hooks_read_the_registry_for_names(self):
        text = " ".join(DOC.read_text().split())
        self.assertNotIn("The identifier scan inside the prompt hook and the commit hooks reads names", text)

    def test_the_document_names_no_machine_path_client_or_secret(self):
        text = DOC.read_text()
        self.assertNotRegex(text, r"/Users/|/home/|ghp_|sk-ant")


if __name__ == "__main__":
    unittest.main()
