"""Client-only security, items 1, 3 and 4 of docs/handoff-client-only-security.md (owner decisions D-A, D-B, D-D).

Outside a client room: no credential-folder denies, no control-plane write denies, no B' (CRM and outreach) denies. The room keeps
every one of them (its generated output is also pinned byte for byte by tests/unit/test_open_profiles.py against the golden).
Not proven here: how a live Claude session treats the settings (no model call is made)."""
import json
import os
import unittest
from pathlib import Path

from tests import canary, support
from bwlib import policy

ROOT = support.ROOT
OPEN = ("free", "crm", "drafting", "research", "admin")
HOME_CRED = (".ssh", ".config/gh", "Library/Keychains") + policy.CREDENTIAL_STORES


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name, enforce=None):
        room = "rm_0001" if name == "room" else None
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room, enforce=enforce))

    def rules(self, wall):
        return policy.permission_denies(wall)

    def blob(self, wall, enforce=None):
        return "\n".join(list(wall.deny_read) + list(wall.deny_write) + list(wall.deny_write_globs) + self.rules(wall))


class CredentialDeniesTests(Case):
    def test_no_open_profile_denies_a_credential_folder_in_any_layer(self):
        for name in OPEN:
            for enforce in (None, "os"):
                w = self.wall(name, enforce)
                blob = self.blob(w)
                for sub in HOME_CRED:
                    self.assertNotIn(str(self.c.home / sub), blob, (name, enforce, sub))
                for cat in ("ssh", "gh-config", "keychains", "credentials-other"):
                    self.assertNotIn(cat, set(w.categories.values()), (name, cat))

    def test_the_room_still_denies_every_credential_folder(self):
        for enforce in (None, "os"):
            w = self.wall("room", enforce)
            for sub in HOME_CRED:
                self.assertIn(str(self.c.home / sub), w.deny_read, (enforce, sub))
            self.assertIn("Read(/%s)" % (self.c.home / ".ssh"), self.rules(w))

    def test_the_open_profiles_still_deny_the_agent_state_folders(self):
        """Not asked for by the owner: `~/.claude` and `~/.codex` are agent state, not a credential store, and stay denied."""
        for name in OPEN:
            w = self.wall(name)
            self.assertIn(str(self.c.home / ".claude"), w.deny_read, name)


class ControlPlaneWriteTests(Case):
    PATHS = ("brain/policy", "brain/skills", "brain/facts", "brain/lenses", "brain/lessons", "brain/memory", "brain/maps",
             "brain/tombstones", "machinery", "registry", "specs", "docs", "design", "tests", "spikes", "PLAN.md", "README.md",
             "CONTEXT.md", ".gitignore", "setup.sh", ".githooks", ".gitattributes", "AGENTS.md", "CLAUDE.md")

    def test_an_open_profile_has_no_write_deny_on_the_whole_repo_outside_git_internals(self):
        for name in OPEN:
            for enforce in (None, "os"):
                w = self.wall(name, enforce)
                rules = self.rules(w)
                for rel in self.PATHS:
                    p = str(self.c.root / rel)
                    self.assertFalse([x for x in w.deny_write if x == p or x.startswith(p + "/")], (name, enforce, rel))
                    self.assertFalse([r for r in rules if r.startswith("Edit(/%s" % p)], (name, enforce, rel))
                self.assertNotIn("control-plane", set(w.categories.values()), name)
                self.assertNotIn("extra-write-deny", set(w.categories.values()), name)

    def test_an_open_profile_has_no_instruction_file_glob_deny(self):
        for name in OPEN:
            w = self.wall(name)
            self.assertEqual(w.deny_write_globs, [], name)
            self.assertEqual(w.edit_deny_globs, [], name)
            # only the generated control files of the pieces (a different list: not asked for) name an instruction file
            root = str(self.c.root)
            for r in self.rules(w):
                self.assertFalse(("CLAUDE.md" in r or "AGENTS.md" in r) and "pieces/" not in r, (name, r))
            self.assertNotIn("Edit(**/CLAUDE.md)", self.rules(w), name)

    def test_the_main_repos_git_internals_stay_write_denied_for_every_profile(self):
        for name in OPEN + ("room",):
            w = self.wall(name)
            for n in policy.GIT_INTERNALS:
                self.assertIn(str(self.c.root / n), w.deny_write, (name, n))

    def test_the_room_still_write_denies_the_control_plane_and_the_extra_files(self):
        w = self.wall("room")
        rules = self.rules(w)
        for rel in ("brain/policy", "machinery", "registry", "specs", "docs", "design", "AGENTS.md", "PLAN.md", "README.md"):
            self.assertIn(str(self.c.root / rel), w.deny_write, rel)
            self.assertIn("Edit(/%s)" % (self.c.root / rel), rules, rel)
        self.assertTrue(w.deny_write_globs)

    def test_the_constants_the_pin_and_the_review_listing_use_are_kept(self):
        for n in ("AGENTS.md", "machinery", "brain/policy"):
            self.assertIn(n, policy.CONTROL_PLANE)
        self.assertIn("brain/tombstones", policy.EXTRA_WRITE_DENY)


