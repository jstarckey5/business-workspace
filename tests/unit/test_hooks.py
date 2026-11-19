"""Spec 04b / T4: the agent hooks (UserPromptSubmit warn-only, Stop block with a ceiling) and their PER-EVENT CRASH POLICY.

ADR 0003: never print `allow`; a guard must catch every exception; an uncaught Python exception is exit 1 and python exits 2
when it cannot open its script, and exit 2 on these events has effects other than on PreToolUse. So here: every entry point
returns exit 0 whatever happens; Stop leaves a BLOCKED record when it crashes; UserPromptSubmit logs and continues. Process
level tests run the real scripts."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support
from bwlib import hooks

SCRIPTS = support.ROOT / "machinery" / "hooks"
NAMES = ["Zebra Holdings", "zebraholdings.invalid", "zx-canary-1a2b3c4d"]


def pw(event, names=NAMES):
    return hooks.prompt_warn(event, lambda: list(names))


class PromptWarnTests(unittest.TestCase):
    def test_a_restricted_name_in_the_prompt_warns_without_naming_anything(self):
        out = pw({"prompt": "please summarise the Zebra Holdings Ltd call", "permission_mode": "dontAsk"})
        self.assertEqual(list(out), ["systemMessage"])
        self.assertIn("restricted identifier", out["systemMessage"])
        for leak in ("Zebra", "zebra", "Holdings", "rm_"):
            self.assertNotIn(leak, out["systemMessage"])

    def test_matching_is_over_squashed_characters_so_separators_case_accents_and_zero_width_do_not_hide_a_name(self):
        for prompt in ("Z e b r a  Holdings", "ZEBRA-HOLDINGS-LTD", "zébra hólding​s", "zebra_holdings", "ZeBrAhOlDiNgSltd",
                       "mail me at ops@zebraholdings.invalid", "id zx-canary-1a2b3c4d here"):
            self.assertIsNotNone(pw({"prompt": prompt, "permission_mode": "dontAsk"}), prompt)

    def test_an_ordinary_prompt_and_a_short_alias_do_not_warn(self):
        self.assertIsNone(pw({"prompt": "write the status report for the week", "permission_mode": "dontAsk"}))
        self.assertIsNone(pw({"prompt": "the zoo was nice", "permission_mode": "dontAsk"}, names=["Zoo", "ab"]))

    def test_a_permission_mode_other_than_dontask_warns(self):
        for mode in ("default", "acceptEdits", "plan", "bypassPermissions"):
            out = pw({"prompt": "hello", "permission_mode": mode})
            self.assertIn("permission mode", out["systemMessage"], mode)
        self.assertIsNone(pw({"prompt": "hello"}))                       # no mode given: nothing to say
        self.assertIsNone(pw({"prompt": "hello", "permission_mode": "dontAsk"}))

    def test_outside_a_room_the_permission_mode_is_not_warned_about_but_a_restricted_name_still_is(self):
        """CR-23: `mode_check` is False for an open session; the identifier warning is not part of the wall."""
        for mode in ("default", "acceptEdits", "plan", "bypassPermissions", "dontAsk"):
            self.assertIsNone(hooks.prompt_warn({"prompt": "hello", "permission_mode": mode}, lambda: list(NAMES), False), mode)
        out = hooks.prompt_warn({"prompt": "about Zebra Holdings", "permission_mode": "default"}, lambda: list(NAMES), False)
        self.assertIn("restricted identifier", out["systemMessage"])
        self.assertNotIn("permission mode", out["systemMessage"])

    def test_both_warnings_arrive_in_one_message(self):
        out = pw({"prompt": "about Zebra Holdings", "permission_mode": "default"})
        self.assertIn("restricted identifier", out["systemMessage"])
        self.assertIn("permission mode", out["systemMessage"])

    def test_names_that_cannot_be_read_say_so_generically_and_do_not_crash(self):
        def boom():
            raise RuntimeError("sealed registry unreadable: Zebra")
        out = hooks.prompt_warn({"prompt": "hello", "permission_mode": "dontAsk"}, boom)
        self.assertIn("could not be checked", out["systemMessage"])
        self.assertNotIn("Zebra", out["systemMessage"])

    def test_it_never_blocks_never_allows_and_never_adds_context_for_the_model(self):
        out = pw({"prompt": "Zebra Holdings", "permission_mode": "default"})
        self.assertEqual(set(out), {"systemMessage"})


class RoomScopeTests(support.TempCase):
    """CR-23: `hooks.run` asks whether the prompt is in a client room before it warns about the permission mode."""

    def run_prompt(self, event, room_fn=None, **kw):
        return hooks.run("UserPromptSubmit", json.dumps(dict({"prompt": "hello", "permission_mode": "default"}, **event)),
                         state_dir=self.tmp / "st", names_fn=lambda: [], context_fn=lambda e, s: None, room_fn=room_fn, **kw)

    def test_the_injected_answer_decides(self):
        self.assertIn("permission mode", self.run_prompt({}, room_fn=lambda e, s: True)[1])
        self.assertEqual(self.run_prompt({}, room_fn=lambda e, s: False), (0, ""))

    def test_a_scope_check_that_crashes_says_nothing_about_the_mode(self):
        def boom(e, s):
            raise RuntimeError("x")
        self.assertEqual(self.run_prompt({}, room_fn=boom), (0, ""))

    def test_by_default_a_room_started_by_hand_gets_no_permission_mode_warning(self):
        """2026-11-18 (a room is entered by `cd`): no launcher record means no `dontAsk` design to warn about, in the room folder or
        below it; only a launcher-registered room session (test_a_launcher_record_decides_before_the_folder_does) is warned."""
        from tests import recfix
        room = recfix.container(self.tmp / "sealed repo" / "rm_0001", "room")
        (room / "records" / "deep" / "er").mkdir(parents=True)
        for cwd in (room, room / "records", room / "records" / "deep" / "er"):
            self.assertEqual(self.run_prompt({"cwd": str(cwd)}), (0, ""), cwd)

    def test_by_default_no_marker_a_non_room_marker_a_relative_or_missing_folder_is_not_a_room(self):
        from tests import recfix
        piece = recfix.container(self.tmp / "piece", "outreach")
        for ev in ({}, {"cwd": str(self.tmp)}, {"cwd": str(piece)}, {"cwd": "relative/dir"}, {"cwd": 5}, {"cwd": str(self.tmp / "nope")}):
            self.assertEqual(self.run_prompt(ev), (0, ""), ev)

    def test_a_launcher_record_decides_before_the_folder_does(self):
        from tests import recfix
        from bwlib import ctxhook
        room = recfix.container(self.tmp / "r" / "rm_0001", "room")
        orig = ctxhook.resolve_session
        try:
            ctxhook.resolve_session = lambda state, *a, **k: {"profile": "free", "cwd": "/x"}
            self.assertEqual(self.run_prompt({"cwd": str(room)}), (0, ""))
            ctxhook.resolve_session = lambda state, *a, **k: {"profile": "room", "cwd": str(room)}
            self.assertIn("permission mode", self.run_prompt({"cwd": str(self.tmp)})[1])
        finally:
            ctxhook.resolve_session = orig


class StopGuardTests(support.TempCase):
    def event(self, **kw):
        e = {"hook_event_name": "Stop", "session_id": "sess-1", "cwd": "/somewhere", "stop_hook_active": False}
        e.update(kw)
        return e

    def test_records_that_validate_do_not_block(self):
        self.assertIsNone(hooks.stop_guard(self.event(), self.tmp, lambda cwd: 0))

    def test_invalid_records_block_done_with_a_decision_block_not_an_allow(self):
        out = hooks.stop_guard(self.event(), self.tmp, lambda cwd: 3)
        self.assertEqual(out["decision"], "block")
        self.assertIn("engctl validate", out["reason"])
        self.assertIn("3", out["reason"])

    def test_at_most_two_blocks_per_session_then_it_lets_the_session_finish(self):
        results = [hooks.stop_guard(self.event(), self.tmp, lambda cwd: 1) for _ in range(4)]
        self.assertEqual([bool(r) for r in results], [True, True, False, False])
        other = hooks.stop_guard(self.event(session_id="sess-2"), self.tmp, lambda cwd: 1)
        self.assertEqual(other["decision"], "block")                       # the counter is per session

    def test_it_never_blocks_when_the_stop_hook_is_already_active(self):
        self.assertIsNone(hooks.stop_guard(self.event(stop_hook_active=True), self.tmp, lambda cwd: 5))

    def test_a_missing_or_relative_cwd_means_no_conditions(self):
        for cwd in (None, "", "relative/path", 5):
            self.assertIsNone(hooks.stop_guard(self.event(cwd=cwd), self.tmp, lambda c: 9), cwd)

    def test_a_hostile_session_id_cannot_choose_the_counter_file(self):
        for sid in ("../../etc/x", "a/b", "x" * 100, "", None, 7):
            hooks.stop_guard(self.event(session_id=sid), self.tmp, lambda cwd: 1)
        names = sorted(p.name for p in (self.tmp / "hooks").iterdir())
        self.assertTrue(all(n == "stop-unknown.count" for n in names), names)

    def test_the_real_validator_counts_blocking_errors_in_a_container_and_nothing_elsewhere(self):
        from tests import recfix
        room = recfix.container(self.tmp / "room dir" / "rm_0001", "room")
        self.assertEqual(hooks._validation_errors(str(room)), 0)
        (room / "records" / "tasks").mkdir(parents=True)
        (room / "records" / "tasks" / "tk_00000001.json").write_text("{broken")
        self.assertEqual(hooks._validation_errors(str(room)), 1)
        self.assertEqual(hooks._validation_errors(str(self.tmp)), 0)  # not a container


class CrashPolicyTests(support.TempCase):
    """T4: per-event crash policy, injected in-process."""

    def test_stop_crash_exits_zero_and_leaves_a_blocked_record_without_content(self):
        def boom(cwd):
            raise RuntimeError("secret detail: Zebra Holdings")
        code, out = hooks.run("Stop", json.dumps({"cwd": "/x", "session_id": "s"}), state_dir=self.tmp, problems_fn=boom)
        self.assertEqual((code, out), (0, ""))
        line = json.loads((self.tmp / "hooks" / "blocked.jsonl").read_text().splitlines()[-1])
        self.assertEqual((line["event"], line["code"], line["error"]), ("Stop", "internal-error", "RuntimeError"))
        self.assertNotIn("Zebra", json.dumps(line))
        self.assertEqual(os.stat(self.tmp / "hooks" / "blocked.jsonl").st_mode & 0o777, 0o600)

    def test_prompt_crash_logs_and_continues_with_no_output_and_no_blocked_record(self):
        def boom():
            raise MemoryError("x")
        code, out = hooks.run("UserPromptSubmit", json.dumps({"prompt": "hi", "permission_mode": "dontAsk"}),
                              state_dir=self.tmp, names_fn=lambda: (_ for _ in ()).throw(MemoryError("x")))
        self.assertEqual(code, 0)  # the names failure is a generic warning, not a crash
        code, out = hooks.run("UserPromptSubmit", "{not json", state_dir=self.tmp)
        self.assertEqual((code, out), (0, ""))
        self.assertTrue((self.tmp / "hooks" / "errors.jsonl").exists())
        self.assertFalse((self.tmp / "hooks" / "blocked.jsonl").exists())

    def test_whatever_the_input_the_exit_code_is_zero_and_never_two(self):
        bad = ["", "   ", "{", "[]", "null", "5", '"text"', "\xff\xfe", "{" * 5000, json.dumps({"prompt": 5}),
               json.dumps({"prompt": "x" * 300000}), json.dumps({"stop_hook_active": "yes"})]
        for event in ("Stop", "UserPromptSubmit", "SomethingElse"):
            for text in bad:
                code, out = hooks.run(event, text, state_dir=self.tmp, names_fn=lambda: ["Zebra Holdings"],
                                      problems_fn=lambda cwd: 0)
                self.assertEqual(code, 0, (event, text[:20]))

    def test_an_unwritable_state_directory_still_exits_zero(self):
        f = self.tmp / "a file"
        f.write_text("x")
        code, out = hooks.run("Stop", "{bad", state_dir=f / "inside")
        self.assertEqual((code, out), (0, ""))

    def test_the_marker_proves_each_event_and_changes_nothing_else(self):
        marker = self.tmp / "marker file"
        for event in ("UserPromptSubmit", "Stop"):
            hooks.run(event, "{}", state_dir=self.tmp, environ={"BW_HOOK_MARKER": str(marker)},
                      names_fn=lambda: [], problems_fn=lambda c: 0)
        self.assertEqual(marker.read_text().splitlines(), ["UserPromptSubmit fired", "Stop fired"])
        hooks.run("Stop", "{}", state_dir=self.tmp, environ={}, problems_fn=lambda c: 0)
        self.assertEqual(len(marker.read_text().splitlines()), 2)

    def test_every_output_has_only_the_allowed_keys_and_never_an_allow(self):
        outs = []
        for ev in ({"prompt": "Zebra Holdings", "permission_mode": "default"}, {"prompt": "x", "permission_mode": "dontAsk"}):
            outs.append(hooks.prompt_warn(ev, lambda: ["Zebra Holdings"]))
        outs.append(hooks.stop_guard({"cwd": "/x", "session_id": "s"}, self.tmp, lambda c: 1))
        for o in filter(None, outs):
            self.assertTrue(set(o) <= {"systemMessage", "decision", "reason"})
            self.assertNotIn("allow", json.dumps(o).lower())
            self.assertNotIn("permissionDecision", json.dumps(o))


class SourceScanTests(unittest.TestCase):
    """N1 (ADR 0003): no generated hook and no hook script may print an allow decision."""

    def test_no_hook_source_can_print_a_permission_decision_or_an_allow(self):
        for f in [SCRIPTS / "prompt_warn.py", SCRIPTS / "stop_guard.py",
                  support.ROOT / "machinery" / "lib" / "bwlib" / "hooks.py"]:
            text = f.read_text()
            for line in text.splitlines():
                code = line.split("#")[0]
                self.assertNotRegex(code, r"""["']allow["']""", (f.name, line))
                self.assertNotRegex(code, r"""["']ask["']""", (f.name, line))
                self.assertNotRegex(code, r"""["']permissionDecision["']""", (f.name, line))

    def test_the_scripts_never_exit_with_a_variable_status(self):
        for f in (SCRIPTS / "prompt_warn.py", SCRIPTS / "stop_guard.py"):
            exits = [l.strip() for l in f.read_text().splitlines() if "sys.exit" in l]
            self.assertEqual(exits, ["sys.exit(0)"], f.name)


class ScriptProcessTests(support.TempCase):
    """The real scripts as processes: `"<python>" -I "<script>"`, from a folder whose path contains a space."""

    def run_script(self, name, stdin, extra_env=None, script=None, shell=False):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir"), "BW_STATE_DIR": str(self.tmp / "bw state"),
               "BW_CONFIG_DIR": str(self.tmp / "bw config"), "LC_ALL": "C"}
        (self.tmp / "home dir").mkdir(exist_ok=True)
        env.update(extra_env or {})
        script = script or (SCRIPTS / name)
        if shell:
            cmd = '"%s" -I "%s" || exit 0' % (sys.executable, script)
            return subprocess.run(["/bin/sh", "-c", cmd], input=stdin, capture_output=True, text=True, env=env, timeout=60)
        return subprocess.run([sys.executable, "-I", str(script)], input=stdin, capture_output=True, text=True, env=env,
                              timeout=60)

    def blocked(self):
        f = self.tmp / "bw state" / "hooks" / "blocked.jsonl"
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []

    def test_both_scripts_exit_zero_on_garbage_and_on_nothing(self):
        for name in ("prompt_warn.py", "stop_guard.py"):
            for stdin in ("", "not json", '{"prompt": 1}', "\x00\x01"):
                r = self.run_script(name, stdin)
                self.assertEqual(r.returncode, 0, (name, stdin, r.stderr))

    def test_stop_garbage_leaves_a_blocked_record_and_prompt_garbage_does_not(self):
        self.run_script("stop_guard.py", "not json")
        self.assertEqual([b["code"] for b in self.blocked()], ["internal-error"])
        self.run_script("prompt_warn.py", "not json")
        self.assertEqual(len(self.blocked()), 1)

    def room_dir(self):
        from tests import recfix
        return recfix.container(self.tmp / "room dir" / "rm_0001", "room")

    def test_a_prompt_in_a_room_started_by_hand_gets_no_permission_mode_warning_through_the_real_script(self):
        room = self.room_dir()
        (room / "records").mkdir(exist_ok=True)
        for cwd in (room, room / "records"):                                  # the room folder or one inside it
            r = self.run_script("prompt_warn.py", json.dumps({"prompt": "hello", "permission_mode": "default", "cwd": str(cwd)}))
            self.assertEqual(r.returncode, 0)
            self.assertNotIn("permission mode", r.stdout)

    def test_a_prompt_outside_a_room_gets_no_permission_mode_warning_through_the_real_script(self):
        """CR-23: a session that is not in a client room is a normal tab; there is no `dontAsk` to warn about."""
        from tests import recfix
        crm = recfix.container(self.tmp / "crm dir", "crm")
        for cwd in (self.tmp, crm, None):
            ev = {"prompt": "hello", "permission_mode": "default"}
            if cwd is not None:
                ev["cwd"] = str(cwd)
            r = self.run_script("prompt_warn.py", json.dumps(ev))
            self.assertEqual(r.returncode, 0, cwd)
            self.assertNotIn("permission mode", r.stdout, cwd)

    def broken_record(self, root):
        (root / "records" / "handoffs").mkdir(parents=True)                     # a record type every container kind holds
        (root / "records" / "handoffs" / "ho_00000001.json").write_text("{broken")
        return root

    def test_the_real_validator_is_for_a_client_room_alone_and_counts_nothing_in_the_crm_or_outreach(self):
        """CR-23 (handoff item 14): the Stop guard means something only inside a client room. Even if the hook were
        wired into some other folder (a copied settings file), a CRM or outreach container with a broken record must
        neither count an error nor block "done"."""
        from tests import recfix
        from bwlib import container, records
        for kind in ("crm", "outreach"):
            root = self.broken_record(recfix.container(self.tmp / ("%s dir" % kind), kind))
            info = container.read(root)
            self.assertTrue([p for p in records.validate(root, info.kind) if p.level == "error" and p.blocks],
                            "precondition: the record really is broken for kind %s" % kind)
            self.assertEqual(hooks._validation_errors(str(root)), 0, kind)
            self.assertEqual(hooks._validation_errors(str(root / "records")), 0, kind)
        room = self.broken_record(recfix.container(self.tmp / "room dir" / "rm_0001", "room"))
        self.assertEqual(hooks._validation_errors(str(room)), 1)                        # no regression: a room still counts

    def test_stop_prints_nothing_through_the_real_script_outside_a_client_room(self):
        from tests import recfix
        for kind in ("crm", "outreach"):
            root = self.broken_record(recfix.container(self.tmp / ("%s dir" % kind), kind))
            r = self.run_script("stop_guard.py", json.dumps({"cwd": str(root), "session_id": "s-%s" % kind}))
            self.assertEqual((r.returncode, r.stdout), (0, ""), kind)
        self.assertEqual(self.blocked(), [])                                            # nothing was blocked, nothing crashed

    def test_stop_without_a_container_prints_nothing(self):
        r = self.run_script("stop_guard.py", json.dumps({"cwd": str(self.tmp), "session_id": "s1"}))
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_stop_blocks_through_the_real_script_when_the_records_do_not_validate(self):
        from tests import recfix
        room = recfix.container(self.tmp / "room dir" / "rm_0001", "room")
        (room / "records" / "tasks").mkdir(parents=True)
        (room / "records" / "tasks" / "tk_00000001.json").write_text("{broken")
        r = self.run_script("stop_guard.py", json.dumps({"cwd": str(room), "session_id": "s1"}))
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["decision"], "block")
        r = self.run_script("stop_guard.py", json.dumps({"cwd": str(room), "session_id": "s1", "stop_hook_active": True}))
        self.assertEqual(r.stdout, "")

    def test_a_script_whose_library_is_missing_still_exits_zero_and_stop_still_leaves_its_record(self):
        lone = self.tmp / "no lib" / "machinery" / "hooks"
        lone.mkdir(parents=True)
        for name in ("prompt_warn.py", "stop_guard.py"):
            shutil.copy(SCRIPTS / name, lone / name)
            r = self.run_script(name, "{}", script=lone / name)
            self.assertEqual(r.returncode, 0, (name, r.stderr))
        self.assertEqual([b["code"] for b in self.blocked()], ["import-error"])

    def test_the_generated_command_form_maps_a_missing_script_to_exit_zero_not_pythons_exit_two(self):
        bare = subprocess.run([sys.executable, "-I", str(self.tmp / "missing.py")], capture_output=True)
        self.assertEqual(bare.returncode, 2)                                  # the trap ADR 0003 N4 warns about
        r = self.run_script("x", "{}", script=self.tmp / "missing.py", shell=True)
        self.assertEqual(r.returncode, 0)

    def test_it_works_from_a_path_with_a_space_in_the_documented_quoted_form(self):
        spaced = self.tmp / "a folder with spaces" / "machinery"
        shutil.copytree(support.ROOT / "machinery", spaced, ignore=shutil.ignore_patterns("__pycache__", "eng", "eng-approve",
                                                                                             "engctl"))
        marker = self.tmp / "marker.txt"
        r = self.run_script("x", json.dumps({"prompt": "hi", "permission_mode": "default", "cwd": str(self.room_dir())}),
                            script=spaced / "hooks" / "prompt_warn.py", shell=True, extra_env={"BW_HOOK_MARKER": str(marker)})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(marker.read_text(), "UserPromptSubmit fired\n")      # the script ran from the spaced path (the doctor's proof)


if __name__ == "__main__":
    unittest.main()
