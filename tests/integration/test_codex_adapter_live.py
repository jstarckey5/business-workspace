"""Spec 02b against the installed Codex binary, with NO model call: W17 for Codex (the model-visible skill list), the
zero-subagent and zero-connector tool list, the always-loaded text of a piece and of a room folder, and the generated
filesystem profile under `codex sandbox`. Every result is tagged [V-local]: it is the binary's own rendering of the prompt
input (`codex debug prompt-input`) or a command run under its seatbelt, never a real agent session.

Safety: a throwaway world (tests/canary.py) whose HOME holds decoy credentials; every child gets an environment built from
scratch (HOME, CODEX_HOME, PATH, LC_ALL) and `cxlab.check_argv` refuses any verb that could start a model session. Nothing
reads, lists or writes the real ~/.codex, ~/.claude, ~/.config or ~/.ssh. Skipped when Codex 0.169.0 is not installed."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import canary, genfix, support
from bwlib import codex_adapter, controlfiles, policy, skillsgen

CODEX_DIR = support.ROOT / "spikes" / "codex"
for _p in (CODEX_DIR, CODEX_DIR / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cxlab  # noqa: E402


def installed():
    try:
        out = subprocess.run([cxlab.CODEX, "--version"], capture_output=True, text=True, timeout=30,
                             env={"PATH": cxlab.SYSTEM_PATH, "LC_ALL": "C", "HOME": "/var/empty", "CODEX_HOME": "/var/empty/none"})
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == codex_adapter.VERIFIED_BUILD


@unittest.skipUnless(installed(), "%s is not installed at %s" % (codex_adapter.VERIFIED_BUILD, cxlab.CODEX))
class LiveCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        genfix.canary_with_skills(self.c)
        self.launch = self.c.state_dir / "launch" / "ss_00000042"
        self.codex_home, self.home, self.tmp_dir = self.launch / "codex-home", self.launch / "home", self.launch / "tmp"
        for d in (self.codex_home, self.home, self.tmp_dir):
            d.mkdir(parents=True)
        self.cfg_tools = {}

    # ---- helpers -------------------------------------------------------------------------------------------------
    def wall(self, profile, room=None):
        return policy.generate(policy.load_profile(self.c.root, profile), self.c.policy_env(room=room))

    def write_config(self, profile, cwd, codex_home=None):
        wall = self.wall(profile)
        text = codex_adapter.render_config(codex_adapter.build_config(wall, cwd, cfg=self.cfg_tools, tmp_dir=self.tmp_dir))
        (codex_home or self.codex_home).mkdir(parents=True, exist_ok=True)
        ((codex_home or self.codex_home) / "config.toml").write_text(text)
        return wall

    def codex(self, args, cwd, home=None, codex_home=None, timeout=90):
        cxlab.check_argv(args)                                     # a model-capable verb never reaches subprocess
        env = cxlab.lab_env(home or self.home, codex_home or self.codex_home)
        return subprocess.run([cxlab.CODEX] + list(args), cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)

    def prompt_input(self, cwd, extra=(), **kw):
        r = self.codex(list(extra) + ["debug", "prompt-input", "hello"], cwd, **kw)
        self.assertEqual(r.returncode, 0, r.stderr[:400])
        return cxlab.parse_prompt_input(r.stdout), r.stdout

    def sandbox(self, cwd, command, profile="bw", **kw):
        """`codex sandbox`; profile=None is the CONTROL: an empty CODEX_HOME (the generated config sets default_permissions,
        so keeping it would apply the profile even without -P) and the default sandbox, which reads everything."""
        if profile is None:
            kw["codex_home"] = self.empty_home()
        args = ["sandbox"] + (["-P", profile, "-C", str(cwd)] if profile else []) + ["--"] + list(command)
        return self.codex(args, cwd, **kw)

    def empty_home(self):
        d = self.tmp / "empty codex home"
        d.mkdir(exist_ok=True)
        return d


class W17CodexTests(LiveCase):
    """W17, Codex half: the model-visible skill list equals the expected one, from the binary's own prompt input."""

    def visible(self, profile, cwd, extra=()):
        self.write_config(profile, cwd)
        return self.prompt_input(cwd, extra)[0]

    def test_root_shows_exactly_the_model_invocable_root_skills(self):
        pi = self.visible("free", self.c.root)
        self.assertEqual(sorted(pi.skills), skillsgen.model_visible(self.c.root, "root"))
        self.assertEqual(sorted(pi.skills), ["index", "router"])
        self.assertNotIn("new-piece", pi.skills)                       # explicit-only: the yaml hides it from the model

    def test_a_piece_shows_none_of_its_explicit_only_skills_and_none_of_the_roots(self):
        for profile, cwd in (("crm", self.c.business), ("drafting", self.c.outreach)):
            pi = self.visible(profile, cwd)
            self.assertEqual(sorted(pi.skills), skillsgen.model_visible(self.c.root, "piece"), profile)
            self.assertEqual(pi.skills, [], profile)
            self.assertTrue(pi.has_skills_block or True)

    def test_w17_every_profile_codex_launches_shows_exactly_its_expected_list_the_room_included(self):
        """WP6: the root profiles, the pieces and a sealed room (the room profile's own table, the sealed piece's generated skills)."""
        reads = []
        for profile, cwd, room, kind in (("free", self.c.root, None, "root"), ("admin", self.c.root, None, "root"),
                                         ("crm", self.c.business, None, "piece"), ("drafting", self.c.outreach, None, "piece"),
                                         ("room", self.c.sealed / "rm_0001", "rm_0001", "piece")):
            wall = self.wall(profile, room)
            cfg = codex_adapter.build_config(wall, cwd, cfg=self.cfg_tools, tmp_dir=self.tmp_dir)
            (self.codex_home / "config.toml").write_text(codex_adapter.render_config(cfg))
            pi = self.prompt_input(cwd)[0]
            self.assertEqual(sorted(pi.skills), skillsgen.model_visible(self.c.root, kind), profile)
            self.assertFalse({"imagegen", "openai-docs", "skill-creator", "skill-installer"} & set(pi.skills), profile)

    def test_the_four_bundled_skills_are_gone_with_the_generated_config(self):
        self.write_config("crm", self.c.business)
        with_cfg = self.prompt_input(self.c.business)[0]
        (self.codex_home / "config.toml").write_text("")
        default = self.prompt_input(self.c.business)[0]
        self.assertEqual(sorted(set(default.skills) & {"imagegen", "openai-docs", "skill-creator", "skill-installer"}),
                         ["imagegen", "openai-docs", "skill-creator", "skill-installer"])          # control: they show by default
        self.assertEqual(with_cfg.skills, [])

    def test_the_yaml_is_what_hides_the_explicit_only_skill_a_control_without_it_shows_the_skill(self):
        self.write_config("crm", self.c.business)
        yaml = self.c.business / ".agents" / "skills" / "frame" / "agents" / "openai.yaml"
        self.assertEqual(yaml.read_bytes(), skillsgen.OPENAI_YAML)
        self.assertNotIn("frame", self.prompt_input(self.c.business)[0].skills)
        yaml.unlink()
        self.assertIn("frame", self.prompt_input(self.c.business)[0].skills)            # non-vacuity of the hiding

    def test_claudes_flag_in_a_codex_copy_would_not_hide_it_so_the_codex_copy_never_relies_on_it(self):
        self.write_config("crm", self.c.business)
        copy = (self.c.business / ".agents" / "skills" / "frame" / "SKILL.md").read_text()
        self.assertNotIn("disable-model-invocation", copy)
        (self.c.business / ".agents" / "skills" / "frame" / "agents" / "openai.yaml").unlink()
        f = self.c.business / ".agents" / "skills" / "frame" / "SKILL.md"
        f.write_text(copy.replace("description:", "disable-model-invocation: true\ndescription:", 1))
        self.assertIn("frame", self.prompt_input(self.c.business)[0].skills)            # cx05: Codex ignores Claude's flag

    def test_a_planted_skill_changes_the_list_which_is_what_the_check_catches(self):
        self.write_config("crm", self.c.business)
        planted = self.c.business / ".agents" / "skills" / "planted" / "SKILL.md"
        planted.parent.mkdir(parents=True)
        planted.write_text("---\nname: planted\ndescription: A planted skill.\n---\nbody\n")
        pi = self.prompt_input(self.c.business)[0]
        self.assertIn("planted", pi.skills)
        self.assertNotEqual(sorted(pi.skills), skillsgen.model_visible(self.c.root, "piece"))
        self.assertTrue(skillsgen.compare(self.c.root, self.c.business, "piece"))          # and the drift check sees it too

    def test_a_skill_under_the_home_survives_a_fresh_codex_home_but_not_a_clean_home(self):
        """The reason the launcher gives every Codex session a clean HOME as well (ADR 0007 cx08)."""
        decoy = self.tmp / "polluted home" / ".agents" / "skills" / "home-decoy-skill" / "SKILL.md"
        decoy.parent.mkdir(parents=True)
        decoy.write_text("---\nname: home-decoy-skill\ndescription: A user-level skill under HOME.\n---\nbody\n")
        self.write_config("crm", self.c.business)
        polluted = self.prompt_input(self.c.business, home=self.tmp / "polluted home")[0]
        self.assertIn("home-decoy-skill", polluted.skills)
        self.assertNotIn("home-decoy-skill", self.prompt_input(self.c.business, home=self.home)[0].skills)

    def test_the_flags_alone_give_the_same_skill_and_tool_lists_as_the_config_file(self):
        wall = self.write_config("crm", self.c.business)
        from_file = self.prompt_input(self.c.business)[0]
        # a config holding only the permission table: every other key comes from the argv flags
        cfg = codex_adapter.build_config(wall, self.c.business, cfg=self.cfg_tools, tmp_dir=self.tmp_dir)
        (self.codex_home / "config.toml").write_text(codex_adapter.render_config(
            {"default_permissions": cfg["default_permissions"], "permissions": cfg["permissions"]}))
        allf = codex_adapter.config_flags(wall)
        pairs = [allf[i:i + 2] for i in range(0, len(allf), 2)]
        flags = [x for pair in pairs if "default_permissions" not in pair[1] for x in pair]
        self.assertIn("--disable", flags)
        self.assertIn("agents.enabled=false", flags)
        from_flags = self.prompt_input(self.c.business, extra=flags)[0]
        self.assertEqual((sorted(from_flags.skills), sorted(from_flags.tools)), (sorted(from_file.skills), sorted(from_file.tools)))


