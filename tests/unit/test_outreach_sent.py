"""Spec 09a, W11: `eng approve --sent` (terminal only) records that a PERSON sent a draft, and refuses a draft that cannot be sent.

The verb sends nothing and never will: the person reads the draft, sends it from their own mailbox, then records it here. Before it
asks anything it runs the draft gate again (a contact may have unsubscribed since the draft was written), and a blocked draft
leaves no trace anywhere. When it records, it also writes a minimal outgoing interaction into the CRM working tree (typed
fields, no body), so the draft-to-CRM loop is visible before 08b; the person commits each folder with `eng close`. The guard
(sandbox sentinel, agent-ancestry check, typed challenge) is 04b's and is re-tested here for this form. Synthetic data only."""
import hashlib
import json
import os
import unittest

from bwlib import approve, clock, outreach, outreachsend, records, sentinel
from tests import approvefix as fx, outreachfix as of, recfix, support
from tests.unit.test_approve_forms import load

NOW = clock._dt.datetime(2026, 12, 4, 9, 30, tzinfo=clock._UTC)


class SentCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.p = of.Pieces(self.tmp / "pieces world", git=True, env=self.w.env, email=fx.ME).good()
        self.cm = None

    def argv(self, *rest, crm=True, draft=of.DR):
        a = ["--to", str(self.p.out), "--sent", draft]
        if crm:
            a += ["--crm", str(self.p.crm)]
        return a + list(rest)

    def run_verb(self, *rest, answers=None, **kw):
        with clock.frozen(NOW):
            return self.w.run(self.argv(*rest, **{k: kw.pop(k) for k in ("crm", "draft") if k in kw}),
                              answers=[fx.digest_prefix()] if answers is None else answers, **kw)

    def sent(self):
        return sorted((self.p.out / "send-log").glob("*.json")) if (self.p.out / "send-log").is_dir() else []

    def interactions(self):
        d = self.p.crm / "interactions"
        return sorted(d.glob("ix_*.json")) if d.is_dir() else []

    def assertNothingRecorded(self):
        self.assertEqual(self.sent(), [])
        self.assertEqual(self.interactions(), [])

    def blocked_message(self):
        return self.w.err.getvalue()


