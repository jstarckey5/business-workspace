"""CR-23 (owner decision of 2026-11-18, docs/handoff-client-only-security.md item 2): security applies to client rooms only.

`free`, `crm`, `drafting`, `research` and `admin` are open working contexts: their generated Claude settings carry no `dontAsk`
mode, no allowlist, no deny-by-name command rules and no blocking hook; only the `room` profile keeps its rules, byte for byte.
The path rules that items 1, 3 and 4 of the handoff remove (B', credentials, the control plane) are NOT this change: they are
still emitted here and are only checked not to be an allowlist, a command-name deny or a hook.

What this file does not prove: how Claude Code treats a settings file with no mode (a live session is needed; no model call is
made here), and that the Codex room table is unchanged beyond the facts asserted below (the Codex tests are their own files)."""
import json
import os
import re
import sys
import unittest
from pathlib import Path

from tests import canary, support
from bwlib import claude_adapter, codex_adapter, launch, policy, prelaunch

ROOT = support.ROOT
OPEN = ("free", "crm", "drafting", "research", "admin")
GOLDEN = ROOT / "tests" / "golden" / "claude-room-wall.json"
OS_GOLDEN = json.loads((ROOT / "tests" / "golden" / "claude-os-settings.json").read_text())
FAKE_PY = "/opt/bwgolden/python3.13"
BLOCKING_EVENTS = ("PreToolUse", "PostToolUse", "Stop", "SubagentStop", "SessionStart", "PreCompact")
NAME_DENY = re.compile(r"^Bash\([a-z][a-z0-9-]*( [a-z][a-z0-9-]*)?:\*\)$")      # `Bash(cat:*)`, `Bash(git push:*)`: a command by name


def golden_world():
    """The room wall, settings, hooks and argv in the fixed fake world of the OS golden (a generator change moves it)."""
    e = OS_GOLDEN["env"]

    def env(enforce):
        return policy.Env(root=Path(e["root"]), home=Path(e["home"]), sealed=Path(e["sealed"]), config_dir=Path(e["config_dir"]),
                          state_dir=Path(e["state_dir"]), pieces=e["pieces"], rooms=e["rooms"], room="rm_0001",
                          enforce={"room": "os"} if enforce == "os" else {})
    prof = policy.load_profile(ROOT, "room")
    out = {"note": "The room profile's neutral policy, its generated Claude settings (rules and os), its hooks and its argv in a fixed "
                   "fake world, as they were BEFORE CR-23 (security only in client rooms). tests/unit/test_open_profiles.py checks "
                   "that the room output equals this byte for byte; rewrite it only on purpose (BW_WRITE_GOLDEN=1).",
           "policy": prof, "settings": {}, "argv": {}}
    cwd = e["sealed"] + "/rm_0001"
    hooks = claude_adapter.hook_settings(FAKE_PY, e["root"])
    for enforce in ("rules", "os"):
        wall = policy.generate(prof, env(enforce))
        out["settings"][enforce] = claude_adapter.build_settings(wall, cwd=cwd, root=e["root"], hooks=hooks)
        out["argv"][enforce] = claude_adapter.build_argv(
            "/opt/bwgolden/claude", wall, "/opt/bwgolden/state/settings.json", "/opt/bwgolden/state/mcp.json",
            "/opt/bwgolden/state/context.md", "claude-sonnet-5-5", "Begin the frame phase for room rm_0001.",
            add_dirs=[e["root"] + "/brain/facts", e["root"] + "/pieces/business"], effort="high")
    out["hooks"] = hooks
    return json.loads(json.dumps(out))