class PiecesAreOrdinaryFoldersTests(Case):
    def pieces(self):
        return {"pc_business": self.c.business, "pc_outreach": self.c.outreach}

    def test_every_profile_may_read_and_write_the_crm_and_outreach_folders(self):
        for name in OPEN:
            w = self.wall(name)
            rules = self.rules(w)
            for piece, base in self.pieces().items():
                for sub in ("", "drafts", "contacts", "send-log", "board", "inputs", "prospect-research", "context/cards"):
                    p = str(base / sub) if sub else str(base)
                    self.assertFalse([x for x in w.deny_read if x == p or x.startswith(p + "/")], (name, piece, sub))
                    self.assertFalse([r for r in rules if r.startswith("Read(/%s" % p)], (name, piece, sub))
                self.assertNotIn(str(base), w.deny_write, (name, piece))
            self.assertNotIn("b-prime", set(w.categories.values()), name)

    def test_the_pieces_git_history_is_not_denied_either(self):
        for name in OPEN:
            w = self.wall(name)
            for base in self.pieces().values():
                self.assertNotIn(str(base / ".git"), w.deny_read, name)

    def test_a_room_still_cannot_read_another_room_nor_the_registry(self):
        w = self.wall("room")
        rules = self.rules(w)
        self.assertIn("Read(/%s)" % (self.c.sealed / "rm_0002"), rules)
        self.assertIn("Read(/%s)" % (self.c.sealed / "registry"), rules)
        self.assertIn(str(self.c.sealed / "rm_0002"), w.tool_read_denies)

    def test_a_profile_that_reads_the_crm_as_an_extra_dir_may_also_write_it(self):
        w = self.wall("drafting")
        self.assertNotIn(str(self.c.business), w.deny_write)
        rules = self.rules(w)
        self.assertNotIn("Edit(/%s)" % self.c.business, rules)
        self.assertNotIn("Edit(/%s/**)" % self.c.business, rules)

    def test_human_act_records_generated_control_and_git_internals_of_a_piece_stay_denied(self):
        """Not asked for by the owner (items 1, 3 and 4 name B', credentials and the control plane only)."""
        w = self.wall("free")
        for base in self.pieces().values():
            self.assertIn(str(base / "approvals"), w.deny_write)
            self.assertIn(str(base / ".git" / "config"), w.deny_write)
            self.assertIn(str(base / "AGENTS.md"), w.deny_write)


class DataTests(unittest.TestCase):
    def test_no_policy_file_has_b_prime_allowed(self):
        for name in policy.PROFILES:
            self.assertNotIn("b_prime_allowed", json.loads((ROOT / "brain" / "policy" / ("%s.yaml" % name)).read_text()), name)

    def test_the_real_registry_has_no_b_prime(self):
        for p in json.loads((ROOT / "registry" / "pieces.yaml").read_text()):
            self.assertNotIn("b_prime", p, p["id"])

    def test_the_default_pieces_and_the_new_piece_verb_have_no_b_prime(self):
        from bwlib import pieces
        for p in pieces.default_pieces():
            self.assertNotIn("b_prime", p)
        self.assertNotIn("--b-prime", (ROOT / "machinery" / "lib" / "bwlib" / "adminpieces.py").read_text())

    def test_the_policy_schema_no_longer_names_b_prime_allowed(self):
        self.assertNotIn("b_prime_allowed", (ROOT / "machinery" / "schemas" / "policy.schema.json").read_text())

    def test_the_generator_has_no_b_prime_code(self):
        src = (ROOT / "machinery" / "lib" / "bwlib" / "policy.py").read_text()
        self.assertNotIn("_bprime_paths", src)
        self.assertNotIn("b_prime_allowed", src)


if __name__ == "__main__":
    unittest.main()