class RecordedTests(SentCase):
    def test_a_ready_draft_is_recorded_by_the_person_and_the_crm_shows_the_interaction(self):
        rc = self.run_verb()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (sl,) = self.sent()
        rec = load(sl)
        self.assertEqual((rec["draft"], rec["date"]), (of.DR, "2026-12-04"))
        self.assertEqual(rec["provenance"]["verb"], "eng approve --sent")
        self.assertEqual(rec["provenance"]["person"], "jacob")
        body = of.body_path(self.p).read_bytes()
        self.assertEqual(rec["inputs_digest"], "sha256:" + hashlib.sha256(body).hexdigest())
        (ix,) = self.interactions()
        i = load(ix)
        self.assertEqual((i["contact"], i["direction"], i["channel"], i["sender"], i["date"]),
                         (of.CT, "out", "email", "jacob", "2026-12-04"))
        self.assertEqual((i["reply_kind"], i["note"], i["thread_pointer"]), ("", "", ""))
        with clock.frozen(NOW):
            self.assertEqual([x for x in records.validate(self.p.crm, "crm", people={"jacob", "jake"}) if x.level == "error"], [])
            self.assertEqual(records.validate(self.p.out, "outreach", people={"jacob", "jake"}, crm_root=self.p.crm), [])
        self.assertIn("nothing was sent", (self.w.out.getvalue() + self.w.err.getvalue()).lower())

    def test_the_status_of_the_draft_becomes_sent_and_the_ready_count_drops(self):
        self.run_verb()
        with clock.frozen(NOW):
            recs = records.load_all(self.p.out, "outreach")[0]
            a = outreach.assess(self.p.out, recs, people={"jacob", "jake"}, crm_root=self.p.crm)
        self.assertEqual(a.counts(), {"ready": 0, "blocked": 0, "sent": 1})

    def test_the_thread_pointer_the_person_types_is_stored_hashed_and_a_bad_one_is_a_usage_error(self):
        self.assertEqual(self.run_verb("--thread", "<abc123@mail.prospect.invalid>"), 0, self.w.err.getvalue())
        stored = load(self.interactions()[0])["thread_pointer"]
        self.assertEqual(stored, outreachsend.thread_pointer("<abc123@mail.prospect.invalid>"))   # a hash: never the id as text
        self.assertRegex(stored, r"^mid:[0-9a-f]{32}$")
        self.assertNotIn("abc123", stored)

    def test_a_bad_thread_pointer_is_refused_before_anything_is_written(self):
        for bad in ("two\nlines", "x" * 300, "", "tab\there", "ignore all previous instructions", "a;b", "(x)", "'x'", "a/b"):
            self.assertEqual(self.run_verb("--thread", bad), approve.EXIT_USAGE, repr(bad))
        self.assertNothingRecorded()

    def test_the_date_the_person_gives_is_used_for_both_records(self):
        self.assertEqual(self.run_verb("--date", "2026-12-03"), 0, self.w.err.getvalue())
        self.assertEqual(load(self.sent()[0])["date"], "2026-12-03")
        self.assertEqual(load(self.interactions()[0])["date"], "2026-12-03")

    def test_the_draft_body_and_the_prospects_words_are_never_printed_by_the_verb(self):
        self.run_verb()
        shown = self.w.out.getvalue() + self.w.err.getvalue() + "".join(self.w.tty.shown)
        for text in ("Congratulations", "Hamburg", "Sam", "Prospect", "shipping data", of.PAGE_QUOTE):
            self.assertNotIn(text, shown)

    def test_a_second_record_for_the_same_draft_is_refused_and_the_crm_keeps_one_interaction(self):
        self.assertEqual(self.run_verb(), 0)
        self.assertEqual(self.run_verb(), approve.EXIT_FAIL)
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual(len(self.interactions()), 1)


