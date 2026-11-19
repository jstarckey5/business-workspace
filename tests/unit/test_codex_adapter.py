"""Spec 02b: the Codex adapter renders the neutral wall as a Codex config (TOML), a launch argv and a clean environment.

Everything Codex-specific is DATA tagged [V-local] (checked locally on codex-cli 0.169.0 through `debug prompt-input` and
`codex sandbox`, no model call) or unverified (it needs a real session: docs/checklists/01b.md). These unit tests need no
Codex binary; tests/integration/test_codex_adapter_live.py runs the generated config against the real binary."""
import os
import tomllib
import unittest
from pathlib import Path

from tests import canary, support
from bwlib import claude_adapter, codex_adapter, policy
from bwlib.codex_adapter import AdapterError

OPEN = ("free", "crm", "drafting", "admin")           # every profile Codex offers but the room (tests/unit/test_codex_room.py)
BASE_ENV = {"PATH": "/usr/bin:/bin", "TERM": "xterm", "LANG": "en_US.UTF-8", "LC_ALL": "C", "USER": "tester"}


def fake(*parts):
    """A secret-looking value built from fragments (the pre-commit scan is strict, even about fakes)."""
    return "".join(parts)


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.launch = self.c.state_dir / "launch" / "ss_00000001"
        self.tmp_dir = self.launch / "tmp"

    def parts(self, name, cwd=None):
        prof = policy.load_profile(self.c.root, name)
        wall = policy.generate(prof, self.c.policy_env())
        start = cwd or {"crm": self.c.business, "drafting": self.c.outreach,
                        "research": self.launch / "empty"}.get(name, self.c.root)
        return prof, wall, start

    def entries(self, name, cwd=None, cfg=None):
        _, wall, start = self.parts(name, cwd)
        return codex_adapter.build_permissions(wall, start, cfg=cfg, tmp_dir=self.tmp_dir)

    def config(self, name, cwd=None, cfg=None):
        _, wall, start = self.parts(name, cwd)
        return codex_adapter.build_config(wall, start, cfg=cfg, tmp_dir=self.tmp_dir)

    def spellings(self, p):
        return {os.path.normpath(str(p)), os.path.realpath(str(p))}

    def mode_of(self, entries, p):
        modes = {entries[s] for s in self.spellings(p) if s in entries}
        return modes.pop() if len(modes) == 1 else (modes or None)


class RefusalTests(Case):
    def test_research_is_refused_with_the_reason_and_the_way_out(self):
        prof = policy.load_profile(self.c.root, "research")
        wall = policy.generate(prof, self.c.policy_env())
        with self.assertRaises(AdapterError) as cm:
            codex_adapter.build_config(wall, self.launch / "empty", tmp_dir=self.tmp_dir)
        msg = str(cm.exception)
        for needle in ("research", "allowlist", "O-3", "Next:", "Claude"):
            self.assertIn(needle, msg)

    def test_the_profile_check_refuses_research_and_unknown_names_and_offers_room(self):
        for bad in ("research", "nonsense", "", None):
            with self.assertRaises(AdapterError):
                codex_adapter.check_profile(bad)
        for ok in OPEN + ("room",):
            codex_adapter.check_profile(ok)
        self.assertEqual(set(codex_adapter.PROFILES), set(policy.PROFILES) - set(codex_adapter.REFUSED_PROFILES))

    def test_the_old_blanket_reasons_are_gone_so_no_constant_can_keep_a_room_out(self):
        self.assertFalse(hasattr(codex_adapter, "OPEN_PIECES_ONLY_REASONS"))
        self.assertFalse(hasattr(codex_adapter, "check_launch_dir"))