class RoomUnchangedTests(unittest.TestCase):
    def test_the_room_policy_settings_hooks_and_argv_equal_the_golden_byte_for_byte(self):
        got = golden_world()
        if os.environ.get("BW_WRITE_GOLDEN") == "1":
            GOLDEN.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n")
        want = json.loads(GOLDEN.read_text())
        self.assertEqual(json.dumps(got, indent=1, sort_keys=True), json.dumps(want, indent=1, sort_keys=True))

    def test_the_golden_room_keeps_every_rule_the_open_profiles_lose(self):
        want = json.loads(GOLDEN.read_text())
        s = want["settings"]["rules"]
        self.assertEqual(s["permissions"]["defaultMode"], "dontAsk")
        self.assertTrue(s["permissions"]["allow"])
        self.assertTrue([r for r in s["permissions"]["deny"] if NAME_DENY.match(r)])
        self.assertEqual(sorted(s["hooks"]), ["Stop", "UserPromptSubmit"])
        argv = want["argv"]["rules"]
        self.assertEqual(argv[argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "project")


class OpenCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name, enforce=None):
        room = "rm_0001" if name == "room" else None
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room, enforce=enforce))

    def cwd(self, name):
        return {"room": self.c.sealed / "rm_0001", "crm": self.c.business, "drafting": self.c.outreach}.get(name, self.c.root)

    def settings(self, name, enforce=None, hooks=None):
        return claude_adapter.build_settings(self.wall(name, enforce), cwd=self.cwd(name), root=self.c.root, hooks=hooks)


class OpenPolicyDataTests(OpenCase):
    def test_no_open_profile_lists_an_allowed_command_or_a_denied_command_name(self):
        for name in OPEN:
            d = policy.load_profile(self.c.root, name)
            self.assertEqual(d["commands"], [], name)
            self.assertEqual(d["deny_commands"], [], name)
            self.assertIs(d["bash_auto_allow"], True, name)       # "any command": no allowlist

    def test_the_room_profile_keeps_its_commands_and_its_denied_names(self):
        d = policy.load_profile(self.c.root, "room")
        for c in ("ctx", "engctl new-id", "engctl validate", "engctl digest", "engctl quote-hash"):     # other changes may add verbs, never drop these
            self.assertIn(c, d["commands"], c)
        for n in ("cat", "grep", "sed", "head", "tail", "ls", "git", "gh", "gh auth", "ssh", "claude", "codex", "osascript"):
            self.assertIn(n, d["deny_commands"], n)
        self.assertIs(d["bash_auto_allow"], False)

    def test_every_profile_still_names_the_enforce_switch(self):
        for name in policy.PROFILES:
            self.assertEqual(policy.load_profile(self.c.root, name)["enforce"], "rules", name)


class OpenSettingsTests(OpenCase):
    def test_no_dontask_no_mode_and_no_allowlist_for_an_open_profile(self):
        for name in OPEN:
            for enforce in (None, "os"):
                s = self.settings(name, enforce)
                perms = s.get("permissions", {})
                self.assertNotIn("defaultMode", perms, (name, enforce))
                self.assertNotIn("allow", perms, (name, enforce))
                self.assertNotIn("dontAsk", json.dumps(s), (name, enforce))
                self.assertNotIn("Bash(*)", json.dumps(s), (name, enforce))
                self.assertNotIn("sandbox", s, (name, enforce))          # an open session has no OS wall of ours either

    def test_no_deny_by_command_name_and_no_push_or_gh_rule_for_an_open_profile(self):
        for name in OPEN:
            for enforce in (None, "os"):
                deny = self.settings(name, enforce).get("permissions", {}).get("deny", [])
                self.assertEqual([r for r in deny if NAME_DENY.match(r)], [], (name, enforce))
                blob = "\n".join(deny)
                for word in ("cat:", "ls:", "grep:", "git:", "gh:", "git push", "gh auth", "ssh:", "osascript", "api.github.com",
                             "pushurl", "receive-pack"):
                    self.assertNotIn(word, blob, (name, enforce, word))

    def test_connectors_stay_off_and_the_settings_are_json(self):
        for name in OPEN:
            s = self.settings(name)
            self.assertIs(s["disableClaudeAiConnectors"], True, name)
            json.dumps(s)

    def test_the_room_still_has_the_mode_the_allowlist_and_the_name_denies_under_both_layers(self):
        for enforce in (None, "os"):
            s = self.settings("room", enforce)
            self.assertEqual(s["permissions"]["defaultMode"], "dontAsk")
            self.assertTrue(s["permissions"]["allow"])
            self.assertTrue([r for r in s["permissions"]["deny"] if NAME_DENY.match(r)])
        self.assertNotIn("sandbox", self.settings("room"))
        self.assertTrue(self.settings("room", "os")["sandbox"]["enabled"])

    def test_the_enforce_switch_still_raises_the_room_to_the_sandbox_and_no_other_profile_gets_one(self):
        self.assertEqual(self.wall("room", "os").enforce, "os")
        for name in OPEN:
            self.assertNotIn("sandbox", self.settings(name, "os"), name)

    def test_render_os_itself_is_unchanged_for_every_wall(self):
        """The sandbox renderer is kept as it was (the OS golden calls it directly, so it cannot move unseen)."""
        for name, w in OS_GOLDEN["walls"].items():
            wp = w["write_protections"]
            wall = policy.Wall(**dict(w, enforce="os", categories={}, write_protections=policy.WriteDenies(
                paths=[tuple(x) for x in wp["paths"]], globs=wp["globs"], relative_globs=wp["relative_globs"])))
            got = claude_adapter.render_os(wall, cwd=OS_GOLDEN["cwd"][name], hooks=None)
            self.assertEqual(json.dumps(got, indent=1, sort_keys=True), json.dumps(OS_GOLDEN["settings"][name], indent=1, sort_keys=True), name)