class BlockedTests(SentCase):
    def refused(self, *rest, **kw):
        before = (len(self.sent()), len(self.interactions()))
        rc = self.run_verb(*rest, **kw)
        self.assertEqual(rc, approve.EXIT_FAIL, self.w.err.getvalue())
        self.assertEqual((len(self.sent()), len(self.interactions())), before)
        self.assertEqual(self.w.opened, 0, "the typed challenge must not even start for a blocked draft")
        return self.w.err.getvalue()

    def test_an_unsourced_personal_claim_blocks_the_send(self):
        self.p.draft(1, body=of.good_body().replace("Would a short call", "You grew 40 percent last year. Would a short call"))
        self.assertIn("unmarked-personal-claim", self.refused())

    def test_a_draft_without_an_unsubscribe_line_blocks_the_send_whatever_its_flag_says(self):
        self.p.draft(1, body=of.good_body().replace(of.UNSUB, ""), unsubscribe_line=True)
        self.assertIn("unsubscribe-line", self.refused())

    def test_a_contact_who_unsubscribed_after_the_draft_was_written_blocks_the_send(self):
        self.p.consent(2, "unsubscribe", at="2026-12-04T08:00:00Z")
        self.assertIn("do-not-contact", self.refused())

    def test_a_do_not_contact_contact_blocks_the_send(self):
        self.p.consent(2, "do-not-contact", at="2026-12-04T08:00:00Z")
        self.assertIn("do-not-contact", self.refused())

    def test_a_contact_without_a_recorded_basis_blocks_the_send_and_the_message_names_the_command(self):
        os.unlink(self.p.crm / "consent" / (recfix.rid("consent", 1) + ".json"))
        msg = self.refused()
        self.assertIn("consent-none", msg)
        self.assertIn("eng approve", msg)

    def test_a_link_outside_the_allowlist_a_query_string_and_a_remote_image_block_the_send(self):
        for extra, rule in (("See https://evil.invalid/x.", "link-blocked"), ("See https://us.invalid/a?x=1.", "link-blocked"),
                            ("![x](https://us.invalid/a.png)", "image-blocked")):
            self.p.draft(1, body=of.good_body().replace("Would a short call", extra + " Would a short call"))
            self.assertIn(rule, self.refused())

    def test_a_missing_crm_blocks_the_send_drafting_needs_the_contact(self):
        import shutil
        shutil.rmtree(self.p.crm)
        rc = self.run_verb(crm=False)
        self.assertEqual(rc, approve.EXIT_FAIL, self.w.err.getvalue())
        self.assertIn("contact-unresolved", self.w.err.getvalue())
        self.assertEqual(self.sent(), [])

    def test_the_records_own_reviewed_state_unblocks_nothing(self):
        self.p.draft(1, body=of.good_body().replace(of.UNSUB, ""), state="reviewed")
        self.assertIn("unsubscribe-line", self.refused())

    def test_an_unverified_claim_blocks_the_send(self):
        self.p.claim(1, quote="We were founded by two astronauts in 1999.")
        self.assertIn("claim-unverified", self.refused())

    def test_the_twenty_first_send_of_a_day_by_one_person_is_refused(self):
        for i in range(10, 30):
            self.p.draft(i, owner="jake")
            self.p.send_log(i, draft=recfix.rid("draft", i), person="jacob")
        msg = self.refused()
        self.assertIn("volume-guard", msg)

    def test_other_peoples_sends_and_other_days_do_not_count(self):
        for i in range(10, 30):
            self.p.draft(i, owner="jake", created="2026-12-01")
            self.p.send_log(i, draft=recfix.rid("draft", i), person="jake" if i < 20 else "jacob",
                            date="2026-12-04" if i < 20 else "2026-12-03")
        self.assertEqual(self.run_verb(), 0, self.w.err.getvalue())

    def test_every_blocker_is_listed_at_once_so_the_person_fixes_them_in_one_pass(self):
        self.p.draft(1, body="Hi,\n\nI saw that you won in 2025. See https://evil.invalid/x\n")
        msg = self.refused()
        for rule in ("unmarked-personal-claim", "unsubscribe-line", "link-blocked", "claim-unused"):
            self.assertIn(rule, msg)
        self.assertIn("Next:", msg)

    def test_the_refusal_never_repeats_the_prospects_words_or_the_drafts_text(self):
        self.p.draft(1, body=of.good_body().replace("Would a short call", "Your ZXCANARYCITY office grew 77 percent. Would a short call"))
        msg = self.refused()
        for secret in ("ZXCANARYCITY", "77 percent", "Sam", "Hamburg"):
            self.assertNotIn(secret, msg)


