"""Spec 07c, T31b (CR-17, IV-A6, IV-A4): a client message is drafted at any step and a PERSON sends it from their own mailbox; it is
recorded only by `eng approve --sent <message id>` (kind client-message, bound to the digest of the draft body, no second-person
approval). Every figure in it must come from a current cost line. T33: there is no `--client-decision` form. Synthetic data only."""
import hashlib
import json
import unittest
from pathlib import Path

from tests import approvefix as fx, recfix, support, trustfix
from bwlib import approve, messages, records

MID = recfix.rid("message", 1)


class MsgCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp)
        recfix.put(self.w.room, "message", 1, step="price", purpose="update", state="reviewed")

    def body(self, text, n=1):
        p = self.w.room / "messages" / ("%s.md" % recfix.rid("message", n))
        p.parent.mkdir(exist_ok=True)
        p.write_text(text)
        return p

    def sent(self, answers=None, who="jacob", extra=()):
        return self.w.approve(who, ["--sent", MID] + list(extra), answers)

    def records(self):
        return [self.w.load(p) for p in self.w.records("sent")]


class RecordingTests(MsgCase):
    def test_a_sent_record_is_bound_to_the_digest_of_the_draft_body_and_says_nothing_was_sent_from_here(self):
        p = self.body("Hello, thank you for the call. We will send the options on Friday.\n")
        self.assertEqual(self.sent(), 0, self.w.err.getvalue())
        (rec,) = self.records()
        self.assertEqual((rec["kind"], rec["message"]), ("client-message", MID))
        self.assertEqual(rec["inputs_digest"], "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(rec["provenance"]["verb"], "eng approve --sent")
        self.assertEqual(rec["provenance"]["person"], "jacob")
        self.assertIn("Nothing was sent from here", self.w.out.getvalue())
        self.assertEqual([e for e in records.validate(self.w.room, "room", people={"jacob", "jake"}) if e.level == "error"], [])

    def test_the_date_defaults_to_today_and_can_be_given(self):
        self.body("Thank you.\n")
        self.assertEqual(self.sent(extra=["--date", "2026-12-05"]), 0)
        self.assertEqual(self.records()[0]["date"], "2026-12-05")

    def test_no_second_person_is_asked_or_needed(self):
        """CR-17, IV-N10: one person, one prompt, no approval record, no signature, no second terminal."""
        self.body("Thank you.\n")
        self.assertEqual(self.sent(answers=[fx.digest_prefix()], who="jake"), 0)
        self.assertEqual(len(self.records()), 1)
        self.assertEqual(self.records()[0]["provenance"]["person"], "jake")
        self.assertEqual(self.w.records("approval"), [])
        self.assertEqual(self.w.tty.answers, [])                     # exactly one answer was consumed

    def test_a_wrong_code_records_nothing(self):
        self.body("Thank you.\n")
        self.assertEqual(self.sent(answers=["nope"]), approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(self.records(), [])

    def test_the_same_body_cannot_be_recorded_twice(self):
        self.body("Thank you.\n")
        self.sent()
        self.assertEqual(self.sent(), 1)
        self.assertEqual(len(self.records()), 1)
        self.assertIn("already", self.w.err.getvalue())

    def test_an_edited_body_is_a_new_message_to_record(self):
        p = self.body("Thank you.\n")
        self.sent()
        p.write_text("Thank you, and one more thing.\n")
        self.assertEqual(self.sent(), 0)
        self.assertEqual(len(self.records()), 2)

    def test_a_body_that_changes_while_the_person_confirms_records_nothing(self):
        p = self.body("Thank you.\n")

        def edit(shown):
            p.write_text("A different message.\n")
            return fx.digest_prefix()(shown)
        self.assertEqual(self.sent(answers=[edit]), 1)
        self.assertEqual(self.records(), [])
        self.assertIn("changed", self.w.err.getvalue())


class RefusalTests(MsgCase):
    def refused(self, text, why=None):
        self.body(text)
        rc = self.sent()
        self.assertEqual(rc, 1, self.w.err.getvalue())
        self.assertEqual(self.records(), [])
        self.assertEqual(self.w.tty.shown, [])                      # refused BEFORE the person was asked anything
        self.assertIn("Next:", self.w.err.getvalue())
        if why:
            self.assertIn(why, self.w.err.getvalue())

    def test_a_figure_that_is_not_in_the_cost_lines_is_refused(self):
        self.refused("The whole thing will cost $1,234 in the first year.\n", "cost lines")
        self.refused("It takes about 9 weeks.\n", "cost lines")
        self.refused("That is roughly 4000 in all.\n", "cost lines")

    def test_a_figure_spelled_out_a_percentage_and_an_internal_id_are_refused(self):
        self.refused("It will cost twenty dollars a month.\n")
        self.refused("We can save you 30% of the effort.\n")
        self.refused("See sc_0000dead for the page.\n")

    def test_a_figure_that_is_in_the_cost_lines_is_allowed(self):
        """The build hours of an option are 8, 14 and 26: a message may quote them as the cost line says."""
        self.body("In our estimate the work takes about 14 hours, and 26 on a bad day.\n")
        self.assertEqual(self.sent(), 0, self.w.err.getvalue())

    def test_a_money_figure_that_is_an_option_total_is_allowed(self):
        from bwlib import optionsmodel as M
        recs, _ = records.load_all(self.w.room, "room")
        t = M.option_totals(recs["cost-line"], self.w.pack.option_ids["zero-custom-code"])
        self.body("The one-off cost is about $%s.\n" % M.number(t["once"][1]))
        self.assertEqual(self.sent(), 0, self.w.err.getvalue())

    def test_dates_times_and_years_are_not_figures(self):
        self.body("Can we speak on 2026-12-01 at 3:30, or on any day in December 2026?\n")
        self.assertEqual(self.sent(), 0, self.w.err.getvalue())

    def test_a_figure_from_a_stale_cost_line_is_refused(self):
        n = int(self.w.pack.option_ids["custom-build"].split("_")[1], 16)
        o = self.w.pack.rec("option", n)
        o["label"] = "Changed after pricing"
        self.w.pack.write("option", n, o)
        self.refused("In our estimate the work takes about 14 hours.\n", "STALE")

    def test_a_message_with_no_figure_is_allowed_even_while_prices_are_stale(self):
        n = int(self.w.pack.option_ids["custom-build"].split("_")[1], 16)
        o = self.w.pack.rec("option", n)
        o["label"] = "Changed after pricing"
        self.w.pack.write("option", n, o)
        self.body("Thank you, we will be in touch.\n")
        self.assertEqual(self.sent(), 0, self.w.err.getvalue())

    def test_a_missing_message_a_missing_body_an_empty_body_and_a_linked_body_are_refused(self):
        self.assertEqual(self.sent(), 1)                              # no body file
        self.body("")
        self.assertEqual(self.sent(), 1)
        p = self.body("x")
        p.unlink()
        real = self.tmp / "elsewhere.md"
        real.write_text("Thank you.\n")
        p.symlink_to(real)
        self.assertEqual(self.sent(), 1)
        self.assertEqual(self.w.approve("jacob", ["--sent", recfix.rid("message", 7)]), 2)
        self.assertEqual(self.records(), [])

    def test_the_crm_and_thread_options_belong_to_outreach_not_a_message(self):
        self.body("Thank you.\n")
        self.assertEqual(self.sent(extra=["--thread", "abc"]), 2)
        self.assertEqual(self.sent(extra=["--crm", str(self.tmp)]), 2)

    def test_a_message_is_recorded_only_in_a_room(self):
        w2 = fx.World(self.tmp / "other")
        rc = w2.run(["--to", str(w2.outreach), "--sent", MID], answers=[fx.digest_prefix()])
        self.assertNotEqual(rc, 0)

    def test_the_gate_checks_run_again_at_the_moment_of_recording(self):
        """Send-time re-check (heads-up b): a cost line changed after the draft was written changes what is true NOW."""
        self.body("In our estimate the work takes about 14 hours.\n")
        for kind, ids in self.w.pack.cost_ids.items():
            n = int(ids["build-hours"].split("_")[1], 16)
            x = self.w.pack.rec("cost-line", n)
            x["likely"] = 15
            self.w.pack.write("cost-line", n, x)
        self.assertEqual(self.sent(), 1)
        self.assertIn("not in the cost lines", self.w.err.getvalue())


class OnlyApproveSentTests(MsgCase):
    """T31b, T33: the only way a message becomes `sent` is `eng approve --sent`; there is no client-decision form."""

    def test_there_is_no_client_decision_or_client_event_form_anywhere(self):
        for form in ("--client-decision", "--client-event", "--decision"):
            with self.assertRaises(approve.UsageError):
                approve.parse([form, "x"])
        self.assertNotIn("client-decision", approve.USAGE)
        self.assertNotIn("client-event", approve.USAGE)

    def test_intake_has_no_sent_or_decision_form(self):
        from bwlib import cli
        import io, contextlib
        for form in ("--sent", "--client-decision"):
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = cli.cmd_intake([form, MID])
            self.assertNotEqual(rc, 0)

    def test_a_session_cannot_mint_a_sent_record_with_engctl(self):
        import contextlib, io, os
        from bwlib import engctl
        old = os.getcwd()
        os.chdir(self.w.room)
        try:
            with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ValueError):
                engctl.cmd_new_id(["sent"], str(self.w.room))
        finally:
            os.chdir(old)

    def test_a_message_draft_has_no_state_that_says_sent(self):
        import jsonload
        schema = jsonload.load(records.SCHEMA_DIR / "message.schema.json")
        self.assertEqual(schema["properties"]["state"]["enum"], ["draft", "reviewed"])


class FiguresUnitTests(unittest.TestCase):
    def test_figures_found(self):
        self.assertEqual(messages.figure_values("It costs $1,234.50 and takes 14 hours, about 4000 in all."), [1234.5, 14.0, 4000.0])

    def test_dates_times_and_years_are_dropped(self):
        self.assertEqual(messages.figure_values("On 2026-12-01 at 3:30 in 2026, call 10 days later."), [10.0])

    def test_a_spelled_figure_is_reported(self):
        self.assertTrue(messages.spelled("twenty dollars a month"))
        self.assertFalse(messages.spelled("a few words"))


if __name__ == "__main__":
    unittest.main()
