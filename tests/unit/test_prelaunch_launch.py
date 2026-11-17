"""Spec 02a PR2: pre-launch checks (T17a), sessions and the concurrency refusal (W20), the launch plan."""
import hashlib
import json
import os
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import launch, pin, policy, prelaunch, sessions

TEMPLATE = support.ROOT / "machinery" / "templates" / "claude-project-settings.json"


class PrelaunchTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.dir = self.tmp / "a room dir"
        self.dir.mkdir()

    def plant_claude(self, settings=None, extra=None):
        d = self.dir / ".claude"
        d.mkdir(exist_ok=True)
        (d / "settings.json").write_bytes(TEMPLATE.read_bytes() if settings is None else settings.encode())
        for name, text in (extra or {}).items():
            (d / name).write_text(text)

    def check(self):
        return prelaunch.check_dir(self.dir, TEMPLATE)

    def test_clean_directory_and_exact_template_pass(self):
        self.assertEqual(self.check(), [])
        self.plant_claude()
        self.assertEqual(self.check(), [])

    def test_planted_hook_settings_are_refused(self):
        self.plant_claude(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "touch x"}]}]}}))
        self.assertTrue(self.check())

    def test_one_byte_edit_of_the_template_is_refused(self):
        self.plant_claude(TEMPLATE.read_text() + " ")
        self.assertTrue(self.check())

    def test_extra_files_in_the_directory_are_refused(self):
        for name in ("settings.local.json", "hooks.sh", "CLAUDE.md"):
            self.plant_claude(extra={name: "x"})
            self.assertTrue(self.check(), name)
            (self.dir / ".claude" / name).unlink()

    def test_extra_subdirectory_is_refused(self):
        self.plant_claude()
        (self.dir / ".claude" / "skills").mkdir()
        self.assertTrue(self.check())

    def test_codex_directory_and_mcp_json_are_refused(self):
        (self.dir / ".codex").mkdir()
        self.assertTrue(self.check())
        (self.dir / ".codex").rmdir()
        (self.dir / ".mcp.json").write_text("{}")
        self.assertTrue(self.check())

    def test_claude_as_a_file_or_symlink_is_refused(self):
        (self.dir / ".claude").write_text("x")
        self.assertTrue(self.check())
        (self.dir / ".claude").unlink()
        real = self.tmp / "real claude"
        real.mkdir()
        (real / "settings.json").write_bytes(TEMPLATE.read_bytes())
        os.symlink(real, self.dir / ".claude")
        self.assertTrue(self.check())

    def test_symlinked_settings_file_is_refused(self):
        d = self.dir / ".claude"
        d.mkdir()
        os.symlink(TEMPLATE, d / "settings.json")
        self.assertTrue(self.check())

    def test_enclosing_git_root_is_checked_too(self):
        repo = self.tmp / "sealed repo"
        room = repo / "rm_0001"
        room.mkdir(parents=True)
        support.init_repo(repo, self.env)
        (repo / ".claude").mkdir()
        (repo / ".claude" / "settings.json").write_text("{}")
        self.assertTrue(prelaunch.check_dir(room, TEMPLATE))

    def test_missing_target_is_a_problem(self):
        self.assertTrue(prelaunch.check_dir(self.tmp / "nope", TEMPLATE))

    def test_every_problem_has_a_next_line_and_names_no_file_content(self):
        self.plant_claude("SECRET-CONTENT-IN-SETTINGS")
        for p in self.check():
            self.assertNotIn("SECRET-CONTENT", p)
        self.assertTrue(any("Next:" in p for p in self.check()))


