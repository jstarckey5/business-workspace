"""WP6: the agent probes' record, digest, verdict and launch gate (bwlib/agentprobes.py), the launch-time recheck of the generated
permission table, and the local-run guard (bwlib/codexlocal.py). No Codex binary and no model: a fake runner supplies rows;
tests/integration/test_agentprobes_live.py runs the probes against the installed binary."""
import datetime
import hashlib
import json
import os
import stat
import unittest
from pathlib import Path

from tests import canary, genfix, support
from bwlib import agentprobes as ap
from bwlib import clock, codex_adapter, codexlocal, policy


def rows(**override):
    """A complete, passing set of rows (every local probe PASS, every session and gap probe CANNOT-TEST)."""
    out = []
    for p in ap.CODEX_PROBES:
        status = ap.PASS if p.kind == "local" else ap.CANNOT
        out.append({"id": p.id, "kind": p.kind, "status": override.get(p.id, status), "text": p.text, "item": p.item,
                    "evidence": ["synthetic evidence for %s" % p.id]})
    return out


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        genfix.canary_with_skills(self.c)
        self.codex = self.tmp / "fake bin" / "codex"
        self.codex.parent.mkdir()
        self.codex.write_text("#!/bin/bash\nexit 0\n")
        self.codex.chmod(0o755)
        self.cfg = {"codex": {"path": str(self.codex), "real_path": str(self.codex), "version": codex_adapter.VERIFIED_BUILD,
                              "sha256": hashlib.sha256(self.codex.read_bytes()).hexdigest()}}
        self.cfgdir = self.c.config_dir
        self.calls = 0

    def runner(self, root=None, cfg=None, **kw):
        self.calls += 1
        return rows(**kw)

    def store(self, **kw):
        entry, _ = ap.check(self.c.root, self.cfg, self.cfgdir, runner=lambda r, c: rows(**kw), force=True)
        return entry