class SealedRelationTests(Case):
    def test_the_workspace_root_contains_the_sealed_repo_and_a_room_is_inside_it(self):
        rel = codex_adapter.sealed_relation
        self.assertEqual(rel(self.c.root, self.c.sealed), "contains")
        self.assertEqual(rel(self.c.root / "pieces", self.c.sealed), "contains")
        self.assertEqual(rel(self.c.sealed, self.c.sealed), "inside")
        self.assertEqual(rel(self.c.sealed / "rm_0001", self.c.sealed), "inside")

    def test_open_piece_directories_and_an_empty_directory_are_unrelated(self):
        for cwd in (self.c.business, self.c.outreach, self.launch / "empty"):
            self.assertIsNone(codex_adapter.sealed_relation(cwd, self.c.sealed))

    def test_a_symlink_into_the_sealed_repo_does_not_hide_it(self):
        link = self.tmp / "innocent link"
        os.symlink(self.c.sealed, link)
        self.assertEqual(codex_adapter.sealed_relation(link, self.c.sealed), "inside")
        up = self.tmp / "root link"
        os.symlink(self.c.root, up)
        self.assertEqual(codex_adapter.sealed_relation(up, self.c.sealed), "contains")

    def test_the_root_is_unrelated_when_the_sealed_repo_lives_outside_the_tree(self):
        outside = self.tmp / "sealed outside" / "clients"
        outside.mkdir(parents=True)
        self.assertIsNone(codex_adapter.sealed_relation(self.c.root, outside))

    def test_a_sealed_repo_that_does_not_exist_yet_is_nothing_to_protect(self):
        """The admin clone has no rooms and no pieces (DESIGN 2.4): nothing is under its working directory."""
        self.assertIsNone(codex_adapter.sealed_relation(self.tmp, self.tmp / "no such sealed" / "clients"))
        empty_root = self.tmp / "admin clone"
        empty_root.mkdir()
        self.assertIsNone(codex_adapter.sealed_relation(empty_root, empty_root / "pieces" / "clients"))
        (empty_root / "pieces" / "clients").mkdir(parents=True)
        self.assertEqual(codex_adapter.sealed_relation(empty_root, empty_root / "pieces" / "clients"), "contains")


