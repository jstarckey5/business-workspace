"""Spec 02a PR2: the Claude adapter renders the neutral wall as --settings JSON and a launch argv."""
import json
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import claude_adapter, policy

ROOT = support.ROOT
PROFILES = ("free", "research", "crm", "drafting", "room", "admin")
OPEN = tuple(p for p in PROFILES if p != "room")          # CR-23: only the room is generated as a wall; tests/unit/test_open_profiles.py has the rest
FORBIDDEN_BARE = {"Read", "Edit", "Write", "Bash", "Glob", "Grep"}


class AdapterCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)

    def wall(self, name):
        room = "rm_0001" if name == "room" else None
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room)), room

    def cwd(self, name):
        return {"room": self.c.sealed / "rm_0001", "crm": self.c.business, "drafting": self.c.outreach}.get(name, self.c.root)

    def settings(self, name, enforce=None):
        """`enforce="os"` is the opt-in kernel emission (CR-20); the default is rules."""
        room = "rm_0001" if name == "room" else None
        w = policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room, enforce=enforce))
        return claude_adapter.build_settings(w, cwd=self.cwd(name), root=self.c.root), w


class SettingsTests(AdapterCase):
    def test_the_default_emits_no_sandbox_keys_at_all_for_every_profile(self):
        """CR-20: no profile keeps the OS sandbox by default: deny rules and hooks, nothing for the kernel."""
        for name in PROFILES:
            s, w = self.settings(name)
            self.assertEqual(w.enforce, "rules", name)
            self.assertNotIn("sandbox", s, name)
            self.assertTrue(s["permissions"]["deny"], name)

    def test_os_switch_sandbox_section_mirrors_the_wall_for_the_room(self):
        """CR-23: the `enforce: os` switch is kept for the room; an open profile has no sandbox of ours (the renderer itself is still
        checked for every wall against the golden: GoldenOsRendererTests)."""
        for name in PROFILES:
            s, w = self.settings(name, enforce="os")
            self.assertEqual(w.enforce, "os", name)
            if name != "room":
                self.assertNotIn("sandbox", s, name)
                continue
            sb = s["sandbox"]
            self.assertTrue(sb["enabled"], name)
            self.assertEqual(sb["autoAllowBashIfSandboxed"], False, name)
            self.assertIs(sb["allowUnsandboxedCommands"], False, name)
            fs = sb["filesystem"]
            self.assertEqual(fs["denyRead"], w.deny_read, name)
            self.assertEqual(fs["denyWrite"], w.deny_write + w.deny_write_globs, name)
            self.assertEqual(fs.get("allowRead", []), w.allow_read, name)
            self.assertEqual(fs.get("allowWrite", []), w.allow_write, name)

    def test_connectors_off_everywhere_and_dontask_default_mode_for_the_room_only(self):
        for name in PROFILES:
            s, _ = self.settings(name)
            self.assertIs(s["disableClaudeAiConnectors"], True)
            if name == "room":
                self.assertEqual(s["permissions"]["defaultMode"], "dontAsk")
            else:
                self.assertNotIn("defaultMode", s["permissions"], name)

    def test_no_forbidden_keys_anywhere(self):
        for name in PROFILES:
            s, _ = self.settings(name)
            flat = json.dumps(s)
            for bad in ("excludedCommands", "allowedDomains"):
                self.assertNotIn(bad, flat, name)

    def test_permission_deny_is_the_policy_rule_list(self):
        for name in PROFILES:
            for enforce in (None, "os"):
                s, w = self.settings(name, enforce=enforce)
                want = policy.permission_denies_os(w) if (enforce == "os" and name == "room") else policy.permission_denies(w)
                self.assertEqual(s["permissions"]["deny"], want, (name, enforce))

    def test_allow_rules_are_never_a_bare_file_or_shell_tool_name(self):
        """A bare `Read`, `Edit`, `Write`, `Bash`, `Glob` or `Grep` allow lifts the working-directory confinement. `Bash(*)` is the
        one allow of any command (free and admin under `rules`, where there is no sandbox to auto-allow), and the web tools are
        allowed by their bare names where the profile has web (dontAsk refuses a tool that is not allowed)."""
        for name in PROFILES:
            for enforce in (None, "os"):
                s, _ = self.settings(name, enforce=enforce)
                self.assertTrue(name == "room" or "allow" not in s["permissions"], name)         # CR-23: an open profile has no allow list
                for rule in s["permissions"].get("allow", []):
                    self.assertNotIn(rule, FORBIDDEN_BARE, (name, rule))
                    self.assertTrue("(" in rule or rule in ("WebSearch", "WebFetch"), (name, rule))

    def test_under_rules_the_room_may_run_only_its_list_and_an_open_profile_has_no_allow_list_at_all(self):
        for name in PROFILES:
            s, w = self.settings(name)
            if name != "room":
                self.assertNotIn("allow", s["permissions"], name)
                self.assertNotIn("Bash(*)", json.dumps(s), name)
                continue
            bash = [r for r in s["permissions"]["allow"] if r.startswith("Bash(")]
            self.assertEqual(bash, policy.bash_allow_rules(w), name)
            self.assertNotIn("Bash(*)", bash)
        s, w = self.settings("room", enforce="os")                      # under os the sandbox carries the paths: the list as before
        self.assertNotIn("Bash(*)", s["permissions"]["allow"])

    def test_web_is_allowed_by_name_in_the_room_that_has_web(self):
        s, w = self.settings("room")
        allowed = [r for r in s["permissions"]["allow"] if r in ("WebSearch", "WebFetch")]
        self.assertEqual(sorted(allowed), ["WebFetch", "WebSearch"] if w.web == "yes" else [])

    def test_edit_allow_is_scoped_to_the_working_directory_only_in_the_room(self):
        s, _ = self.settings("room")
        edits = [r for r in s["permissions"]["allow"] if r.startswith("Edit(")]
        self.assertEqual(edits, ["Edit(/%s/**)" % self.cwd("room")])

    def test_bash_allow_rules_use_the_quoted_absolute_form(self):
        s, w = self.settings("room")
        self.assertEqual([r for r in s["permissions"]["allow"] if r.startswith("Bash(")], policy.bash_allow_rules(w))
        s, w = self.settings("room", enforce="os")       # the room lists `ctx`, `eng` and the engctl verbs, quoted and absolute
        self.assertEqual(len(policy.bash_allow_rules(w)), 3)
        self.assertTrue(policy.bash_allow_rules(w)[0].endswith('/machinery/bin/ctx":*)'))

    def test_web_tools_in_every_profile_but_admin(self):
        for name in PROFILES:
            w, _ = self.wall(name)
            self.assertEqual(any(t in w.tools for t in ("WebSearch", "WebFetch")), name != "admin", name)

    def test_paths_with_spaces_are_preserved(self):
        s, w = self.settings("room", enforce="os")
        self.assertTrue(any(" " in p for p in s["sandbox"]["filesystem"]["denyRead"]))
        s, w = self.settings("free")
        self.assertTrue(any(" " in r for r in s["permissions"]["deny"] if r.startswith("Read(")))

    def test_is_json_serialisable_and_deterministic(self):
        a, _ = self.settings("room")
        b, _ = self.settings("room")
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_repo_project_settings_are_absent_or_equal_the_template(self):
        """The builder's own folder must NOT enforce the wall while building (PLAN 2a: it is installed after the
        real-data gate by `eng doctor --install-wall`). If it is installed, it must equal the template exactly."""
        t = (ROOT / "machinery" / "templates" / "claude-project-settings.json").read_bytes()
        f = ROOT / ".claude" / "settings.json"
        if f.exists() and f.read_bytes() not in (t, b"{}\n"):
            self.fail(".claude/settings.json is neither absent, empty, nor the template")

    def test_committed_template_is_generic_and_has_no_machine_paths(self):
        text = (ROOT / "machinery" / "templates" / "claude-project-settings.json").read_text()
        for needle in ("/Users", "/home", "/var/", "/private"):
            self.assertNotIn(needle, text)
        data = json.loads(text)
        # CR-20: a project settings file is loaded with `--setting-sources project`, so a sandbox block here would turn the OS
        # sandbox on for EVERY launch directory that carries it (a room's baseline): the sandbox belongs to the `os` emission only
        self.assertNotIn("sandbox", data)
        self.assertNotIn("hooks", data)  # hooks arrive with spec 04b, referenced as "$CLAUDE_PROJECT_DIR"/...


