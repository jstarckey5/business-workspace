"""Spec 07c: `eng admin attack` (a person starts the panel), `eng intake --client-approval` and `eng intake --review-findings` (terminal-only
forms). No real model call: the call is a fake function. Synthetic data only."""
import json
import os
import unittest
from pathlib import Path

from tests import approvefix as fx, recfix, support, trustfix
from bwlib import approve, attack, intake, records, status
from tests.unit.test_attack import FakeInvoke, finding

IDS = {"jacob", "jake"}


class AdminAttackCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)
        self.w.package(panel=False)

    def admin(self, *args, invoke=None, table=None, who="jacob"):
        self.w.as_person(who)
        d = self.w.deps()
        d.attack_invoke = invoke
        if table is not None:
            d.table = lambda: table
        return approve.run_admin(["attack", "--to", str(self.w.room)] + list(args), d)

    def runs(self):
        return [r for r in (self.w.load(p) for p in self.w.records("run")) if r["gate"] == attack.GATE]


class RunTests(AdminAttackCase):
    def test_a_person_runs_the_panel_and_sees_each_reviewer_and_the_next_step(self):
        inv = FakeInvoke({"advocate": [finding("major", "conflict", "x")]})
        self.assertEqual(self.admin(invoke=inv), 0, self.w.err.getvalue())
        out = self.w.out.getvalue()
        for role in attack.ROSTER:
            self.assertIn("reviewer %s: done" % role, out)
        self.assertIn("1 finding(s) filed", out)
        self.assertIn("Next:", out)
        self.assertEqual(len(self.runs()), 3)

    def test_a_second_run_is_refused_and_continue_runs_only_the_missing_agents(self):
        self.admin(invoke=FakeInvoke(fail_roles={"security-privacy"}))
        self.assertEqual(len(self.runs()), 2)
        inv = FakeInvoke()
        self.assertEqual(self.admin(invoke=inv), 1)
        self.assertIn("--continue", self.w.err.getvalue())
        self.assertEqual(inv.calls, [])
        self.assertEqual(self.admin("--continue", invoke=inv), 0, self.w.err.getvalue())
        self.assertEqual(inv.calls, ["security-privacy"])
        self.assertIn("already has a current run", self.w.out.getvalue())

    def test_a_blocked_agent_names_what_was_not_run_and_exits_non_zero(self):
        rc = self.admin(invoke=FakeInvoke(fail_roles={"advocate"}))
        self.assertEqual(rc, 1)
        err = self.w.err.getvalue()
        self.assertIn("BLOCKED", err)
        self.assertIn("security-privacy", err)
        self.assertIn("Next: eng admin attack --continue", err)

    def test_it_refuses_under_an_agent_session(self):
        rc = self.admin(invoke=FakeInvoke(), table={4242: (4000, "Python"), 4000: (3000, "claude"), 3000: (1, "Terminal")})
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertEqual(self.runs(), [])

    def test_a_missing_package_or_claude_path_is_a_refusal_with_a_next_line(self):
        for p in self.w.records("package"):
            p.unlink()
        self.assertEqual(self.admin(invoke=FakeInvoke()), 1)
        self.assertIn("Next:", self.w.err.getvalue())

    def test_the_real_call_needs_the_claude_path_in_the_tools_file(self):
        self.w.as_person("jacob")
        d = self.w.deps()
        d.config_dir = self.tmp / "no config here"
        rc = approve.run_admin(["attack", "--to", str(self.w.room)], d)
        self.assertEqual(rc, 1)
        self.assertIn("tools file", self.w.err.getvalue())

    def test_bad_arguments_are_a_usage_error(self):
        for args in (("--bogus",), ("--continue", "--continue"), ("--bundle-only", "--continue")):
            self.assertEqual(self.admin(*args, invoke=FakeInvoke()), approve.EXIT_USAGE, args)