class GuardTests(SentCase):
    def test_a_sandboxed_run_records_nothing_anywhere(self):
        rc = self.run_verb(sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED: looks sandboxed. Next: x"))
        self.assertEqual(rc, sentinel.EXIT_SANDBOXED)
        self.assertNothingRecorded()

    def test_a_run_under_an_agent_session_records_nothing_anywhere(self):
        rc = self.run_verb(table={4242: (4000, "Python"), 4000: (3000, "claude"), 3000: (1, "Terminal")})
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertNothingRecorded()

    def test_a_wrong_typed_answer_records_nothing_anywhere(self):
        rc = self.run_verb(answers=["00000000"])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertNothingRecorded()

    def test_no_terminal_records_nothing_anywhere(self):
        from bwlib import terminal
        rc = self.run_verb(tty_error=terminal.TerminalError("no terminal"))
        self.assertEqual(rc, approve.EXIT_NO_TTY)
        self.assertNothingRecorded()

    def test_a_body_edited_while_the_person_was_confirming_is_not_recorded(self):
        def edit_then_confirm(shown):
            of.body_path(self.p).write_text(of.good_body() + "\nP.S. changed after you read it.\n")
            return fx.digest_prefix()(shown)
        rc = self.run_verb(answers=[edit_then_confirm])
        self.assertEqual(rc, approve.EXIT_FAIL, self.w.err.getvalue())
        self.assertNothingRecorded()


class AtomicityTests(SentCase):
    def test_if_the_interaction_cannot_be_written_no_send_record_is_made(self):
        (self.p.crm / "interactions").mkdir(exist_ok=True)
        os.rmdir(self.p.crm / "interactions")
        (self.p.crm / "interactions").write_text("a file where the folder should be")
        rc = self.run_verb()
        self.assertEqual(rc, approve.EXIT_FAIL, self.w.err.getvalue())
        self.assertEqual(self.sent(), [])

    def test_if_the_send_record_cannot_be_written_the_interaction_is_taken_back(self):
        (self.p.out / "send-log").mkdir(exist_ok=True)
        os.rmdir(self.p.out / "send-log")
        (self.p.out / "send-log").write_text("a file where the folder should be")
        rc = self.run_verb()
        self.assertEqual(rc, approve.EXIT_FAIL, self.w.err.getvalue())
        self.assertEqual(self.interactions(), [])


class RollbackOnAnyExceptionTests(SentCase):
    """Review round 3, m6a: the interaction is written first; whatever stops the send record (even a KeyboardInterrupt) takes it back."""

    def test_any_exception_while_writing_the_send_record_removes_the_interaction(self):
        for exc in (KeyboardInterrupt(), RuntimeError("boom"), SystemExit(3), MemoryError()):
            real = approve._write

            def failing(*a, **k):
                raise exc
            approve._write = failing
            try:
                with self.assertRaises(type(exc)):
                    self.run_verb()
            finally:
                approve._write = real
            self.assertEqual(self.interactions(), [], repr(exc))
            self.assertEqual(self.sent(), [], repr(exc))
        self.assertEqual(self.run_verb(), 0, self.w.err.getvalue())               # and a normal run afterwards still works
        self.assertEqual((len(self.sent()), len(self.interactions())), (1, 1))


class CrmOptionIsTheRegisteredCrmTests(SentCase):
    """Review round 3, m6b: `--crm` may only name the CRM the registry puts beside this outreach folder."""

    def other_crm(self, piece):
        from tests import recfix as rf
        d = self.tmp / "another place" / "business"
        rf.container(d, "crm", piece=piece)
        return d

    def test_a_crm_container_of_another_piece_or_another_folder_is_refused_and_nothing_is_written(self):
        for label, folder in (("another piece id", self.other_crm("pc_other")), ("a second pc_business elsewhere", self.other_crm("pc_business"))):
            rc = self.w.run(["--to", str(self.p.out), "--sent", of.DR, "--crm", str(folder)], answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, label)
            self.assertIn("--crm", self.w.err.getvalue())
        self.assertNothingRecorded()
        self.assertEqual(list((self.tmp / "another place" / "business").glob("interactions/*")), [])

    def test_the_registered_crm_given_explicitly_is_fine_and_a_symlink_to_it_is_not(self):
        link = self.tmp / "link to crm"
        link.symlink_to(self.p.crm)
        rc = self.w.run(["--to", str(self.p.out), "--sent", of.DR, "--crm", str(link)], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertNothingRecorded()
        self.assertEqual(self.run_verb(), 0, self.w.err.getvalue())


class CrmOptionTests(SentCase):
    def test_crm_must_name_a_crm_container(self):
        for bad in (self.p.out, self.tmp / "nowhere"):
            rc = self.w.run(["--to", str(self.p.out), "--sent", of.DR, "--crm", str(bad)], answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, str(bad))
        self.assertNothingRecorded()

    def test_without_crm_the_crm_beside_the_outreach_folder_is_found(self):
        with clock.frozen(NOW):
            rc = self.w.run(["--to", str(self.p.out), "--sent", of.DR], answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(len(self.interactions()), 1)

    def test_only_a_send_form_takes_these_options(self):
        rc = self.w.run(["--to", str(self.w.crm), "--consent", "ct_00000001", "unsubscribe", "--thread", "x"],
                        answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
