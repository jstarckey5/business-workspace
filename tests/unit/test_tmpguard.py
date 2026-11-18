"""Cold review B3: Claude's per-user temp (/tmp/claude-<uid>) is shared, persistent and writable by every profile.
A room, CRM or outreach session must not leave data there for a later session of any profile (every profile has web since CR-1).
Sessions may run together now, so the purge only happens when nobody else is live."""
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


class BeforeLaunchTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.t = self.tmp / "tmp" / "claude-501"
        self.state = self.tmp / "state dir"
        (self.t / "sub").mkdir(parents=True)
        (self.t / "sub" / "left.txt").write_text("room data")

    def test_a_dirty_tree_is_purged_before_the_next_launch_of_ANY_profile_when_nobody_is_live(self):
        for profile in ("free", "research", "admin", "crm", "drafting", "room"):
            tmpguard.mark_dirty(self.state)
            (self.t / "sub").mkdir(parents=True, exist_ok=True)
            (self.t / "sub" / "left.txt").write_text("x")
            tmpguard.before_launch(self.state, profile, [self.t], lambda: [])
            self.assertFalse(self.t.exists(), profile)

    def test_a_room_crm_or_outreach_launch_marks_the_tree_dirty_and_the_others_do_not(self):
        for profile in ("room", "crm", "drafting"):
            self.assertEqual(tmpguard.before_launch(self.state, profile, [self.t], lambda: []), "marked")
            self.assertTrue(tmpguard.is_dirty(self.state), profile)
            tmpguard.purge_if_dirty(self.state, [self.t])
        for profile in ("free", "research", "admin"):
            tmpguard.before_launch(self.state, profile, [self.t], lambda: [])
            self.assertFalse(tmpguard.is_dirty(self.state), profile)

    def test_nothing_is_purged_while_another_session_is_live(self):
        """A purge would delete a live session's scratch files: the flag stays until a quiet launch."""
        tmpguard.mark_dirty(self.state)
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [{"id": "ss_1"}])
        self.assertTrue((self.t / "sub" / "left.txt").exists())
        self.assertTrue(tmpguard.is_dirty(self.state))
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [])
        self.assertFalse(self.t.exists())
        self.assertFalse(tmpguard.is_dirty(self.state))

    def test_an_unreadable_session_table_means_no_purge(self):
        tmpguard.mark_dirty(self.state)

        tmpguard.before_launch(self.state, "free", [self.t], lambda: None)         # `sessions.live` returns None when it cannot tell
        self.assertTrue((self.t / "sub" / "left.txt").exists())
        self.assertTrue(tmpguard.is_dirty(self.state))

    def test_a_clean_tree_is_left_alone(self):
        tmpguard.before_launch(self.state, "free", [self.t], lambda: [])
        self.assertTrue((self.t / "sub" / "left.txt").exists())

    def test_the_old_web_capable_split_is_gone(self):
        self.assertFalse(hasattr(tmpguard, "WEB_CAPABLE"))


class LaunchTmpTests(support.TempCase):
    def test_exec_marks_dirty_for_room_crm_and_outreach_and_purges_before_any_launch_when_quiet(self):
        c = canary.build(self.tmp)
        tmpd = self.tmp / "t" / "claude-501"
        tmpd.mkdir(parents=True)
        (tmpd / "left.txt").write_text("room data")
        state = c.state_dir

        class P:  # a minimal stand-in plan
            def __init__(self, profile, root):
                self.profile, self.files, self.dirs = profile, [], []
                self.cwd, self.web, self.session_id = root, True, "ss_00000001"
                self.argv, self.env = ["/bin/true"], {}

        calls = []
        cwd0 = os.getcwd()
        self.addCleanup(os.chdir, cwd0)
        launch.exec_plan(P("room", c.root), state, execve=lambda *a: calls.append(a), tmp_dirs=[tmpd], proc_table=lambda: {})
        self.assertTrue(tmpguard.is_dirty(state))              # the room launch marks it (nothing was dirty before)
        self.assertTrue((tmpd / "left.txt").exists())          # and left what a previous clean state held
        for f in (state / "sessions").glob("*.json"):
            f.unlink()
        launch.exec_plan(P("free", c.root), state, execve=lambda *a: calls.append(a), tmp_dirs=[tmpd], proc_table=lambda: {})
        self.assertFalse(tmpd.exists())                        # the next launch (any profile) cleaned it first
        self.assertFalse(tmpguard.is_dirty(state))

    def test_exec_does_not_purge_beside_a_live_session(self):
        c = canary.build(self.tmp)
        tmpd = self.tmp / "t" / "claude-501"
        tmpd.mkdir(parents=True)
        (tmpd / "left.txt").write_text("another session's scratch")
        state = c.state_dir
        tmpguard.mark_dirty(state)
        sessions.register(state, "room", web=True, pid=4242, start="t", cwd="/w")

        class P:
            profile, files, dirs, web, session_id = "free", [], [], True, "ss_00000002"
            cwd, argv, env = c.root, ["/bin/true"], {}

        cwd0 = os.getcwd()
        self.addCleanup(os.chdir, cwd0)
        launch.exec_plan(P(), state, execve=lambda *a: None, tmp_dirs=[tmpd], proc_table=lambda: {4242: "t"})
        self.assertTrue((tmpd / "left.txt").exists())
        self.assertTrue(tmpguard.is_dirty(state))


if __name__ == "__main__":
    unittest.main()
