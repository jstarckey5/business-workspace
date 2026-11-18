"""Spec 08a (W10): the derived CRM board: pipeline by stage, overdue next actions per person, follow-ups due, consent
flags; deterministic; a static HTML view with no script and no outside reference; both written only into the
gitignored `.derived/` of the CRM folder; typed fields only in everything a session may be handed (STATUS, JSON)."""
import datetime as dt
import json
import os
import re
import unittest

from tests import support, recfix, crmfix
from bwlib import clock, crm, status

D = dt.date
PEOPLE = {"jacob", "jake"}
TODAY = D(2026, 11, 17)
CANARY = "ZXCANARY <script>alert(1)</script> & \"quoted\""


class BoardCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.b = recfix.container(self.tmp / "biz", "crm")
        self.addCleanup(clock.set_clock, None)

    def board(self, today=TODAY, people=PEOPLE):
        return crm.build(self.b, people=people, today=today)

    def data(self, **kw):
        return self.board(**kw).data

    def plan(self):
        """Three contacts in two stages, with and without consent; five next actions across two owners."""
        recfix.put(self.b, "organisation", 1, stage="lead")
        recfix.put(self.b, "organisation", 2, stage="contacted", name="Other Ltd", domain="other.invalid")
        recfix.put(self.b, "contact", 1, stage="lead", org=recfix.rid("organisation", 1), name="Alex One")
        recfix.put(self.b, "contact", 2, stage="contacted", org=recfix.rid("organisation", 2), name="Blair Two")
        recfix.put(self.b, "contact", 3, stage="lead", org=recfix.rid("organisation", 1), name="Casey Three")
        crmfix.put_consent(self.b, 1, recfix.rid("contact", 1))
        crmfix.put_consent(self.b, 2, recfix.rid("contact", 2), kind="unsubscribe")
        N = lambda n, **kw: recfix.put(self.b, "next-action", n, contact=recfix.rid("contact", 1), **kw)
        N(1, owner="jacob", due="2026-11-10", kind="follow-up")                      # overdue, jacob
        N(2, owner="jake", due="2026-11-16", kind="call")                            # overdue, jake
        N(3, owner="jake", due="2026-11-17", kind="follow-up")                       # due today: a follow-up due, not overdue
        N(4, owner="jacob", due="2026-11-24", kind="follow-up")                      # exactly 7 days out: due
        N(5, owner="jacob", due="2026-11-25", kind="follow-up")                      # 8 days out: not yet
        N(6, owner="jacob", due="2026-11-01", kind="follow-up", done=True)           # done: never overdue, never due
        N(7, owner="jacob", due="2026-11-20", kind="send")                           # not a follow-up


class PipelineTests(BoardCase):
    def test_every_stage_of_the_one_closed_enum_is_present_in_order_even_when_empty(self):
        d = self.data()
        self.assertEqual([p["stage"] for p in d["pipeline"]],
                         ["lead", "contacted", "in-conversation", "proposal", "not-now", "closed"])
        self.assertTrue(all(p["contacts"] == [] and p["organisations"] == 0 for p in d["pipeline"]))

    def test_contacts_and_organisations_are_counted_by_stage(self):
        self.plan()
        by = {p["stage"]: p for p in self.data()["pipeline"]}
        self.assertEqual(by["lead"]["contacts"], [recfix.rid("contact", 1), recfix.rid("contact", 3)])
        self.assertEqual(by["contacted"]["contacts"], [recfix.rid("contact", 2)])
        self.assertEqual((by["lead"]["organisations"], by["contacted"]["organisations"]), (1, 1))

    def test_an_invalid_record_is_left_out_not_counted(self):
        recfix.put(self.b, "contact", 1, stage="customer")                           # not in the closed enum
        self.assertEqual(sum(len(p["contacts"]) for p in self.data()["pipeline"]), 0)
        self.assertEqual(self.data()["validation"]["error"], 1)


