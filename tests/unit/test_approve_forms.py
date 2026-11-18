"""Spec 04b: the `eng approve` forms (--attest, --pack, --exception, --consent, --sent), T15 basics.

Each writes ONE human-act record through `records.create_human_act`, with a provenance stamp, bound to an
`inputs_digest` where the schema has one, after the typed challenge on the terminal. The positive path here uses
an injected terminal; the real one at a real terminal is the owner-run checklist (docs/checklists/04b.md)."""
import hashlib
import json
import unittest

from tests import support, approvefix as fx, recfix
from bwlib import approvals, approve, clock, records


def load(p):
    return json.loads(p.read_text())


class AttestTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        recfix.put(self.w.room, "requirement", 1)
        self.argv = ["--to", str(self.w.room), "--attest", "G5", "nothing else is missing"]

    def test_writes_one_attest_record_bound_to_the_current_inputs(self):
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.records(self.w.room, "approval")
        rec = load(p)
        self.assertEqual((rec["kind"], rec["subject"], rec["text"]), ("attest", "G5", "nothing else is missing"))
        self.assertEqual(rec["inputs_digest"], records.requirements_digest(self.w.room))
        self.assertEqual(rec["provenance"]["verb"], "eng approve --attest")
        self.assertEqual(rec["provenance"]["person"], "jacob")
        self.assertRegex(rec["provenance"]["at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertIn(rec["id"], self.w.out.getvalue())
        self.assertEqual([x for x in records.validate(self.w.room, "room", people={"jacob", "jake"})
                          if x.level == "error"], [])

    def test_the_challenge_is_the_first_eight_hex_characters_of_the_digest_that_is_shown(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        shown = "\n".join(self.w.tty.shown)
        digest = records.requirements_digest(self.w.room)
        self.assertIn(digest, shown)
        self.assertIn("nothing else is missing", shown)  # the person sees what they are attesting
        self.assertIn("G5", shown)
        self.assertIn("first 8", shown)

    def test_typing_the_wrong_prefix_of_the_digest_fails(self):
        digest = records.requirements_digest(self.w.room)
        rc = self.w.run(self.argv, answers=[digest.split(":")[1][1:9]])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_the_record_goes_stale_when_the_inputs_change_and_only_then(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        state = lambda: [e["state"] for e in approvals.evaluate(self.w.room)]  # noqa: E731
        self.assertEqual(state(), ["CURRENT"])
        recfix.put(self.w.room, "requirement", 2, statement="Another statement")
        self.assertEqual(state(), ["STALE"])
        # an unrelated record does not change the inputs
        recfix.put(self.w.room, "task", 1)
        self.assertEqual(state(), ["STALE"])

    def test_a_new_attest_after_the_change_is_current_and_the_old_one_stays_as_history(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        recfix.put(self.w.room, "requirement", 2, statement="Another statement")
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        got = sorted(e["state"] for e in approvals.evaluate(self.w.room))
        self.assertEqual(got, ["CURRENT", "STALE"])
        self.assertEqual(len(self.w.records(self.w.room, "approval")), 2)

    def test_the_same_statement_twice_makes_two_records_never_an_overwrite(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        first = self.w.records(self.w.room, "approval")[0].read_bytes()
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(len(self.w.records(self.w.room, "approval")), 2)
        self.assertIn(first, [p.read_bytes() for p in self.w.records(self.w.room, "approval")])

    def test_usage_errors_exit_2_before_the_terminal_is_touched(self):
        base = ["--to", str(self.w.room), "--attest"]
        for args in (["g1", "x"], ["G5"], ["G5", ""], ["G5", "   "], ["G5", "two\nlines"], ["G5", "x" * 1001],
                     ["G 1", "x"], ["G5", "a", "b"], ["G5" * 20, "x"], ["G5", "tab\there"]):
            rc = self.w.run(base + args, answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, args)
            self.assertEqual(self.w.opened, 0, args)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_an_unregistered_git_email_refuses_with_a_next_line(self):
        support.git(self.w.room, "config", "--local", "user.email", "stranger@example.invalid", env=self.w.env)
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(rc, 1)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertNotIn("stranger@example.invalid", self.w.err.getvalue())
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_the_wrong_container_kind_is_refused(self):
        rc = self.w.run(["--to", str(self.w.crm), "--attest", "G5", "x"], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)

    def test_a_folder_that_is_not_a_container_is_refused(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        rc = self.w.run(["--to", str(plain), "--attest", "G5", "x"], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)

    def test_a_symlinked_records_directory_refuses_and_writes_nothing_outside(self):
        (self.w.room / "records").mkdir(exist_ok=True)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.w.room / "records" / "approvals").symlink_to(elsewhere)
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertNotEqual(rc, 0)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_the_text_is_never_echoed_into_error_output(self):
        self.w.run(["--to", str(self.w.room), "--attest", "G5", "secret-looking text\nsecond line"])
        self.assertNotIn("secret-looking", self.w.err.getvalue())


class PackTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        d = self.w.room / "deliverables" / "playback-1"
        (d / "sub").mkdir(parents=True)
        (d / "what-we-heard.md").write_text("# What we heard\n")
        (d / "sub" / "figures.md").write_text("figure\n")
        self.argv = ["--to", str(self.w.room), "--pack", "playback-1"]

    def test_records_a_pack_approval_bound_to_the_files_and_prints_the_digest(self):
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.records(self.w.room, "approval")
        rec = load(p)
        self.assertEqual((rec["kind"], rec["subject"]), ("pack", "playback-1"))
        self.assertEqual(rec["provenance"]["verb"], "eng approve --pack")
        self.assertEqual(rec["inputs_digest"], approvals.pack_digest(self.w.room, "playback-1"))
        self.assertIn(rec["inputs_digest"], self.w.out.getvalue())  # "prints the sent-file digest"

    def test_the_digest_covers_names_and_bytes(self):
        a = approvals.pack_digest(self.w.room, "playback-1")
        (self.w.room / "deliverables" / "playback-1" / "what-we-heard.md").write_text("# Changed\n")
        b = approvals.pack_digest(self.w.room, "playback-1")
        self.assertNotEqual(a, b)
        (self.w.room / "deliverables" / "playback-1" / "what-we-heard.md").write_text("# What we heard\n")
        self.assertEqual(approvals.pack_digest(self.w.room, "playback-1"), a)
        (self.w.room / "deliverables" / "playback-1" / "sub" / "figures.md").rename(
            self.w.room / "deliverables" / "playback-1" / "sub" / "renamed.md")
        self.assertNotEqual(approvals.pack_digest(self.w.room, "playback-1"), a)

    def test_editing_a_file_after_approval_makes_the_approval_stale(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["CURRENT"])
        (self.w.room / "deliverables" / "playback-1" / "sub" / "figures.md").write_text("edited after approval\n")
        self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["STALE"])

    def test_a_deleted_pack_is_stale_not_an_error(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        import shutil
        shutil.rmtree(self.w.room / "deliverables" / "playback-1")
        self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["STALE"])

    def test_missing_empty_and_badly_named_packs_are_usage_errors(self):
        (self.w.room / "deliverables" / "empty").mkdir()
        for slug in ("nope", "empty", "../x", "a/b", "A B", "", "-x"):
            rc = self.w.run(["--to", str(self.w.room), "--pack", slug], answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, slug)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_a_symlink_inside_the_pack_is_refused(self):
        (self.w.room / "deliverables" / "playback-1" / "link.md").symlink_to(self.tmp / "outside.md")
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_a_hardlink_inside_the_pack_is_refused(self):
        import os
        (self.tmp / "hl.md").write_text("x\n")
        os.link(self.tmp / "hl.md", self.w.room / "deliverables" / "playback-1" / "hard.md")
        self.assertEqual(self.w.run(self.argv, answers=[fx.digest_prefix()]), approve.EXIT_USAGE)

    def test_a_registered_send_time_check_that_fails_blocks_the_approval(self):
        """07b/07c register the price-age and G6/G7 freshness re-checks here; the seam exists now."""
        approvals.PACK_CHECKS.append(lambda root, slug: ["a price line is older than the allowed age"])
        try:
            rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        finally:
            approvals.PACK_CHECKS.pop()
        self.assertEqual(rc, 1)
        self.assertIn("price line", self.w.err.getvalue())
        self.assertEqual(self.w.records(self.w.room, "approval"), [])


class ExceptionTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.argv = ["--to", str(self.w.room), "--exception", "owner unreachable, client call tomorrow", "--for", "jake"]

    def test_records_an_exception_for_the_absent_person_that_expires_in_seven_days(self):
        day0 = clock._dt.datetime(2026, 12, 1, 9, 0, tzinfo=clock._UTC)
        with clock.frozen(day0):
            self.assertEqual(self.w.run(self.argv, answers=[fx.digest_prefix()]), 0, self.w.err.getvalue())
            (p,) = self.w.records(self.w.room, "approval")
            rec = load(p)
            self.assertEqual((rec["kind"], rec["subject"]), ("exception", "jake"))
            self.assertEqual(rec["text"], "owner unreachable, client call tomorrow")
            self.assertEqual(rec["provenance"]["verb"], "eng approve --exception")
            self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["ACTIVE"])
        with clock.frozen(day0 + clock._dt.timedelta(days=6, hours=23)):
            self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["ACTIVE"])
        with clock.frozen(day0 + clock._dt.timedelta(days=7, hours=1)):
            self.assertEqual([e["state"] for e in approvals.evaluate(self.w.room)], ["EXPIRED"])

    def test_the_absent_person_must_be_someone_else_and_registered(self):
        for who in ("jacob", "nobody", "Jake", ""):
            rc = self.w.run(["--to", str(self.w.room), "--exception", "reason", "--for", who],
                            answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, who)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_a_reason_and_a_person_are_both_required(self):
        for args in (["--exception", "reason"], ["--exception", "", "--for", "jake"],
                     ["--exception", "x\ny", "--for", "jake"], ["--exception", "x" * 501, "--for", "jake"]):
            self.assertEqual(self.w.run(["--to", str(self.w.room)] + args, answers=[fx.digest_prefix()]),
                             approve.EXIT_USAGE, args)


class ConsentTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        recfix.put(self.w.crm, "contact", 1)
        self.contact = recfix.rid("contact", 1)

    def argv(self, *rest):
        return ["--to", str(self.w.crm), "--consent", self.contact, *rest]

    def test_records_a_basis_with_a_provenance_stamp_in_the_crm_consent_store(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 1, 10, 0, tzinfo=clock._UTC)):
            rc = self.w.run(self.argv("basis", "--basis", "legitimate-interest"), answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.records(self.w.crm, "consent")
        rec = load(p)
        self.assertEqual((rec["contact"], rec["kind"], rec["basis"], rec["date"]),
                         (self.contact, "basis", "legitimate-interest", "2026-12-01"))
        self.assertEqual(rec["provenance"]["verb"], "eng approve --consent")
        self.assertEqual(rec["provenance"]["person"], "jacob")

    def test_unsubscribe_and_do_not_contact_take_no_basis(self):
        for kind in ("unsubscribe", "do-not-contact"):
            self.assertEqual(self.w.run(self.argv(kind), answers=[fx.digest_prefix()]), 0, kind)
        self.assertEqual(len(self.w.records(self.w.crm, "consent")), 2)
        for kind in ("unsubscribe", "do-not-contact"):
            self.assertEqual(self.w.run(self.argv(kind, "--basis", "consent"), answers=[fx.digest_prefix()]),
                             approve.EXIT_USAGE)

    def test_a_basis_record_needs_a_basis_and_only_the_closed_values(self):
        self.assertEqual(self.w.run(self.argv("basis"), answers=[fx.digest_prefix()]), approve.EXIT_USAGE)
        self.assertEqual(self.w.run(self.argv("basis", "--basis", "vibes"), answers=[fx.digest_prefix()]),
                         approve.EXIT_USAGE)
        self.assertEqual(self.w.run(self.argv("forever"), answers=[fx.digest_prefix()]), approve.EXIT_USAGE)

    def test_the_contact_must_exist_in_this_crm(self):
        rc = self.w.run(["--to", str(self.w.crm), "--consent", "ct_ffffffff", "unsubscribe"],
                        answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)
        rc = self.w.run(["--to", str(self.w.crm), "--consent", "not-an-id", "unsubscribe"], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertEqual(self.w.records(self.w.crm, "consent"), [])

    def test_an_explicit_real_date_is_accepted_and_an_impossible_one_is_not(self):
        self.assertEqual(self.w.run(self.argv("unsubscribe", "--date", "2026-11-30"), answers=[fx.digest_prefix()]), 0)
        self.assertEqual(self.w.run(self.argv("unsubscribe", "--date", "2026-02-30"), answers=[fx.digest_prefix()]),
                         approve.EXIT_USAGE)
        self.assertEqual(self.w.run(self.argv("unsubscribe", "--date", "yesterday"), answers=[fx.digest_prefix()]),
                         approve.EXIT_USAGE)

    def test_only_a_crm_container_takes_a_consent(self):
        rc = self.w.run(["--to", str(self.w.room), "--consent", self.contact, "unsubscribe"],
                        answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)

    def test_the_typed_challenge_is_required(self):
        self.assertEqual(self.w.run(self.argv("unsubscribe"), answers=["nope"]), approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(self.w.records(self.w.crm, "consent"), [])


class SentTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.draft = recfix.rid("draft", 1)
        recfix.put(self.w.outreach, "draft", 1)
        (self.w.outreach / "drafts" / (self.draft + ".md")).write_text("Hello, a sourced draft.\n")

    def argv(self, *rest):
        return ["--to", str(self.w.outreach), "--sent", self.draft, *rest]

    def test_records_that_a_person_sent_the_draft_bound_to_its_body(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 4, 9, 30, tzinfo=clock._UTC)):
            rc = self.w.run(self.argv(), answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.records(self.w.outreach, "send-log")
        rec = load(p)
        self.assertEqual((rec["draft"], rec["date"]), (self.draft, "2026-12-04"))
        self.assertEqual(rec["provenance"]["verb"], "eng approve --sent")
        body = (self.w.outreach / "drafts" / (self.draft + ".md")).read_bytes()
        self.assertEqual(rec["inputs_digest"], "sha256:" + hashlib.sha256(body).hexdigest())
        self.assertEqual([x for x in records.validate(self.w.outreach, "outreach", people={"jacob", "jake"})
                          if x.level == "error"], [])

    def test_an_unknown_or_malformed_draft_is_refused(self):
        for d in ("dr_ffffffff", "draft-1", "../x"):
            rc = self.w.run(["--to", str(self.w.outreach), "--sent", d], answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, d)
        self.assertEqual(self.w.records(self.w.outreach, "send-log"), [])

    def test_a_draft_without_its_body_file_is_refused(self):
        (self.w.outreach / "drafts" / (self.draft + ".md")).unlink()
        self.assertEqual(self.w.run(self.argv(), answers=[fx.digest_prefix()]), approve.EXIT_USAGE)

    def test_a_second_record_for_the_same_draft_is_refused_as_a_likely_mistake(self):
        self.assertEqual(self.w.run(self.argv(), answers=[fx.digest_prefix()]), 0)
        self.assertEqual(self.w.run(self.argv(), answers=[fx.digest_prefix()]), 1)
        self.assertEqual(len(self.w.records(self.w.outreach, "send-log")), 1)

    def test_only_an_outreach_container_takes_a_send_record(self):
        rc = self.w.run(["--to", str(self.w.crm), "--sent", self.draft], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)


class ListTests(support.TempCase):
    def test_no_argument_lists_what_awaits_the_person_and_writes_nothing(self):
        w = fx.World(self.tmp)
        recfix.put(w.room, "requirement", 1)
        w.run(["--to", str(w.room), "--attest", "G5", "ok"], answers=[fx.digest_prefix()])
        recfix.put(w.room, "requirement", 2, statement="more")
        before = w.tree(w.room)
        w.opened = 0
        rc = w.run(["--to", str(w.room)])
        self.assertEqual(rc, 0)
        self.assertEqual(w.tree(w.room), before)
        self.assertIn("STALE", w.out.getvalue())
        self.assertEqual(w.opened, 0)  # a listing needs no challenge


if __name__ == "__main__":
    unittest.main()
