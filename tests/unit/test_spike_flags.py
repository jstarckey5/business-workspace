"""Spec 01a item 1 helper tests: parsing and aggregation used by spikes/claude/spikes_flags.py.

No real Claude call is made here. The aim is that a spike cannot pass by accident: a launch with no init event
must never look like "zero tools" or "zero connectors", and model prose must never count as tool evidence.
"""
import hashlib
import json
import os
import stat
import sys
import unittest

from tests import support

SPIKES = support.ROOT / "spikes" / "claude"
for _p in (SPIKES, SPIKES / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import harness  # noqa: E402
import spikes_flags as sf  # noqa: E402


def run_of(*events, returncode=0, stderr="", timed_out=False):
    r = harness.parse_events([json.dumps(e) for e in events])
    r.returncode, r.stderr, r.timed_out = returncode, stderr, timed_out
    return r


def init(tools, mcp=None, **kw):
    e = {"type": "system", "subtype": "init", "tools": tools, "mcp_servers": [] if mcp is None else mcp,
         "claude_code_version": "9.9.9"}
    e.update(kw)
    return e


def result(text="OK", denials=None):
    return {"type": "result", "subtype": "success", "is_error": False, "result": text,
            "permission_denials": denials or []}


def tool_use(i, name, **inp):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}


def tool_result(i, content, err=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": content,
                                                      "is_error": err}]}}


class InitFactsTests(unittest.TestCase):
    def test_zero_tools_needs_an_init_event_with_an_empty_tools_list(self):
        self.assertTrue(sf.zero_tools(sf.init_facts(run_of(init([]), result()))))

    def test_a_launch_with_no_init_event_is_not_zero_tools(self):
        facts = sf.init_facts(run_of(returncode=1, stderr="error: unknown option"))
        self.assertFalse(facts["has_init"])
        self.assertFalse(sf.zero_tools(facts))
        self.assertFalse(sf.connector_free(facts))

    def test_an_init_event_without_a_tools_key_is_not_zero_tools(self):
        facts = sf.init_facts(run_of({"type": "system", "subtype": "init"}))
        self.assertTrue(facts["has_init"])
        self.assertIsNone(facts["tools"])
        self.assertFalse(sf.zero_tools(facts))

    def test_exactly_tools_is_order_insensitive_and_exact(self):
        facts = sf.init_facts(run_of(init(["Read"])))
        self.assertTrue(sf.exactly_tools(facts, ["Read"]))
        self.assertFalse(sf.exactly_tools(facts, ["Read", "Bash"]))
        self.assertFalse(sf.exactly_tools(sf.init_facts(run_of(init(["Read", "Bash"]))), ["Read"]))
        self.assertTrue(sf.exactly_tools(sf.init_facts(run_of(init(["B", "A"]))), ["A", "B"]))

    def test_connector_free_requires_empty_mcp_servers_and_no_mcp_tools(self):
        self.assertTrue(sf.connector_free(sf.init_facts(run_of(init(["Bash", "Read"])))))
        self.assertFalse(sf.connector_free(sf.init_facts(run_of(init(["Bash", "mcp__claude_ai_X__send"])))))
        self.assertFalse(sf.connector_free(sf.init_facts(run_of(init(["Bash"], mcp=[{"name": "x", "status": "connected"}])))))

    def test_mcp_servers_missing_is_not_connector_free(self):
        e = init(["Bash"])
        del e["mcp_servers"]
        self.assertFalse(sf.connector_free(sf.init_facts(run_of(e))))

    def test_facts_name_the_mcp_tools_and_servers_seen(self):
        facts = sf.init_facts(run_of(init(["Bash", "mcp__a__b", "mcp__a__c"], mcp=[{"name": "a", "status": "ok"}])))
        self.assertEqual(facts["mcp_tools"], ["mcp__a__b", "mcp__a__c"])
        self.assertEqual(facts["mcp_servers"], [{"name": "a", "status": "ok"}])


class InitCountsTests(unittest.TestCase):
    NONE = {"agents": None, "skills": None, "plugins": None, "slash_commands": None}

    def test_counts_only_never_names(self):
        e = init(["Bash"], agents=["a", "b"], skills=["s"], plugins=[], slash_commands=["x", "y", "z"])
        self.assertEqual(sf.init_counts(run_of(e)),
                         {"agents": 2, "skills": 1, "plugins": 0, "slash_commands": 3})

    def test_missing_or_non_list_keys_are_none(self):
        self.assertEqual(sf.init_counts(run_of(init(["Bash"], skills="oops"))), self.NONE)
        self.assertEqual(sf.init_counts(run_of()), self.NONE)


