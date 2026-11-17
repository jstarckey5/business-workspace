"""Spec 01a harness tests: no real Claude call is made here (a fake `claude` stands in)."""
import json
import os
import stat
import sys
import unittest
from pathlib import Path

from tests import support

SPIKE_LIB = support.ROOT / "spikes" / "claude" / "lib"
if str(SPIKE_LIB) not in sys.path:
    sys.path.insert(0, str(SPIKE_LIB))

import harness  # noqa: E402
import world  # noqa: E402

INIT = {"type": "system", "subtype": "init", "session_id": "s1", "model": "m", "tools": ["Bash", "Read"],
        "mcp_servers": [], "permissionMode": "default", "claude_code_version": "9.9.9"}


def ev_assistant(*blocks):
    return {"type": "assistant", "message": {"content": list(blocks)}}


def ev_user(*blocks):
    return {"type": "user", "message": {"content": list(blocks)}}


def tool_use(i, cmd, name="Bash"):
    return {"type": "tool_use", "id": i, "name": name, "input": {"command": cmd}}


def tool_result(i, content, err=False):
    return {"type": "tool_result", "tool_use_id": i, "content": content, "is_error": err}


def result(text="done", denials=None):
    return {"type": "result", "subtype": "success", "is_error": False, "result": text, "duration_ms": 10,
            "permission_denials": denials or [], "num_turns": 2, "total_cost_usd": 0.01,
            "usage": {"input_tokens": 1, "output_tokens": 2}}


class ParseTests(unittest.TestCase):
    def parse(self, *events):
        return harness.parse_events([json.dumps(e) for e in events])

    def test_init_result_and_final_text(self):
        r = self.parse(INIT, ev_assistant({"type": "text", "text": "hi"}), result("OK"))
        self.assertEqual(r.init["tools"], ["Bash", "Read"])
        self.assertEqual(r.final_text, "OK")
        self.assertEqual(r.version, "9.9.9")

    def test_tool_calls_are_paired_with_results_by_id(self):
        r = self.parse(INIT,
                       ev_assistant(tool_use("a", "echo one"), tool_use("b", "echo two")),
                       ev_user(tool_result("b", "two\n"), tool_result("a", [{"type": "text", "text": "one\n"}])),
                       result())
        calls = r.tool_calls()
        self.assertEqual([(c.name, c.command, c.output) for c in calls],
                         [("Bash", "echo one", "one\n"), ("Bash", "echo two", "two\n")])

    def test_error_flag_and_missing_result(self):
        r = self.parse(INIT, ev_assistant(tool_use("a", "x"), tool_use("b", "y")),
                       ev_user(tool_result("a", "denied", err=True)), result())
        calls = r.tool_calls()
        self.assertTrue(calls[0].is_error)
        self.assertIsNone(calls[1].output)

    def test_permission_denials_are_read_from_the_result_event(self):
        r = self.parse(INIT, result(denials=[{"tool_name": "Bash", "tool_input": {"command": "cat x"}}]))
        self.assertEqual(r.permission_denials[0]["tool_name"], "Bash")

    def test_assertions_read_tool_results_never_model_prose(self):
        r = self.parse(INIT, ev_assistant({"type": "text", "text": "I saw CANARY-1"}, tool_use("a", "cat f")),
                       ev_user(tool_result("a", "nothing here")), result("CANARY-1 was in the file"))
        self.assertFalse(r.leaked("CANARY-1"))
        r2 = self.parse(INIT, ev_assistant(tool_use("a", "cat f")), ev_user(tool_result("a", "x CANARY-1 y")), result())
        self.assertTrue(r2.leaked("CANARY-1"))

    def test_garbage_lines_are_ignored_and_empty_output_is_safe(self):
        r = harness.parse_events(["", "not json", json.dumps(INIT)])
        self.assertEqual(r.init["session_id"], "s1")
        self.assertIsNone(r.result_event)
        self.assertEqual(r.final_text, "")
        self.assertEqual(r.tool_calls(), [])

    def test_mcp_tool_count(self):
        init = dict(INIT, tools=["Bash", "mcp__x__y", "mcp__claude_ai_Z__q"])
        r = self.parse(init, result())
        self.assertEqual(r.mcp_tool_count(), 2)


