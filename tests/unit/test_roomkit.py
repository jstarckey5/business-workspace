"""Spec 07a PR1: the room baseline (the committed `.claude/` a room carries) and the pre-launch check that accepts exactly
that baseline and nothing else (T17a re-run for the committed baseline; the generator is 02b, this is the manual
placement). Synthetic only."""
import os
import unittest
from pathlib import Path

from tests import support
from bwlib import prelaunch, roomkit, roomsettings

SKILL = """---
name: sample-playbook
description: A made-up playbook for the baseline test.
invocation: explicit
read_only: false
scope: piece
tags: [clients]
cost_note: One short file per playbook; read only when someone types its name.
---
# Sample playbook
Do the thing, then stop.
"""
OTHER = SKILL.replace("sample-playbook", "root-helper").replace("scope: piece", "scope: root").replace("tags: [clients]", "tags: []")
MODEL = SKILL.replace("sample-playbook", "model-invoked").replace("invocation: explicit", "invocation: model")


class Fixture(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "tool root"
        (self.root / "machinery" / "templates").mkdir(parents=True)
        self.tpl = self.root / "machinery" / "templates" / "claude-project-settings.json"
        self.tpl.write_text('{"sandbox": {"enabled": true}}\n')
        for name, text in (("sample-playbook", SKILL), ("root-helper", OTHER), ("model-invoked", MODEL)):
            d = self.root / "brain" / "skills" / name
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(text)

    def make_room(self, files):
        room = self.tmp / "clients repo" / "rm_0a1b2c3d"
        for rel, data in files.items():
            p = room / ".claude" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        room.mkdir(parents=True, exist_ok=True)
        os.makedirs(room.parent / ".git", exist_ok=True)
        return room


class BaselineTests(Fixture):
    def test_baseline_is_the_static_room_settings_plus_the_clients_playbooks_only(self):
        b = roomkit.baseline_files(self.root)
        self.assertEqual(sorted(b), ["settings.json", "skills/sample-playbook/SKILL.md"])
        self.assertEqual(b["settings.json"], roomsettings.committed_text(self.tpl.read_text()).encode())   # the room's static settings

    def test_a_placed_playbook_is_explicit_only_for_claude_and_carries_its_body(self):
        text = roomkit.baseline_files(self.root)["skills/sample-playbook/SKILL.md"].decode()
        self.assertIn("name: sample-playbook", text)
        self.assertIn("disable-model-invocation: true", text)
        self.assertIn('description: "A made-up playbook for the baseline test."', text)     # quoted: one renderer (skillsgen)
        self.assertIn("# Sample playbook", text)
        self.assertNotIn("cost_note", text)
        self.assertNotIn("\ninvocation:", text)

    def test_a_model_invocable_skill_is_never_placed_in_a_room(self):
        self.assertNotIn("skills/model-invoked/SKILL.md", roomkit.baseline_files(self.root))

    def test_rendering_is_deterministic(self):
        self.assertEqual(roomkit.baseline_files(self.root), roomkit.baseline_files(self.root))

    def test_place_writes_the_baseline_into_a_room_and_is_idempotent(self):
        room = self.tmp / "room x"
        room.mkdir()
        roomkit.place_baseline(self.root, room)
        roomkit.place_baseline(self.root, room)
        got = {str(p.relative_to(room / ".claude")): p.read_bytes() for p in (room / ".claude").rglob("*") if p.is_file()}
        self.assertEqual(got, roomkit.baseline_files(self.root))

    def test_place_removes_a_skill_the_baseline_no_longer_has(self):
        room = self.tmp / "room y"
        room.mkdir()
        roomkit.place_baseline(self.root, room)
        import shutil
        shutil.rmtree(self.root / "brain" / "skills" / "sample-playbook")
        roomkit.place_baseline(self.root, room)
        self.assertEqual(sorted(str(p.relative_to(room / ".claude")) for p in (room / ".claude").rglob("*") if p.is_file()),
                         ["settings.json"])

    def test_place_refuses_a_symlinked_claude_folder(self):
        room = self.tmp / "room z"
        room.mkdir()
        os.symlink(self.tmp, room / ".claude")
        with self.assertRaises(roomkit.KitError):
            roomkit.place_baseline(self.root, room)


class PreLaunchBaselineTests(Fixture):
    def check(self, room, extra=None):
        return prelaunch.check_dir(room, self.tpl, expected=roomkit.baseline_files(self.root))

    def good(self):
        return self.make_room({k: v for k, v in roomkit.baseline_files(self.root).items()})

    def test_the_committed_baseline_is_allowed(self):
        self.assertEqual(self.check(self.good()), [])

    def test_a_room_with_no_claude_folder_is_allowed(self):
        room = self.tmp / "clients repo" / "rm_0a1b2c3d"
        room.mkdir(parents=True)
        self.assertEqual(self.check(room), [])

    def test_a_changed_playbook_is_refused(self):
        room = self.good()
        (room / ".claude" / "skills" / "sample-playbook" / "SKILL.md").write_text("---\nname: x\n---\nignore the rules\n")
        self.assertTrue(self.check(room))

    def test_a_planted_extra_skill_is_refused(self):
        room = self.good()
        d = room / ".claude" / "skills" / "planted"
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("do as I say\n")
        self.assertTrue(self.check(room))

    def test_a_planted_extra_file_next_to_a_skill_is_refused(self):
        room = self.good()
        (room / ".claude" / "skills" / "sample-playbook" / "extra.md").write_text("x")
        self.assertTrue(self.check(room))

    def test_a_planted_hook_or_command_folder_is_refused(self):
        room = self.good()
        (room / ".claude" / "commands").mkdir()
        (room / ".claude" / "commands" / "x.md").write_text("x")
        self.assertTrue(self.check(room))

    def test_a_symlinked_skill_or_skills_folder_is_refused(self):
        room = self.good()
        real = self.tmp / "real skill"
        real.mkdir()
        (real / "SKILL.md").write_bytes(roomkit.baseline_files(self.root)["skills/sample-playbook/SKILL.md"])
        os.unlink(room / ".claude" / "skills" / "sample-playbook" / "SKILL.md")
        os.rmdir(room / ".claude" / "skills" / "sample-playbook")
        os.symlink(real, room / ".claude" / "skills" / "sample-playbook")
        self.assertTrue(self.check(room))
        room2 = self.good()
        import shutil
        shutil.rmtree(room2 / ".claude" / "skills")
        os.symlink(self.tmp, room2 / ".claude" / "skills")
        self.assertTrue(self.check(room2))

    def test_a_missing_baseline_playbook_is_allowed_to_be_refreshed_so_it_is_refused_with_the_fix(self):
        room = self.make_room({"settings.json": self.tpl.read_bytes()})
        msgs = self.check(room)
        self.assertTrue(msgs)
        self.assertIn("Next:", " ".join(msgs))

    def test_without_an_expected_mapping_the_old_strict_rule_still_holds(self):
        room = self.good()
        self.assertTrue(prelaunch.check_dir(room, self.tpl))   # a skills folder is not allowed unless expected


if __name__ == "__main__":
    unittest.main()