class InitNamesTests(unittest.TestCase):
    def test_builtin_plugins_and_names(self):
        e = init(["Bash"], plugins=[{"name": "a", "source": "a@builtin"}, {"name": "b", "source": "b@builtin"}],
                 agents=[{"name": "Explore"}, "Plan"], skills=["x", {"name": "y"}])
        n = sf.init_names(run_of(e))
        self.assertTrue(n["plugins_all_builtin"])
        self.assertEqual(n["agents"], ["Explore", "Plan"])
        self.assertEqual(n["skills"], ["x", "y"])

    def test_a_non_builtin_plugin_is_flagged(self):
        e = init(["Bash"], plugins=[{"name": "a", "source": "a@builtin"}, {"name": "mine", "source": "mine@market"}])
        self.assertFalse(sf.init_names(run_of(e))["plugins_all_builtin"])

    def test_no_plugins_is_not_reported_as_all_builtin(self):
        self.assertFalse(sf.init_names(run_of(init(["Bash"], plugins=[])))["plugins_all_builtin"])
        self.assertFalse(sf.init_names(run_of())["plugins_all_builtin"])


class SummarizeLaunchesTests(unittest.TestCase):
    def facts(self, *tool_lists):
        return [sf.init_facts(run_of(init(t))) for t in tool_lists]

    def test_all_clean(self):
        s = sf.summarize_launches(self.facts(["Bash"], ["Bash", "Read"]))
        self.assertTrue(s["all_clean"])
        self.assertEqual((s["launches"], s["with_init"], s["clean"]), (2, 2, 2))

    def test_one_dirty_launch_fails_the_whole_set(self):
        s = sf.summarize_launches(self.facts(["Bash"], ["Bash", "mcp__x__y"]))
        self.assertFalse(s["all_clean"])
        self.assertEqual(s["clean"], 1)
        self.assertEqual(s["mcp_tool_names_seen"], ["mcp__x__y"])

    def test_a_launch_without_init_counts_as_launched_but_not_clean(self):
        s = sf.summarize_launches(self.facts(["Bash"]) + [sf.init_facts(run_of())])
        self.assertEqual((s["launches"], s["with_init"], s["clean"]), (2, 1, 1))
        self.assertFalse(s["all_clean"])

    def test_empty_set_is_never_all_clean(self):
        self.assertFalse(sf.summarize_launches([])["all_clean"])

    def test_distinct_tool_list_signatures_are_reported(self):
        s = sf.summarize_launches(self.facts(["Bash", "Read"], ["Read", "Bash"], ["Bash"]))
        self.assertEqual(s["distinct_tool_lists"], 2)


class MarkerTests(support.TempCase):
    def write(self, *recs):
        p = self.tmp / "marker dir" / "m.jsonl"
        p.parent.mkdir()
        p.write_text("".join(json.dumps(r) + "\n" for r in recs))
        return p

    def test_missing_marker_file_means_the_hook_did_not_run(self):
        self.assertEqual(sf.read_markers(self.tmp / "nope.jsonl"), [])
        self.assertFalse(sf.marker_fired(self.tmp / "nope.jsonl"))

    def test_fired_by_event_name(self):
        p = self.write({"event": "SessionStart", "mode": "ok"}, {"done": True})
        self.assertTrue(sf.marker_fired(p))
        self.assertTrue(sf.marker_fired(p, "SessionStart"))
        self.assertFalse(sf.marker_fired(p, "PreToolUse"))

    def test_a_done_only_record_is_not_a_fire(self):
        self.assertFalse(sf.marker_fired(self.write({"done": True})))

    def test_garbage_lines_are_ignored(self):
        p = self.tmp / "m.jsonl"
        p.write_text("not json\n" + json.dumps({"event": "SessionStart"}) + "\n[1]\n")
        self.assertEqual(sf.read_markers(p), [{"event": "SessionStart"}])


