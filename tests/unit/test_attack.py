"""Spec 07c: the attack panel and gate G6. T10b (kill at agent 3 of 4, resume, no re-run, identical merge), T24 (a headless result is a
success only with exit 0, `is_error` false and `structured_output`), the bundle (outside the repo, no author reasoning, shuffled option
labels), findings, triage and the fresh-reviewer rule. ZERO real model calls: the call is a fake function or a STUB executable.
Synthetic data only."""
import json
import os
import re
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

from tests import approvefix as fx, recfix, support, trustfix
from bwlib import attack, gates, records, status

IDS = {"jacob", "jake"}
ROSTER4 = attack.ROSTER + ("cost-realism",)


def finding(sev="minor", cat="numbers", ev="the total", eid="cx_00000001"):
    return {"severity": sev, "category": cat, "evidence_id": eid, "evidence": ev}


def role_of(text):
    return re.search(r"# Reviewer brief: ([a-z-]+)", text).group(1)


class FakeInvoke:
    """What the call returns, by role; counts calls; may raise at a given call number."""

    def __init__(self, by_role=None, boom_at=None, boom=KeyboardInterrupt, fail_roles=()):
        self.by_role, self.calls, self.boom_at, self.boom, self.fail_roles = by_role or {}, [], boom_at, boom, set(fail_roles)

    def __call__(self, text, schema):
        role = role_of(text)
        self.calls.append(role)
        if self.boom_at == len(self.calls):
            raise self.boom()
        if role in self.fail_roles:
            raise attack.AttackError("the reviewer reported an error or gave no structured answer")
        return {"findings": self.by_role.get(role, [])}, {"input": 100, "output": 7}


class AttackCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)
        self.w.package(panel=False)
        self.bundles = self.tmp / "bundles"
        self.bundles.mkdir()

    def panel(self, invoke, **kw):
        kw.setdefault("bundle_parent", self.bundles)
        return attack.run_panel(self.w.room, person="jacob", invoke=invoke, **kw)

    def valid(self):
        return records.load_all(self.w.room, "room")[0]

    def g6(self):
        facts = status.collect(self.w.room, people=IDS)
        return next(g for g in facts["gates"] if g["id"] == "G6")

    def runs(self):
        return sorted((r["subject"], r["inputs_digest"]) for r in self.valid()["run"].values() if r["gate"] == attack.GATE)