class MergedSettingsTests(unittest.TestCase):
    def test_forbidden_keys_refused(self):
        for bad in ({"excludedCommands": ["x"]}, {"sandbox": {"network": {"allowedDomains": ["a.invalid"]}}},
                    {"sandbox": {"allowUnsandboxedCommands": True}},
                    {"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "x"}]}]}},
                    {"sandbox": {"excludedCommands": ["git"]}}):
            self.assertTrue(prelaunch.check_settings(bad), bad)

    def test_generated_shape_passes(self):
        ok = json.loads(TEMPLATE.read_text())
        self.assertEqual(prelaunch.check_settings(ok), [])
        self.assertEqual(prelaunch.check_settings({"sandbox": {"allowUnsandboxedCommands": False}}), [])

    def test_sandbox_must_not_be_disabled(self):
        self.assertTrue(prelaunch.check_settings({"sandbox": {"enabled": False}}))


class SessionsTests(support.TempCase):
    def table(self, live):
        return lambda: dict(live)

    def test_register_and_live_detection_by_pid_and_start_time(self):
        s = sessions.register(self.tmp, "free", web=True, pid=100, start="Mon Nov 17 10:00:00 2026", cwd="/w")
        live = sessions.live(self.tmp, self.table({100: "Mon Nov 17 10:00:00 2026"}))
        self.assertEqual([x["id"] for x in live], [s])

    def test_pid_reuse_with_a_different_start_time_is_not_live_and_is_cleaned(self):
        s = sessions.register(self.tmp, "free", web=True, pid=100, start="Mon Nov 17 10:00:00 2026", cwd="/w")
        self.assertEqual(sessions.live(self.tmp, self.table({100: "Tue Nov 18 09:00:00 2026"})), [])
        self.assertFalse((self.tmp / "sessions" / (s + ".json")).exists())

    def test_dead_pid_is_cleaned(self):
        s = sessions.register(self.tmp, "room", web=False, pid=7, start="x", cwd="/w")
        self.assertEqual(sessions.live(self.tmp, self.table({})), [])
        self.assertFalse((self.tmp / "sessions" / (s + ".json")).exists())

    def test_sealed_launch_refused_while_a_web_session_is_live(self):
        sessions.register(self.tmp, "free", web=True, pid=100, start="t", cwd="/w")
        with self.assertRaises(sessions.ConflictError) as cm:
            sessions.check_conflict(self.tmp, "room", self.table({100: "t"}))
        self.assertIn("Next:", str(cm.exception))

    def test_web_launch_refused_while_a_sealed_session_is_live(self):
        sessions.register(self.tmp, "room", web=False, pid=100, start="t", cwd="/w")
        with self.assertRaises(sessions.ConflictError):
            sessions.check_conflict(self.tmp, "free", self.table({100: "t"}))
        with self.assertRaises(sessions.ConflictError):
            sessions.check_conflict(self.tmp, "research", self.table({100: "t"}))

    def test_non_conflicting_combinations_pass(self):
        sessions.register(self.tmp, "crm", web=False, pid=100, start="t", cwd="/w")
        sessions.register(self.tmp, "free", web=True, pid=101, start="t", cwd="/w")
        t = self.table({100: "t", 101: "t"})
        sessions.check_conflict(self.tmp, "crm", t)          # crm next to crm / free
        sessions.check_conflict(self.tmp, "drafting", t)
        sessions.check_conflict(self.tmp, "free", t)         # two web sessions are fine
        sessions.register(self.tmp, "room", web=False, pid=102, start="t", cwd="/w")
        sessions.check_conflict(self.tmp, "room", {102: "t"} and self.table({102: "t"}))  # two sealed sessions ok

    def test_corrupt_session_file_blocks_rather_than_being_ignored(self):
        d = self.tmp / "sessions"
        d.mkdir(parents=True)
        (d / "ss_bad.json").write_text("{not json")
        with self.assertRaises(sessions.ConflictError):
            sessions.check_conflict(self.tmp, "room", self.table({}))

    def test_session_files_are_0600_in_a_0700_directory(self):
        sessions.register(self.tmp, "free", web=True, pid=1, start="t", cwd="/w")
        self.assertEqual((self.tmp / "sessions").stat().st_mode & 0o777, 0o700)
        f = next((self.tmp / "sessions").iterdir())
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)

    def test_real_process_table_contains_this_process_and_its_start_is_plausible(self):
        import time
        t = sessions.ps_table()
        self.assertIn(os.getpid(), t)
        self.assertEqual(t[os.getpid()], sessions.start_of(os.getpid()))
        sec = float(t[os.getpid()])
        self.assertLess(time.time() - sec, 86400)
        self.assertGreaterEqual(time.time() - sec, 0)
        self.assertIn(os.getppid(), t)

    def test_start_of_a_missing_pid_is_none_and_two_processes_differ(self):
        self.assertIsNone(sessions.start_of(2 ** 22 - 3))
        self.assertNotEqual(sessions.start_of(os.getpid()), sessions.start_of(os.getppid()))

    def test_unreadable_process_table_fails_closed(self):
        sessions.register(self.tmp, "free", web=True, pid=1, start="t", cwd="/w")
        def boom():
            raise OSError("no")
        with self.assertRaises(sessions.ConflictError):
            sessions.check_conflict(self.tmp, "room", boom)


class PlanCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.claude = self.tmp / "fake bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_text("#!/bin/bash\nexit 0\n")
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, interpreter_sha="f" * 64,
                  confirm=lambda d, s: d[:12])
        self.environ = {"PATH": "/usr/bin:/bin", "HOME": str(self.c.home), "TERM": "xterm", "LANG": "en_US.UTF-8",
                        "GH_TOKEN": "ghtoken-should-vanish", "GITHUB_TOKEN": "x", "ANTHROPIC_API_KEY": "k-should-vanish",
                        "AWS_SECRET_ACCESS_KEY": "a", "SSH_AUTH_SOCK": "/tmp/agent.sock", "RANDOM_VAR": "keep?"}

    def plan(self, profile="room", room="rm_0001", **kw):
        return launch.build_plan(root=self.c.root, profile=profile, room=room, cfg=self.cfg, config_dir=self.c.config_dir,
                                 state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {},
                                 pieces_env=self.c.policy_env(room=room), **kw)


class PlanTests(PlanCase):
    def test_room_plan_shape(self):
        p = self.plan()
        self.assertEqual(p.cwd, self.c.sealed / "rm_0001")
        self.assertEqual(p.argv[0], str(self.claude))
        self.assertIn("rm_0001", p.argv[1])
        self.assertEqual(p.profile, "room")

    def test_argv_and_environment_contain_no_alias_client_text_or_token(self):
        p = self.plan()
        blob = "\n".join(p.argv) + "\n" + "\n".join("%s=%s" % kv for kv in p.env.items())
        for needle in ("Canary Co", self.c.canary["room_a"], "ghtoken-should-vanish", "k-should-vanish", "agent.sock"):
            self.assertNotIn(needle, blob)
        for k in ("GH_TOKEN", "GITHUB_TOKEN", "ANTHROPIC_API_KEY", "AWS_SECRET_ACCESS_KEY", "SSH_AUTH_SOCK", "RANDOM_VAR"):
            self.assertNotIn(k, p.env)
        for k in ("PATH", "HOME", "TERM", "LANG"):
            self.assertIn(k, p.env)

    def test_claudes_own_temp_tree_moves_into_the_session_directory(self):
        p = self.plan()
        d = p.env["CLAUDE_CODE_TMPDIR"]
        self.assertTrue(d.startswith(str(self.c.state_dir / "launch" / p.session_id)))
        self.assertIn(Path(d), [Path(x) for x in p.dirs])

    def test_telemetry_switch_is_set(self):
        self.assertEqual(self.plan().env.get("DISABLE_TELEMETRY"), "1")

    def test_files_live_in_the_denied_state_dir_with_private_modes(self):
        p = self.plan()
        for f in p.files:
            self.assertTrue(str(f.path).startswith(str(self.c.state_dir)), f.path)
            self.assertEqual(f.mode, 0o600)
        self.assertTrue(any(f.path.name == "settings.json" for f in p.files))
        self.assertTrue(any(f.path.name == "mcp.json" for f in p.files))
        s = [f for f in p.files if f.path.name == "settings.json"][0]
        self.assertTrue(p.argv[p.argv.index("--settings") + 1] == str(s.path))
        self.assertEqual(json.loads([f for f in p.files if f.path.name == "mcp.json"][0].text), {"mcpServers": {}})

    def test_settings_file_is_the_adapter_output_and_passes_the_merged_check(self):
        from bwlib import prelaunch
        p = self.plan()
        s = json.loads([f for f in p.files if f.path.name == "settings.json"][0].text)
        self.assertEqual(prelaunch.check_settings(s), [])
        self.assertIn(str(self.c.sealed), s["sandbox"]["filesystem"]["denyRead"])
        self.assertEqual(s["sandbox"]["filesystem"]["allowRead"][0], str(self.c.sealed / "rm_0001"))

    def test_room_gets_add_dir_for_the_open_brain_only(self):
        p = self.plan()
        dirs = [a for a in p.argv if a.startswith("--add-dir=")]
        self.assertIn("--add-dir=%s" % (self.c.root / "brain" / "facts"), dirs)
        self.assertFalse(any("pieces" in d or "registry" in d for d in dirs))

    def test_other_profiles_cwds(self):
        self.assertEqual(self.plan("free", None).cwd, self.c.root)
        self.assertEqual(self.plan("crm", None).cwd, self.c.business)
        self.assertEqual(self.plan("drafting", None).cwd, self.c.outreach)

    def test_session_ids_are_opaque_and_unique(self):
        a, b = self.plan(), self.plan()
        self.assertNotEqual(a.session_id, b.session_id)
        self.assertRegex(a.session_id, r"^ss_[0-9a-f]{8}$")

    def test_real_rooms_are_refused_until_sealed_ok_and_the_gate(self):
        reg = self.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        d = json.loads(reg.read_text())
        d["synthetic"] = False
        reg.write_text(json.dumps(d))
        with self.assertRaises(launch.LaunchError) as cm:
            self.plan()
        self.assertIn("Next:", str(cm.exception))

    def test_unknown_room_and_bad_ids_refused(self):
        for bad in ("rm_9999", "acme", "../rm_0001", None):
            with self.assertRaises((launch.LaunchError, policy.PolicyError), msg=repr(bad)):
                launch.build_plan(root=self.c.root, profile="room", room=bad, cfg=self.cfg, config_dir=self.c.config_dir,
                                  state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {},
                                  pieces_env=self.c.policy_env(room=bad))

    def test_claude_binary_hash_mismatch_is_refused(self):
        self.cfg["claude"]["sha256"] = "0" * 64
        with self.assertRaises(launch.LaunchError):
            self.plan()
        self.cfg["claude"] = None
        with self.assertRaises(launch.LaunchError):
            self.plan()

    def test_planted_claude_dir_in_the_room_is_refused_before_any_plan(self):
        d = self.c.sealed / "rm_0001" / ".claude"
        d.mkdir()
        (d / "settings.json").write_text('{"hooks": {}}')
        with self.assertRaises(launch.LaunchError):
            self.plan()

    def test_concurrency_refusal_through_the_plan(self):
        from bwlib import sessions
        sessions.register(self.c.state_dir, "free", web=True, pid=4242, start="t", cwd="/w")
        with self.assertRaises(launch.LaunchError):
            launch.build_plan(root=self.c.root, profile="room", room="rm_0001", cfg=self.cfg, config_dir=self.c.config_dir,
                              state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {4242: "t"},
                              pieces_env=self.c.policy_env(room="rm_0001"))

    def test_m4_exec_rechecks_the_concurrency_rule_under_the_lock(self):
        """A web session that registered AFTER the plan was built still refuses the sealed exec."""
        import os
        self.addCleanup(os.chdir, os.getcwd())
        p = self.plan()
        sessions.register(self.c.state_dir, "free", web=True, pid=4242, start="t", cwd="/w")
        calls = []
        with self.assertRaises(launch.LaunchError):
            launch.exec_plan(p, self.c.state_dir, execve=lambda *a: calls.append(a), tmp_dirs=[],
                             proc_table=lambda: {4242: "t"})
        self.assertEqual(calls, [])

    def test_headless_mode_uses_print_flags(self):
        p = self.plan(mode="headless")
        self.assertIn("-p", p.argv)

    def test_planning_writes_nothing(self):
        before = support.tree_hash(self.c.state_dir)
        self.plan()
        self.assertEqual(support.tree_hash(self.c.state_dir), before)


if __name__ == "__main__":
    unittest.main()