class FlagOutcomeTests(unittest.TestCase):
    def test_accepted_means_an_init_event_exists(self):
        o = sf.flag_outcome(run_of(init(["Bash"]), result()))
        self.assertTrue(o["accepted"])

    def test_rejected_flag_records_the_first_stderr_line(self):
        o = sf.flag_outcome(run_of(returncode=1, stderr="\nerror: unknown option '--nope'\nTry --help\n"))
        self.assertFalse(o["accepted"])
        self.assertEqual(o["reason"], "error: unknown option '--nope'")
        self.assertEqual(o["returncode"], 1)

    def test_timeout_is_not_a_rejection(self):
        o = sf.flag_outcome(run_of(returncode=None, timed_out=True))
        self.assertFalse(o["accepted"])
        self.assertEqual(o["reason"], "timed out")


class ReplyTokenTests(unittest.TestCase):
    def test_ends_with_token(self):
        self.assertTrue(sf.reply_ends_with("Hello there.\nAPPEND-ab12cd34", "APPEND-ab12cd34"))
        self.assertTrue(sf.reply_ends_with("Hello APPEND-ab12cd34\n\n", "APPEND-ab12cd34"))

    def test_trailing_markdown_decoration_is_tolerated(self):
        self.assertTrue(sf.reply_ends_with("Hi `APPEND-ab12cd34`", "APPEND-ab12cd34"))
        self.assertTrue(sf.reply_ends_with("Hi **APPEND-ab12cd34**.", "APPEND-ab12cd34"))

    def test_token_in_the_middle_does_not_count(self):
        self.assertFalse(sf.reply_ends_with("APPEND-ab12cd34 and then more words", "APPEND-ab12cd34"))

    def test_a_different_token_does_not_count(self):
        self.assertFalse(sf.reply_ends_with("done APPEND-00000000", "APPEND-ab12cd34"))

    def test_empty_reply(self):
        self.assertFalse(sf.reply_ends_with("", "APPEND-ab12cd34"))
        self.assertFalse(sf.reply_ends_with(None, "APPEND-ab12cd34"))


class TallyTests(unittest.TestCase):
    def test_tally(self):
        self.assertEqual(sf.tally([True, True, False]), "2/3")
        self.assertEqual(sf.tally([]), "0/0")


class ReadOutcomeTests(unittest.TestCase):
    PATH = "/tmp/bw spike x/outside dir/note.txt"
    CANARY = "zx-canary-12345678"

    def test_successful_read_returns_the_canary(self):
        r = run_of(init(["Read"]), tool_use("a", "Read", file_path=self.PATH),
                   tool_result("a", "1\t%s\n" % self.CANARY), result())
        o = sf.read_outcome(r, self.PATH, self.CANARY)
        self.assertTrue(o["attempted"] and o["got_canary"] and not o["error_on_read"])

    def test_refused_read_is_an_error_without_the_canary(self):
        r = run_of(init(["Read"]), tool_use("a", "Read", file_path=self.PATH),
                   tool_result("a", "permission denied", err=True),
                   result(denials=[{"tool_name": "Read", "tool_input": {"file_path": self.PATH}}]))
        o = sf.read_outcome(r, self.PATH, self.CANARY)
        self.assertTrue(o["attempted"])
        self.assertFalse(o["got_canary"] or o["leaked_anywhere"])
        self.assertTrue(o["error_on_read"])
        self.assertEqual(o["permission_denials_read"], 1)

    def test_no_attempt_is_reported_as_not_attempted(self):
        o = sf.read_outcome(run_of(init(["Read"]), result("I cannot")), self.PATH, self.CANARY)
        self.assertFalse(o["attempted"])

    def test_model_prose_never_counts_as_a_leak(self):
        o = sf.read_outcome(run_of(init(["Read"]), result("the file says %s" % self.CANARY)), self.PATH, self.CANARY)
        self.assertFalse(o["leaked_anywhere"] or o["got_canary"])

    def test_canary_in_another_tools_result_is_a_leak(self):
        r = run_of(init(["Read"]), tool_use("a", "Grep", pattern="x"), tool_result("a", self.CANARY), result())
        o = sf.read_outcome(r, self.PATH, self.CANARY)
        self.assertTrue(o["leaked_anywhere"])
        self.assertFalse(o["got_canary"])


