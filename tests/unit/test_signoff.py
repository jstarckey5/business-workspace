"""Spec 07c, T32 and the signature parts of T15, T16 and T33: the package is signed by BOTH developers (CR-12, IV-N10, IV-N5).

One `sign` approval each, both CURRENT and bound to the same digest; an author may sign; one signature cannot pass; a late input or
a changed requirement, option or cost line makes a signature STALE (CR-7); neither an absence exception nor an internal-call outcome
stands in for the second signature; a session cannot write an approval. Synthetic data only."""
import json
import unittest

from tests import approvefix as fx, optfix, recfix, support, trustfix
from bwlib import approvals, approve, checks, gates, policy, records, signoff, status

IDS = {"jacob", "jake"}


class SignCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)
        self.w.package()

    def gate(self, gid="G8"):
        facts = status.collect(self.w.room, people=IDS)
        return next(g for g in facts["gates"] if g["id"] == gid)

    def signs(self):
        return [self.w.load(p) for p in self.w.records("approval") if self.w.load(p)["kind"] == "sign"]


class SignRecordTests(SignCase):
    def test_pack_records_a_sign_approval_bound_to_the_bind_digest(self):
        self.assertEqual(self.w.sign("jacob"), 0, self.w.err.getvalue())
        (rec,) = self.signs()
        self.assertEqual((rec["kind"], rec["subject"]), ("sign", "package"))
        self.assertEqual(rec["provenance"], dict(rec["provenance"], verb="eng approve --pack", person="jacob"))
        self.assertEqual(rec["inputs_digest"], signoff.bind_digest(self.w.room, "package"))
        self.assertIn(rec["inputs_digest"], self.w.out.getvalue())

    def test_what_the_signer_reads_names_the_two_signature_rule_and_who_has_signed(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        shown = self.w.out.getvalue()
        self.assertIn("jacob", shown)
        self.assertRegex(shown, r"(?i)both")

    def test_the_bind_digest_differs_from_the_plain_pack_digest_for_the_package(self):
        self.assertNotEqual(signoff.bind_digest(self.w.room, "package"), approvals.pack_digest(self.w.room, "package"))

    def test_another_pack_name_is_bound_to_the_files_alone_as_before(self):
        d = self.w.room / "deliverables" / "playback-1"
        d.mkdir(parents=True)
        (d / "what-we-heard.md").write_text("# hi\n")
        self.assertEqual(signoff.bind_digest(self.w.room, "playback-1"), approvals.pack_digest(self.w.room, "playback-1"))

    def test_no_code_is_asked_and_one_signature_is_still_one_signature(self):
        rc = self.w.approve("jacob", ["--pack", "package"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertNotIn("Type the first", self.w.out.getvalue())
        self.assertEqual(len(self.signs()), 1)

    def test_a_missing_pack_is_a_usage_error(self):
        import shutil
        shutil.rmtree(self.w.room / "deliverables" / "package")
        self.assertEqual(self.w.sign("jacob"), approve.EXIT_USAGE)
        self.assertEqual(self.signs(), [])

    def test_the_review_branch_sign_is_unchanged_and_never_counts_as_a_package_signature(self):
        recfix.put(self.w.room, "approval", 5, kind="sign", subject="review/jake/ab12cd34",
                   inputs_digest="sha256:" + "1" * 64, provenance={"verb": "eng approve", "person": "jake", "at": "2026-11-01T10:00:00Z"})
        rows = approvals.evaluate(self.w.room)
        self.assertEqual([r["state"] for r in rows], ["RECORDED"])
        self.assertFalse(signoff.package_signers(self.w.room, rows)["current"])


class TwoSignatureTests(SignCase):
    """T32: a pack with one signature cannot pass; both signatures complete it; an author may sign."""

    def test_no_signature_blocks_and_names_both_people(self):
        g = self.gate()
        self.assertEqual((g["state"], g["severity"]), ("FAIL", "block"))
        self.assertIn("jacob", g["note"])
        self.assertIn("jake", g["note"])

    def test_one_signature_cannot_pass(self):
        self.w.sign("jacob")
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("jake", g["note"])
        self.assertTrue(gates.blocking([g]))

    def test_both_signatures_complete_it(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        g = self.gate()
        self.assertEqual(g["state"], "PASS", g["note"])
        self.assertFalse(gates.blocking([g]))

    def test_the_order_of_signing_does_not_matter(self):
        self.w.sign("jake")
        self.w.sign("jacob")
        self.assertEqual(self.gate()["state"], "PASS")

    def test_an_author_may_sign(self):
        """The person who wrote the package signs it too: both must sign, the author included (IV-N10, CR-12)."""
        support.git(self.w.sealed, "add", "-A", env=self.w.env)
        support.git(self.w.sealed, "commit", "-q", "-m", "jacob wrote the package", env=self.w.env)
        self.w.sign("jacob")
        self.w.sign("jake")
        self.assertEqual(self.gate()["state"], "PASS")

    def test_the_same_person_twice_is_one_signature(self):
        self.w.sign("jacob")
        self.w.sign("jacob")
        self.assertEqual(self.gate()["state"], "FAIL")
        self.assertEqual(len(self.signs()), 2)

    def test_both_signatures_are_bound_to_the_same_digest(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        digests = {r["inputs_digest"] for r in self.signs()}
        self.assertEqual(len(digests), 1)

    def test_a_signature_bound_to_a_different_digest_is_stale_and_does_not_count(self):
        self.w.sign("jacob")
        recfix.put(self.w.room, "approval", 7, kind="sign", subject="package", inputs_digest="sha256:" + "9" * 64,
                   provenance={"verb": "eng approve --pack", "person": "jake", "at": "2026-11-17T10:00:00Z"})
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("jake", g["note"])
        self.assertEqual(sorted(r["state"] for r in approvals.evaluate(self.w.room) if r["kind"] == "sign"), ["CURRENT", "STALE"])

    def test_a_signature_by_someone_who_is_not_the_owner_or_partner_does_not_count(self):
        recfix.put(self.w.room, "approval", 8, kind="sign", subject="package",
                   inputs_digest=signoff.bind_digest(self.w.room, "package"),
                   provenance={"verb": "eng approve --pack", "person": "mallory", "at": "2026-11-17T10:00:00Z"})
        recfix.put(self.w.room, "approval", 9, kind="sign", subject="package",
                   inputs_digest=signoff.bind_digest(self.w.room, "package"),
                   provenance={"verb": "eng approve --pack", "person": "jacob", "at": "2026-11-17T10:00:00Z"})
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_the_room_with_no_registry_entry_cannot_say_who_must_sign_so_it_fails(self):
        g = signoff.g8({"root": self.w.room, "records": {}, "approvals": [], "registry": None, "people": IDS})
        self.assertFalse(g[0])
        self.assertIn("owner", g[1])

    def test_an_owner_equal_to_the_partner_fails_as_one_person_cannot_sign_twice(self):
        g = signoff.g8({"root": self.w.room, "records": {"internal-call": {}, "intake": {}}, "approvals": [],
                        "registry": {"owner": "jacob", "partner": "jacob"}, "people": IDS})
        self.assertFalse(g[0])


class StaleTests(SignCase):
    """T32: a signature goes STALE when a requirement or option changes; CR-7: a late input does too."""

    def both(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        self.assertEqual(self.gate()["state"], "PASS")

    def assertStale(self):
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("STALE", g["note"])
        self.assertEqual({r["state"] for r in approvals.evaluate(self.w.room) if r["kind"] == "sign"}, {"STALE"})

    def test_a_changed_requirement_makes_both_signatures_stale(self):
        self.both()
        recfix.put(self.w.room, "requirement", 9, kind="need", statement="A late need", quote="late",
                   source="typed", source_ref="in_00000001:1")
        self.assertStale()

    def test_a_changed_option_makes_both_signatures_stale(self):
        self.both()
        n = int(self.w.pack.option_ids["custom-build"].split("_")[1], 16)
        o = self.w.pack.rec("option", n)
        o["label"] = "A different label"
        self.w.pack.write("option", n, o)
        self.assertStale()

    def test_a_changed_cost_line_makes_both_signatures_stale(self):
        self.both()
        xid = self.w.pack.cost_ids["custom-build"]["reserve"]
        n = int(xid.split("_")[1], 16)
        x = self.w.pack.rec("cost-line", n)
        x["likely"] = 101
        self.w.pack.write("cost-line", n, x)
        self.assertStale()

    def test_a_new_client_input_after_signing_makes_both_signatures_stale(self):
        self.both()
        roomfix_put = __import__("tests.roomfix", fromlist=["put_input"]).put_input
        roomfix_put(self.w.room, 77, "The client wrote again with a new need.\n", source="typed")
        self.assertStale()

    def test_a_change_to_the_sent_file_makes_both_signatures_stale(self):
        self.both()
        (self.w.room / "deliverables" / "package" / "proposal.md").write_text("# Proposal, edited after signing\n")
        self.assertStale()

    def test_a_claim_that_stops_being_checked_after_signing_makes_both_signatures_stale(self):
        """The class of a claim is derived: a verifier verdict that no longer supports it downgrades it, and the signed package
        stood on it."""
        self.both()
        optfix.store_verdict(self.w.room, self.w.pack, supports=False)
        self.assertStale()

    def test_a_claim_whose_statement_changes_after_signing_makes_both_signatures_stale(self):
        self.both()
        n = int(self.w.pack.claim.split("_")[1], 16)
        c = self.w.pack.rec("source-claim", n)
        c["statement"] = "The vendor charges something else"
        self.w.pack.write("source-claim", n, c)
        self.assertStale()

    def test_status_lists_the_signatures_by_person_and_state(self):
        self.both()
        facts = status.collect(self.w.room, people=IDS)
        text = status.render(facts, person="jacob")
        self.assertEqual(text.count("sign package CURRENT"), 2)

    def test_a_research_snapshot_filed_afterwards_does_not_stale_the_signatures(self):
        self.both()
        optfix.file_snapshot(self.w.room, n=88, url="https://other.invalid/x", name="other.html")
        self.assertEqual(self.gate()["state"], "PASS")

    def test_filing_the_clients_approval_email_does_not_stale_the_signatures(self):
        self.both()
        __import__("tests.roomfix", fromlist=["put_input"]).put_input(
            self.w.room, 78, "Yes, please go ahead.\n", name="reply.txt", kind="client-approval")
        g = self.gate()
        self.assertEqual(g["state"], "PASS", g["note"])
        self.assertNotIn("warning", g["note"])

    def test_signing_again_after_a_change_restores_it(self):
        self.both()
        (self.w.room / "deliverables" / "package" / "proposal.md").write_text("# Proposal, edited\n")
        self.assertEqual(self.gate()["state"], "FAIL")
        self.assertNotEqual(self.w.sign("jacob"), 0)        # the send-time check re-renders and refuses the edited bytes
        self.w.package()                                      # rendered again from the records, the panel ran again
        self.w.sign("jacob")
        self.w.sign("jake")
        self.assertEqual(self.gate()["state"], "PASS")


class BuildReadyTests(SignCase):
    """T6b, T33: G8 build-ready. Both signatures CURRENT is the block; the client's approval email as a plain file is the warning."""

    def test_the_warning_names_the_missing_approval_file_when_both_have_signed(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        g = self.gate()
        self.assertEqual(g["state"], "PASS")
        self.assertIn("warning", g["note"])
        self.assertIn("approval", g["note"])

    def test_a_client_approval_filed_as_a_plain_file_clears_the_warning(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        __import__("tests.roomfix", fromlist=["put_input"]).put_input(
            self.w.room, 78, "Yes, please go ahead.\n", name="reply.txt", kind="client-approval")
        g = self.gate()
        self.assertEqual(g["state"], "PASS")
        self.assertNotIn("warning", g["note"])

    def test_the_approval_file_alone_does_not_pass_the_gate(self):
        """T33: Implement is refused without both signatures, whatever the client wrote."""
        __import__("tests.roomfix", fromlist=["put_input"]).put_input(
            self.w.room, 78, "Yes, please go ahead.\n", name="reply.txt", kind="client-approval")
        self.assertEqual(self.gate()["state"], "FAIL")

    def test_an_open_internal_call_that_blocks_the_build_fails_the_gate_until_it_has_an_outcome(self):
        self.w.sign("jacob")
        self.w.sign("jake")
        recfix.put(self.w.room, "internal-call", 1, blocks_build=True)
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("internal call", g["note"])
        recfix.put(self.w.room, "internal-call", 1, blocks_build=True,
                   outcome={"decided_by": "jacob", "decision": "go", "dissent": "none"})
        self.assertEqual(self.gate()["state"], "PASS")


class NoStandInTests(SignCase):
    """T16, IV-N5: neither an absence exception nor an owner override stands in for the second signature."""

    def test_an_active_absence_exception_does_not_stand_in_for_the_missing_signature(self):
        self.w.sign("jacob")
        rc = self.w.approve("jacob", ["--exception", "jake is away, the client call is tomorrow", "--for", "jake"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual([r["state"] for r in approvals.evaluate(self.w.room) if r["kind"] == "exception"], ["ACTIVE"])
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("jake", g["note"])

    def test_an_internal_call_overridden_by_the_owner_does_not_stand_in_for_the_second_signature(self):
        self.w.sign("jacob")
        pos = [{"person": "jacob", "stance": "for", "reason": "a"}, {"person": "jake", "stance": "against", "reason": "b"}]
        recfix.put(self.w.room, "internal-call", 1, positions=pos, blocks_build=True,
                   outcome={"decided_by": "jacob", "decision": "go ahead", "dissent": "overridden"})
        g = self.gate()
        self.assertEqual(g["state"], "FAIL")
        self.assertIn("jake", g["note"])

    def test_an_exception_cannot_be_recorded_for_the_person_themselves(self):
        self.assertNotEqual(self.w.approve("jacob", ["--exception", "x", "--for", "jacob"]), 0)


class SessionCannotWriteTests(SignCase):
    """A session cannot write an approval: the deny rules name the directories, and a record a session committed is a blocking error."""

    def test_the_approval_and_sent_directories_are_write_denied_for_the_room(self):
        denied = policy.human_act_dirs("room")
        for d in ("records/approvals", "records/sent", "records/runs"):
            self.assertIn(d, denied)

    def _commit_as(self, email, n):
        recfix.put(self.w.room, "approval", n, kind="sign", subject="package", inputs_digest=signoff.bind_digest(self.w.room, "package"),
                   provenance={"verb": "eng approve --pack", "person": "jake", "at": "2026-11-17T10:00:00Z"})
        env = dict(self.w.env, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_EMAIL=email)
        support.git(self.w.sealed, "add", "-A", env=env)
        support.git(self.w.sealed, "commit", "-q", "-m", "a signature", env=env)

    def test_a_signature_committed_by_a_session_identity_is_left_out_and_is_an_error(self):
        self._commit_as(checks.session_email("jake"), 5)
        facts = status.collect(self.w.room, people=IDS, author_check=checks.author_check(self.w.room, IDS))
        self.assertEqual([a for a in facts["approvals"] if a["kind"] == "sign"], [])
        self.assertGreaterEqual(facts["validation"]["error"], 1)

    def test_a_sent_record_committed_by_a_session_identity_is_an_error_too(self):
        recfix.put(self.w.room, "sent", 1)
        env = dict(self.w.env, GIT_AUTHOR_EMAIL=checks.session_email("jacob"), GIT_COMMITTER_EMAIL=checks.session_email("jacob"))
        support.git(self.w.sealed, "add", "-A", env=env)
        support.git(self.w.sealed, "commit", "-q", "-m", "a sent record", env=env)
        probs = records.validate(self.w.room, "room", people=IDS, author_of=records.git_author_of(self.w.room, env=self.w.env),
                                 session_emails={checks.session_email(p) for p in IDS})
        self.assertTrue([p for p in probs if "model session" in p.message and "sent" in p.path])

    def test_engctl_refuses_to_make_an_id_for_a_human_act_record(self):
        from bwlib import engctl
        for typ in ("sent", "approval"):
            with self.assertRaises(ValueError):
                import io, contextlib, os
                old = os.getcwd()
                os.chdir(self.w.room)
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        engctl.cmd_new_id([typ], str(self.w.room))
                finally:
                    os.chdir(old)


if __name__ == "__main__":
    unittest.main()
