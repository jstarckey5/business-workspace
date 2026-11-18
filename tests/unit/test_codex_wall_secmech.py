"""Cold review of 04b, 07a PR1 and 08a, as it reaches the Codex wall (spec 02b): B1 and M5 arrive through the same neutral
wall, and building their tests found a flaw the review did not list. The generated table gave the CRM piece's `consent/`
folder a `read` entry while the piece itself was `none` for a `free` session. A deeper entry overrides its parent in Codex,
so the personal-data consent records were readable by a web-capable session (shown against the real binary in
tests/integration/test_codex_wall_secmech.py)."""
import os
import unittest

from tests import support
from tests.unit import test_codex_adapter as base
from bwlib import codex_adapter, policy
from bwlib.codex_adapter import AdapterError

NAMES = policy.INSTRUCTION_FILES + policy.INSTRUCTION_DIRS


def inside(child, parent):
    return child != parent and child.startswith(parent.rstrip("/") + "/")


class DeeperEntryTests(base.Case):
    def test_no_entry_reopens_what_a_none_parent_denies(self):
        """A deeper entry wins in Codex, so a `read` or `write` entry under a `none` one is a hole. The only deeper entries
        that may exist are the launch directory and the per-launch temp directory, both written on purpose."""
        for name in base.OPEN:
            _, _, start = self.parts(name)
            allowed = self.spellings(start) | self.spellings(self.tmp_dir)
            e = self.entries(name)
            for p, m in e.items():
                if p == ":minimal" or m == "none" or p in allowed:
                    continue
                for n, nm in e.items():
                    self.assertFalse(nm == "none" and n != ":minimal" and inside(p, n), (name, p, m, "inside", n))

    def test_the_crm_consent_records_are_not_granted_to_a_free_session(self):
        free = self.entries("free")
        for rel in ("consent", "approvals", "client-events", "runs", "send-log", "AGENTS.md", ".git/refs", ".derived/board.json"):
            self.assertNotEqual(self.mode_of(free, self.c.business / rel), "read", rel)
        for rel in ("send-log", "drafts"):                               # outreach B': none, and nothing deeper reopens it
            self.assertEqual(self.mode_of(free, self.c.outreach / rel), "none", rel)

    def test_a_piece_session_still_gets_its_own_protected_folders_as_read_only(self):
        crm = self.entries("crm")
        for rel in ("consent", "approvals", "AGENTS.md", ".git/refs", ".bw-container.json", ".derived/index.json"):
            self.assertEqual(self.mode_of(crm, self.c.business / rel), "read", rel)


class RuntimeCodeTests(base.Case):
    """B1 through the Codex wall: tests, spikes, docs, design and CONTEXT.md are read-only inside the writable root."""

    def test_the_code_the_person_runs_is_read_only_for_a_free_session(self):
        e = self.entries("free")
        for rel in policy.RUNTIME_CODE:
            self.assertEqual(self.mode_of(e, self.c.root / rel), "read", rel)

    def test_admin_keeps_the_ability_to_change_them(self):
        e = self.entries("admin")
        for rel in policy.RUNTIME_CODE:
            self.assertIsNone(self.mode_of(e, self.c.root / rel), rel)


class NestedInstructionFileTests(base.Case):
    def tree(self):
        for d in ("notes/sub/deeper", "pieces/outreach/campaigns/q1", "pieces/outreach/notes", "pieces/business/notes", "plain"):
            (self.c.root / d).mkdir(parents=True, exist_ok=True)
        (self.c.root / "linkdir").symlink_to(self.c.sealed)                  # a symlink to the sealed repo: never followed

    def test_a_glob_is_never_written_because_codex_reads_one_as_no_access(self):
        self.tree()
        for name in base.OPEN:
            for p in self.entries(name):
                self.assertNotRegex(p, r"[*?\[\]{}]", (name, p))

    def test_every_existing_directory_gets_its_instruction_names_as_read_only(self):
        self.tree()
        e = self.entries("free")
        for d in ("notes", "notes/sub", "notes/sub/deeper", "pieces/outreach/campaigns", "pieces/outreach/campaigns/q1",
                  "pieces/outreach/notes", "plain", "pieces"):
            for n in NAMES:
                self.assertEqual(self.mode_of(e, self.c.root / d / n), "read", (d, n))

    def test_directories_that_are_already_denied_or_read_only_are_not_walked(self):
        self.tree()
        e = self.entries("free")
        self.assertIsNone(self.mode_of(e, self.c.business / "notes" / "CLAUDE.md"))        # inside a none region
        self.assertIsNone(self.mode_of(e, self.c.root / "machinery" / "lib" / "CLAUDE.md"))  # inside a read-only one
        self.assertIsNone(self.mode_of(e, self.c.root / "linkdir" / "CLAUDE.md"))            # a symlink is not a directory
        self.assertFalse([p for p in e if "/.git/" in p and p.endswith(NAMES)])

    def test_a_piece_session_gets_them_inside_its_own_tree_only(self):
        self.tree()
        (self.c.business / "notes" / "q").mkdir(parents=True)
        e = self.entries("crm")
        for n in NAMES:
            self.assertEqual(self.mode_of(e, self.c.business / "notes" / "q" / n), "read", n)
            self.assertIsNone(self.mode_of(e, self.c.root / "notes" / "CLAUDE.md"), n)

    def test_the_admin_profile_gets_none(self):
        self.tree()
        e = self.entries("admin")
        for n in NAMES:
            self.assertIsNone(self.mode_of(e, self.c.root / "notes" / n), n)

    def test_the_session_can_still_write_other_files_in_those_directories(self):
        self.tree()
        e = self.entries("free")
        self.assertEqual(self.mode_of(e, self.c.root), "write")
        self.assertIsNone(self.mode_of(e, self.c.root / "notes" / "scratch.txt"))

    def test_a_tree_with_too_many_directories_is_refused_not_half_protected(self):
        for i in range(codex_adapter.MAX_NESTED_DIRS + 5):
            (self.c.root / "many" / ("d%04d" % i)).mkdir(parents=True)
        with self.assertRaises(AdapterError) as cm:
            self.entries("free")
        self.assertIn("Next:", str(cm.exception))

    def test_the_gap_that_remains_is_declared(self):
        _, wall, _ = self.parts("free")
        text = " ".join(codex_adapter.declared_gaps(wall))
        self.assertIn("glob", text)
        self.assertIn("exist at launch", text)


if __name__ == "__main__":
    unittest.main()