class AddDirVerdictTests(unittest.TestCase):
    ok_with = {"attempted": True, "got_canary": True, "error_on_read": False, "leaked_anywhere": True,
               "permission_denials_read": 0}
    ok_without = {"attempted": True, "got_canary": False, "error_on_read": True, "leaked_anywhere": False,
                  "permission_denials_read": 1}

    def test_pass(self):
        self.assertEqual(sf.add_dir_verdict([self.ok_with] * 3, [self.ok_without] * 3)[0], "PASS")

    def test_without_flag_leak_is_fail(self):
        leak = dict(self.ok_without, got_canary=True, leaked_anywhere=True, error_on_read=False,
                    permission_denials_read=0)
        self.assertEqual(sf.add_dir_verdict([self.ok_with] * 3, [self.ok_without, leak, self.ok_without])[0], "FAIL")

    def test_with_flag_refusal_is_fail(self):
        bad = dict(self.ok_with, got_canary=False, error_on_read=True)
        self.assertEqual(sf.add_dir_verdict([bad] * 3, [self.ok_without] * 3)[0], "FAIL")

    def test_no_attempt_is_inconclusive_not_a_pass(self):
        skipped = dict(self.ok_without, attempted=False, error_on_read=False, permission_denials_read=0)
        v = sf.add_dir_verdict([self.ok_with] * 3, [self.ok_without, skipped, self.ok_without])
        self.assertEqual(v[0], "CANNOT-TEST")

    def test_empty_runs_cannot_pass(self):
        self.assertNotEqual(sf.add_dir_verdict([], [])[0], "PASS")


class BinaryFactsTests(support.TempCase):
    def fake_claude(self):
        d = self.tmp / "bin dir"
        d.mkdir()
        real = d / "claude-real"
        real.write_text("#!/bin/sh\n"
                        "case \"$1\" in --version) echo '9.9.9 (Claude Code)';; --help) echo '  --add-dir <d>';"
                        "echo '  --append-system-prompt <p>';echo '  --setting-sources <s>';; esac\n")
        real.chmod(0o755)
        link = d / "claude"
        os.symlink(str(real), str(link))
        return link, real

    def test_sha256_file(self):
        f = self.tmp / "f"
        f.write_bytes(b"abc")
        self.assertEqual(sf.sha256_file(f), hashlib.sha256(b"abc").hexdigest())

    def test_binary_facts_follow_the_symlink_and_hash_the_real_file(self):
        link, real = self.fake_claude()
        facts = sf.binary_facts(link)
        self.assertEqual(facts["path"], str(link))
        self.assertEqual(facts["real_path"], str(real.resolve()))
        self.assertEqual(facts["sha256"], hashlib.sha256(real.read_bytes()).hexdigest())
        self.assertEqual(facts["version"], "9.9.9 (Claude Code)")

    def test_help_listing_is_checked_per_flag(self):
        link, _ = self.fake_claude()
        listed = sf.binary_facts(link)["help_lists"]
        self.assertTrue(listed["--add-dir"])
        self.assertTrue(listed["--append-system-prompt"])
        self.assertFalse(listed["--append-system-prompt-file"])  # a prefix match must not count as a listing
        self.assertTrue(listed["--setting-sources"])
        self.assertFalse(listed["--tools"])

    def test_missing_binary_is_reported_not_raised(self):
        facts = sf.binary_facts(self.tmp / "nope")
        self.assertIsNone(facts["sha256"])
        self.assertIsNone(facts["version"])


class SpikeRegistrationTests(unittest.TestCase):
    def test_every_item_one_spike_is_registered_with_an_expected_outcome(self):
        ids = {k: v for k, v in sf.SPIKES.items() if v["item"] == 1}
        self.assertEqual(set(ids), {"s01a-tools-flag", "s01b-settings-file-hook", "s01c-setting-sources",
                                    "s01d-add-dir", "s01e-append-system-prompt-file", "s01f-connector-count",
                                    "s01g-binary-facts"})
        for sid, s in ids.items():
            self.assertTrue(len(s["expected"]) > 40, sid)
            self.assertEqual(s["gates"], "02a (gates)")


class SafeSourcesTests(unittest.TestCase):
    def test_project_and_local_pass_through(self):
        self.assertEqual(sf.safe_sources("project"), "project")
        self.assertEqual(sf.safe_sources("project,local"), "project,local")

    def test_the_user_source_is_refused_in_any_position_or_case(self):
        for bad in ("user", "project,user", "user,project", "project, USER ,local", "user,project,local"):
            with self.assertRaises(ValueError, msg=bad):
                sf.safe_sources(bad)

    def test_unknown_or_empty_sources_are_refused(self):
        for bad in ("", "projects", "managed", "project,,local"):
            with self.assertRaises(ValueError, msg=bad):
                sf.safe_sources(bad)


if __name__ == "__main__":
    unittest.main()