class OpenHooksTests(OpenCase):
    def test_an_open_session_gets_the_prompt_hook_only_and_no_blocking_event(self):
        for name in OPEN:
            h = claude_adapter.hook_settings(sys.executable, self.c.root, name)
            self.assertEqual(sorted(h), ["UserPromptSubmit"], name)
            self.assertFalse(set(h) & set(BLOCKING_EVENTS), name)
            self.assertEqual(claude_adapter.hooks_problems(h), [], name)

    def test_a_room_session_keeps_both_hooks_and_the_default_is_the_room_form(self):
        self.assertEqual(sorted(claude_adapter.hook_settings(sys.executable, self.c.root, "room")), ["Stop", "UserPromptSubmit"])
        self.assertEqual(claude_adapter.hook_settings(sys.executable, self.c.root),
                         claude_adapter.hook_settings(sys.executable, self.c.root, "room"))

    def test_an_unknown_profile_is_refused(self):
        for bad in ("nobody", "", None, "ROOM"):
            with self.assertRaises(claude_adapter.AdapterError, msg=repr(bad)):
                claude_adapter.hook_settings(sys.executable, self.c.root, bad)

    def test_a_stop_hook_in_an_open_settings_file_is_refused_at_launch(self):
        """The launch-time check compares the settings' hooks with the ones generated for THIS profile: a Stop hook added to an open
        session's settings is not the approved set."""
        open_hooks = claude_adapter.hook_settings(sys.executable, self.c.root, "free")
        room_hooks = claude_adapter.hook_settings(sys.executable, self.c.root, "room")
        s = self.settings("free", hooks=room_hooks)
        self.assertTrue(prelaunch.check_settings(s, approved_hooks=open_hooks))
        self.assertEqual(prelaunch.check_settings(self.settings("free", hooks=open_hooks), approved_hooks=open_hooks), [])