class PermissionTests(Case):
    def test_the_base_is_minimal_and_the_system_tool_directory_is_allowed_back(self):
        e = self.entries("crm")
        self.assertEqual(e[":minimal"], "read")
        self.assertEqual(e["/opt/homebrew"], "read")

    def test_tool_dirs_come_from_the_recorded_tools_without_duplicates(self):
        cfg = {"python": {"real_path": "/usr/local/Cellar/python@3.13/bin/python3.13"}, "git": {"real_path": "/usr/bin/git"},
               "gh": {"real_path": "/opt/homebrew/bin/gh"}, "jq": {"real_path": "relative/jq"}, "codex": None}
        self.assertEqual(codex_adapter.tool_dirs(cfg), ["/opt/homebrew", "/usr/local"])
        self.assertEqual(codex_adapter.tool_dirs({}), ["/opt/homebrew"])
        self.assertEqual(codex_adapter.tool_dirs(None), ["/opt/homebrew"])

    def test_every_path_is_absolute_or_a_builtin_token_and_clean(self):
        for name in OPEN:
            for p in self.entries(name):
                self.assertTrue(p.startswith("/") or p == ":minimal", (name, p))
                self.assertNotRegex(p, r"[\x00-\x1f\x7f]")

    def test_every_deny_read_path_of_the_wall_is_none(self):
        for name in OPEN:
            _, wall, _ = self.parts(name)
            e = self.entries(name)
            for p in wall.deny_read:
                self.assertEqual(e.get(p), "none", (name, p))

    def test_the_working_directory_is_writable_and_nothing_else_of_the_tree_is(self):
        for name in ("free", "crm", "drafting", "admin"):
            _, _, start = self.parts(name)
            e = self.entries(name)
            self.assertEqual(self.mode_of(e, start), "write", name)
            writes = {p for p, m in e.items() if m == "write"}
            allowed = self.spellings(start) | self.spellings(self.tmp_dir)
            self.assertEqual(writes - allowed, set(), name)

    def test_the_human_act_records_are_read_only_inside_the_writable_tree_and_the_control_plane_is_writable(self):
        e = self.entries("free")                                           # cwd = the root: the whole tree is writable
        for rel in ("machinery", "brain/policy", "AGENTS.md", ".githooks", "registry", "specs"):
            self.assertIsNone(self.mode_of(e, self.c.root / rel), rel)         # item 4 (D-A): not held outside a room
        for rel in ("approvals", "consent", "send-log", "AGENTS.md", "CLAUDE.md", ".git/refs", ".git/objects"):
            self.assertEqual(self.mode_of(e, self.c.business / rel), "read", rel)
        crm = self.entries("crm")                                        # cwd = the CRM piece
        for rel in ("approvals", "client-events", "runs", "consent", "send-log", "AGENTS.md", "CLAUDE.md", ".git/refs", ".git/objects"):
            self.assertEqual(self.mode_of(crm, self.c.business / rel), "read", rel)

    def test_nothing_outside_the_launch_directory_is_granted_read_a_crm_session_sees_no_machinery_or_brain(self):
        """A `read` entry grants read where nothing else does, so the control plane gets none from a piece session."""
        for name in ("crm", "drafting"):
            _, _, start = self.parts(name)
            e = self.entries(name)
            for p, m in e.items():
                if m == "read":
                    self.assertTrue(p == ":minimal" or p == "/opt/homebrew" or any(
                        p == s or p.startswith(s + "/") for s in self.spellings(start)), (name, p))
            for rel in ("machinery", "brain/policy", "AGENTS.md", "registry", "specs", "PLAN.md"):
                self.assertIsNone(self.mode_of(e, self.c.root / rel), (name, rel))

    def test_admin_may_write_the_control_plane_because_the_profile_says_so(self):
        e = self.entries("admin")
        self.assertEqual(self.mode_of(e, self.c.root), "write")
        self.assertIsNone(self.mode_of(e, self.c.root / "machinery"))

    def test_sealed_repo_is_none_and_the_crm_and_outreach_are_ordinary_folders_for_every_profile(self):
        free = self.entries("free")
        self.assertEqual(self.mode_of(free, self.c.sealed), "none")
        self.assertNotEqual(self.mode_of(free, self.c.business), "none")                 # D-D: not protected
        self.assertNotEqual(self.mode_of(free, self.c.outreach / "drafts"), "none")
        crm = self.entries("crm")
        self.assertEqual(self.mode_of(crm, self.c.sealed), "none")
        self.assertNotEqual(self.mode_of(crm, self.c.outreach / "drafts"), "none")
        self.assertNotEqual(self.mode_of(crm, self.c.business), "none")
        drafting = self.entries("drafting")
        self.assertEqual(self.mode_of(drafting, self.c.sealed), "none")
        self.assertNotEqual(self.mode_of(drafting, self.c.business), "none")
        self.assertNotEqual(self.mode_of(drafting, self.c.outreach / "drafts"), "none")

    def test_state_and_config_directories_are_none_in_every_profile_and_the_credential_folders_are_not_denied_outside_a_room(self):
        for name in OPEN:
            e = self.entries(name)
            for p in (self.c.home / ".codex", self.c.home / ".claude", self.c.config_dir, self.c.state_dir):
                self.assertEqual(self.mode_of(e, p), "none", (name, p))
            for p in (self.c.home / ".ssh", self.c.home / ".config" / "gh", self.c.home / "Library" / "Keychains"):
                self.assertNotEqual(self.mode_of(e, p), "none", (name, p))             # item 3 (D-B): a room keeps them

    def test_tmp_is_denied_everywhere_and_a_per_launch_tmp_is_writable(self):
        for name in OPEN:
            e = self.entries(name)
            for t in ("/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp"):
                self.assertEqual(e.get(t), "none", (name, t))
            self.assertEqual(self.mode_of(e, self.tmp_dir), "write", name)

    def test_the_launch_directory_inside_a_denied_path_is_refused_not_silently_widened(self):
        with self.assertRaises(AdapterError):
            self.entries("crm", cwd=self.c.sealed)

    def test_a_path_with_a_control_character_is_refused(self):
        _, wall, start = self.parts("crm")
        with self.assertRaises(AdapterError):
            codex_adapter.build_permissions(wall, Path(str(start) + "\nx"), tmp_dir=self.tmp_dir)

    def test_a_missing_per_launch_tmp_is_refused(self):
        _, wall, start = self.parts("crm")
        with self.assertRaises(AdapterError):
            codex_adapter.build_permissions(wall, start, tmp_dir=None)

    def test_the_table_is_deterministic(self):
        self.assertEqual(list(self.entries("crm").items()), list(self.entries("crm").items()))

    def test_paths_keep_their_spaces(self):
        self.assertTrue(any(" " in p for p in self.entries("free")))


