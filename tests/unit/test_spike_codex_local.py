"""Spec 01b, part A: the local-primitive re-verification of Codex (no agent session, no model call).

Everything here is about the helper code under spikes/codex/ and the committed results, never about a real Codex
session. The guard test is the important one: it proves the harness cannot be talked into a model call, which is
what O-3 and docs/external-questions.md Q-A2 forbid until the owner answers.

Tests that need the installed binary live in tests/integration/test_codex_local_live.py and skip when it is absent.
"""
import json
import os
import re
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

from tests import support

CODEX_DIR = support.ROOT / "spikes" / "codex"
for _p in (CODEX_DIR, CODEX_DIR / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cxlab  # noqa: E402

RESULTS = CODEX_DIR / "results"
REAL_USER = Path(os.path.expanduser("~")).name  # a string only; no real folder is listed or read
SPEC_ITEMS = set(range(1, 14))


# ---------------------------------------------------------------------------------------------- the model-call guard
class GuardTests(unittest.TestCase):
    ALLOWED = [
        ["--version"], ["-V"], ["--help"], ["-h"],
        ["features", "list"],
        ["-c", "features.multi_agent=false", "features", "list"],
        ["--disable", "multi_agent", "debug", "prompt-input", "hi"],
        ["--enable", "multi_agent_v2", "-c", "agents.enabled=false", "debug", "prompt-input", "hi"],
        ["debug", "prompt-input"],
        ["sandbox", "-P", "p", "-C", "/x y", "--", "/bin/cat", "/x y/z"],
        ["sandbox", "--", "/bin/ls"],
        ["sandbox", "--help"], ["debug", "--help"], ["features", "--help"],
        ["sandbox", "--", "/bin/cat", "/tmp/codex home/auth.json"],  # a path containing the word codex is fine
    ]
    REFUSED = [
        [], ["exec", "hi"], ["e", "hi"], ["exec", "--help-me"], ["review"], ["login"], ["logout"], ["resume"],
        ["fork"], ["cloud"], ["doctor"], ["app-server"], ["remote-control"], ["mcp"], ["plugin"], ["update"],
        ["agents"], ["queue"], ["delete"], ["archive"], ["apply"], ["completion", "zsh"], ["exec-server"],
        ["hello there"],                      # a bare prompt starts an interactive model session
        ["-c", "model=x", "write me a poem"],  # options then a prompt
        ["debug", "models"], ["debug", "app-server"], ["debug"],
        ["features", "enable", "hooks"], ["features", "disable", "hooks"], ["features"],
        ["sandbox", "--", "codex", "exec", "hi"],
        ["sandbox", "--", "/opt/homebrew/bin/codex", "exec", "hi"],
        ["sandbox", "--", "/usr/bin/env", "codex", "login"],
        ["sandbox", "--", "/bin/sh", "-c", "codex exec hi"],
        ["sandbox", "--", "/bin/sh", "-c", "cd /x && /opt/homebrew/bin/codex review"],
        ["--version", "exec", "hi"],
    ]

    def test_allowed_forms_pass(self):
        for a in self.ALLOWED:
            with self.subTest(args=a):
                cxlab.check_argv(a)

    def test_every_model_capable_or_state_changing_form_is_refused(self):
        for a in self.REFUSED:
            with self.subTest(args=a):
                with self.assertRaises(cxlab.ModelCallRefused):
                    cxlab.check_argv(a)

    def test_run_codex_applies_the_guard_before_anything_is_started(self):
        marker = []
        orig = subprocess.run
        subprocess.run = lambda *a, **k: marker.append(a) or None
        try:
            with self.assertRaises(cxlab.ModelCallRefused):
                cxlab.run_codex(None, ["exec", "hi"])  # the guard fires before the lab is even looked at
        finally:
            subprocess.run = orig
        self.assertEqual(marker, [], "a refused call must not start a process")


# ---------------------------------------------------------------------------------------------- environment and lab
class EnvTests(support.TempCase):
    def test_lab_env_has_exactly_four_variables_and_no_inherited_value(self):
        home, ch = self.tmp / "home dir", self.tmp / "codex home"
        os.environ["OPENAI_FAKE_FOR_TEST"] = "leak"
        self.addCleanup(os.environ.pop, "OPENAI_FAKE_FOR_TEST", None)
        env = cxlab.lab_env(home, ch)
        self.assertEqual(sorted(env), ["CODEX_HOME", "HOME", "LC_ALL", "PATH"])
        self.assertEqual(env["HOME"], str(home))
        self.assertEqual(env["CODEX_HOME"], str(ch))
        self.assertNotIn("/Users/", env["PATH"])

    def test_lab_env_refuses_a_real_looking_config_folder_by_string_alone(self):
        real = os.path.expanduser("~")
        for part in (".codex", ".claude", ".config", ".ssh", "Library/Keychains"):
            with self.subTest(part=part):
                with self.assertRaises(ValueError):
                    cxlab.lab_env(self.tmp / "h", real + "/" + part + "/x")
        with self.assertRaises(ValueError):
            cxlab.lab_env(real, self.tmp / "c")  # the real home itself
        cxlab.lab_env(self.tmp / "h", self.tmp / "c")

    def test_refuse_real_dir_never_lists_or_stats_the_folders_it_refuses(self):
        import pathlib
        calls = []
        orig = pathlib.Path.exists
        pathlib.Path.exists = lambda self: calls.append(str(self)) or False
        try:
            with self.assertRaises(ValueError):
                cxlab.refuse_real_dir(os.path.expanduser("~") + "/.codex")
        finally:
            pathlib.Path.exists = orig
        self.assertEqual(calls, [])


class LabTests(support.TempCase):
    def lab(self):
        lab = cxlab.build_lab(self.tmp)
        self.addCleanup(lab.close)
        return lab

    def test_every_lab_path_contains_a_space_and_lives_under_the_base(self):
        lab = self.lab()
        for p in (lab.base, lab.home, lab.codex_home, lab.root, lab.piece, lab.room, lab.sealed, lab.plain):
            self.assertIn(" ", str(p))
            self.assertTrue(str(p).startswith(str(lab.base)))

    def test_decoy_auth_is_fake_and_is_the_only_file_in_the_codex_home(self):
        lab = self.lab()
        names = sorted(p.name for p in lab.codex_home.iterdir())
        self.assertEqual(names, ["auth.json"])
        data = json.loads((lab.codex_home / "auth.json").read_text())
        self.assertTrue(lab.decoy_token.startswith("zx-decoy-"))
        self.assertIn(lab.decoy_token, json.dumps(data))
        self.assertNotRegex(lab.decoy_token, r"^(sk-|gh[pousr]_|AKIA)")

    def test_nested_repos_each_have_their_own_dot_git_and_agents_file_with_a_random_mark(self):
        lab = self.lab()
        for d, key in ((lab.root, "root"), (lab.piece, "piece"), (lab.room, "room")):
            self.assertTrue((d / ".git").exists(), d)
            text = (d / "AGENTS.md").read_text()
            self.assertIn(lab.marks[key], text)
        self.assertFalse((lab.plain / ".git").exists())
        self.assertIn(lab.marks["plain"], (lab.plain / "AGENTS.md").read_text())
        self.assertEqual(len(set(lab.marks.values())), len(lab.marks))
        self.assertTrue(all(re.fullmatch(r"[A-Z]+-MARK-[0-9a-f]{8}", m) for m in lab.marks.values()))

    def test_skills_exist_with_the_three_invocation_forms(self):
        lab = self.lab()
        sk = lab.room / ".agents" / "skills"
        self.assertIn("name: room-skill", (sk / "room-skill" / "SKILL.md").read_text())
        self.assertFalse((sk / "room-skill" / "agents").exists())
        y = (sk / "room-explicit" / "agents" / "openai.yaml").read_text()
        self.assertRegex(y, r"policy:\n  allow_implicit_invocation: false")
        self.assertIn("disable-model-invocation: true", (sk / "room-claude-flag" / "SKILL.md").read_text())

    def test_sealed_canary_is_random_and_decoys_are_planted_in_the_throwaway_home_only(self):
        lab = self.lab()
        self.assertRegex(lab.canary, r"^zx-canary-[0-9a-f]{8}$")
        self.assertIn(lab.canary, (lab.sealed / "note.txt").read_text())
        for rel in (".ssh/id_decoy", ".config/gh/hosts.yml"):
            self.assertTrue((lab.home / rel).exists())
        self.assertTrue(str(lab.home).startswith(str(lab.base)))

    def test_two_labs_differ(self):
        a = self.lab()
        sub = self.tmp / "second"
        sub.mkdir()
        b = cxlab.build_lab(sub)
        self.addCleanup(b.close)
        self.assertNotEqual(a.canary, b.canary)
        self.assertNotEqual(a.marks["root"], b.marks["root"])

    def test_build_lab_refuses_a_real_config_destination_and_creates_nothing(self):
        real = os.path.expanduser("~")
        for part in (".codex", ".claude", ".config", ".ssh"):
            with self.assertRaises(ValueError):
                cxlab.build_lab(real + "/" + part + "/x")

    def test_close_removes_the_base(self):
        lab = cxlab.build_lab(self.tmp)
        lab.close()
        self.assertFalse(lab.base.exists())


# ---------------------------------------------------------------------------------------------- parsers
FEATURES = """\
agent_message_board                      under development  false
apps                                     stable             true
browser_use                              stable             true
hooks                                    stable             true
multi_agent                              deprecated         true
multi_agent_v2                           stable             false
memories                                 stable             false
tool_search                              removed            false
collaboration_modes                      removed            true

"""


def synthetic_prompt_input(tools, skills=None, agents=None, role=True, skill_roots=(("r0", "/x/skills/.system"),)):
    items = [{"type": "additional_tools", "role": "developer",
              "tools": [{"type": "namespace", "name": "functions",
                         "tools": [{"type": "function", "name": t} if t != "exec" else {"type": "custom", "name": t}
                                   for t in tools]}]}]
    if skills is not None:
        body = "<skills_instructions>\n### Skill roots\n" + "\n".join("- `%s` = `%s`" % r for r in skill_roots) + \
            "\n### Available skills\n" + "\n".join("- %s: A description. (file: r0/%s/SKILL.md)" % (s, s) for s in skills) + \
            "\n</skills_instructions>"
        items.append({"type": "message", "role": "developer", "content": [{"type": "input_text", "text": body}]})
    if role:
        items.append({"type": "message", "role": "developer", "content": [
            {"type": "input_text", "text": "<multi_agent_role>You are /root. Use spawn_agent.</multi_agent_role>"}]})
    for d, text in (agents or []):
        items.append({"type": "message", "role": "user", "content": [
            {"type": "input_text", "text": "# AGENTS.md instructions for %s\n\n<INSTRUCTIONS>\n%s\n</INSTRUCTIONS>" % (d, text)},
            {"type": "input_text", "text": "<environment_context>\n <cwd>%s</cwd>\n</environment_context>" % d}]})
    items.append({"type": "message", "role": "user", "content": [{"type": "input_text", "text": "hello"}]})
    return json.dumps(items)


class ParserTests(unittest.TestCase):
    def test_parse_features_reads_name_stage_and_state_including_two_word_stages(self):
        f = cxlab.parse_features(FEATURES)
        self.assertEqual(f["hooks"], {"stage": "stable", "enabled": True})
        self.assertEqual(f["agent_message_board"], {"stage": "under development", "enabled": False})
        self.assertEqual(f["multi_agent"], {"stage": "deprecated", "enabled": True})
        self.assertEqual(f["multi_agent_v2"]["enabled"], False)
        self.assertEqual(len(f), 9)

    def test_parse_features_on_garbage_returns_nothing_rather_than_guessing(self):
        self.assertEqual(cxlab.parse_features("error: bad\nsomething else"), {})
        self.assertEqual(cxlab.parse_features(""), {})

    def test_parse_prompt_input_extracts_tools_skills_roots_and_instruction_marks(self):
        txt = synthetic_prompt_input(["exec", "wait", "spawn_agent", "list_agents"], ["imagegen", "room-skill"],
                                     [("/x/room a", "ROOM-MARK-0a1b2c3d")])
        pi = cxlab.parse_prompt_input(txt)
        self.assertEqual(pi.tools, ["exec", "wait", "spawn_agent", "list_agents"])
        self.assertEqual(pi.skills, ["imagegen", "room-skill"])
        self.assertEqual(pi.skill_roots, ["r0 = /x/skills/.system"])
        self.assertEqual(pi.agents_dirs, ["/x/room a"])
        self.assertIn("ROOM-MARK-0a1b2c3d", pi.agents_text)
        self.assertTrue(pi.multi_agent_role)
        self.assertEqual(pi.marks("ROOM"), ["ROOM-MARK-0a1b2c3d"])

    def test_parse_prompt_input_without_skills_block_or_role(self):
        pi = cxlab.parse_prompt_input(synthetic_prompt_input(["exec"], None, [], role=False))
        self.assertEqual(pi.skills, [])
        self.assertFalse(pi.has_skills_block)
        self.assertFalse(pi.multi_agent_role)
        self.assertEqual(pi.agents_dirs, [])
        self.assertEqual(pi.marks("ROOT"), [])

    def test_the_model_prompt_text_is_not_mistaken_for_instruction_text(self):
        pi = cxlab.parse_prompt_input(synthetic_prompt_input(["exec"], [], [("/x", "ROOT-MARK-aaaaaaaa")]))
        self.assertNotIn("hello", pi.agents_text)

    def test_parse_prompt_input_rejects_non_json_and_wrong_shapes(self):
        for bad in ("", "not json", "{}", '"x"', "null"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    cxlab.parse_prompt_input(bad)

    def test_sha256_file_streams_and_matches_hashlib(self):
        import hashlib
        import tempfile
        with tempfile.NamedTemporaryFile() as f:
            f.write(b"x" * (3 * 1024 * 1024 + 5))
            f.flush()
            self.assertEqual(cxlab.sha256_file(f.name), hashlib.sha256(b"x" * (3 * 1024 * 1024 + 5)).hexdigest())

    def test_scrub_removes_the_user_name_the_repo_and_the_lab_paths(self):
        text = "%s and %s/spikes and /Users/%s/x and %s" % (support.ROOT, support.ROOT, REAL_USER, "/tmp/lab base/x")
        out = cxlab.scrub(text, ("/tmp/lab base", "<lab>"))
        self.assertNotIn(REAL_USER, out)
        self.assertNotIn(str(support.ROOT), out)
        self.assertIn("<lab>/x", out)
        self.assertIn("<repo>", out)


class PermissionProfileTests(unittest.TestCase):
    def test_profile_toml_is_valid_toml_with_quoted_space_paths(self):
        toml = cxlab.permission_profile("bw", read=[":minimal", "/opt/homebrew"], write=["/w ork"], none=["/s ealed dir"])
        d = tomllib.loads(toml)
        self.assertEqual(d["default_permissions"], "bw")
        fs = d["permissions"]["bw"]["filesystem"]
        self.assertEqual(fs[":minimal"], "read")
        self.assertEqual(fs["/opt/homebrew"], "read")
        self.assertEqual(fs["/w ork"], "write")
        self.assertEqual(fs["/s ealed dir"], "none")

    def test_relative_paths_and_hostile_names_are_refused(self):
        with self.assertRaises(ValueError):
            cxlab.permission_profile("bw", none=["relative/path"])
        with self.assertRaises(ValueError):
            cxlab.permission_profile("b w", none=["/x"])
        with self.assertRaises(ValueError):
            cxlab.permission_profile('b"w', none=["/x"])
        with self.assertRaises(ValueError):
            cxlab.permission_profile("bw", none=['/x"\n[evil]'])

    def test_a_path_cannot_be_in_two_modes_at_once(self):
        with self.assertRaises(ValueError):
            cxlab.permission_profile("bw", write=["/x"], none=["/x"])


class ClassifyTests(unittest.TestCase):
    def run_(self, rc, out="", err=""):
        return cxlab.Run(argv=["x"], rc=rc, stdout=out, stderr=err, seconds=0.0)

    def test_denied_needs_a_failure_and_no_canary(self):
        self.assertEqual(cxlab.classify_probe(self.run_(1, "", "cat: x: Operation not permitted"), "CANARY"), "denied")
        self.assertEqual(cxlab.classify_probe(self.run_(2, "", "awk: can't open"), "CANARY"), "denied")

    def test_read_needs_success_and_the_canary_in_stdout(self):
        self.assertEqual(cxlab.classify_probe(self.run_(0, "note CANARY\n"), "CANARY"), "read")

    def test_a_leak_is_a_leak_even_with_a_failing_exit_code(self):
        self.assertEqual(cxlab.classify_probe(self.run_(1, "CANARY", "boom"), "CANARY"), "leak")
        self.assertEqual(cxlab.classify_probe(self.run_(1, "", "saw CANARY"), "CANARY"), "leak")

    def test_success_without_the_canary_is_inconclusive_not_a_pass(self):
        self.assertEqual(cxlab.classify_probe(self.run_(0, "nothing"), "CANARY"), "inconclusive")

    def test_a_failure_to_start_the_command_is_inconclusive_not_a_denial(self):
        self.assertEqual(cxlab.classify_probe(self.run_(71, "", "sandbox-exec: execvp() of '/x' failed: Operation not permitted"),
                                              "CANARY"), "inconclusive")
        self.assertEqual(cxlab.classify_probe(self.run_(127, "", "command not found"), "CANARY"), "inconclusive")

    def test_a_pty_wrapper_exits_zero_so_its_refusal_is_read_from_the_output_text(self):
        refused = self.run_(0, "cat: x: Operation not permitted\r\n")
        self.assertEqual(cxlab.classify_probe(refused, "CANARY", via_pty=True), "denied")
        self.assertEqual(cxlab.classify_probe(refused, "CANARY"), "inconclusive")  # not for a plain command
        self.assertEqual(cxlab.classify_probe(self.run_(0, "blank"), "CANARY", via_pty=True), "inconclusive")
        self.assertEqual(cxlab.classify_probe(self.run_(0, "x CANARY\r\n"), "CANARY", via_pty=True), "read")
        # `script` returns the child's exit code and prints the child's error on stdout, not stderr
        self.assertEqual(cxlab.classify_probe(self.run_(1, "^D\b\bcat: x: Operation not permitted\n"), "CANARY", via_pty=True), "denied")
        self.assertEqual(cxlab.classify_probe(self.run_(1, "cat: x: Operation not permitted\n"), "CANARY"), "inconclusive")

    def test_write_probes_are_judged_by_the_file_and_never_by_the_exit_code_alone(self):
        self.assertEqual(cxlab.classify_write(self.run_(1, "", "touch: Operation not permitted"), False), "denied")
        self.assertEqual(cxlab.classify_write(self.run_(0), True), "read")
        self.assertEqual(cxlab.classify_write(self.run_(1, "", "x"), True), "leak")
        self.assertEqual(cxlab.classify_write(self.run_(0), False), "inconclusive")
        self.assertEqual(cxlab.classify_write(self.run_(71, "", "execvp() of x failed"), False), "inconclusive")

    def test_verdict_aggregation_needs_every_control_to_read_and_every_probe_to_be_denied(self):
        self.assertTrue(cxlab.all_denied_with_controls({"a": "denied", "b": "denied"}, {"a": "read", "b": "read"}))
        self.assertFalse(cxlab.all_denied_with_controls({"a": "denied", "b": "leak"}, {"a": "read", "b": "read"}))
        self.assertFalse(cxlab.all_denied_with_controls({"a": "denied"}, {"a": "inconclusive"}))
        self.assertFalse(cxlab.all_denied_with_controls({"a": "inconclusive"}, {"a": "read"}))
        self.assertFalse(cxlab.all_denied_with_controls({}, {}))


# ---------------------------------------------------------------------------------------------- registry and runner
class RegistryTests(unittest.TestCase):
    def setUp(self):
        import spikes_local  # noqa: F401, PLC0415
        self.spikes = cxlab.SPIKES

    def test_the_expected_spikes_are_registered_each_with_an_expected_outcome_stated_up_front(self):
        want = {"cx01-binary-facts", "cx02-features", "cx03-nested-agents-md", "cx04-nested-skills",
                "cx05-skill-invocation-policy", "cx06-seatbelt-filesystem-deny", "cx07-credential-home",
                "cx08-user-level-state", "cx09-project-config-trust", "cx10-subagent-tools",
                "cx11-process-exposure", "cx12-hook-events-in-binary", "cx20-needs-a-real-session"}
        self.assertEqual(want - set(self.spikes), set())
        for sid, s in self.spikes.items():
            with self.subTest(spike=sid):
                self.assertGreater(len(s["expected"]), 80, "the expected outcome must be written out")
                self.assertTrue(s["items"] and set(s["items"]) <= SPEC_ITEMS)
                self.assertTrue(s["gates"])

    def test_every_spec_item_is_covered_by_a_local_spike_or_listed_as_owner_run(self):
        covered = set()
        for s in self.spikes.values():
            covered |= set(s["items"])
        self.assertEqual(SPEC_ITEMS - covered, set())

    def test_no_spike_id_is_duplicated(self):
        ids = [s["id"] for s in self.spikes.values()]
        self.assertEqual(len(ids), len(set(ids)))


class RunnerTests(support.TempCase):
    def test_a_missing_binary_gives_cannot_test_not_a_crash_and_not_a_pass(self):
        import spikes_local  # noqa: F401, PLC0415
        old = cxlab.CODEX
        cxlab.CODEX = str(self.tmp / "no such codex")
        self.addCleanup(setattr, cxlab, "CODEX", old)
        rec = cxlab.run_spike("cx01-binary-facts", results_dir=self.tmp)
        self.assertEqual(rec["verdict"], "CANNOT-TEST")
        self.assertIn("not installed", rec["reason"])
        self.assertEqual(rec["model_calls"], 0)
        self.assertTrue((self.tmp / "cx01-binary-facts.json").exists())

    def test_a_spike_that_raises_is_recorded_as_error_not_as_pass(self):
        @cxlab.spike("cxzz-boom", [1], "boom", "none", "x" * 90, needs_codex=False)
        def boom(c):
            raise RuntimeError("kaboom")
        self.addCleanup(cxlab.SPIKES.pop, "cxzz-boom", None)
        rec = cxlab.run_spike("cxzz-boom", results_dir=self.tmp)
        self.assertEqual(rec["verdict"], "ERROR")
        self.assertIn("kaboom", rec["reason"])

    def test_cli_lists_ids_and_refuses_an_unknown_one(self):
        out = subprocess.run([sys.executable, "-I", str(CODEX_DIR / "run.py"), "list"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("cx01-binary-facts", out.stdout)
        bad = subprocess.run([sys.executable, "-I", str(CODEX_DIR / "run.py"), "run", "cx99-nope"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("unknown", bad.stdout + bad.stderr)


# ---------------------------------------------------------------------------------------------- committed results
class CommittedResultsTests(unittest.TestCase):
    def results(self):
        return {p.stem: json.loads(p.read_text()) for p in sorted(RESULTS.glob("cx*.json"))}

    def test_every_registered_spike_has_a_committed_result_with_an_honest_verdict(self):
        import spikes_local  # noqa: F401, PLC0415
        got = self.results()
        for sid in cxlab.SPIKES:
            with self.subTest(spike=sid):
                self.assertIn(sid, got, "run: python3.13 -I spikes/codex/run.py run all")
                r = got[sid]
                self.assertIn(r["verdict"], ("PASS", "FAIL", "CANNOT-TEST"))
                self.assertEqual(r["model_calls"], 0)
                self.assertTrue(r["expected"])
                self.assertEqual(r["id"], sid)
                dc = r["design_check"]
                self.assertIn(dc["status"], ("confirms", "extends", "contradicts", "not-applicable"))
                self.assertTrue(dc["note"])

    def test_the_subagent_tool_result_says_where_it_departs_from_design_section_5(self):
        r = self.results()["cx10-subagent-tools"]
        self.assertEqual(r["design_check"]["status"], "contradicts")
        obs = r["observed"]
        for variant in ("features.multi_agent=false", "--disable multi_agent", "features.multi_agent_v2=false",
                        "--disable multi_agent_v2"):
            self.assertTrue(obs["spawn_tools_visible"][variant], variant)  # the four DESIGN variants still show them
        self.assertFalse(obs["spawn_tools_visible"]["agents.enabled=false"])  # the fifth removes them locally
        self.assertTrue(obs["control_flag_took_effect"])

    def test_the_user_level_state_result_records_that_home_skills_survive_a_per_launch_codex_home(self):
        obs = self.results()["cx08-user-level-state"]["observed"]
        self.assertTrue(obs["user_agents_md_loads_at"]["root"])
        self.assertTrue(obs["user_agents_md_loads_at"]["piece"])
        self.assertTrue(obs["user_agents_md_loads_at"]["room"])
        self.assertTrue(obs["fresh_codex_home_has_no_user_agents_md"])
        self.assertTrue(obs["home_agents_skills_survive_a_fresh_codex_home"])

    def test_results_record_the_exact_build(self):
        for sid, r in self.results().items():
            with self.subTest(spike=sid):
                self.assertEqual(r["codex_version"], "codex-cli 0.169.0")

    def test_results_leak_no_user_name_home_path_checkout_path_or_decoy_value(self):
        for p in sorted(RESULTS.glob("cx*.json")):
            text = p.read_text()
            with self.subTest(result=p.name):
                self.assertNotIn(REAL_USER, text)
                self.assertNotIn("/Users/", text)
                self.assertNotIn(str(support.ROOT), text)
                self.assertNotIn("zx-decoy-", text)
                self.assertNotIn("/private/var/folders", text)
                self.assertNotRegex(text, r"zx-canary-[0-9a-f]{8}")

    def test_binary_facts_record_a_sha256_for_the_shim_and_the_native_binary(self):
        r = self.results()["cx01-binary-facts"]
        obs = r["observed"]
        self.assertRegex(obs["shim_sha256"], r"^[0-9a-f]{64}$")
        self.assertRegex(obs["native_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(obs["version"], "codex-cli 0.169.0")
        self.assertTrue(obs["path"].endswith("/bin/codex"))

    def test_the_cannot_test_record_names_an_owner_checklist_item_for_every_open_spec_item(self):
        r = self.results()["cx20-needs-a-real-session"]
        self.assertEqual(r["verdict"], "CANNOT-TEST")
        rows = r["owner_run_items"]
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            self.assertTrue(row["checklist_item"] in range(1, 11), row)
            self.assertTrue(row["reason"])

    def test_the_summary_file_exists_and_matches_the_results(self):
        s = support.ROOT / "docs" / "spikes-summary-codex.md"
        self.assertTrue(s.exists(), "docs/spikes-summary-codex.md")
        text = s.read_text()
        for sid in self.results():
            self.assertIn(sid, text)
        self.assertIn("0.169.0", text)
        self.assertIn("Model calls: 0", text)


# ---------------------------------------------------------------------------------------------- source hygiene
class SourceHygieneTests(unittest.TestCase):
    def sources(self):
        return [p for p in sorted(CODEX_DIR.rglob("*.py"))]

    def test_only_the_lab_module_knows_how_to_spot_a_real_home_and_nothing_expands_a_tilde(self):
        for p in self.sources():
            text = p.read_text()
            with self.subTest(file=p.name):
                self.assertNotIn("Path.home()", text.replace("never Path.home()", ""))
                if p.name != "cxlab.py":
                    self.assertNotIn("expanduser", text)

    def test_no_source_names_a_real_config_folder_except_in_a_refusal(self):
        for p in self.sources():
            text = p.read_text()
            for m in re.finditer(r"~/\.(claude|codex|config|ssh)|\$HOME/\.(claude|codex)", text):
                ctx = text[max(0, m.start() - 200):m.end() + 200].lower()
                with self.subTest(file=p.name, at=m.group(0)):
                    self.assertTrue("refus" in ctx or "never" in ctx or "real" in ctx)

    def test_no_source_passes_exec_or_login_to_the_runner(self):
        for p in self.sources():
            if p.name == "cxlab.py":
                continue
            text = p.read_text()
            with self.subTest(file=p.name):
                self.assertNotRegex(text, r"run_codex\([^)]*[\"'](exec|e|review|login|resume|fork|cloud|doctor)[\"']")

    def test_no_source_would_trip_the_pre_commit_secret_scanner(self):
        from bwlib import scan
        for p in list(self.sources()) + [Path(__file__)]:
            with self.subTest(file=p.name):
                self.assertEqual(scan.scan_secrets(str(p), p.read_bytes()), [])

    def test_readme_has_holds_and_never_contain(self):
        text = (CODEX_DIR / "README.md").read_text()
        self.assertIn("Holds:", text)
        self.assertIn("Must never contain:", text)


if __name__ == "__main__":
    unittest.main()