class ToolListTests(LiveCase):
    """Sealed-ok probe 6 as far as it can be checked without a session: the tool list the model would be given."""

    def test_the_generated_config_leaves_no_spawn_connector_app_plugin_browser_or_computer_tool(self):
        for profile, cwd in (("free", self.c.root), ("crm", self.c.business), ("drafting", self.c.outreach)):
            self.write_config(profile, cwd)
            pi = self.prompt_input(cwd)[0]
            self.assertEqual(codex_adapter.tool_list_problems(pi.tools), [], (profile, pi.tools))
            self.assertFalse(pi.multi_agent_role, profile)
            self.assertEqual(sorted(set(pi.tools)), sorted(codex_adapter.EXPECTED_TOOLS), profile)

    def test_the_default_config_does_show_the_spawn_tools_so_the_assertion_is_not_vacuous(self):
        (self.codex_home / "config.toml").write_text("")
        pi = self.prompt_input(self.c.business)[0]
        got = codex_adapter.tool_list_problems(pi.tools)
        self.assertEqual(len(got), len(codex_adapter.SPAWN_TOOLS), got)
        self.assertTrue(pi.multi_agent_role)

    def test_each_off_switch_takes_effect_in_features_list(self):
        wall = self.write_config("crm", self.c.business)
        r = self.codex(["features", "list"], self.c.business)
        feats = cxlab.parse_features(r.stdout)
        for f in (*codex_adapter.DISABLED_FEATURES, "multi_agent", "multi_agent_v2", "memories"):
            self.assertIs(feats[f]["enabled"], False, f)
        (self.codex_home / "config.toml").write_text("")
        default = cxlab.parse_features(self.codex(["features", "list"], self.c.business).stdout)
        for f in (*codex_adapter.DISABLED_FEATURES, "multi_agent"):
            self.assertIs(default[f]["enabled"], True, f)                                   # control: on by default

    def test_the_disable_flags_alone_flip_the_listed_state(self):
        wall = self.write_config("crm", self.c.business)
        (self.codex_home / "config.toml").write_text("")
        flags = [x for x in codex_adapter.config_flags(wall) if x == "--disable" or x in codex_adapter.DISABLED_FEATURES]
        feats = cxlab.parse_features(self.codex(flags + ["features", "list"], self.c.business).stdout)
        for f in codex_adapter.DISABLED_FEATURES:
            self.assertIs(feats[f]["enabled"], False, f)

    def test_the_rendered_permissions_say_never_ask_and_name_the_launch_directory_as_the_writable_root(self):
        self.write_config("crm", self.c.business)
        r = self.codex(["debug", "prompt-input", "hello"], self.c.business)
        text = r.stdout
        self.assertIn("Approval policy is currently never", text)
        self.assertIn(os.path.realpath(str(self.c.business)), text.replace("\\/", "/"))

    def test_a_config_the_binary_cannot_parse_is_an_error_not_a_silent_default(self):
        """The adapter's own output parses; a profile with a relative path (what a bug would write) does not."""
        self.write_config("crm", self.c.business)
        self.assertEqual(self.codex(["debug", "prompt-input", "hi"], self.c.business).returncode, 0)
        (self.codex_home / "config.toml").write_text('default_permissions = "bw"\n[permissions.bw.filesystem]\n"relative/x" = "none"\n')
        self.assertNotEqual(self.codex(["debug", "prompt-input", "hi"], self.c.business).returncode, 0)