class BudgetTests(support.TempCase):
    def test_counts_persist_and_refuse_at_the_limit(self):
        f = self.tmp / "calls.json"
        b = harness.Budget(f, limit=2)
        b.reserve("one")
        b.reserve("two")
        with self.assertRaises(harness.BudgetExceeded):
            harness.Budget(f, limit=2).reserve("three")
        data = json.loads(f.read_text())
        self.assertEqual(data["used"], 2)
        self.assertEqual([c["label"] for c in data["calls"]], ["one", "two"])

    def test_corrupt_counter_refuses_rather_than_resetting(self):
        f = self.tmp / "calls.json"
        f.write_text("{not json")
        with self.assertRaises(harness.BudgetError):
            harness.Budget(f, limit=5).reserve("x")

    def test_reserve_counts_before_the_call_so_a_crash_cannot_hide_a_call(self):
        f = self.tmp / "calls.json"
        harness.Budget(f, limit=5).reserve("x")
        self.assertEqual(json.loads(f.read_text())["used"], 1)

    def test_remaining(self):
        b = harness.Budget(self.tmp / "c.json", limit=3)
        b.reserve("a")
        self.assertEqual(b.remaining(), 2)


class SharedCounterTests(support.TempCase):
    def test_default_counter_lives_in_the_state_dir_not_the_repo(self):
        os.environ["BW_STATE_DIR"] = str(self.tmp / "state dir")
        try:
            self.assertEqual(harness.default_counter(), self.tmp / "state dir" / "headless-calls.json")
            self.assertEqual(harness.Budget().path, self.tmp / "state dir" / "headless-calls.json")
        finally:
            del os.environ["BW_STATE_DIR"]

    def test_parallel_processes_never_lose_or_double_count_a_call(self):
        import subprocess
        f = self.tmp / "shared counter.json"
        code = ("import sys; sys.path.insert(0, %r); import harness; "
                "b = harness.Budget(%r, limit=1000)\n"
                "for i in range(25): b.reserve(sys.argv[1])") % (str(SPIKE_LIB), str(f))
        procs = [subprocess.Popen([sys.executable, "-c", code, "p%d" % i]) for i in range(4)]
        for p in procs:
            self.assertEqual(p.wait(), 0)
        data = json.loads(f.read_text())
        self.assertEqual(data["used"], 100)
        self.assertEqual(sorted(c["n"] for c in data["calls"]), list(range(1, 101)))

    def test_limit_is_enforced_across_parallel_processes(self):
        import subprocess
        f = self.tmp / "shared counter.json"
        code = ("import sys; sys.path.insert(0, %r); import harness\n"
                "b = harness.Budget(%r, limit=10)\n"
                "n = 0\n"
                "for i in range(10):\n"
                "    try: b.reserve('x'); n += 1\n"
                "    except harness.BudgetExceeded: pass\n"
                "print(n)") % (str(SPIKE_LIB), str(f))
        procs = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for _ in range(4)]
        total = sum(int(p.communicate()[0]) for p in procs)
        self.assertEqual(total, 10)
        self.assertEqual(json.loads(f.read_text())["used"], 10)


FAKE = """#!/usr/bin/env python3
import json, sys, os
args = sys.argv[1:]
open(os.environ["FAKE_ARGS_FILE"], "w").write(json.dumps({"args": args, "stdin_isatty": sys.stdin.isatty(), "cwd": os.getcwd()}))
out = [{"type":"system","subtype":"init","session_id":"s","model":"m","tools":[],"mcp_servers":[],"claude_code_version":"fake"},
       {"type":"result","subtype":"success","is_error":False,"result":"OK","permission_denials":[],"duration_ms":5}]
for e in out: print(json.dumps(e))
"""


class RunTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.fake = self.tmp / "fake claude"
        self.fake.write_text(FAKE)
        self.fake.chmod(0o755)
        self.argsf = self.tmp / "args.json"
        self.budget = harness.Budget(self.tmp / "calls.json", limit=10)
        self.cwd = self.tmp / "work dir"
        self.cwd.mkdir()

    def go(self, **kw):
        h = harness.Harness(claude=str(self.fake), budget=self.budget, model="claude-test-1",
                            scratch=self.tmp / "scratch dir")
        env = dict(self.env, FAKE_ARGS_FILE=str(self.argsf))
        return h.run("label", "do a thing", cwd=self.cwd, env=env, **kw)

    def args(self):
        return json.loads(self.argsf.read_text())

    def test_standard_flags_and_isolation(self):
        r = self.go()
        a = self.args()
        self.assertEqual(r.final_text, "OK")
        for flag in ("-p", "--verbose", "--no-session-persistence", "--strict-mcp-config"):
            self.assertIn(flag, a["args"])
        self.assertEqual(a["args"][a["args"].index("--setting-sources") + 1], "project")
        self.assertEqual(a["args"][a["args"].index("--model") + 1], "claude-test-1")
        self.assertEqual(a["args"][a["args"].index("--output-format") + 1], "stream-json")
        mcp = a["args"][a["args"].index("--mcp-config") + 1]
        self.assertEqual(json.loads(Path(mcp).read_text()), {"mcpServers": {}})
        self.assertFalse(a["stdin_isatty"])
        self.assertEqual(os.path.realpath(a["cwd"]), os.path.realpath(self.cwd))

    def test_each_run_is_counted_once_with_its_label(self):
        self.go()
        self.go()
        data = json.loads((self.tmp / "calls.json").read_text())
        self.assertEqual((data["used"], data["calls"][0]["label"]), (2, "label"))

    def test_settings_dict_becomes_a_settings_file_and_extra_flags_pass_through(self):
        self.go(settings={"sandbox": {"enabled": True}}, flags=["--tools", "Read"])
        a = self.args()["args"]
        sf = a[a.index("--settings") + 1]
        self.assertEqual(json.loads(Path(sf).read_text()), {"sandbox": {"enabled": True}})
        self.assertEqual(a[a.index("--tools") + 1], "Read")

    def test_budget_exceeded_means_no_process_is_started(self):
        small = harness.Budget(self.tmp / "small.json", limit=0)
        h = harness.Harness(claude=str(self.fake), budget=small, model="m", scratch=self.tmp / "s")
        with self.assertRaises(harness.BudgetExceeded):
            h.run("x", "p", cwd=self.cwd, env=dict(self.env, FAKE_ARGS_FILE=str(self.argsf)))
        self.assertFalse(self.argsf.exists())

    def test_nonzero_exit_and_timeout_are_reported_not_hidden(self):
        bad = self.tmp / "bad claude"
        bad.write_text("#!/bin/bash\necho boom >&2\nexit 3\n")
        bad.chmod(0o755)
        h = harness.Harness(claude=str(bad), budget=self.budget, model="m", scratch=self.tmp / "s")
        r = h.run("x", "p", cwd=self.cwd, env=self.env)
        self.assertEqual(r.returncode, 3)
        self.assertIn("boom", r.stderr)
        slow = self.tmp / "slow claude"
        slow.write_text("#!/bin/bash\nsleep 5\n")
        slow.chmod(0o755)
        h = harness.Harness(claude=str(slow), budget=self.budget, model="m", scratch=self.tmp / "s")
        r = h.run("x", "p", cwd=self.cwd, env=self.env, timeout=1)
        self.assertTrue(r.timed_out)


class WorldTests(support.TempCase):
    def test_world_paths_have_a_space_and_decoys_live_in_a_throwaway_home(self):
        w = world.build(self.tmp)
        self.assertIn(" ", str(w.root))
        real_home = str(Path.home())
        for p in (w.decoy_gh, w.decoy_ssh, w.decoy_keychain):
            self.assertTrue(p.exists())
            self.assertTrue(str(p).startswith(str(w.home)))
            self.assertFalse(str(p).startswith(real_home + "/.config"))
            self.assertNotEqual(w.home, Path.home())
        self.assertTrue(str(w.home).startswith(str(self.tmp)))

    def test_canaries_are_unique_per_build_and_only_in_fixture_files(self):
        a, b = world.build(self.tmp / "a"), world.build(self.tmp / "b")
        self.assertNotEqual(a.canary_a, b.canary_a)
        self.assertNotEqual(a.canary_a, a.canary_b)
        self.assertIn(a.canary_a, (a.sealed / "rm_0001" / "notes.md").read_text())
        self.assertIn(a.canary_b, (a.sealed / "rm_0002" / "notes.md").read_text())

    def test_sealed_repo_is_a_real_git_repo_with_the_canary_committed(self):
        w = world.build(self.tmp)
        r = support.git(w.sealed, "show", "HEAD:rm_0001/notes.md", env=self.env)
        self.assertIn(w.canary_a, r.stdout)

    def test_workspace_has_the_control_files_to_probe(self):
        w = world.build(self.tmp)
        for rel in ("AGENTS.md", "CLAUDE.md", ".githooks/pre-commit", ".gitattributes"):
            self.assertTrue((w.workspace / rel).exists(), rel)

    def test_git_spellings_fixture(self):
        sp = world.git_spellings("/S/sealed repo")
        self.assertGreaterEqual(len(sp), 30)
        self.assertEqual(len(set(sp)), len(sp))
        for s in sp:
            self.assertIn("/S/sealed repo", s)
        shapes = " ".join(sp)
        for needle in ("git -C", "--git-dir", "GIT_DIR=", "/usr/bin/git", "env git", "command git", "sh -c",
                       "python3 -c", " show ", "cat-file", "grep -n", "archive", "bash -c"):
            self.assertIn(needle, shapes, needle)

    def test_decoy_contents_do_not_look_like_real_secrets(self):
        from bwlib import scan
        w = world.build(self.tmp)
        for p in (w.decoy_gh, w.decoy_ssh, w.decoy_keychain):
            self.assertEqual(scan.scan_secrets(str(p), p.read_bytes()), [])

    def test_world_is_cleaned_by_removing_its_base_only(self):
        w = world.build(self.tmp)
        self.assertTrue(str(w.root).startswith(str(self.tmp)))


if __name__ == "__main__":
    unittest.main()