class BundleOnlyTests(AdminAttackCase):
    def test_the_bundle_is_left_outside_the_repo_and_no_run_is_recorded(self):
        self.assertEqual(self.admin("--bundle-only"), 0, self.w.err.getvalue())
        out = self.w.out.getvalue()
        path = out.split(" at ")[1].split(" (attack digest")[0]
        self.assertTrue(Path(path).is_dir())
        self.assertFalse(os.path.realpath(path).startswith(os.path.realpath(self.w.sealed)))
        self.assertIn("eng intake --review-findings", out)
        self.assertEqual(self.runs(), [])
        import shutil
        shutil.rmtree(path, ignore_errors=True)

    def test_a_reviewer_file_written_in_that_bundle_is_imported_and_g6_counts_it(self):
        self.admin("--bundle-only")
        path = Path(self.w.out.getvalue().split(" at ")[1].split(" (attack digest")[0])
        try:
            digest = json.loads((path / "bundle.json").read_text())["attack_digest"]
            f = path / "findings" / "advocate.json"
            f.write_text(json.dumps({"reviewer": "advocate", "attack_digest": digest, "findings": [finding("major")]}))
            role, ids = attack.import_review(self.w.room, f, person="jacob")
            self.assertEqual((role, len(ids)), ("advocate", 1))
        finally:
            import shutil
            shutil.rmtree(path, ignore_errors=True)


class IntakeFormsTests(support.TempCase):
    """`--client-approval` files the client's email as a plain file; neither form stales anything."""

    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)
        self.w.package()

    def reply(self, text="Yes, please go ahead with option three.\n"):
        p = self.tmp / "reply.txt"
        p.write_text(text)
        return p

    def provider(self):
        return lambda: intake.registry_aliases(self.w.sealed)

    def test_the_approval_email_is_filed_as_a_plain_file_of_kind_client_approval(self):
        res = intake.file_client_approval(self.w.room, self.reply(), person="jacob", aliases_provider=self.provider())
        (rec,) = [self.w.load(p) for p in (self.w.room / "inputs" / "provenance").glob("in_*.json") if self.w.load(p)["id"] == res["id"]]
        self.assertEqual((rec["kind"], rec["person"]), ("client-approval", "jacob"))
        self.assertEqual((self.w.room / rec["stored_as"]).read_text(), "Yes, please go ahead with option three.\n")
        self.assertEqual([e for e in records.validate(self.w.room, "room", people=IDS) if e.level == "error"], [])

    def test_it_is_a_room_only_form_and_a_misfile_is_refused(self):
        w2 = fx.World(self.tmp / "other")
        with self.assertRaises(intake.IntakeError):
            intake.file_client_approval(w2.crm, self.reply(), person="jacob", aliases_provider=self.provider())
        with self.assertRaises(intake.IntakeError):
            intake.file_client_approval(self.w.room, self.reply("thanks from %s\n" % self.w.names["alias"]), person="jacob",
                                        aliases_provider=lambda: {"rm_ffff": [self.w.names["alias"]]})

    def test_filing_it_does_not_make_the_package_or_the_signatures_stale(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        intake.file_client_approval(self.w.room, self.reply(), person="jacob", aliases_provider=self.provider())
        facts = status.collect(self.w.room, people=IDS)
        g = {x["id"]: x for x in facts["gates"]}
        self.assertEqual((g["G7"]["state"], g["G8"]["state"]), ("PASS", "PASS"), (g["G7"], g["G8"]))
        self.assertEqual(facts["late"]["new_inputs"], 0)
        self.assertNotIn("warning", g["G8"]["note"])

    def test_the_manifest_the_frame_records_leaves_it_out(self):
        intake.file_client_approval(self.w.room, self.reply(), person="jacob", aliases_provider=self.provider())
        import contextlib, io
        from bwlib import engctl
        old = os.getcwd()
        os.chdir(self.w.room)
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                engctl.cmd_digest(["inputs"], str(self.w.room))
        finally:
            os.chdir(old)
        listed = json.loads(buf.getvalue())
        recs = records.load_all(self.w.room, "room")[0]["intake"]
        approvals_ = [i for i, r in recs.items() if r["kind"] == "client-approval"]
        self.assertTrue(approvals_)
        self.assertTrue(all(i not in listed for i in approvals_))


if __name__ == "__main__":
    unittest.main()