class OpenArgvTests(OpenCase):
    def argv(self, name, mode="interactive"):
        return claude_adapter.build_argv("/opt/c laude/claude", self.wall(name), "/s dir/settings.json", "/s dir/mcp.json",
                                         "/s dir/context.md", "claude-sonnet-5-5", "Free session at the workspace root.", mode=mode)

    def test_an_open_profile_is_started_with_no_permission_mode_and_the_user_settings_too(self):
        for name in OPEN:
            for mode in ("interactive", "headless"):
                a = self.argv(name, mode)
                self.assertNotIn("--permission-mode", a, (name, mode))
                self.assertNotIn("dontAsk", a, (name, mode))
                self.assertEqual(a[a.index("--setting-sources") + 1], "user,project", (name, mode))
                self.assertIn("--strict-mcp-config", a)                          # connectors stay off
                self.assertIn("--tools=" + ",".join(self.wall(name).tools), a)

    def test_the_room_argv_is_as_before(self):
        a = self.argv("room")
        self.assertEqual(a[a.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(a[a.index("--setting-sources") + 1], "project")

    def test_no_profile_is_ever_started_with_a_skip_permissions_flag(self):
        for name in OPEN + ("room",):
            a = self.argv(name)
            for bad in ("--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--allowedTools", "--allowed-tools"):
                self.assertNotIn(bad, a, (name, bad))


class OpenLaunchPlanTests(OpenCase):
    def setUp(self):
        super().setUp()
        import hashlib
        from bwlib import pin
        self.claude = self.tmp / "fake bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_text("#!/bin/bash\nexit 0\n")
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"path": sys.executable, "sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, pin.interpreter_sha(self.cfg), lambda d, s: d[:12])
        self.environ = {"PATH": "/usr/bin:/bin", "HOME": str(self.c.home), "TERM": "xterm", "LANG": "en_US.UTF-8"}

    def plan(self, profile, room=None):
        return launch.build_plan(root=self.c.root, profile=profile, room=room, cfg=self.cfg, config_dir=self.c.config_dir,
                                 state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {},
                                 pieces_env=self.c.policy_env(room=room))

    def written(self, plan):
        f = next(f for f in plan.files if f.path.name == "settings.json")
        return json.loads(f.text)

    def test_an_open_launch_writes_the_open_settings_and_starts_with_no_mode(self):
        for name in ("free", "crm", "drafting", "admin"):
            p = self.plan(name)
            s = self.written(p)
            self.assertNotIn("defaultMode", s.get("permissions", {}), name)
            self.assertNotIn("allow", s.get("permissions", {}), name)
            self.assertEqual(sorted(s["hooks"]), ["UserPromptSubmit"], name)
            self.assertNotIn("--permission-mode", p.argv, name)
            self.assertEqual(p.argv[p.argv.index("--setting-sources") + 1], "user,project", name)

    def test_the_room_launch_is_unchanged(self):
        p = self.plan("room", "rm_0001")
        s = self.written(p)
        self.assertEqual(s["permissions"]["defaultMode"], "dontAsk")
        self.assertNotIn("hooks", s)          # the room's pinned `.claude/settings.json` carries them (roomsettings): none runs twice
        self.assertEqual(p.argv[p.argv.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(p.argv[p.argv.index("--setting-sources") + 1], "project")


class CodexIsUnchangedTests(OpenCase):
    def test_the_codex_room_table_is_built_from_the_same_wall_lists_as_before(self):
        w = self.wall("room")
        cfg = codex_adapter.build_config(w, self.c.sealed / "rm_0001", cfg={}, tmp_dir=self.tmp / "tmp", extra_read=[])
        fs = cfg["permissions"][codex_adapter.PROFILE_NAME]["filesystem"]
        self.assertTrue(any(v == "none" for v in fs.values()))
        self.assertEqual(fs[str(self.c.sealed / "rm_0001")], "write")
        self.assertIn("no command allowlist", " ".join(codex_adapter.declared_gaps(w)))      # the room keeps its allowlist (a gap for Codex)

    def test_the_codex_engctl_note_follows_the_profile_not_the_commands_list(self):
        """The Codex filesystem wall (which an open profile keeps) still keeps `machinery/` out of a piece or room session, so `engctl`
        cannot run there whatever the policy lists for Claude: crm and drafting list no commands since CR-23 and are still told so."""
        for name in ("room", "crm", "drafting"):
            note = codex_adapter.tool_note(self.wall(name))
            self.assertIn("engctl", note, name)
            self.assertIn("cannot run", note, name)
        for name in ("free", "admin"):                 # started at the root: the machinery is readable
            self.assertEqual(codex_adapter.tool_note(self.wall(name)), "", name)

    def test_an_open_codex_session_no_longer_declares_the_allowlist_gap_because_it_has_no_allowlist(self):
        for name in ("free", "crm", "drafting", "admin"):
            self.assertNotIn("no command allowlist", " ".join(codex_adapter.declared_gaps(self.wall(name))), name)


if __name__ == "__main__":
    unittest.main()
