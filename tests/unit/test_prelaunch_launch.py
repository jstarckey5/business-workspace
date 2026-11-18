"""Spec 02a PR2: pre-launch checks (T17a), the session registry, the launch plan."""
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

    def test_the_sealed_versus_web_refusal_is_gone_for_every_pairing(self):
        """CR-1: every profile has web, so sessions of one user may run together. The check and its profile
        tables no longer exist, and nothing in the registry makes a launch depend on another live session."""
        for gone in ("check_conflict", "WEB_PROFILES", "SEALED_PROFILES", "ConflictError"):
            self.assertFalse(hasattr(sessions, gone), gone)
        for kept in ("register", "live", "unclosed", "clear_unclosed", "start_of", "ps_table", "locked"):
            self.assertTrue(hasattr(sessions, kept), kept)
        pid = 100
        for profile, web in (("room", True), ("free", True), ("crm", True), ("drafting", True), ("research", True),
                             ("room", True)):
            sessions.register(self.tmp, profile, web=web, pid=pid, start="t", cwd="/w")
            pid += 1
        live = sessions.live(self.tmp, self.table({p: "t" for p in range(100, pid)}))
        self.assertEqual(len(live), 6)               # all of them live together; the registry only reports

    def test_a_corrupt_session_file_means_live_cannot_tell(self):
        """`live` returns None, not a list: the temp purge treats that as "somebody may be running" and deletes nothing."""
        d = self.tmp / "sessions"
        d.mkdir(parents=True)
        (d / "ss_bad.json").write_text("{not json")
        self.assertIsNone(sessions.live(self.tmp, self.table({})))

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

    def test_unreadable_process_table_means_live_cannot_tell(self):
        sessions.register(self.tmp, "free", web=True, pid=1, start="t", cwd="/w")

        def boom():
            raise OSError("no")
        self.assertIsNone(sessions.live(self.tmp, boom))
        self.assertTrue((self.tmp / "sessions").glob("ss_*.json"))           # nothing was retired on a guess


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
    def test_a_planted_git_config_key_that_runs_code_refuses_the_launch_and_prints_no_value(self):
        """Round 3, M5: a session that wrote `.git/config` left a key that runs a program for the PERSON's next git command."""
        cfg = self.c.root / ".git" / "config"
        clean = cfg.read_text()
        for planted in ("[core]\n\tfsmonitor = /tmp/evil-program\n", "[alias]\n\tst = !evil-program\n",
                        "[credential]\n\thelper = !evil-program\n"):
            cfg.write_text(clean + planted)
            with self.assertRaises(launch.LaunchError) as cm:
                self.plan("free", None)
            self.assertIn("git config", str(cm.exception))
            self.assertIn("Next:", str(cm.exception))
            self.assertNotIn("evil-program", str(cm.exception))
        cfg.write_text(clean)
        self.assertEqual(self.plan("free", None).profile, "free")

    def test_the_isolated_gh_credential_helper_does_not_refuse_a_launch(self):
        cfg = self.c.root / ".git" / "config"
        gh = str(self.tmp / "gh config")
        cfg.write_text(cfg.read_text() + '[credential "https://github.com"]\n\thelper =\n\thelper = !GH_CONFIG_DIR=%s gh auth git-credential\n' % gh)
        self.cfg["gh_config_dir"] = gh
        self.assertEqual(self.plan("free", None).profile, "free")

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
        self.assertNotIn("sandbox", s)                                  # CR-20: rules, not the OS sandbox
        deny = s["permissions"]["deny"]
        self.assertIn("Read(/%s/**)" % (self.c.sealed / "rm_0002"), deny)           # another room
        self.assertNotIn("Read(/%s/**)" % (self.c.sealed / "rm_0001"), deny)        # its own
        self.assertNotIn("Read(/%s/**)" % self.c.sealed, deny)

    def test_room_gets_add_dir_for_the_open_brain_and_the_open_pieces_not_the_sealed_repo(self):
        """CR-2: a room reads the open brain and the open pieces (CRM and outreach); the Read tool reaches only added directories."""
        p = self.plan()
        dirs = [a for a in p.argv if a.startswith("--add-dir=")]
        self.assertIn("--add-dir=%s" % (self.c.root / "brain" / "facts"), dirs)
        self.assertIn("--add-dir=%s" % self.c.business, dirs)
        self.assertIn("--add-dir=%s" % self.c.outreach, dirs)
        self.assertFalse(any(d.endswith(("pieces/clients", "registry")) or "/registry" in d for d in dirs))
        self.assertEqual(len([d for d in dirs if "/pieces/" in d]), 2)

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

    def test_a_room_plan_and_exec_proceed_beside_a_live_web_session(self):
        """CR-1 (W22): the earlier refusal, at plan time and again under the lock at exec, is removed."""
        import os
        from bwlib import sessions
        self.addCleanup(os.chdir, os.getcwd())
        sessions.register(self.c.state_dir, "free", web=True, pid=4242, start="t", cwd="/w")
        p = launch.build_plan(root=self.c.root, profile="room", room="rm_0001", cfg=self.cfg, config_dir=self.c.config_dir,
                              state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {4242: "t"},
                              pieces_env=self.c.policy_env(room="rm_0001"))
        self.assertTrue(p.web)                                     # a room session has web too
        calls = []
        launch.exec_plan(p, self.c.state_dir, execve=lambda *a: calls.append(a), tmp_dirs=[], proc_table=lambda: {4242: "t"})
        self.assertEqual(len(calls), 1)                            # it started
        self.assertEqual(len(sessions.live(self.c.state_dir, lambda: {4242: "t", os.getpid(): sessions.start_of(os.getpid())})), 2)

    def test_headless_mode_uses_print_flags(self):
        p = self.plan(mode="headless")
        self.assertIn("-p", p.argv)

    def test_planning_writes_nothing(self):
        before = support.tree_hash(self.c.state_dir)
        self.plan()
        self.assertEqual(support.tree_hash(self.c.state_dir), before)


if __name__ == "__main__":
    unittest.main()
