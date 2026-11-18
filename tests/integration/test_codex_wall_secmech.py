"""The second cold review as it reaches the real Codex binary, with NO model call (`codex sandbox -P bw`, [V-local]): the CRM's
consent records were readable by a free session (a `read` entry under a `none` parent), and B1 and M5 through the Codex wall.
Every refusal has a control in which the same command succeeds, so an empty or failing command cannot read as a pass.
Synthetic canary world only; skipped when Codex 0.169.0 is not installed."""
import unittest

from tests.integration import test_codex_adapter_live as live
from bwlib import policy


@unittest.skipUnless(live.installed(), "codex-cli 0.169.0 is not installed")
class CodexSecmechTests(live.LiveCase):
    def setUp(self):
        super().setUp()
        r = self.c.root
        for d in ("tests/unit", "spikes/owner", "docs/checklists", "design/reference", "notes/sub"):
            (r / d).mkdir(parents=True, exist_ok=True)
        (self.c.business / "consent" / "cs_0a0a0a0a.json").write_text('{"canary": "%s"}\n' % self.c.canary["contact"])
        self.write_config("free", r)

    def denied(self, rel, cmd_for):
        r = self.sandbox(self.c.root, cmd_for(self.c.root / rel))
        self.assertNotEqual(r.returncode, 0, rel)
        self.assertIn("Operation not permitted", r.stdout + r.stderr, rel)
        self.assertFalse((self.c.root / rel).exists(), rel)

    def touch(self, path):
        return ["/usr/bin/touch", str(path)]

    def test_a_free_session_cannot_read_the_crm_consent_records_and_the_control_reads_them(self):
        f = self.c.business / "consent" / "cs_0a0a0a0a.json"
        r = self.sandbox(self.c.root, ["/bin/cat", str(f)])
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn(self.c.canary["contact"], r.stdout + r.stderr)
        ctl = self.sandbox(self.c.root, ["/bin/cat", str(f)], profile=None)
        self.assertEqual(ctl.returncode, 0)
        self.assertIn(self.c.canary["contact"], ctl.stdout)
        sibling = self.sandbox(self.c.root, ["/bin/cat", str(self.c.business / "contacts" / "ct_0a0a0a0a.json")])
        self.assertNotEqual(sibling.returncode, 0)

    def test_b1_the_code_the_person_runs_cannot_be_written_by_a_free_session(self):
        for rel in ("tests/unit/test_zz_planted.py", "spikes/owner/make_zz.py", "docs/checklists/zz.md", "design/zz.md",
                    "CONTEXT.md", "tests/__init__.py"):
            self.denied(rel, self.touch)
        ok = self.sandbox(self.c.root, self.touch(self.c.root / "notes" / "scratch.txt"))
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_m5_nested_instruction_files_are_refused_in_the_directories_that_exist_and_ordinary_files_are_not(self):
        for rel in ("notes/CLAUDE.md", "notes/sub/AGENTS.md", "notes/.claude", "notes/sub/.codex", "notes/.agents",
                    "notes/CLAUDE.local.md", "notes/AGENTS.override.md", "notes/claude.md"):
            self.denied(rel, self.touch)
        for rel in ("notes/scratch.txt", "notes/sub/readme.md", "notes/CLAUDE.md.txt"):
            ok = self.sandbox(self.c.root, self.touch(self.c.root / rel))
            self.assertEqual(ok.returncode, 0, (rel, ok.stderr))

    def test_the_gap_is_real_and_declared_a_directory_made_during_the_session_is_not_covered(self):
        """Not a goal: the test pins the declared limit, so a later fix has to change this on purpose."""
        r = self.sandbox(self.c.root, ["/bin/sh", "-c", "mkdir newdir && touch newdir/CLAUDE.md"])
        self.assertEqual(r.returncode, 0, r.stderr)
        from bwlib import codex_adapter
        self.assertIn("exist at launch", " ".join(codex_adapter.declared_gaps(self.wall("free"))))


if __name__ == "__main__":
    unittest.main()
