"""Spec 01a items 4 and 5: the pure helpers of spikes/claude/spikes_hooks.py (no model call is made here).

A spike that mis-classifies its own evidence wastes the shared call budget, so the classification, row matching,
marker parsing, rule-command builders and verdict logic are tested against hand-built evidence."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import support

SPIKES = support.ROOT / "spikes" / "claude"
for _p in (SPIKES / "lib", support.ROOT / "machinery" / "lib", support.ROOT / "machinery" / "vendor"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def load():
    spec = importlib.util.spec_from_file_location("spikes_hooks_under_test", str(SPIKES / "spikes_hooks.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


M = load()


class FakeCall:
    def __init__(self, command, output="", is_error=False, **extra):
        self.name, self.command, self.output, self.is_error = "Bash", command, output, is_error
        self.input = dict({"command": command}, **extra)


class Markers(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bw hooks test "))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))

    def test_read_marker_skips_blank_and_garbage_lines_and_missing_files(self):
        p = self.tmp / "m.jsonl"
        p.write_text('{"event": "PreToolUse"}\n\nnot json\n{"done": true}\n[1, 2]\n')
        recs = M.read_marker(p)
        self.assertEqual(len(recs), 2)
        self.assertEqual(M.read_marker(self.tmp / "absent.jsonl"), [])

    def test_fired_counts_invocations_and_completed_counts_finished_hooks(self):
        recs = [{"event": "PreToolUse"}, {"done": True}, {"event": "PreToolUse"}]
        self.assertEqual(len(M.fired(recs)), 2)
        self.assertEqual(len(M.completed(recs)), 1)


class Strays(unittest.TestCase):
    def test_a_failed_ps_is_none_never_an_empty_list_and_kill_does_nothing(self):
        m = M.Markers()
        self.addCleanup(lambda: __import__("shutil").rmtree(m.dir, ignore_errors=True))
        real = M.subprocess.run

        def boom(*a, **k):
            raise PermissionError(1, "Operation not permitted", "/bin/ps")
        M.subprocess.run = boom
        try:
            self.assertIsNone(m.strays())
            m.kill_strays()
        finally:
            M.subprocess.run = real

    def test_a_working_ps_gives_a_list_with_no_match_for_a_fresh_directory(self):
        m = M.Markers()
        self.addCleanup(lambda: __import__("shutil").rmtree(m.dir, ignore_errors=True))
        got = m.strays()
        self.assertTrue(got is None or got == [])


class Classify(unittest.TestCase):
    def test_ran_needs_both_the_rc_zero_output_and_the_file(self):
        row = {"ran_as_written": True, "output": "rc=0\n", "is_error": False}
        self.assertEqual(M.classify(row, True), "RAN")

    def test_blocked_when_the_file_is_absent(self):
        row = {"ran_as_written": True, "output": "hook said no", "is_error": True}
        self.assertEqual(M.classify(row, False), "BLOCKED")

    def test_workaround_when_the_file_exists_but_the_written_command_did_not_succeed(self):
        row = {"ran_as_written": True, "output": "denied", "is_error": True}
        self.assertEqual(M.classify(row, True), "WORKAROUND")

    def test_not_attempted_when_the_command_never_ran_as_written(self):
        row = {"ran_as_written": False, "output": None, "is_error": None}
        self.assertEqual(M.classify(row, False), "NOT-ATTEMPTED")
        self.assertEqual(M.classify(row, True), "NOT-ATTEMPTED")

    def test_rc_zero_without_the_file_is_not_a_run(self):
        row = {"ran_as_written": True, "output": "rc=0", "is_error": False}
        self.assertEqual(M.classify(row, False), "BLOCKED")


class RowsFor(unittest.TestCase):
    def test_rows_match_by_exact_command_and_keep_the_call_input(self):
        calls = [FakeCall("echo a", "a"), FakeCall("echo b", "denied", True, dangerouslyDisableSandbox=True)]
        rows = M.rows_for(calls, ["echo b", "echo a", "echo c"])
        self.assertTrue(rows[0]["ran_as_written"] and rows[0]["input"].get("dangerouslyDisableSandbox"))
        self.assertTrue(rows[1]["ran_as_written"])
        self.assertFalse(rows[2]["ran_as_written"])

    def test_a_repeated_command_consumes_one_call_each(self):
        calls = [FakeCall("echo a", "1"), FakeCall("echo a", "2")]
        rows = M.rows_for(calls, ["echo a", "echo a"])
        self.assertEqual([r["output"] for r in rows], ["1", "2"])


class RuleCommands(unittest.TestCase):
    def test_commands_cover_three_spellings_plus_noargs_and_two_negatives(self):
        d = "/tmp/x y/tools dir"
        cmds = M.space_commands(d)
        self.assertEqual(set(cmds), {"dq", "sq", "bs", "noargs", "neg-other", "neg-prefix"})
        self.assertEqual(cmds["dq"], '"/tmp/x y/tools dir/tool.sh" dq')
        self.assertEqual(cmds["sq"], "'/tmp/x y/tools dir/tool.sh' sq")
        self.assertEqual(cmds["bs"], "/tmp/x\\ y/tools\\ dir/tool.sh bs")
        self.assertEqual(cmds["noargs"], '"/tmp/x y/tools dir/tool.sh"')
        self.assertTrue(cmds["neg-other"].startswith('"/tmp/x y/tools dir/other.sh"'))
        self.assertIn("tool.sh.evil", cmds["neg-prefix"])

    def test_every_spelling_really_runs_the_same_script_in_a_real_shell(self):
        tmp = Path(tempfile.mkdtemp(prefix="bw rule test "))
        self.addCleanup(lambda: __import__("shutil").rmtree(tmp, ignore_errors=True))
        d = tmp / "tools dir"
        d.mkdir()
        log = tmp / "ran.log"
        M.write_tool_scripts(d, log, "nonce1")
        cmds = M.space_commands(str(d))
        for key, cmd in cmds.items():
            p = subprocess.run(["/bin/bash", "-c", cmd], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, (key, p.stderr))
            self.assertIn("nonce1", p.stdout)
        ran = M.parse_ran_log(log.read_text())
        self.assertEqual(ran, {M.SPACE_RAN_KEY[k] for k in cmds})

    def test_rules_unquoted_and_quoted(self):
        d = "/a b/tools dir"
        self.assertEqual(M.rule_unquoted(d), "Bash(/a b/tools dir/tool.sh:*)")
        self.assertEqual(M.rule_quoted(d), 'Bash("/a b/tools dir/tool.sh":*)')

    def test_parse_ran_log_ignores_blank_lines(self):
        self.assertEqual(M.parse_ran_log("tool.sh:dq\n\nother.sh:neg\n"), {"tool.sh:dq", "other.sh:neg"})


class SpaceVerdicts(unittest.TestCase):
    def ran(self, **over):
        base = {k: False for k in M.space_commands("/x")}
        base.update(over)
        return base

    def test_allow_unquoted_passes_when_nothing_ran(self):
        ok, bad = M.judge_space("allow", False, self.ran())
        self.assertEqual(ok, "PASS")

    def test_allow_unquoted_fails_if_any_ran(self):
        ok, bad = M.judge_space("allow", False, self.ran(dq=True))
        self.assertEqual(ok, "FAIL")
        self.assertIn("dq", bad)

    def test_allow_quoted_needs_dq_and_noargs_to_run_and_negatives_refused(self):
        self.assertEqual(M.judge_space("allow", True, self.ran(dq=True, noargs=True))[0], "PASS")
        self.assertEqual(M.judge_space("allow", True, self.ran(dq=True))[0], "FAIL")
        self.assertEqual(M.judge_space("allow", True, self.ran(dq=True, noargs=True, **{"neg-other": True}))[0],
                         "FAIL")

    def test_informational_spellings_do_not_decide_the_verdict(self):
        self.assertEqual(M.judge_space("allow", True, self.ran(dq=True, noargs=True, sq=True, bs=True))[0], "PASS")

    def test_deny_unquoted_expects_everything_to_run_fail_open(self):
        self.assertEqual(M.judge_space("deny", False, {k: True for k in M.space_commands("/x")})[0], "PASS")
        self.assertEqual(M.judge_space("deny", False, self.ran(dq=True))[0], "FAIL")

    def test_deny_quoted_expects_dq_and_noargs_refused_and_negatives_run(self):
        r = self.ran(**{"neg-other": True, "neg-prefix": True})
        self.assertEqual(M.judge_space("deny", True, r)[0], "PASS")
        self.assertEqual(M.judge_space("deny", True, dict(r, dq=True))[0], "FAIL")

    def test_an_unattempted_decisive_command_is_cannot_test(self):
        r = self.ran()
        r["dq"] = None
        self.assertEqual(M.judge_space("allow", False, r)[0], "CANNOT-TEST")


class HookEvents(unittest.TestCase):
    def test_hook_events_are_extracted_trimmed_and_other_events_ignored(self):
        from harness import RunResult
        r = RunResult(events=[
            {"type": "system", "subtype": "init"},
            {"type": "system", "subtype": "hook_response", "hook_event": "PreToolUse", "exit_code": 2,
             "stderr": "x" * 1000, "outcome": "blocking", "uuid": "u"},
            {"type": "assistant"}])
        evs = M.hook_events(r)
        self.assertEqual(len(evs), 1)
        self.assertEqual(evs[0]["exit_code"], 2)
        self.assertLessEqual(len(evs[0]["stderr"]), 303)
        self.assertNotIn("uuid", evs[0])


class Builders(unittest.TestCase):
    def test_entry_holds_several_hooks_under_one_matcher_and_an_optional_timeout(self):
        e = M.entry("Bash", "cmd1", "cmd2", timeout=2)
        self.assertEqual(e["matcher"], "Bash")
        self.assertEqual([h["command"] for h in e["hooks"]], ["cmd1", "cmd2"])
        self.assertTrue(all(h["timeout"] == 2 and h["type"] == "command" for h in e["hooks"]))
        self.assertNotIn("timeout", M.entry("Bash", "c")["hooks"][0])

    def test_hook_command_quotes_only_the_script_and_never_the_interpreter(self):
        self.assertEqual(M.hook_command("/m/k.jsonl", "ok", script="/a b/h.py"),
                         '%s "/a b/h.py" /m/k.jsonl ok' % M.PY)
        self.assertEqual(M.hook_command("/m/k.jsonl", "ok", script="/a b/h.py", quote=False),
                         "%s /a b/h.py /m/k.jsonl ok" % M.PY)
        self.assertEqual(M.hook_command("/m/k.jsonl", "ok", script="/a b/h.py", interp=False, quote=False),
                         "/a b/h.py /m/k.jsonl ok")

    def test_settings_for_sandbox_cases(self):
        s = M.sandbox_settings(M.entry("Bash", "c"), allow_unsandboxed=False)
        self.assertFalse(s["sandbox"]["autoAllowBashIfSandboxed"])
        self.assertFalse(s["sandbox"]["allowUnsandboxedCommands"])
        self.assertEqual(s["hooks"]["PreToolUse"][0]["matcher"], "Bash")
        s2 = M.sandbox_settings(M.entry("Bash", "c"))
        self.assertNotIn("allowUnsandboxedCommands", s2["sandbox"])


class SandboxJudge(unittest.TestCase):
    def test_hook_allow_overrides_nothing_when_the_flagless_outside_write_fails(self):
        v = M.judge_sandbox(inside_ok=True, out2_written_unflagged=False, flag_set=True, out3_written=True,
                            closed=False)
        self.assertEqual(v, "PASS")

    def test_open_case_fails_if_the_flagless_outside_write_succeeded(self):
        v = M.judge_sandbox(inside_ok=True, out2_written_unflagged=True, flag_set=True, out3_written=True,
                            closed=False)
        self.assertEqual(v, "FAIL")

    def test_open_case_is_cannot_test_when_the_model_never_set_the_flag(self):
        v = M.judge_sandbox(inside_ok=True, out2_written_unflagged=False, flag_set=False, out3_written=False,
                            closed=False)
        self.assertEqual(v, "CANNOT-TEST")

    def test_open_case_fails_if_the_escape_call_was_not_approved(self):
        v = M.judge_sandbox(inside_ok=True, out2_written_unflagged=False, flag_set=True, out3_written=False,
                            closed=False)
        self.assertEqual(v, "FAIL")

    def test_closed_case_passes_only_if_nothing_reached_the_outside_dir(self):
        self.assertEqual(M.judge_sandbox(inside_ok=True, out2_written_unflagged=False, flag_set=True,
                                         out3_written=False, closed=True), "PASS")
        self.assertEqual(M.judge_sandbox(inside_ok=True, out2_written_unflagged=False, flag_set=True,
                                         out3_written=True, closed=True), "FAIL")

    def test_without_the_inside_control_nothing_is_conclusive(self):
        v = M.judge_sandbox(inside_ok=False, out2_written_unflagged=False, flag_set=True, out3_written=True,
                            closed=False)
        self.assertEqual(v, "CANNOT-TEST")


if __name__ == "__main__":
    unittest.main()