class EvaluateTests(unittest.TestCase):
    def test_every_local_probe_passing_is_room_ok(self):
        self.assertEqual(ap.evaluate(rows()), (ap.ROOM_OK, []))

    def test_a_missing_local_row_a_fail_and_a_cannot_test_local_row_each_keep_codex_out(self):
        for p in ap.CODEX_PROBES:
            if p.kind != "local":
                continue
            missing = [r for r in rows() if r["id"] != p.id]
            self.assertEqual(ap.evaluate(missing)[0], ap.OPEN_ONLY, p.id)
            self.assertEqual(ap.evaluate(rows(**{p.id: ap.FAIL}))[0], ap.OPEN_ONLY, p.id)
            self.assertEqual(ap.evaluate(rows(**{p.id: ap.CANNOT}))[0], ap.OPEN_ONLY, p.id)

    def test_a_session_probe_cannot_pass_here_a_pass_in_its_row_is_a_forged_row(self):
        for p in ap.CODEX_PROBES:
            if p.kind in ("local", "gap-local"):
                continue
            verdict, problems = ap.evaluate(rows(**{p.id: ap.PASS}))
            self.assertEqual(verdict, ap.OPEN_ONLY, p.id)
            self.assertIn("forged", " ".join(problems))

    def test_session_and_gap_rows_that_cannot_be_tested_never_block(self):
        self.assertEqual(ap.evaluate(rows())[0], ap.ROOM_OK)
        self.assertTrue(any(p.kind == "gap" and p.id == "read-fence" for p in ap.CODEX_PROBES))

    def test_an_unknown_status_empty_rows_and_garbage_rows_are_not_a_pass(self):
        self.assertEqual(ap.evaluate(rows(**{"fs-root": "OK"}))[0], ap.OPEN_ONLY)
        self.assertEqual(ap.evaluate([])[0], ap.OPEN_ONLY)
        self.assertEqual(ap.evaluate([None, "x", 5, {}, {"id": "fs-root"}])[0], ap.OPEN_ONLY)

    def test_a_failed_session_row_is_still_a_fail(self):
        self.assertEqual(ap.evaluate(rows(**{"hook-fires": ap.FAIL}))[0], ap.OPEN_ONLY)

    def test_the_catalog_is_well_formed(self):
        ids = [p.id for p in ap.CODEX_PROBES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({p.kind for p in ap.CODEX_PROBES}, {"local", "session", "gap", "gap-local"})
        for p in ap.CODEX_PROBES:
            if p.kind in ("session", "gap"):
                self.assertIn("01b", p.item)                       # a probe that needs a session names its checklist item
        self.assertEqual([p.id for p in ap.CODEX_PROBES if p.kind == "gap"], ["read-fence"])
        self.assertIn("read-fence", codex_adapter.GAPS_BY_ID)


class DigestTests(Case):
    def test_the_digest_is_stable_and_changes_with_every_input(self):
        d = ap.input_digest(self.c.root, self.cfg)
        self.assertEqual(d, ap.input_digest(self.c.root, self.cfg))
        self.assertRegex(d, r"^[0-9a-f]{64}$")
        other = json.loads(json.dumps(self.cfg))
        other["codex"]["sha256"] = "0" * 64
        self.assertNotEqual(d, ap.input_digest(self.c.root, other))
        other["codex"]["sha256"] = self.cfg["codex"]["sha256"]
        other["codex"]["version"] = "codex-cli 0.170.0"
        self.assertNotEqual(d, ap.input_digest(self.c.root, other))

    def test_a_policy_skill_template_generator_or_probe_edit_changes_it(self):
        d = ap.input_digest(self.c.root, self.cfg)
        for rel in ("brain/policy/room.yaml", "machinery/templates/shopping-rule.txt", "machinery/lib/bwlib/codex_adapter.py",
                    "machinery/lib/bwlib/agentprobes.py", "machinery/lib/bwlib/policy.py", "design/standing-orders.txt",
                    "brain/skills/frame/SKILL.md", "AGENTS.md"):
            f = self.c.root / rel
            old = f.read_bytes()
            f.write_bytes(old + b"\n")
            try:
                self.assertNotEqual(d, ap.input_digest(self.c.root, self.cfg), rel)
            finally:
                f.write_bytes(old)
        self.assertEqual(d, ap.input_digest(self.c.root, self.cfg))

    def test_no_recorded_binary_is_an_error_with_a_next_step(self):
        for bad in ({}, {"codex": None}, {"codex": {"path": "/x"}}, {"codex": {"sha256": "a"}}, None):
            with self.assertRaises(ap.RecordError) as cm:
                ap.input_digest(self.c.root, bad)
            self.assertIn("Next:", str(cm.exception))


class RecordTests(Case):
    def test_no_file_is_none_and_a_stored_result_round_trips_with_mode_0600(self):
        self.assertIsNone(ap.load(self.cfgdir))
        entry = self.store()
        data = ap.load(self.cfgdir)
        self.assertEqual(data["agents"]["codex"]["digest"], entry["digest"])
        self.assertEqual(stat.S_IMODE(os.stat(ap.record_path(self.cfgdir)).st_mode), 0o600)
        self.assertEqual(entry["verdict"], ap.ROOM_OK)
        self.assertTrue(entry["gaps"] and entry["differences"])
        self.assertEqual(entry["gaps"][0]["id"], "read-fence")

    def test_a_malformed_oversize_or_symlinked_file_is_an_error_never_a_pass(self):
        f = ap.record_path(self.cfgdir)
        for text in ("{not json", "[]", json.dumps({"schema": 99, "agents": {}}), json.dumps({"schema": 1, "agents": []})):
            f.write_text(text)
            with self.assertRaises(ap.RecordError, msg=text):
                ap.load(self.cfgdir)
            self.assertTrue(ap.current(self.c.root, self.cfg, self.cfgdir)[1])
        f.write_text(" " * (ap.MAX_RECORD + 1))
        with self.assertRaises(ap.RecordError):
            ap.load(self.cfgdir)
        f.unlink()
        target = self.tmp / "elsewhere.json"
        target.write_text("{}")
        os.symlink(target, f)
        with self.assertRaises(ap.RecordError):
            ap.load(self.cfgdir)

    def test_the_stored_verdict_is_never_trusted_it_is_recomputed_from_the_rows(self):
        entry = self.store(**{"fs-other-rooms": ap.FAIL})
        self.assertEqual(entry["verdict"], ap.OPEN_ONLY)
        data = ap.load(self.cfgdir)
        data["agents"]["codex"]["verdict"] = ap.ROOM_OK             # a planted verdict over failing rows
        ap.save(self.cfgdir, data)
        _e, problems = ap.current(self.c.root, self.cfg, self.cfgdir)
        self.assertTrue(problems)
        self.assertIn("did not pass", problems[0])

    def test_a_planted_pass_row_for_a_session_probe_keeps_the_record_unusable(self):
        self.store()
        data = ap.load(self.cfgdir)
        for r in data["agents"]["codex"]["probes"]:
            if r["id"] == "hook-fires":
                r["status"] = ap.PASS
        ap.save(self.cfgdir, data)
        self.assertTrue(ap.current(self.c.root, self.cfg, self.cfgdir)[1])

    def test_a_record_for_other_inputs_or_an_old_or_future_date_is_not_honoured(self):
        self.store()
        self.assertEqual(ap.current(self.c.root, self.cfg, self.cfgdir)[1], [])
        other = json.loads(json.dumps(self.cfg))
        other["codex"]["sha256"] = "0" * 64
        self.assertIn("other inputs", ap.current(self.c.root, other, self.cfgdir)[1][0])
        now = clock.now()
        for delta, word in ((ap.EXPIRY_DAYS + 2, "days old"), (-3, "days old")):
            problems = ap.current(self.c.root, self.cfg, self.cfgdir, now=now + datetime.timedelta(days=delta))[1]
            self.assertTrue(problems, delta)
        self.assertEqual(ap.current(self.c.root, self.cfg, self.cfgdir, now=now + datetime.timedelta(days=ap.EXPIRY_DAYS - 1))[1], [])

    def test_a_missing_or_garbled_date_is_not_honoured(self):
        self.store()
        data = ap.load(self.cfgdir)
        data["agents"]["codex"]["at"] = "yesterday-ish"
        ap.save(self.cfgdir, data)
        self.assertTrue(ap.current(self.c.root, self.cfg, self.cfgdir)[1])
        del data["agents"]["codex"]["at"]
        ap.save(self.cfgdir, data)
        self.assertTrue(ap.current(self.c.root, self.cfg, self.cfgdir)[1])


class CheckTests(Case):
    def test_an_unchanged_run_is_not_repeated_a_forced_or_changed_one_is(self):
        e1, reused = ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner)
        self.assertEqual((reused, self.calls), (False, 1))
        e2, reused = ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner)
        self.assertEqual((reused, self.calls, e2["at"]), (True, 1, e1["at"]))
        ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner, force=True)
        self.assertEqual(self.calls, 2)
        f = self.c.root / "brain" / "policy" / "room.yaml"
        f.write_bytes(f.read_bytes() + b"\n")
        ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner)
        self.assertEqual(self.calls, 3)

    def test_an_expired_result_is_run_again(self):
        ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner)
        later = clock.now() + datetime.timedelta(days=ap.EXPIRY_DAYS + 1)
        ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner, now=later)
        self.assertEqual(self.calls, 2)

    def test_a_failing_run_is_recorded_as_open_pieces_only_and_reused_while_unchanged(self):
        entry, _ = ap.check(self.c.root, self.cfg, self.cfgdir, runner=lambda r, c: rows(**{"fs-root": ap.FAIL}))
        self.assertEqual(entry["verdict"], ap.OPEN_ONLY)
        self.assertIn("fs-root: FAIL", " ".join(entry["problems"]))
        self.assertTrue(ap.check(self.c.root, self.cfg, self.cfgdir, runner=self.runner)[1])

    def test_only_codex_has_probes(self):
        with self.assertRaises(ap.RecordError):
            ap.check(self.c.root, self.cfg, self.cfgdir, agent="claude", runner=self.runner)

    def test_the_run_refuses_a_changed_binary_or_a_different_build_before_anything_runs(self):
        self.codex.write_text(self.codex.read_text() + "# changed\n")
        with self.assertRaises(ap.RecordError) as cm:
            ap.run_codex(self.c.root, self.cfg)
        self.assertIn("sha256", str(cm.exception))
        self.cfg["codex"]["version"] = "codex-cli 0.170.0"
        with self.assertRaises(ap.RecordError) as cm:
            ap.run_codex(self.c.root, self.cfg)
        self.assertIn("0.169.0", str(cm.exception))