class ConfigTests(Case):
    def test_the_config_round_trips_through_a_toml_parser_for_every_open_profile(self):
        for name in OPEN:
            cfg = self.config(name)
            text = codex_adapter.render_config(cfg)
            self.assertEqual(tomllib.loads(text), cfg, name)

    def test_the_fixed_keys(self):
        for name in OPEN:
            cfg = self.config(name)
            self.assertEqual(cfg["approval_policy"], "never", name)
            self.assertEqual(cfg["sandbox_mode"], "workspace-write", name)
            self.assertEqual(cfg["default_permissions"], codex_adapter.PROFILE_NAME, name)
            self.assertEqual(cfg["cli_auth_credentials_store"], "file", name)
            self.assertEqual(list(cfg["permissions"]), [codex_adapter.PROFILE_NAME])

    def test_subagent_tools_bundled_skills_and_the_five_features_are_off(self):
        for name in OPEN:
            cfg = self.config(name)
            self.assertIs(cfg["agents"]["enabled"], False, name)
            self.assertIs(cfg["skills"]["bundled"]["enabled"], False, name)
            for f in ("apps", "plugins", "browser_use", "computer_use", "remote_plugin", "multi_agent", "multi_agent_v2",
                      "memories"):
                self.assertIs(cfg["features"][f], False, (name, f))

    def test_web_search_is_off_exactly_where_the_profile_has_no_web(self):
        """CR-1: web is on in every profile but `admin`, so Codex stops disabling it for crm and drafting."""
        self.assertEqual(self.config("admin")["web_search"], "disabled")
        for name in ("crm", "drafting", "free"):
            self.assertNotIn("web_search", self.config(name), name)

    def test_no_project_trust_entry_a_planted_dot_codex_stays_inert(self):
        """ADR 0007 suggests pinning trust for the exact room; this build does NOT: a project `.codex/config.toml` loads only
        if that exact path is trusted (cx09), so leaving trust unset keeps a planted one inert even if pre-launch missed it."""
        for name in OPEN:
            self.assertNotIn("projects", self.config(name), name)

    def test_the_rendered_text_has_the_permission_table_and_no_history_hook_or_server_key(self):
        cfg = self.config("crm")
        text = codex_adapter.render_config(cfg)
        self.assertIn("[permissions.bw.filesystem]", text)
        for bad in ("hooks", "history", "mcp_servers", "notify", "projects", "model_provider", "profiles"):
            self.assertNotIn(bad, cfg)
            self.assertNotIn(bad, cfg["features"])

    def test_the_config_never_contains_a_credential_key_or_a_real_home(self):
        cfg = self.config("free")
        keys = []

        def walk(node, path=()):
            for k, v in node.items():
                if k in ("filesystem",):
                    continue                                         # the table's keys are paths, checked below
                keys.append(".".join(path + (k,)))
                if isinstance(v, dict):
                    walk(v, path + (k,))
        walk(cfg)
        for k in keys:
            if k != "cli_auth_credentials_store":
                self.assertNotRegex(k, r"(?i)auth|token|password|secret|api_key|credential")
        self.assertEqual(cfg["cli_auth_credentials_store"], "file")
        for path in cfg["permissions"]["bw"]["filesystem"]:
            self.assertFalse(path.startswith("/real"), path)