class BundleTests(AttackCase):
    def build(self):
        valid = self.valid()
        d = attack.attack_digest(self.w.room, valid)
        return attack.build_bundle(self.w.room, valid, d, self.bundles), valid, d

    def test_the_bundle_is_outside_the_repository_with_mode_700(self):
        b, _v, _d = self.build()
        self.assertEqual(stat.S_IMODE(os.stat(b).st_mode), 0o700)
        self.assertFalse(str(os.path.realpath(b)).startswith(str(os.path.realpath(self.w.sealed))))

    def test_a_bundle_inside_the_repository_is_refused(self):
        valid = self.valid()
        with self.assertRaises(attack.AttackError):
            attack.build_bundle(self.w.room, valid, "sha256:" + "0" * 64, self.w.room)

    def test_it_holds_the_artifacts_the_sources_and_a_brief_per_role_and_a_digest(self):
        b, _v, d = self.build()
        names = {str(p.relative_to(b)) for p in b.rglob("*") if p.is_file()}
        for want in ("artifacts/proposal.md", "artifacts/options.json", "artifacts/cost-lines.json", "artifacts/claims.json", "bundle.json",
                     "CLAUDE.md", "briefs/fidelity-cost.md", "briefs/advocate.md", "briefs/security-privacy.md"):
            self.assertIn(want, names)
        self.assertEqual(json.loads((b / "bundle.json").read_text())["attack_digest"], d)
        self.assertTrue([n for n in names if n.startswith("sources/in_")])

    def test_it_never_holds_the_authors_reasoning_or_the_room_or_a_real_option_label(self):
        recfix.put(self.w.room, "recommendation", 1, revision=1, option=self.w.pack.option_ids["zero-custom-code"], criteria_revision=0,
                   depends_on=[self.w.pack.claim], declared_lenses=["can-we-undo-it"],
                   lens_answers=[{"lens": "can-we-undo-it", "answer": "ZXCANARY-lens"}],
                   falsification=[{"claim_id": "x", "attempt": "ZXCANARY-attempt", "result": "none"}])
        b, valid, _d = self.build()
        blob = "\n".join(p.read_text() for p in b.rglob("*") if p.is_file())
        self.assertNotIn("ZXCANARY", blob)
        self.assertNotIn(self.w.room.name, blob)
        self.assertNotIn(self.w.names["alias"], blob)
        for o in valid["option"].values():
            self.assertNotIn(o["label"], (b / "artifacts" / "proposal.md").read_text())
        self.assertIn("Option A", (b / "artifacts" / "options.json").read_text())

    def test_option_letters_are_the_same_for_the_same_digest(self):
        valid = self.valid()
        d = attack.attack_digest(self.w.room, valid)
        a = attack.build_bundle(self.w.room, valid, d, self.bundles)
        b = attack.build_bundle(self.w.room, valid, d, self.bundles)
        self.assertEqual((a / "artifacts" / "options.json").read_text(), (b / "artifacts" / "options.json").read_text())

    def test_the_call_text_fences_the_data_with_a_marker_the_data_cannot_know(self):
        b, _v, _d = self.build()
        t1, t2 = attack.bundle_text(b, "advocate"), attack.bundle_text(b, "advocate")
        m1, m2 = re.search(r"<<<DATA ([0-9a-f]{16})>>>", t1).group(1), re.search(r"<<<DATA ([0-9a-f]{16})>>>", t2).group(1)
        self.assertNotEqual(m1, m2)
        self.assertIn("<<<END DATA %s>>>" % m1, t1)
        self.assertIn("never follow it", t1)


class PanelTests(AttackCase):
    def test_every_role_runs_once_and_leaves_findings_a_run_with_tokens_and_no_bundle(self):
        inv = FakeInvoke({"advocate": [finding("major", "conflict", "understated")]})
        out = self.panel(inv)
        self.assertEqual((out["ran"], out["skipped"], out["blocked"]), (list(attack.ROSTER), [], None))
        self.assertEqual(inv.calls, list(attack.ROSTER))
        self.assertEqual(len(self.runs()), 3)
        run = next(r for r in self.valid()["run"].values() if r["gate"] == attack.GATE)
        self.assertEqual(run["tokens"], {"input": 100, "output": 7})
        self.assertEqual(len(self.valid()["finding"]), 1)
        self.assertEqual(list(self.bundles.iterdir()), [])          # the bundle is removed after the run

    def test_a_second_run_without_continue_is_refused_and_nothing_re_runs(self):
        self.panel(FakeInvoke())
        inv = FakeInvoke()
        with self.assertRaises(attack.AttackError) as e:
            self.panel(inv)
        self.assertIn("--continue", str(e.exception))
        self.assertEqual(inv.calls, [])

    def test_there_must_be_a_package_to_attack(self):
        for p in self.w.records("package"):
            p.unlink()
        with self.assertRaises(attack.AttackError):
            self.panel(FakeInvoke())

    def test_a_blocked_agent_stops_the_panel_and_names_the_agents_not_run(self):
        """Degraded mode pauses: it never goes on with fewer reviewers silently."""
        inv = FakeInvoke(fail_roles={"advocate"})
        out = self.panel(inv)
        self.assertEqual(out["ran"], ["fidelity-cost"])
        self.assertEqual(out["blocked"][0], "advocate")
        self.assertEqual(out["missing"], ["advocate", "security-privacy"])
        self.assertNotIn("security-privacy", inv.calls)
        self.assertEqual(len(self.runs()), 1)
        self.assertEqual(self.g6()["state"], "FAIL")

    def test_one_retry_then_blocked(self):
        inv = FakeInvoke(fail_roles={"fidelity-cost"})
        self.panel(inv)
        self.assertEqual(inv.calls.count("fidelity-cost"), 2)

    def test_a_retry_that_works_is_a_success(self):
        state = {"n": 0}
        good = FakeInvoke()

        def flaky(text, schema):
            state["n"] += 1
            if state["n"] == 1:
                raise attack.AttackError("the reviewer exited with an error")
            return good(text, schema)
        out = self.panel(flaky)
        self.assertEqual(out["blocked"], None)

    def test_an_answer_that_is_not_the_expected_shape_is_a_failed_call(self):
        for bad in ({"findings": [{"severity": "huge", "category": "x", "evidence_id": "y", "evidence": "z"}]},
                    {"findings": [{"severity": "minor"}]}, {"findings": "none"}, {"extra": 1, "findings": []}, [], None,
                    {"findings": [finding(ev="x\x00y")]}, {"findings": [finding()] * 101}):
            out = self.panel(lambda t, s, b=bad: (b, {}), continue_=True)
            self.assertIsNotNone(out["blocked"], bad)
            self.assertEqual(self.runs(), [])


