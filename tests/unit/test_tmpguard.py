"""Cold review B3: Claude's per-user temp (/tmp/claude-<uid>) is shared, persistent and writable by every profile.
A sealed or B' session must not leave data there for a later web-capable session."""
import os
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import launch, sessions, tmpguard


class TmpGuardTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.t = self.tmp / "tmp" / "claude-501"
        self.state = self.tmp / "state dir"

    def fill(self):
        (self.t / "sub dir").mkdir(parents=True)
        (self.t / "sub dir" / "leftover.txt").write_text("client text")
        (self.t / "top.txt").write_text("x")

    def test_default_dirs_are_per_uid_and_cover_both_spellings(self):
        d = tmpguard.claude_tmp_dirs(uid=501)
        self.assertIn("/private/tmp/claude-501", [str(x) for x in d])
        self.assertIn("/tmp/claude-501", [str(x) for x in d])

    def test_purge_removes_the_tree_and_is_idempotent(self):
        self.fill()
        tmpguard.purge([self.t])
        self.assertFalse(self.t.exists())
        tmpguard.purge([self.t])

    def test_purge_refuses_a_symlink_and_never_follows_it(self):
        victim = self.tmp / "victim"
        victim.mkdir()
        (victim / "keep.txt").write_text("keep")
        link = self.tmp / "tmp" / "claude-501"
        link.parent.mkdir(parents=True)
        os.symlink(victim, link)
        with self.assertRaises(tmpguard.TmpGuardError):
            tmpguard.purge([link])
        self.assertTrue((victim / "keep.txt").exists())

    def test_purge_does_not_follow_symlinks_inside(self):
        victim = self.tmp / "victim"
        victim.mkdir()
        (victim / "keep.txt").write_text("keep")
        self.fill()
        os.symlink(victim, self.t / "escape")
        tmpguard.purge([self.t])
        self.assertFalse(self.t.exists())
        self.assertTrue((victim / "keep.txt").exists())

    def test_only_a_dir_named_claude_uid_can_be_purged(self):
        d = self.tmp / "tmp" / "important"
        d.mkdir(parents=True)
        with self.assertRaises(tmpguard.TmpGuardError):
            tmpguard.purge([d])
        self.assertTrue(d.exists())

    def test_dirty_flag_lifecycle(self):
        tmpguard.mark_dirty(self.state)
        self.assertTrue(tmpguard.is_dirty(self.state))
        self.fill()
        self.assertTrue(tmpguard.purge_if_dirty(self.state, [self.t]))
        self.assertFalse(self.t.exists())
        self.assertFalse(tmpguard.is_dirty(self.state))
        self.fill()
        self.assertFalse(tmpguard.purge_if_dirty(self.state, [self.t]))  # clean: left alone
        self.assertTrue(self.t.exists())

    def test_flag_file_is_private(self):
        tmpguard.mark_dirty(self.state)
        f = next(self.state.iterdir())
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)


class LaunchTmpTests(support.TempCase):
    def test_exec_marks_dirty_for_sealed_and_b_prime_profiles_and_purges_for_web_profiles(self):
        c = canary.build(self.tmp)
        tmpd = self.tmp / "t" / "claude-501"
        tmpd.mkdir(parents=True)
        (tmpd / "left.txt").write_text("room data")
        state = c.state_dir

        class P:  # a minimal stand-in plan
            def __init__(self, profile, root):
                self.profile, self.files, self.dirs = profile, [], []
                self.cwd, self.web, self.session_id = root, profile in ("free", "research"), "ss_00000001"
                self.argv, self.env = ["/bin/true"], {}

        calls = []
        cwd0 = os.getcwd()
        self.addCleanup(os.chdir, cwd0)
        launch.exec_plan(P("room", c.root), state, execve=lambda *a: calls.append(a), tmp_dirs=[tmpd])
        self.assertTrue(tmpguard.is_dirty(state))
        self.assertTrue((tmpd / "left.txt").exists())          # a sealed launch does not purge
        sessions_dir = state / "sessions"
        for f in sessions_dir.glob("*.json"):
            f.unlink()
        launch.exec_plan(P("free", c.root), state, execve=lambda *a: calls.append(a), tmp_dirs=[tmpd])
        self.assertFalse(tmpd.exists())                         # the web-capable launch cleaned it first
        self.assertFalse(tmpguard.is_dirty(state))


if __name__ == "__main__":
    unittest.main()