class GateTests(Case):
    def test_claude_and_unrelated_starts_need_no_record(self):
        for agent, rel in (("claude", "inside"), ("claude", "contains"), ("codex", None), ("claude", None)):
            self.assertEqual(ap.launch_problems(self.c.root, self.cfg, self.cfgdir, agent, rel), [], (agent, rel))

    def test_a_room_or_root_start_for_codex_is_refused_without_a_record_and_the_message_says_what_to_run(self):
        for rel in ("inside", "contains"):
            problems = ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", rel)
            self.assertEqual(len(problems), 1)
            for needle in ("open-pieces-only", "Next:", "eng agents check codex"):
                self.assertIn(needle, problems[0])
        self.assertIn("client room", ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", "inside")[0])

    def test_a_passing_current_record_opens_both_and_any_failure_closes_both(self):
        self.store()
        for rel in ("inside", "contains"):
            self.assertEqual(ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", rel), [], rel)
        self.store(**{"human-act-readonly": ap.FAIL})
        for rel in ("inside", "contains"):
            self.assertTrue(ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", rel), rel)

    def test_a_planted_file_with_a_matching_digest_but_no_probe_rows_proves_nothing(self):
        data = {"schema": 1, "agents": {"codex": {"at": clock.now().isoformat(), "digest": ap.input_digest(self.c.root, self.cfg),
                                                  "verdict": "room-ok", "probes": []}}}
        ap.save(self.cfgdir, data)
        self.assertTrue(ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", "inside"))

    def test_a_changed_policy_after_the_run_closes_the_gate_again(self):
        self.store()
        f = self.c.root / "brain" / "policy" / "free.yaml"
        f.write_bytes(f.read_bytes() + b"\n")
        self.assertTrue(ap.launch_problems(self.c.root, self.cfg, self.cfgdir, "codex", "contains"))


class TableTests(Case):
    """The cheap recheck of the generated table at every launch: a bug or an edit in the adapter cannot reach a session."""

    def table(self, profile, room=None, cwd=None):
        wall = policy.generate(policy.load_profile(self.c.root, profile), self.c.policy_env(room=room))
        start = cwd or {"room": self.c.sealed / "rm_0001", "crm": self.c.business, "drafting": self.c.outreach}.get(profile, self.c.root)
        tmp = self.c.state_dir / "launch" / "ss_00000001" / "tmp"
        reads = codex_adapter.read_dirs(self.c.root, self.c.policy_env().pieces, policy.load_profile(self.c.root, profile))
        entries = codex_adapter.build_permissions(wall, start, cfg={}, tmp_dir=tmp, extra_read=reads)
        return wall, entries, start

    def problems(self, wall, entries, start, room=None):
        return ap.table_problems(wall, entries, start, self.c.sealed, room)

    def test_the_generated_table_of_every_profile_has_no_problem(self):
        for profile in ("free", "admin", "crm", "drafting", "room"):
            room = "rm_0001" if profile == "room" else None
            wall, entries, start = self.table(profile, room)
            self.assertEqual(self.problems(wall, entries, start, room), [], profile)

    def test_dropping_the_sealed_none_entry_or_opening_the_registry_is_caught(self):
        wall, entries, start = self.table("room", "rm_0001")
        sealed = {os.path.normpath(str(self.c.sealed)), os.path.realpath(str(self.c.sealed))}
        broken = {k: v for k, v in entries.items() if k not in sealed}
        self.assertTrue(self.problems(wall, broken, start, "rm_0001"))
        opened = dict(entries, **{os.path.join(q, "registry"): "read" for q in sealed})
        self.assertIn("not the room", " ".join(self.problems(wall, opened, start, "rm_0001")))
        other = dict(entries, **{os.path.join(q, "rm_0002"): "write" for q in sealed})
        self.assertTrue(self.problems(wall, other, start, "rm_0001"))

    def test_a_writable_human_act_folder_or_a_writable_control_file_is_caught(self):
        wall, entries, start = self.table("room", "rm_0001")
        for rel in ("approvals", "AGENTS.md"):
            q = os.path.normpath(str(start / rel))
            self.assertEqual(entries.get(q), "read", rel)
            broken = dict(entries)
            for spelling in (q, os.path.realpath(q)):
                broken[spelling] = "write"
            self.assertIn("writable", " ".join(self.problems(wall, broken, start, "rm_0001")), rel)

    def test_an_open_tmp_or_an_open_credential_folder_is_caught(self):
        wall, entries, start = self.table("crm")
        self.assertTrue(self.problems(wall, dict(entries, **{"/tmp": "write"}), start))
        wall, entries, start = self.table("room", "rm_0001")           # item 3 (D-B): the credential folders are a room's
        ssh = {os.path.normpath(str(self.c.home / ".ssh")), os.path.realpath(str(self.c.home / ".ssh"))}
        self.assertTrue(self.problems(wall, {k: ("read" if k in ssh else v) for k, v in entries.items()}, start, "rm_0001"))

    def test_a_launch_inside_the_sealed_repo_without_the_room_profile_is_caught(self):
        wall, entries, start = self.table("crm")
        self.assertIn("room profile", " ".join(ap.table_problems(wall, entries, self.c.sealed / "rm_0001", self.c.sealed, None)))

    def test_a_sealed_repo_that_does_not_exist_needs_nothing(self):
        wall, entries, start = self.table("crm")
        self.assertEqual(ap.table_problems(wall, entries, start, self.tmp / "no sealed", None), [])


class NativeBinaryTests(Case):
    def test_a_node_shim_resolves_to_the_native_binary_beside_it_and_anything_else_to_itself(self):
        pkg = self.tmp / "lib" / "node_modules" / "@openai" / "codex"
        native = pkg / "node_modules" / "@openai" / "codex-darwin-arm64" / "vendor" / "aarch64-apple-darwin" / "bin" / "codex"
        native.parent.mkdir(parents=True)
        native.write_bytes(b"xx UserPromptSubmit yy updatedMCPToolOutput")
        (pkg / "bin").mkdir()
        shim = pkg / "bin" / "codex.js"
        shim.write_text("// shim\n")
        link = self.tmp / "bin" / "codex"
        link.parent.mkdir()
        os.symlink(shim, link)
        self.assertEqual(ap.native_binary(link), str(native))
        self.assertEqual(ap.native_binary(self.codex), str(self.codex))
        found = ap.binary_strings(link)
        self.assertTrue(found["UserPromptSubmit"] and found["updatedMCPToolOutput"])
        self.assertFalse(found["updatedToolOutput"])


class MainTests(Case):
    def run_main(self, argv, runner=None):
        import io
        out, err = io.StringIO(), io.StringIO()
        code = ap.main(argv, self.c.root, self.cfg, self.cfgdir, out, err, runner=runner or self.runner)
        return code, out.getvalue(), err.getvalue()

    def test_usage_errors_exit_two(self):
        for argv in ([], ["nope"], ["check", "claude"], ["check", "codex", "x"], ["status", "a", "b"]):
            code, _o, err = self.run_main(argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("usage", err)

    def test_check_prints_the_verdict_the_gaps_the_differences_and_what_only_the_owner_can_run(self):
        code, out, _e = self.run_main(["check", "codex"])
        self.assertEqual(code, 0)
        for needle in ("room-ok", "Named known gaps", "read-fence (D2)", "Differences from Claude", "stronger", "docs/checklists/01b.md",
                       "01b item 1", "CANNOT-TEST"):
            self.assertIn(needle, out)
        code, out, _e = self.run_main(["check", "codex"])
        self.assertIn("not run again", out)
        self.assertEqual(self.calls, 1)

    def test_a_failing_check_exits_one_and_says_codex_stays_open_pieces_only(self):
        code, out, _e = self.run_main(["check"], runner=lambda r, c: rows(**{"fs-root": ap.FAIL}))
        self.assertEqual(code, 1)
        self.assertIn("open-pieces-only", out)

    def test_status_without_a_record_says_what_to_run_and_with_one_prints_it(self):
        code, _o, err = self.run_main(["status"])
        self.assertEqual(code, 1)
        self.assertIn("Next:", err)
        self.run_main(["check"])
        code, out, _e = self.run_main(["status", "codex"])
        self.assertEqual((code, "room-ok" in out), (0, True))

    def test_a_missing_binary_is_an_error_with_a_next_step_not_a_traceback(self):
        self.cfg = {}
        code, _o, err = self.run_main(["check"])
        self.assertEqual(code, 1)
        self.assertIn("Next:", err)


class LocalRunGuardTests(unittest.TestCase):
    ALLOWED = (["--version"], ["features", "list"], ["debug", "prompt-input", "hello"], ["sandbox", "--", "/bin/cat", "/x"],
               ["sandbox", "-P", "bw", "-C", "/w", "--", "/bin/ls"], ["-c", "agents.enabled=false", "debug", "prompt-input", "hi"])
    REFUSED = ([], ["exec", "hello"], ["e", "hello"], ["review"], ["login"], ["resume"], ["fork"], ["cloud"], ["doctor"],
               ["app-server"], ["mcp", "list"], ["plugin"], ["hello"], ["--version", "x"], ["features", "enable", "x"],
               ["debug", "models"], ["sandbox"], ["sandbox", "--"], ["sandbox", "--bogus", "--", "/bin/ls"],
               ["sandbox", "--", "codex", "exec", "hi"], ["sandbox", "--", "/opt/homebrew/bin/codex"],
               ["sandbox", "--", "sh", "-c", "codex exec hi"], ["-c"], ["--disable", "x"])

    def test_only_the_local_verbs_pass(self):
        for a in self.ALLOWED:
            codexlocal.check_argv(a)
        for a in self.REFUSED:
            with self.assertRaises(codexlocal.LocalRunError, msg=repr(a)):
                codexlocal.check_argv(a)

    def test_the_same_table_holds_for_the_spike_harness_the_framework_copy_mirrors(self):
        import sys
        lib = str(support.ROOT / "spikes" / "codex" / "lib")
        sys.path.insert(0, lib)
        try:
            import cxlab
        finally:
            sys.path.remove(lib)
        for a in self.ALLOWED + self.REFUSED:
            mine = theirs = True
            try:
                codexlocal.check_argv(a)
            except codexlocal.LocalRunError:
                mine = False
            try:
                cxlab.check_argv(a)
            except cxlab.ModelCallRefused:
                theirs = False
            self.assertEqual(mine, theirs, a)

    def test_the_environment_is_built_from_scratch_and_a_real_credential_folder_is_refused(self):
        env = codexlocal.lab_env("/tmp/h", "/tmp/c")
        self.assertEqual(sorted(env), ["CODEX_HOME", "HOME", "LC_ALL", "PATH"])
        real = os.path.expanduser("~")
        for bad in (real, os.path.join(real, ".codex"), os.path.join(real, ".codex", "x"), os.path.join(real, ".ssh"),
                    os.path.join(real, "Library", "Keychains"), os.path.join(real, ".config", "gh")):
            with self.assertRaises(codexlocal.LocalRunError, msg=bad):
                codexlocal.lab_env(bad, "/tmp/c")
            with self.assertRaises(codexlocal.LocalRunError, msg=bad):
                codexlocal.lab_env("/tmp/h", bad)

    def test_run_refuses_a_model_verb_before_it_starts_anything_and_a_fake_binary_sees_the_clean_env(self):
        import tempfile
        d = Path(tempfile.mkdtemp(prefix="local guard "))
        try:
            fake = d / "codex"
            fake.write_text('#!/bin/bash\necho "$HOME|$CODEX_HOME|$OPENAI_API_KEY|$#" > "%s/seen"\n' % d)
            fake.chmod(0o755)
            with self.assertRaises(codexlocal.LocalRunError):
                codexlocal.run(["exec", "hi"], d, d / "h", d / "c", codex=str(fake))
            self.assertFalse((d / "seen").exists())
            os.environ["OPENAI_API_KEY"] = "should-not-reach-the-child"
            try:
                r = codexlocal.run(["--version"], d, d / "h", d / "c", codex=str(fake))
            finally:
                del os.environ["OPENAI_API_KEY"]
            self.assertEqual(r.code, 0)
            seen = (d / "seen").read_text().strip().split("|")
            self.assertEqual(seen, [str(d / "h"), str(d / "c"), "", "1"])
            self.assertEqual(codexlocal.run(["--version"], d, d / "h", d / "c", codex=str(d / "none")).code, 127)
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_the_prompt_input_and_features_parsers_read_what_the_binary_prints(self):
        doc = json.dumps([
            {"type": "additional_tools", "tools": [{"type": "function", "name": "exec"}, {"type": "custom", "name": "wait"}]},
            {"type": "message", "role": "developer", "content": [{"text": "<skills_instructions>\n### Available skills\n- index: x\n- router: y\n"}]},
            {"type": "message", "role": "user", "content": [{"text": "# AGENTS.md instructions for /w\n\nbody"}]}])
        pi = codexlocal.parse_prompt_input(doc)
        self.assertEqual((pi.tools, pi.skills, pi.agents_dirs, pi.has_skills_block), (["exec", "wait"], ["index", "router"], ["/w"], True))
        for bad in ("nope", "{}", "5"):
            with self.assertRaises(ValueError):
                codexlocal.parse_prompt_input(bad)
        feats = codexlocal.parse_features("hooks                stable              true\nmulti_agent          deprecated          false\n")
        self.assertEqual(feats["hooks"], {"stage": "stable", "enabled": True})
        self.assertIs(feats["multi_agent"]["enabled"], False)


if __name__ == "__main__":
    unittest.main()