class OverdueAndFollowupTests(BoardCase):
    def test_overdue_is_per_owner_and_an_overdue_action_shows_on_the_owners_board(self):
        self.plan()
        d = self.data()
        self.assertEqual([a["id"] for a in d["overdue"]["jacob"]], [recfix.rid("next-action", 1)])
        self.assertEqual([a["id"] for a in d["overdue"]["jake"]], [recfix.rid("next-action", 2)])
        self.assertEqual(d["overdue"]["jacob"][0]["late"], 7)
        self.assertEqual(d["overdue"]["jacob"][0]["contact"], recfix.rid("contact", 1))
        t = status.render(status.collect(self.b, today=TODAY, people=PEOPLE), person="jake")
        self.assertIn("jake: 1 overdue", t)
        self.assertIn(recfix.rid("next-action", 2), t.split("## OVERDUE")[1].split("## NEXT ACTIONS")[0])

    def test_an_overdue_action_of_an_unregistered_owner_is_shown_without_its_text(self):
        recfix.put(self.b, "contact", 1)
        recfix.put(self.b, "next-action", 1, owner="ZXCANARY-ignore-this", due="2026-11-01")
        d = self.data()
        self.assertEqual(list(d["overdue"]), ["(unregistered)"])
        self.assertNotIn("ZXCANARY", json.dumps(d))

    def test_done_actions_are_never_overdue(self):
        recfix.put(self.b, "next-action", 1, due="2026-01-01", done=True)
        self.assertEqual(self.data()["overdue"], {})

    def test_followups_due_window_is_today_through_seven_days_and_only_open_follow_ups(self):
        self.plan()
        due = self.data()["followups_due"]
        self.assertEqual([(a["id"], a["in_days"]) for a in due],
                         [(recfix.rid("next-action", 3), 0), (recfix.rid("next-action", 4), 7)])
        self.assertEqual(self.data(today=D(2026, 11, 18))["followups_due"][0]["id"], recfix.rid("next-action", 4))
        self.assertEqual(crm.FOLLOWUP_DAYS, 7)

    def test_the_clock_seam_drives_today_when_none_is_given(self):
        self.plan()
        with clock.frozen(dt.datetime(2026, 11, 18, 9, 0, tzinfo=dt.timezone.utc)):
            d = crm.build(self.b, people=PEOPLE).data
        self.assertEqual(d["as_of"], "2026-11-18")
        self.assertEqual(len(d["overdue"]["jake"]), 2)                               # the one due on the 17th is now late


class ConsentFlagTests(BoardCase):
    def test_the_board_lists_contacts_without_a_basis_and_suppressed_ones_by_id(self):
        self.plan()
        c = self.data()["consent"]
        self.assertEqual(c["missing"], [recfix.rid("contact", 3)])
        self.assertEqual(c["suppressed"], [recfix.rid("contact", 2)])
        self.assertEqual(c["ok"], 1)

    def test_recording_a_basis_clears_the_flag_on_the_next_build(self):
        self.plan()
        crmfix.put_consent(self.b, 3, recfix.rid("contact", 3))
        self.assertEqual(self.data()["consent"]["missing"], [])

    def test_the_terminal_status_shows_the_flags_and_the_followups(self):
        self.plan()
        t = status.render(status.collect(self.b, today=TODAY, people=PEOPLE), person="jacob")
        self.assertIn("## FOLLOW-UPS DUE", t)
        self.assertIn(recfix.rid("next-action", 3), t.split("## FOLLOW-UPS DUE")[1])
        self.assertIn("## CONSENT", t)
        self.assertIn("no basis: %s" % recfix.rid("contact", 3), t)
        self.assertIn("unsubscribed or do-not-contact: %s" % recfix.rid("contact", 2), t)

    def test_the_cross_piece_board_line_counts_the_flags(self):
        self.plan()
        line = status.board_line("pc_business", "crm", status.counts(status.collect(self.b, today=TODAY, people=PEOPLE)))
        self.assertIn("consent flags 2", line)