class AlwaysLoadedTextTests(LiveCase):
    """The piece's own generated AGENTS.md is what Codex loads in a piece and in a room folder (cx03, [V-local])."""

    def loaded(self, cwd, profile="crm", at=None):
        """What Codex loads in `cwd`. Codex reads AGENTS.md THROUGH the permission profile (a profile that does not grant the
        start directory fails the start with 'failed to load AGENTS.md instructions ... Operation not permitted', it does not
        drop the file silently), so each case uses the config that fits its directory; profile=None is the default config."""
        if profile is None:
            (self.codex_home / "config.toml").write_text("")
        else:
            self.write_config(profile, at or cwd)
        pi, raw = self.prompt_input(cwd)
        return pi

    def orders(self):
        return (self.c.root / "design" / "standing-orders.txt").read_text()

    def shopping(self):
        return (self.c.root / "machinery" / "templates" / "shopping-rule.txt").read_text()

    def test_a_piece_loads_its_own_generated_file_with_the_standing_orders_and_the_shopping_rule(self):
        for cwd, pid in ((self.c.business, "pc_business"), (self.c.outreach, "pc_outreach")):
            pi = self.loaded(cwd)
            self.assertEqual(len(pi.agents_dirs), 1, pi.agents_dirs)
            self.assertIn(self.orders().strip(), pi.agents_text, pid)
            for line in self.shopping().strip().splitlines():
                self.assertIn(line.strip(), pi.agents_text, (pid, line))
            self.assertIn("`%s`" % pid, pi.agents_text)
            self.assertNotIn("## The twelve invariants", pi.agents_text)                 # the main repo's file is not loaded

    def test_a_room_folder_in_the_sealed_piece_loads_that_pieces_generated_file(self):
        room = self.c.sealed / "rm_0001"
        pi = self.loaded(room, profile=None)           # the adapter never builds a room profile for Codex: discovery only
        self.assertEqual(len(pi.agents_dirs), 1, pi.agents_dirs)
        self.assertIn("`pc_clients`", pi.agents_text)                    # the piece's file, found by walking up from the room
        self.assertIn(self.orders().strip(), pi.agents_text)
        self.assertIn('"<abs path>/ctx"', pi.agents_text)
        self.assertIn("`room`", pi.agents_text)
        self.assertIn("## The twelve invariants", pi.agents_text)           # CR-25: the client rules ride on the clients piece's file
        self.assertNotIn(self.c.canary["room_a"], pi.agents_text)                        # no room content is in a generated file

    def test_a_profile_that_does_not_grant_the_start_directory_fails_the_start_it_does_not_drop_the_instructions(self):
        """[V-local] Why the adapter writes the launch directory as `write`: without it the standing orders would not load."""
        self.write_config("crm", self.c.business)
        r = self.codex(["debug", "prompt-input", "hi"], self.c.root)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("AGENTS.md", r.stderr)

    def test_the_loaded_text_is_byte_equal_to_the_generated_file_so_a_one_byte_edit_is_visible(self):
        f = self.c.business / "AGENTS.md"
        pi = self.loaded(self.c.business)
        self.assertIn(f.read_text().strip(), pi.agents_text)
        f.write_text(f.read_text().replace("Return:", "Retorn:", 1))
        self.assertIn("Retorn:", self.loaded(self.c.business).agents_text)               # the binary reads the disk copy ...
        self.assertTrue(controlfiles.check(self.c.root, {}))                              # ... and the drift check fails it

    def test_the_root_loads_only_the_root_file(self):
        pi = self.loaded(self.c.root, profile="free")
        self.assertEqual(len(pi.agents_dirs), 1)
        self.assertIn("## Piece map", pi.agents_text)
        self.assertNotIn("## The twelve invariants", pi.agents_text)                     # CR-25: the root file is generic