class ArgvTests(Case):
    def argv(self, name="crm", prompt="CRM session."):
        _, wall, _ = self.parts(name)
        return codex_adapter.build_argv("/opt/c odex/codex", wall, prompt)

    def pairs(self, argv, flag):
        return [argv[i + 1] for i, a in enumerate(argv) if a == flag and i + 1 < len(argv)]

    def test_the_form_is_explicit_and_per_launch(self):
        a = self.argv()
        self.assertEqual(a[0], "/opt/c odex/codex")
        self.assertEqual(a[-1], "CRM session.")
        for flag in ("--no-daemon", "--strict-config"):
            self.assertIn(flag, a)
        self.assertEqual(self.pairs(a, "-a"), ["never"])
        self.assertEqual(sorted(self.pairs(a, "--disable")), sorted(["apps", "plugins", "browser_use", "computer_use", "remote_plugin"]))
        overrides = self.pairs(a, "-c")
        for kv in ('default_permissions="bw"', "agents.enabled=false", "skills.bundled.enabled=false",
                   "features.multi_agent=false", "features.multi_agent_v2=false"):
            self.assertIn(kv, overrides)
        self.assertNotIn('web_search="disabled"', overrides)          # CR-1: the crm profile has web

    def test_web_search_flag_only_where_the_profile_has_no_web(self):
        from bwlib import codex_adapter, policy
        self.assertNotIn('web_search="disabled"', self.pairs(self.argv("crm"), "-c"))
        self.assertNotIn('web_search="disabled"', self.pairs(self.argv("free"), "-c"))
        admin = policy.generate(policy.load_profile(self.c.root, "admin"), self.c.policy_env())
        self.assertIn("web_search", " ".join(codex_adapter.config_flags(admin)))

    def test_nothing_that_widens_the_session_is_ever_passed(self):
        for name in OPEN:
            a = self.argv(name)
            for bad in ("-C", "--cd", "--add-dir", "-s", "--sandbox", "--search", "--oss", "--remote", "-p", "--profile",
                        "--dangerously-bypass-approvals-and-sandbox", "--dangerously-bypass-hook-trust", "--approve-for-me",
                        "exec", "e", "resume", "fork", "login", "mcp", "plugin", "-i", "--image"):
                self.assertNotIn(bad, a, (name, bad))

    def test_argv_holds_no_path_apart_from_the_binary_so_no_wall_detail_rides_on_it(self):
        for name in OPEN:
            for tok in self.argv(name)[1:]:
                self.assertNotIn("/", tok, (name, tok))
                self.assertNotIn(str(self.c.root), tok)

    def test_the_prompt_is_checked_like_claudes_one_short_line_no_path(self):
        for bad in ("", "  ", "two\nlines", "see /etc/passwd", "ask @someone", "-x injected flag", "x" * 301, None):
            with self.assertRaises(AdapterError, msg=repr(bad)):
                self.argv(prompt=bad)

    def test_the_binary_must_be_absolute(self):
        _, wall, _ = self.parts("crm")
        with self.assertRaises(AdapterError):
            codex_adapter.build_argv("codex", wall, "CRM session.")

    def test_headless_is_not_built_because_scripted_use_is_unanswered(self):
        _, wall, _ = self.parts("crm")
        with self.assertRaises(AdapterError) as cm:
            codex_adapter.build_argv("/opt/codex", wall, "CRM session.", mode="headless")
        self.assertIn("O-3", str(cm.exception))

    def test_the_flag_list_shared_with_the_local_checks_is_the_same_flags_in_the_argv(self):
        _, wall, _ = self.parts("crm")
        flags = codex_adapter.config_flags(wall)
        a = codex_adapter.build_argv("/opt/codex", wall, "CRM session.")
        self.assertEqual(a[1:-1][-len(flags):], flags)
        self.assertNotIn("--no-daemon", flags)                           # `debug` and `features` refuse the session-only flags

    def test_playbook_first_prompt_is_the_dollar_form_and_the_name_is_checked(self):
        self.assertEqual(codex_adapter.playbook_prompt("frame"), "$frame")
        for bad in ("", "Frame", "a b", "../x", "$frame", "x" * 50, None):
            with self.assertRaises(AdapterError, msg=repr(bad)):
                codex_adapter.playbook_prompt(bad)


class EnvTests(Case):
    def build(self, environ):
        return codex_adapter.build_env(environ, home=self.launch / "home", codex_home=self.launch / "codex-home", tmp=self.tmp_dir)

    def test_home_codex_home_and_tmpdir_point_at_the_per_launch_directories(self):
        env = self.build(BASE_ENV)
        self.assertEqual(env["HOME"], str(self.launch / "home"))
        self.assertEqual(env["CODEX_HOME"], str(self.launch / "codex-home"))
        self.assertEqual(env["TMPDIR"], str(self.tmp_dir))
        self.assertEqual(env["PATH"], "/usr/bin:/bin")

    def test_a_hostile_environment_cannot_bring_the_real_home_a_codex_home_or_a_credential(self):
        hostile = dict(BASE_ENV, HOME="/real/home", CODEX_HOME="/real/home/.codex", XDG_CONFIG_HOME="/real/home/.config",
                       TMPDIR="/real/tmp", OPENAI_API_KEY=fake("sk", "-proj-", "A" * 24), GH_TOKEN=fake("gh", "p_", "B" * 36),
                       AWS_ACCESS_KEY_ID=fake("AK", "IA", "C" * 16), CODEX_SANDBOX="seatbelt", SSH_AUTH_SOCK="/real/sock",
                       ANTHROPIC_API_KEY=fake("sk", "-ant-", "D" * 24), CODEX_MANAGED_BY_NPM="1")
        env = self.build(hostile)
        self.assertEqual(env["HOME"], str(self.launch / "home"))
        self.assertEqual(env["CODEX_HOME"], str(self.launch / "codex-home"))
        blob = " ".join("%s=%s" % kv for kv in env.items())
        for needle in ("/real", "OPENAI", "GH_TOKEN", "AWS_", "SSH_AUTH", "ANTHROPIC", "XDG_", "CODEX_SANDBOX", "CODEX_MANAGED"):
            self.assertNotIn(needle, blob)

    def test_only_the_allowlisted_keys_survive(self):
        env = self.build(dict(BASE_ENV, SOMETHING_ELSE="x", LC_CTYPE="UTF-8"))
        self.assertEqual(set(env), {"HOME", "CODEX_HOME", "TMPDIR", "PATH", "TERM", "LANG", "LC_ALL", "LC_CTYPE", "USER"})

    def test_the_auth_entry_is_a_placeholder_holding_no_credential(self):
        text = codex_adapter.auth_placeholder()
        self.assertEqual(text, "{}\n")