class ArgvTests(AdapterCase):
    def argv(self, name, mode="interactive", **kw):
        w, room = self.wall(name)
        return claude_adapter.build_argv(
            claude="/opt/c laude/claude", wall=w, settings_file="/s dir/settings.json", mcp_file="/s dir/mcp.json",
            append_file="/s dir/context.md", model="claude-sonnet-5-5", prompt="Begin the frame phase for room rm_0001.",
            mode=mode, **kw)

    def test_interactive_argv_shape(self):
        a = self.argv("room")
        self.assertEqual(a[0], "/opt/c laude/claude")
        self.assertEqual(a[1], "Begin the frame phase for room rm_0001.")  # prompt before any variadic flag
        self.assertIn("--strict-mcp-config", a)
        self.assertEqual(a[a.index("--setting-sources") + 1], "project")
        self.assertEqual(a[a.index("--settings") + 1], "/s dir/settings.json")
        self.assertEqual(a[a.index("--mcp-config") + 1], "/s dir/mcp.json")
        self.assertEqual(a[a.index("--permission-mode") + 1], "dontAsk")
        self.assertEqual(a[a.index("--append-system-prompt-file") + 1], "/s dir/context.md")
        self.assertEqual(a[a.index("--model") + 1], "claude-sonnet-5-5")
        self.assertNotIn("-p", a)
        self.assertNotIn("--no-session-persistence", a)

    def test_headless_adds_print_and_no_persistence(self):
        a = self.argv("room", mode="headless")
        self.assertEqual(a[1:3], ["-p", "Begin the frame phase for room rm_0001."])
        self.assertIn("--no-session-persistence", a)
        self.assertEqual(a[a.index("--output-format") + 1], "stream-json")

    def test_tools_use_the_equals_form_with_an_explicit_list(self):
        for name in PROFILES:
            w, _ = self.wall(name)
            a = self.argv(name)
            self.assertIn("--tools=" + ",".join(w.tools), a, name)
            self.assertNotIn("--tools", a)

    def test_user_setting_source_is_never_used_for_the_room_and_no_bare_read_allow_flag(self):
        for name in PROFILES:
            a = self.argv(name)
            self.assertEqual(a[a.index("--setting-sources") + 1], "project" if name == "room" else "user,project", name)
            self.assertNotIn("--allowedTools", a)
            self.assertNotIn("--allowed-tools", a)
            self.assertNotIn("--dangerously-skip-permissions", a)
            self.assertNotIn("--allow-dangerously-skip-permissions", a)

    def test_prompt_must_not_look_like_it_carries_client_text(self):
        w, _ = self.wall("room")
        for bad in ("", "x" * 600, "line1\nline2", "see /Users/someone/file"):
            with self.assertRaises(claude_adapter.AdapterError, msg=repr(bad)):
                claude_adapter.build_argv(claude="/c", wall=w, settings_file="/s", mcp_file="/m", append_file=None,
                                          model="m", prompt=bad, mode="interactive")

    def test_relative_paths_are_refused(self):
        w, _ = self.wall("room")
        with self.assertRaises(claude_adapter.AdapterError):
            claude_adapter.build_argv(claude="claude", wall=w, settings_file="/s", mcp_file="/m", append_file=None,
                                      model="m", prompt="ok", mode="interactive")


if __name__ == "__main__":
    unittest.main()