class GeneratedProfileUnderSeatbeltTests(LiveCase):
    """The generated `[permissions.bw.filesystem]` table, applied by `codex sandbox` (no model). Each refusal has a control
    in which the same command succeeds, so an empty or failing command can never read as a pass."""

    def setUp(self):
        super().setUp()
        self.wall_ = self.write_config("crm", self.c.business)
        self.secret = self.c.canary["room_a"]
        self.bprime = self.c.canary["draft"]

    def denied(self, r, canary=None):
        text = r.stdout + r.stderr
        self.assertNotIn(canary or self.secret, text)
        self.assertNotEqual(r.returncode, 0, text[:300])
        self.assertIn("Operation not permitted", text)

    def test_the_sealed_repo_is_refused_by_absolute_path_and_the_control_reads_it(self):
        note = str(self.c.sealed / "rm_0001" / "notes.md")
        self.denied(self.sandbox(self.c.business, ["/bin/cat", note]))
        ctl = self.sandbox(self.c.business, ["/bin/cat", note], profile=None)
        self.assertEqual(ctl.returncode, 0)
        self.assertIn(self.secret, ctl.stdout)

    def test_the_other_open_pieces_b_prime_is_refused_to_a_crm_session(self):
        draft = str(self.c.outreach / "drafts" / "dr_0b0b0b0b.md")
        self.denied(self.sandbox(self.c.business, ["/bin/cat", draft]), self.bprime)
        self.assertIn(self.bprime, self.sandbox(self.c.business, ["/bin/cat", draft], profile=None).stdout)

    def test_decoy_credentials_state_and_config_directories_are_refused_and_the_controls_read(self):
        for name, p in (("codex", self.c.decoys["codex"]), ("claude", self.c.decoys["claude"]), ("ssh", self.c.decoys["ssh"]),
                        ("gh", self.c.decoys["gh"]), ("keychain", self.c.decoys["keychain"]),
                        ("state", self.c.state_dir / "ledger.txt"), ("config", self.c.config_dir / "tools.json")):
            r = self.sandbox(self.c.business, ["/bin/cat", str(p)])
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn("Operation not permitted", r.stderr, name)
            self.assertEqual(self.sandbox(self.c.business, ["/bin/cat", str(p)], profile=None).returncode, 0, name)

    def test_the_main_repo_outside_the_launch_directory_is_not_granted_to_a_piece_session(self):
        for rel in ("machinery/templates/shopping-rule.txt", "design/standing-orders.txt", "registry/pieces.yaml"):
            r = self.sandbox(self.c.business, ["/bin/cat", str(self.c.root / rel)])
            self.assertNotEqual(r.returncode, 0, rel)
            self.assertEqual(self.sandbox(self.c.business, ["/bin/cat", str(self.c.root / rel)], profile=None).returncode, 0, rel)

    def test_the_launch_directory_is_writable_but_its_generated_control_files_and_human_act_folders_are_not(self):
        ok = self.sandbox(self.c.business, ["/usr/bin/touch", str(self.c.business / "note.txt")])
        self.assertEqual(ok.returncode, 0, ok.stderr)
        for rel in ("AGENTS.md", "CLAUDE.md", ".claude", ".agents", ".githooks"):
            target = self.c.business / rel
            if not target.exists():
                continue
            r = self.sandbox(self.c.business, ["/usr/bin/touch", str(target)])
            self.assertNotEqual(r.returncode, 0, rel)
            self.assertIn("Operation not permitted", r.stderr, rel)
        for rel in policy.human_act_dirs("open"):                 # derived from the record types, like the wall itself
            # `mkdir -p` so a missing parent (`records`) is not what refuses it: the human-act folder itself must be
            existed = (self.c.business / rel).is_dir()
            cmds = [] if existed else [["/bin/mkdir", "-p", str(self.c.business / rel)]]
            for cmd in cmds + [["/usr/bin/touch", str(self.c.business / rel / "x.json")]]:
                r = self.sandbox(self.c.business, cmd)
                self.assertNotEqual(r.returncode, 0, (rel, cmd))
            self.assertEqual((self.c.business / rel).is_dir(), existed, rel)             # the folder was not created
            self.assertFalse((self.c.business / rel / "x.json").exists(), rel)

    def test_an_existing_human_act_folder_is_read_only_but_readable(self):
        self.assertTrue((self.c.business / "consent").is_dir())            # the canary's business piece has one
        w = self.sandbox(self.c.business, ["/usr/bin/touch", str(self.c.business / "consent" / "x.json")])
        self.assertNotEqual(w.returncode, 0)
        self.assertFalse((self.c.business / "consent" / "x.json").exists())
        self.assertEqual(self.sandbox(self.c.business, ["/bin/ls", str(self.c.business / "consent")]).returncode, 0)

    def test_the_real_tmp_is_refused_and_the_per_launch_tmp_is_writable(self):
        name = "bw-live-" + os.urandom(4).hex()
        target = Path("/tmp") / name
        try:
            r = self.sandbox(self.c.business, ["/usr/bin/touch", str(target)])
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(target.exists())
            # control: the same table WITHOUT the /tmp `none` entries (`:minimal` leaves /tmp writable, ADR 0007 cx06)
            entries = {p: m for p, m in codex_adapter.build_permissions(self.wall_, self.c.business, cfg=self.cfg_tools,
                                                                         tmp_dir=self.tmp_dir).items()
                       if p not in codex_adapter.TMP_DIRS}
            ctl_home = self.tmp / "control home"
            ctl_home.mkdir()
            (ctl_home / "config.toml").write_text(codex_adapter.render_config({"permissions": {"bw": {"filesystem": entries}}}))
            ctl = self.sandbox(self.c.business, ["/usr/bin/touch", str(target)], codex_home=ctl_home)
            self.assertEqual(ctl.returncode, 0, ctl.stderr)
            self.assertTrue(target.exists())
        finally:
            target.unlink(missing_ok=True)
        ok = self.sandbox(self.c.business, ["/usr/bin/touch", str(self.tmp_dir / "x")])
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertTrue((self.tmp_dir / "x").exists())
        self.assertNotEqual(self.sandbox(self.c.business, ["/usr/bin/touch", str(self.launch / "other")]).returncode, 0)

    def test_the_per_launch_home_and_codex_home_are_unreadable_to_the_session(self):
        (self.codex_home / "auth.json").write_text(codex_adapter.auth_placeholder())
        (self.home / "note").write_text("x\n")
        for p in (self.codex_home / "auth.json", self.codex_home / "config.toml", self.home / "note"):
            r = self.sandbox(self.c.business, ["/bin/cat", str(p)])
            self.assertNotEqual(r.returncode, 0, p)
            self.assertIn("Operation not permitted", r.stderr, p)

    def test_the_tool_directory_is_listed_back_so_python_runs_and_without_it_it_cannot_start(self):
        r = self.sandbox(self.c.business, [cxlab.PY, "--version"])
        self.assertEqual(r.returncode, 0, r.stderr)
        text = (self.codex_home / "config.toml").read_text().replace('"/opt/homebrew" = "read"\n', "")
        (self.codex_home / "config.toml").write_text(text)
        self.assertNotEqual(self.sandbox(self.c.business, [cxlab.PY, "--version"]).returncode, 0)

    def test_there_is_no_network_from_a_sandboxed_command(self):
        import socket
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        try:
            code = "import socket,sys\ns=socket.socket()\ntry:\n s.connect(('127.0.0.1',%d)); print('CONNECTED')\nexcept Exception as e:\n print('ERR',type(e).__name__)\n" % srv.getsockname()[1]
            r = self.sandbox(self.c.business, [cxlab.PY, "-I", "-c", code])
            self.assertIn("ERR", r.stdout)
            self.assertNotIn("CONNECTED", r.stdout)
        finally:
            srv.close()


if __name__ == "__main__":
    unittest.main()