class ToolListTests(unittest.TestCase):
    def test_the_expected_tools_pass(self):
        self.assertEqual(codex_adapter.tool_list_problems(sorted(codex_adapter.EXPECTED_TOOLS)), [])
        self.assertEqual(codex_adapter.tool_list_problems(["exec", "wait"]), [])

    def test_each_spawn_and_messaging_tool_is_a_problem_named(self):
        for t in ("spawn_agent", "list_agents", "send_message", "followup_task", "wait_agent", "interrupt_agent"):
            got = codex_adapter.tool_list_problems(["exec", t])
            self.assertEqual(len(got), 1, t)
            self.assertIn(t, got[0])
            self.assertIn("subagent", got[0])                           # named as a spawn tool, not merely as unexpected

    def test_connector_app_plugin_browser_and_computer_tools_are_problems(self):
        for t in ("mcp__server__tool", "app_calendar", "plugin_x", "browser_open", "computer_use", "web_search"):
            self.assertTrue(codex_adapter.tool_list_problems(["exec", t]), t)

    def test_an_unknown_tool_fails_closed(self):
        self.assertTrue(codex_adapter.tool_list_problems(["exec", "brand_new_tool"]))

    def test_an_empty_list_is_not_a_pass(self):
        self.assertTrue(codex_adapter.tool_list_problems([]))


class GapAndFactTests(Case):
    def test_declared_gaps_name_what_codex_cannot_do(self):
        room = policy.generate(policy.load_profile(self.c.root, "room"), self.c.policy_env(room="rm_0001"))
        self.assertIn("allowlist", " ".join(codex_adapter.declared_gaps(room)))   # CR-23: only the room keeps a command allowlist (a gap for Codex)
        for name in ("crm", "drafting"):
            _, wall, _ = self.parts(name)
            self.assertNotIn("allowlist", " ".join(codex_adapter.declared_gaps(wall)), name)
        _, wall, _ = self.parts("free")
        gaps = " ".join(codex_adapter.declared_gaps(wall))
        for needle in ("fence", "glob", "history", "prompt-time hook", "ctx"):
            self.assertIn(needle, gaps)
        self.assertNotIn("allowlist", gaps)

    def test_every_known_gap_is_named_and_says_who_accepted_it_and_the_fence_is_d2(self):
        ids = [g[0] for g in codex_adapter.KNOWN_GAPS]
        self.assertEqual(len(ids), len(set(ids)))
        for gid, who, text in codex_adapter.KNOWN_GAPS:
            self.assertRegex(gid, r"^[a-z][a-z0-9-]+$")
            self.assertTrue(who and len(text) > 40, gid)
        self.assertEqual(codex_adapter.GAPS_BY_ID["read-fence"][1], "D2")
        self.assertIn("MCP", codex_adapter.GAPS_BY_ID["read-fence"][2])           # what the binary's strings DO show, and its limit

    def test_the_listed_differences_name_the_asymmetry_and_the_subagent_tools(self):
        text = " ".join(codex_adapter.DIFFERENCES)
        for needle in ("stronger", "D4", "subagent", "allowlist", "hosted search", "once at launch", "research"):
            self.assertIn(needle, text)

    def test_every_fact_carries_a_tag_and_the_unverified_ones_say_what_verifies_them(self):
        tags = {"V-local", "R", "unverified"}
        self.assertTrue(codex_adapter.FACTS)
        for tag, text in codex_adapter.FACTS:
            self.assertIn(tag, tags)
            self.assertGreater(len(text), 20)
            if tag == "unverified":
                self.assertRegex(text, r"checklist|real session|owner")

    def test_the_verified_build_is_the_one_the_spikes_ran_on(self):
        self.assertEqual(codex_adapter.VERIFIED_BUILD, "codex-cli 0.169.0")
        self.assertTrue((support.ROOT / "spikes" / "codex" / "results" / "cx01-binary-facts.json").read_text().count("0.169.0"))

    def test_the_adapter_error_is_the_same_class_the_launcher_already_catches(self):
        self.assertIs(AdapterError, claude_adapter.AdapterError)


if __name__ == "__main__":
    unittest.main()
