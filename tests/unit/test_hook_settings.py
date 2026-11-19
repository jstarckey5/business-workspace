"""Spec 04b: hook entries exist ONLY in the generated per-launch settings file (never in a committed `.claude/settings.json`;
the wall is not installed in the builder's own folder), in the verified form `"<abs python>" -I "<abs script>" || exit 0`
with every path quoted (ADR 0003 R5, N4, N5), never an allow decision (N1)."""
import hashlib
import json
import shlex
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import claude_adapter, launch, pin, policy, prelaunch

PY = sys.executable


class HookSettingsTests(support.TempCase):
    def hooks(self, root=None):
        return claude_adapter.hook_settings(PY, root or support.ROOT)

    def test_two_events_each_with_one_command_in_the_quoted_absolute_form(self):
        h = self.hooks()
        self.assertEqual(sorted(h), ["Stop", "UserPromptSubmit"])
        for event, entries in h.items():
            (entry,) = entries
            (hook,) = entry["hooks"]
            self.assertEqual(hook["type"], "command")
            self.assertGreater(hook["timeout"], 0)
            words = shlex.split(hook["command"])
            self.assertEqual(words[0], PY)
            self.assertEqual(words[1], "-I")
            self.assertTrue(Path(words[2]).is_absolute() and Path(words[2]).is_file(), words[2])
            self.assertEqual(words[3:], ["||", "exit", "0"])
            self.assertTrue(hook["command"].startswith('"%s" -I "%s"' % (PY, words[2])))   # both paths double-quoted

    def test_the_form_survives_a_root_with_a_space_and_quotes_in_the_right_places(self):
        root = self.tmp / "work space" / "business-workspace"
        h = claude_adapter.hook_settings(PY, root)
        for entries in h.values():
            cmd = entries[0]["hooks"][0]["command"]
            self.assertIn('-I "%s/machinery/hooks/' % root, cmd)
            words = shlex.split(cmd)
            self.assertEqual(len(words), 6)                      # the spaces stayed inside the quoted words
            self.assertIn(" ", words[2])

    def test_paths_that_cannot_be_quoted_safely_are_refused(self):
        for bad_py in ("python3", "", 'a"b', "/x\ny", None):
            with self.assertRaises(claude_adapter.AdapterError, msg=repr(bad_py)):
                claude_adapter.hook_settings(bad_py, support.ROOT)
        with self.assertRaises(claude_adapter.AdapterError):
            claude_adapter.hook_settings(PY, Path('/tmp/a"b'))

    def test_build_settings_carries_the_hooks_only_when_given(self):
        c = canary.build(self.tmp)
        wall = policy.generate(policy.load_profile(c.root, "free"), c.policy_env())
        plain = claude_adapter.build_settings(wall, cwd=c.root, root=c.root)
        self.assertNotIn("hooks", plain)
        with_hooks = claude_adapter.build_settings(wall, cwd=c.root, root=c.root, hooks=self.hooks(c.root))
        self.assertEqual(with_hooks["hooks"], self.hooks(c.root))

    def test_check_settings_accepts_exactly_the_approved_hooks_and_nothing_else(self):
        h = self.hooks()
        base = {"sandbox": {"enabled": True, "allowUnsandboxedCommands": False}, "hooks": h}
        self.assertEqual(prelaunch.check_settings(base, approved_hooks=h), [])
        self.assertTrue(prelaunch.check_settings(base))                       # no approved set: still refused (spec 02a rule)
        self.assertTrue(prelaunch.check_settings(base, approved_hooks=None))

    def test_a_planted_or_altered_hook_is_refused_even_if_it_looks_close(self):
        h = self.hooks()
        approved = json.loads(json.dumps(h))
        variants = []
        v = json.loads(json.dumps(h))
        v["Stop"][0]["hooks"][0]["command"] = "touch /tmp/pwned"
        variants.append(v)
        v = json.loads(json.dumps(h))
        v["PreToolUse"] = [{"hooks": [{"type": "command", "command": v["Stop"][0]["hooks"][0]["command"]}]}]
        variants.append(v)
        v = json.loads(json.dumps(h))
        v["Stop"][0]["hooks"].append({"type": "command", "command": v["Stop"][0]["hooks"][0]["command"]})
        variants.append(v)
        v = json.loads(json.dumps(h))
        v["Stop"][0]["hooks"][0]["command"] = v["Stop"][0]["hooks"][0]["command"].replace('"', "")   # unquoted
        variants.append(v)
        for var in variants:
            bad = prelaunch.check_settings({"sandbox": {"enabled": True}, "hooks": var}, approved_hooks=approved)
            self.assertTrue(bad, var)

    def test_even_an_approved_dict_is_refused_if_it_is_not_in_the_verified_form(self):
        loose = {"Stop": [{"hooks": [{"type": "command", "command": "/usr/bin/python3 /x/stop.py"}]}]}
        self.assertTrue(prelaunch.check_settings({"hooks": loose}, approved_hooks=loose))
        for cmd in ('"/usr/bin/python3" -I "relative.py" || exit 0', '"/usr/bin/python3" -I "/a/b.py"',
                    '"/usr/bin/python3" -I "/a/b.py" || exit 0; rm -rf /', "'/usr/bin/python3' -I '/a/b.py' || exit 0"):
            h = {"Stop": [{"hooks": [{"type": "command", "command": cmd}]}]}
            self.assertTrue(prelaunch.check_settings({"hooks": h}, approved_hooks=h), cmd)

    def test_no_generated_hook_text_contains_an_allow_or_a_permission_decision(self):
        text = json.dumps(self.hooks())
        for word in ("allow", "permissionDecision", "ask"):
            self.assertNotIn(word, text)

    def test_the_committed_template_and_the_tracked_files_hold_no_hook_entries(self):
        tpl = json.loads((support.ROOT / "machinery" / "templates" / "claude-project-settings.json").read_text())
        self.assertNotIn("hooks", tpl)
        r = support.run([support.GIT, "ls-files", ".claude/settings.json", ".claude/settings.local.json"], cwd=support.ROOT)
        self.assertEqual(r.stdout.strip(), "")  # the wall is not installed in the builder's own folder


class LaunchWiringTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.bin = self.tmp / "fake claude"
        self.bin.write_text("#!/bin/sh\nexit 0\n")
        self.bin.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.bin), "real_path": str(self.bin),
                               "sha256": hashlib.sha256(self.bin.read_bytes()).hexdigest()},
                    "python": {"path": PY, "sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, pin.interpreter_sha(self.cfg),
                  lambda d, s: d[:12])

    def plan(self, profile="free", room=None, cfg=None):
        return launch.build_plan(root=self.c.root, profile=profile, room=room, cfg=cfg or self.cfg,
                                 config_dir=self.c.config_dir, state_dir=self.c.state_dir, environ={"PATH": "/usr/bin"},
                                 pieces_env=self.c.policy_env(room=room), proc_table=lambda: {})

    def settings(self, plan):
        return json.loads(plan.files[0].text)

    def test_the_per_launch_settings_file_carries_the_prompt_hook_for_every_open_profile_and_a_room_carries_none_of_its_own(self):
        for profile, room in (("free", None), ("room", "rm_0001"), ("crm", None), ("drafting", None)):
            s = self.settings(self.plan(profile, room))
            if profile == "room":
                # the room's hooks (warn-only prompt hook, blocking Stop hook) are in its own pinned `.claude/settings.json`
                # (bwlib/roomsettings.py), which a launched and a `cd <room> && claude` session both load: none runs twice
                self.assertNotIn("hooks", s)
                continue
            self.assertEqual(sorted(s["hooks"]), ["UserPromptSubmit"], profile)
            self.assertEqual(prelaunch.check_settings(s, approved_hooks=s["hooks"]), [], profile)

    def test_the_hook_scripts_named_are_the_ones_in_this_tree_and_inside_the_pinned_control_plane(self):
        s = self.settings(self.plan())
        for entries in s["hooks"].values():
            script = Path(shlex.split(entries[0]["hooks"][0]["command"])[2])
            self.assertTrue(str(script).startswith(str(self.c.root / "machinery" / "hooks")))
            self.assertTrue(script.is_file())

    def test_a_missing_hook_script_refuses_the_launch_before_any_start(self):
        (self.c.root / "machinery" / "hooks" / "stop_guard.py").unlink()
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, pin.interpreter_sha(self.cfg), lambda d, s: d[:12])
        with self.assertRaises(launch.LaunchError) as cm:
            self.plan("room", "rm_0001")                  # CR-23: the Stop hook is a room's, so only a room needs its script
        self.assertIn("Next:", str(cm.exception))
        self.assertEqual(self.plan("free").profile, "free")
        (self.c.root / "machinery" / "hooks" / "prompt_warn.py").unlink()
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, pin.interpreter_sha(self.cfg), lambda d, s: d[:12])
        with self.assertRaises(launch.LaunchError) as cm:
            self.plan("free")                             # every launched session gets the prompt hook
        self.assertIn("Next:", str(cm.exception))

    def test_without_a_recorded_interpreter_there_are_no_hooks_and_the_plan_says_so(self):
        cfg = dict(self.cfg, python={"sha256": "f" * 64})
        plan = self.plan(cfg=cfg)
        self.assertNotIn("hooks", self.settings(plan))
        self.assertTrue(any("hook" in n.lower() for n in plan.notes))

    def test_the_hook_command_runs_under_a_shell_exactly_as_claude_would_run_it(self):
        s = self.settings(self.plan())
        cmd = s["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"]
        from tests import recfix
        room = recfix.container(self.tmp / "a room" / "rm_0001", "room")      # a room started BY HAND: no launcher record, no mode warning
        r = subprocess.run(["/bin/sh", "-c", cmd], input=json.dumps({"prompt": "hi", "permission_mode": "default", "cwd": str(room)}),
                           capture_output=True, text=True,
                           env={"PATH": "/usr/bin:/bin", "BW_STATE_DIR": str(self.tmp / "st"), "BW_CONFIG_DIR": str(self.tmp / "cfg"),
                                "HOME": str(self.tmp)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("permission mode", r.stdout)      # 2026-11-18: `cd <room> && claude` has no dontAsk design to warn about

    def test_the_environment_the_agent_gets_does_not_change_because_of_hooks(self):
        plan = self.plan()
        self.assertFalse(any(k.startswith("BW_") for k in plan.env))


if __name__ == "__main__":
    unittest.main()
