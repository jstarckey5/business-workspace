"""WP6: the Codex adapter renders the sealed ROOM wall. Codex's wall is the operating system's filesystem profile, so the room
profile denies the whole sealed repo and re-opens exactly the room's own folder with a deeper `write` entry (D4: stronger than
Claude's rules-only room). No Codex binary is needed here; tests/integration/test_codex_room_live.py runs the same table under
the real seatbelt (`codex sandbox`, no model)."""
import os
import unittest
from pathlib import Path

from tests import canary, genfix, support
from bwlib import codex_adapter, policy
from bwlib.codex_adapter import AdapterError


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        genfix.canary_with_skills(self.c)
        self.tmp_dir = self.c.state_dir / "launch" / "ss_00000001" / "tmp"
        self.room = self.c.sealed / "rm_0001"

    def wall(self, profile="room", room="rm_0001"):
        return policy.generate(policy.load_profile(self.c.root, profile), self.c.policy_env(room=room if profile == "room" else None))

    def entries(self, extra_read=(), cwd=None, wall=None):
        return codex_adapter.build_permissions(wall or self.wall(), cwd or self.room, cfg={}, tmp_dir=self.tmp_dir, extra_read=extra_read)

    def mode(self, entries, p):
        modes = {entries[s] for s in {os.path.normpath(str(p)), os.path.realpath(str(p))} if s in entries}
        return modes.pop() if len(modes) == 1 else (modes or None)


class RoomWallTests(Case):
    def test_the_room_builds_a_config_and_the_profile_check_offers_room(self):
        cfg = codex_adapter.build_config(self.wall(), self.room, tmp_dir=self.tmp_dir)
        self.assertEqual(cfg["default_permissions"], "bw")
        self.assertIs(cfg["agents"]["enabled"], False)
        self.assertNotIn("web_search", cfg)                                  # CR-1: a room has web; Codex must not disable it

    def test_the_whole_sealed_repo_is_denied_and_only_the_own_room_is_reopened(self):
        e = self.entries()
        self.assertEqual(self.mode(e, self.c.sealed), "none")
        self.assertEqual(self.mode(e, self.room), "write")
        writes = {p for p, m in e.items() if m == "write"}
        allowed = {os.path.normpath(str(self.room)), os.path.realpath(str(self.room)),
                   os.path.normpath(str(self.tmp_dir)), os.path.realpath(str(self.tmp_dir))}
        self.assertEqual(writes - allowed, set())

    def test_another_room_the_registry_and_the_rates_file_are_not_reachable_by_any_entry(self):
        e = self.entries()
        for p in (self.c.sealed / "rm_0002", self.c.sealed / "registry", self.c.sealed / "rates.yaml"):
            self.assertNotIn(self.mode(e, p), ("read", "write"), p)
        # a room created after this launch is under the same denied parent, so it is denied too (a list of rooms cannot be stale)
        self.assertEqual(self.mode(e, self.c.sealed), "none")
        self.assertNotIn(os.path.normpath(str(self.c.sealed / "rm_9999")), e)

    def test_only_the_generated_instruction_files_above_the_room_are_granted_back(self):
        e = self.entries()
        granted = sorted(os.path.relpath(p, str(self.c.sealed)) for p, m in e.items()
                         if m == "read" and p.startswith(os.path.normpath(str(self.c.sealed)) + "/")
                         and not p.startswith(os.path.normpath(str(self.room)) + "/"))
        self.assertEqual(granted, [".agents", "AGENTS.md"])
        for rel in ("CLAUDE.md", ".claude", "registry", "rates.yaml", ".git"):
            self.assertNotEqual(self.mode(e, self.c.sealed / rel), "read", rel)

    def test_the_human_act_folders_of_the_room_are_read_only_not_writable(self):
        e = self.entries()
        for rel in policy.human_act_dirs("room"):
            self.assertEqual(self.mode(e, self.room / rel), "read", rel)
        for rel in ("inputs/provenance", "inputs/raw"):
            self.assertEqual(self.mode(e, self.room / rel), "read", rel)

    def test_generated_control_files_and_nested_instruction_files_inside_the_room_are_write_protected(self):
        (self.room / "deep" / "er").mkdir(parents=True)
        e = self.entries()
        for rel in ("AGENTS.md", "CLAUDE.md", ".claude", ".agents", ".codex", "deep/AGENTS.md", "deep/er/.codex"):
            self.assertEqual(self.mode(e, self.room / rel), "read", rel)

    def test_the_room_reads_the_open_brain_and_open_pieces_as_exact_read_entries(self):
        reads = [str(self.c.root / "brain" / "lenses"), str(self.c.business), str(self.c.outreach)]
        e = self.entries(extra_read=reads)
        for p in reads:
            self.assertEqual(self.mode(e, p), "read", p)
        self.assertIsNone(self.mode(self.entries(), self.c.business))        # without them a room sees none of it

    def test_an_extra_read_never_re_opens_a_denied_path(self):
        free_wall = self.wall("free")
        e = codex_adapter.build_permissions(free_wall, self.c.root, cfg={}, tmp_dir=self.tmp_dir,
                                            extra_read=[str(self.c.sealed / "rm_0001"), str(self.c.business / "contacts")])
        self.assertEqual(self.mode(e, self.c.sealed), "none")
        self.assertEqual(self.mode(e, self.c.sealed / "rm_0001"), None)
        self.assertEqual(self.mode(e, self.c.business / "contacts"), "read")          # D-D: an ordinary folder, an extra read is granted

    def test_credentials_state_and_config_are_none_in_the_room_too(self):
        e = self.entries()
        for p in (self.c.home / ".codex", self.c.home / ".claude", self.c.home / ".ssh", self.c.home / ".config" / "gh",
                  self.c.home / "Library" / "Keychains", self.c.config_dir, self.c.state_dir):
            self.assertEqual(self.mode(e, p), "none", p)
        for t in codex_adapter.TMP_DIRS:
            self.assertEqual(e.get(t), "none", t)

    def test_a_launch_directory_inside_the_sealed_repo_is_refused_for_every_other_profile(self):
        """The re-opening is the room's alone: it comes from the wall's own `allow_write`, not from the launch directory."""
        for profile in ("crm", "drafting", "free", "admin"):
            with self.assertRaises(AdapterError, msg=profile):
                codex_adapter.build_permissions(self.wall(profile), self.room, cfg={}, tmp_dir=self.tmp_dir)

    def test_a_room_started_in_another_room_than_the_one_its_wall_names_is_refused(self):
        with self.assertRaises(AdapterError):
            codex_adapter.build_permissions(self.wall(), self.c.sealed / "rm_0002", cfg={}, tmp_dir=self.tmp_dir)
        with self.assertRaises(AdapterError):
            codex_adapter.build_permissions(self.wall(), self.c.sealed, cfg={}, tmp_dir=self.tmp_dir)

    def test_the_table_is_deterministic(self):
        self.assertEqual(list(self.entries().items()), list(self.entries().items()))

    def test_the_room_config_flags_are_the_same_as_any_other_profiles(self):
        w = self.wall()
        self.assertEqual(codex_adapter.config_flags(w), codex_adapter.config_flags(self.wall("crm")))


if __name__ == "__main__":
    unittest.main()