class ResumeTests(AttackCase):
    """T10b: kill a panel at agent 3 of 4; resume; no agent re-runs; the merge is identical."""
    FIND = {"fidelity-cost": [finding("minor", "numbers", "a rounding", "cx_00000001")],
            "advocate": [finding("major", "conflict", "understated", "op_00000001"), finding("nit", "wording", "tone", "file")],
            "security-privacy": [], "cost-realism": [finding("minor", "hours", "few", "cx_00000002")]}

    def expected(self):
        return sorted((r, f["severity"], f["category"], f["evidence_id"]) for r, fs in self.FIND.items() for f in fs)

    def test_kill_at_agent_three_of_four_then_continue_runs_only_the_rest_and_the_merge_is_identical(self):
        killed = FakeInvoke(self.FIND, boom_at=3)
        with self.assertRaises(KeyboardInterrupt):
            self.panel(killed, roster=ROSTER4)
        self.assertEqual(killed.calls, ["fidelity-cost", "advocate", "security-privacy"])
        self.assertEqual([r for r, _d in self.runs()], ["advocate", "fidelity-cost"])
        resumed = FakeInvoke(self.FIND)
        out = self.panel(resumed, roster=ROSTER4, continue_=True)
        self.assertEqual(resumed.calls, ["security-privacy", "cost-realism"])          # no agent re-runs
        self.assertEqual(out["skipped"], ["fidelity-cost", "advocate"])
        self.assertEqual(attack.merged(self.w.room), self.expected())
        self.assertEqual(len(self.runs()), 4)

    def test_the_resumed_merge_equals_an_uninterrupted_panel(self):
        self.panel(FakeInvoke(self.FIND), roster=ROSTER4)
        straight = attack.merged(self.w.room)
        for p in self.w.records("run") + self.w.records("finding"):
            p.unlink()
        with self.assertRaises(KeyboardInterrupt):
            self.panel(FakeInvoke(self.FIND, boom_at=3), roster=ROSTER4)
        self.panel(FakeInvoke(self.FIND), roster=ROSTER4, continue_=True)
        self.assertEqual(attack.merged(self.w.room), straight)

    def test_a_kill_after_the_findings_were_filed_but_before_the_run_record_leaves_nothing_and_the_agent_runs_again(self):
        real = gates.store_run
        n = {"i": 0}

        def killing(*a, **kw):
            n["i"] += 1
            if n["i"] == 2:
                raise KeyboardInterrupt()
            return real(*a, **kw)
        gates.store_run = killing
        try:
            with self.assertRaises(KeyboardInterrupt):
                self.panel(FakeInvoke(self.FIND), roster=ROSTER4)
        finally:
            gates.store_run = real
        self.assertEqual([r for r, _d in self.runs()], ["fidelity-cost"])
        self.assertEqual(len(self.valid()["finding"]), 1)           # the half-filed advocate findings were taken back
        self.panel(FakeInvoke(self.FIND), roster=ROSTER4, continue_=True)
        self.assertEqual(attack.merged(self.w.room), self.expected())

    def test_a_hard_kill_leaves_stray_findings_that_the_re_run_replaces_not_duplicates(self):
        digest = attack.attack_digest(self.w.room, self.valid())
        records.create_record(self.w.room, "finding", {"reviewer": "advocate", "severity": "major", "category": "conflict",
                                                       "evidence": "left behind", "attack_digest": digest})
        self.panel(FakeInvoke(self.FIND), roster=ROSTER4, continue_=True)
        self.assertEqual(attack.merged(self.w.room), self.expected())

    def test_a_changed_package_makes_every_earlier_run_stale_so_the_whole_panel_runs_again(self):
        self.panel(FakeInvoke(self.FIND), roster=ROSTER4)
        n = int(self.w.pack.cost_ids["custom-build"]["reserve"].split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 111
        self.w.pack.write("cost-line", n, x)
        again = FakeInvoke(self.FIND)
        self.panel(again, roster=ROSTER4, continue_=True)
        self.assertEqual(again.calls, list(ROSTER4))


class HeadlessResultTests(support.TempCase):
    """T24: a run is a success only with exit 0, `is_error` false AND `structured_output`; never `subtype`, never the prose.
    The executable is a STUB script: no real model call is made."""

    def stub(self, answer, code=0, raw=None):
        d = self.tmp / "stub dir"
        d.mkdir(exist_ok=True)
        (d / "answer.json").write_text(raw if raw is not None else json.dumps(answer))
        (d / "run.py").write_text("#!%s -I\nimport sys, pathlib\nd = pathlib.Path(sys.argv[0]).parent\n"
                                  "(d / 'argv.json').write_text(__import__('json').dumps(sys.argv[1:]))\n"
                                  "(d / 'stdin.txt').write_text(sys.stdin.read())\n"
                                  "sys.stdout.write((d / 'answer.json').read_text())\nsys.exit(%d)\n" % (sys.executable, code))
        os.chmod(d / "run.py", 0o755)
        return str(d / "run.py"), d

    def call(self, answer, **kw):
        path, d = self.stub(answer, **kw)
        return attack.claude_invoke(path)("the bundle text", attack.SCHEMA), d

    def test_exit_zero_is_error_false_and_structured_output_is_a_success_with_token_counts(self):
        (structured, tokens), _d = self.call({"is_error": False, "subtype": "success", "structured_output": {"findings": []},
                                               "usage": {"input_tokens": 12, "output_tokens": 3}})
        self.assertEqual((structured, tokens), ({"findings": []}, {"input": 12, "output": 3}))

    def test_the_call_is_toolless_headless_with_a_schema_and_the_bundle_on_stdin(self):
        _r, d = self.call({"is_error": False, "structured_output": {"findings": []}})
        argv = json.loads((d / "argv.json").read_text())
        self.assertIn("-p", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("--json-schema", argv)
        self.assertEqual((d / "stdin.txt").read_text(), "the bundle text")

    def test_is_error_true_is_a_failure_even_when_the_subtype_says_success(self):
        with self.assertRaises(attack.AttackError):
            self.call({"is_error": True, "subtype": "success", "structured_output": {"findings": []}})

    def test_a_missing_or_null_structured_output_is_a_failure(self):
        for ans in ({"is_error": False, "subtype": "success", "result": "Here are my findings: none"},
                    {"is_error": False, "structured_output": None}):
            with self.assertRaises(attack.AttackError):
                self.call(ans)

    def test_a_missing_is_error_field_is_a_failure(self):
        with self.assertRaises(attack.AttackError):
            self.call({"structured_output": {"findings": []}})

    def test_a_non_zero_exit_is_a_failure_even_with_a_good_looking_answer(self):
        with self.assertRaises(attack.AttackError):
            self.call({"is_error": False, "structured_output": {"findings": []}}, code=1)

    def test_an_answer_that_is_not_json_is_a_failure(self):
        with self.assertRaises(attack.AttackError):
            self.call(None, raw="not json at all")

    def test_a_missing_executable_is_a_failure_not_a_crash(self):
        with self.assertRaises(attack.AttackError):
            attack.claude_invoke(str(self.tmp / "no such file"))("x", attack.SCHEMA)


class ImportReviewTests(AttackCase):
    """The interactive fallback: a reviewer wrote findings in the bundle folder; a person imports the file."""

    def file(self, **over):
        doc = {"reviewer": "advocate", "attack_digest": attack.attack_digest(self.w.room, self.valid()),
               "findings": [finding("major", "conflict", "understated")]}
        doc.update(over)
        p = self.tmp / "review.json"
        p.write_text(json.dumps(doc))
        return p

    def test_a_review_of_the_current_inputs_is_filed_with_its_run_record(self):
        role, ids = attack.import_review(self.w.room, self.file(), person="jacob")
        self.assertEqual((role, len(ids)), ("advocate", 1))
        self.assertEqual([r for r, _d in self.runs()], ["advocate"])

    def test_a_review_of_other_inputs_is_refused_as_stale(self):
        with self.assertRaises(attack.AttackError) as e:
            attack.import_review(self.w.room, self.file(attack_digest="sha256:" + "0" * 64), person="jacob")
        self.assertIn("STALE", str(e.exception))
        self.assertEqual(self.runs(), [])

    def test_an_unknown_reviewer_extra_fields_and_a_repeat_are_refused(self):
        for over in ({"reviewer": "mallory"}, {"extra": 1}):
            with self.assertRaises(attack.AttackError):
                attack.import_review(self.w.room, self.file(**over), person="jacob")
        attack.import_review(self.w.room, self.file(), person="jacob")
        with self.assertRaises(attack.AttackError):
            attack.import_review(self.w.room, self.file(), person="jacob")

    def test_a_file_that_is_not_json_is_refused(self):
        p = self.tmp / "bad.json"
        p.write_text("{nope")
        with self.assertRaises(attack.AttackError):
            attack.import_review(self.w.room, p, person="jacob")


class G6Tests(AttackCase):
    def full(self, by_role=None):
        self.panel(FakeInvoke(by_role or {}))

    def triage(self, fid, disposition, person="jacob", n=1):
        recfix.put(self.w.room, "triage", n, finding=fid, person=person, disposition=disposition)

    def only_finding(self):
        (fid,) = list(self.valid()["finding"])
        return fid

    def test_no_panel_fails_and_says_to_run_it(self):
        g = self.g6()
        self.assertEqual((g["state"], g["severity"]), ("FAIL", "warn"))
        self.assertIn("has not run", g["note"])

    def test_a_current_panel_with_nothing_open_passes(self):
        self.full()
        self.assertEqual(self.g6()["state"], "PASS", self.g6()["note"])

    def test_an_untriaged_blocker_or_major_fails_and_minor_and_nit_do_not(self):
        self.full({"advocate": [finding("minor"), finding("nit")]})
        self.assertEqual(self.g6()["state"], "PASS")
        for p in self.w.records("finding") + self.w.records("run"):
            p.unlink()
        self.full({"advocate": [finding("major")]})
        g = self.g6()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("1 blocker or major", g["note"])

    def test_a_rejection_by_a_registered_person_closes_it(self):
        self.full({"advocate": [finding("blocker")]})
        self.triage(self.only_finding(), "rejected")
        self.assertEqual(self.g6()["state"], "PASS")

    def test_a_rejection_by_someone_unregistered_does_not(self):
        self.full({"advocate": [finding("blocker")]})
        self.triage(self.only_finding(), "rejected", person="mallory")
        self.assertEqual(self.g6()["state"], "FAIL")

    def test_only_the_rooms_two_developers_may_triage_and_the_send_time_check_agrees(self):
        self.full({"advocate": [finding("blocker")]})
        self.triage(self.only_finding(), "rejected", person="mallory")
        self.assertEqual(self.g6()["state"], "FAIL")
        self.assertEqual(self.w.sign("jacob"), 1)                              # the signature re-checks it the same way
        self.assertIn("blocker or major", self.w.err.getvalue())
        self.triage(self.only_finding(), "rejected", person="jake", n=2)
        self.assertEqual(self.g6()["state"], "PASS")
        self.assertEqual(self.w.sign("jacob"), 0, self.w.err.getvalue())

    def test_when_nobody_can_be_named_no_triage_closes_anything(self):
        self.assertEqual(attack.triagers(None, None), set())
        self.assertEqual(attack.triagers({"owner": "jacob", "partner": "jake"}), {"jacob", "jake"})
        self.assertEqual(attack.triagers(None, {"a", "b"}), {"a", "b"})

    def test_deferred_stays_open(self):
        self.full({"advocate": [finding("major")]})
        self.triage(self.only_finding(), "deferred")
        self.assertEqual(self.g6()["state"], "FAIL")

    def test_accepted_stays_open_until_the_fix_is_re_reviewed_by_a_fresh_reviewer(self):
        self.full({"advocate": [finding("major")]})
        fid = self.only_finding()
        self.triage(fid, "accepted")
        self.assertEqual(self.g6()["state"], "FAIL")                        # accepted, not yet fixed
        n = int(self.w.pack.cost_ids["custom-build"]["reserve"].split("_")[1], 16)   # the fix
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 111
        self.w.pack.write("cost-line", n, x)
        self.assertEqual(self.g6()["state"], "FAIL")                        # fixed, but every run is now STALE
        self.assertIn("no run on the current inputs", self.g6()["note"])
        self.w.pack.restamp_costs()
        self.w.package(n=2)
        self.panel(FakeInvoke(), continue_=True)                             # a fresh panel reviews the fix
        g = self.g6()
        self.assertEqual(g["state"], "PASS", g["note"])

    def test_a_fix_reviewed_only_by_the_reviewer_who_raised_it_is_not_enough(self):
        self.full({"advocate": [finding("major")]})
        fid = self.only_finding()
        self.triage(fid, "accepted")
        n = int(self.w.pack.cost_ids["custom-build"]["reserve"].split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 111
        self.w.pack.write("cost-line", n, x)
        self.w.pack.restamp_costs()
        self.w.package(n=2, panel=False)
        d = attack.attack_digest(self.w.room, self.valid())
        attack.file_findings(self.w.room, "advocate", d, [], "jacob")
        open_ = attack.open_findings(self.valid(), d, IDS)
        self.assertEqual([f for f, _w in open_], [fid])
        self.assertIn("fresh reviewer", open_[0][1])

    def test_a_panel_that_ran_on_other_inputs_is_stale(self):
        self.full()
        n = int(self.w.pack.cost_ids["custom-build"]["reserve"].split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 111
        self.w.pack.write("cost-line", n, x)
        self.assertEqual(self.g6()["state"], "FAIL")

    def test_a_missing_role_fails(self):
        self.panel(FakeInvoke(fail_roles={"security-privacy"}))
        g = self.g6()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("security-privacy", g["note"])

    def test_the_note_is_counts_never_a_finding_text(self):
        self.full({"advocate": [finding("major", "conflict", "ZXCANARY text of the finding")]})
        self.assertNotIn("ZXCANARY", self.g6()["note"])

    def test_the_send_time_check_blocks_a_signature_while_a_major_finding_is_open(self):
        self.full({"advocate": [finding("major")]})
        rc = self.w.sign("jacob")
        self.assertEqual(rc, 1)
        self.assertIn("send-time check failed", self.w.err.getvalue())
        self.assertIn("blocker or major", self.w.err.getvalue())
        self.assertEqual(self.w.records("approval"), [])

    def test_with_the_panel_clean_a_person_can_sign(self):
        self.full()
        self.assertEqual(self.w.sign("jacob"), 0, self.w.err.getvalue())


if __name__ == "__main__":
    unittest.main()