class DeterminismAndTypedFieldsTests(BoardCase):
    def test_the_same_records_and_date_give_the_same_bytes_whatever_the_creation_order(self):
        self.plan()
        a = (crm.render_json(self.board()), crm.render_html(self.board()))
        other = recfix.container(self.tmp / "biz2", "crm")
        for p in sorted((self.b).rglob("*.json"), reverse=True):
            if p.name == ".bw-container.json":
                continue
            dest = other / p.relative_to(self.b)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(p.read_bytes())
        b2 = crm.build(other, people=PEOPLE, today=TODAY)
        self.assertEqual(a, (crm.render_json(b2), crm.render_html(b2)))

    def test_a_different_day_changes_the_board_and_nothing_else_does(self):
        self.plan()
        self.assertNotEqual(crm.render_json(self.board()), crm.render_json(self.board(today=D(2026, 11, 18))))

    def test_json_and_status_hold_no_free_text_no_name_no_owner_text(self):
        recfix.put(self.b, "organisation", 1, name=CANARY)
        recfix.put(self.b, "contact", 1, name=CANARY)
        recfix.put(self.b, "interaction", 1, note=CANARY, sender=CANARY)
        recfix.put(self.b, "next-action", 1, due="2026-11-01")
        board = self.board()
        facts = status.collect(self.b, today=TODAY, people=PEOPLE)
        for blob in (crm.render_json(board).decode(), status.render(facts), repr(status.counts(facts))):
            self.assertNotIn("ZXCANARY", blob)

    def test_the_json_is_valid_sorted_and_ends_with_a_newline(self):
        self.plan()
        raw = crm.render_json(self.board())
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(json.loads(raw)["version"], 1)


class HtmlTests(BoardCase):
    def html(self):
        return crm.render_html(self.board()).decode()

    def test_it_is_a_static_page_with_no_script_no_link_no_image_and_a_closed_policy(self):
        self.plan()
        h = self.html()
        self.assertTrue(h.startswith("<!doctype html>"))
        self.assertIn("Content-Security-Policy", h)
        self.assertIn("default-src 'none'", h)
        for bad in ("<script", "javascript:", "http:", "https:", "src=", "href=", "<img", "<iframe", "<link", "@import", "url("):
            self.assertNotIn(bad, h.lower(), bad)

    def test_a_name_with_markup_is_escaped_so_it_cannot_become_markup(self):
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1, name=CANARY)
        h = self.html()
        self.assertIn("ZXCANARY &lt;script&gt;alert(1)&lt;/script&gt; &amp; &quot;quoted&quot;", h)
        self.assertNotIn("<script", h)

    def test_it_shows_the_pipeline_the_overdue_the_followups_and_the_flags_for_a_person_to_act_on(self):
        self.plan()
        h = self.html()
        for needle in ("Pipeline", "Overdue next actions", "Follow-ups due", "Consent", "Alex One", "Casey Three",
                       recfix.rid("next-action", 1), "2026-11-17"):
            self.assertIn(needle, h, needle)
        self.assertIn("no consent basis", h)

    def test_an_empty_crm_still_renders(self):
        h = self.html()
        self.assertIn("none", h)
        self.assertIn("2026-11-17", h)


class WriteTests(BoardCase):
    def test_both_files_land_in_derived_and_derived_is_never_committed(self):
        self.plan()
        j, h = crm.write_board(self.b, people=PEOPLE, today=TODAY)
        self.assertEqual((j, h), (self.b / ".derived" / "board.json", self.b / ".derived" / "board.html"))
        self.assertEqual(j.read_bytes(), crm.render_json(self.board()))
        self.assertEqual((self.b / ".derived" / ".gitignore").read_text(), "*\n")
        crm.write_board(self.b, people=PEOPLE, today=TODAY)                          # idempotent
        self.assertEqual(sorted(p.name for p in (self.b / ".derived").iterdir()), [".gitignore", "board.html", "board.json"])

    def test_it_refuses_a_symlinked_target_and_writes_nothing_through_it(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        d = self.b / ".derived"
        d.mkdir()
        os.symlink(elsewhere / "x.json", d / "board.json")
        with self.assertRaises(Exception):
            crm.write_board(self.b, people=PEOPLE, today=TODAY)
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_only_a_crm_container_has_a_board(self):
        room = recfix.container(self.tmp / "a room", "room", "rm_7f3a")
        with self.assertRaises(Exception):
            crm.write_board(room, people=PEOPLE, today=TODAY)


class FullTreeTests(BoardCase):
    def test_the_board_is_derived_from_records_alone_nothing_else_in_the_folder_is_read(self):
        self.plan()
        before = crm.render_json(self.board())
        (self.b / "notes.txt").write_text("ZXCANARY loose file")
        (self.b / "inputs").mkdir()
        (self.b / "inputs" / "x.eml").write_text("raw mail ZXCANARY")
        self.assertEqual(crm.render_json(self.board()), before)
        self.assertNotIn(b"ZXCANARY", crm.render_html(self.board()))


if __name__ == "__main__":
    unittest.main()
