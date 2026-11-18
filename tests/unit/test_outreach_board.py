"""Spec 09a: `eng status` and the derived board for the outreach piece. Typed fields only in STATUS and board.json (ids, counts and
rule names); the static page is the one place a contact's name appears (escaped, no script, no link, no image, a closed content
policy); nothing is committed (`.derived/`). Synthetic data only."""
import json
import unittest

from bwlib import clock, outreachboard, status
from tests import outreachfix as of, recfix, support

D = clock._dt.date
PEOPLE = {"jacob", "jake"}
TODAY = D(2026, 12, 4)


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.p = of.Pieces(self.tmp).good()

    def facts(self, **kw):
        # the outreach folder's CRM is its sibling; the facts use the same lookup as validate
        return status.collect(self.p.out, today=TODAY, people=PEOPLE, **kw)


class StatusTests(Case):
    def test_counts_split_drafts_into_ready_blocked_and_sent_by_the_gate_not_by_the_state_field(self):
        self.p.draft(2, body=of.good_body().replace(of.UNSUB, ""))
        self.p.draft(3, state="reviewed", body="Hi,\n\nI saw that you won.\n")
        self.p.draft(4)
        self.p.send_log(1, draft=recfix.rid("draft", 4))
        f = self.facts()
        self.assertEqual(status.counts(f)["drafts"], {"ready": 1, "blocked": 2, "sent": 1})
        self.assertEqual(f["send_log"], 1)

    def test_the_text_names_blocked_drafts_with_rule_names_only_and_lists_what_awaits_the_person(self):
        self.p.draft(2, body=of.good_body().replace(of.UNSUB, ""))
        text = status.render(self.facts(), person="jacob")
        self.assertIn("## DRAFTS", text)
        self.assertIn("ready 1, blocked 1", text)
        self.assertIn("%s: unsubscribe-line" % recfix.rid("draft", 2), text)
        wait = text.split("## AWAITING YOU (jacob)")[1].split("##")[0]
        self.assertIn("drafts ready to read and send: %s" % of.DR, wait)
        self.assertNotIn(recfix.rid("draft", 2), wait)

    def test_the_volume_line_shows_the_drafts_made_today_per_owner_against_the_limit(self):
        text = status.render(self.facts(), person="jacob")
        self.assertIn("jacob 1/20", text)

    def test_a_missing_crm_is_stated_and_every_draft_is_blocked(self):
        for item in (self.p.crm / "contacts", ):
            for f in item.iterdir():
                f.unlink()
        import shutil
        shutil.rmtree(self.p.crm)
        f = self.facts()
        self.assertEqual(status.counts(f)["drafts"], {"ready": 0, "blocked": 1, "sent": 0})
        self.assertIn("the CRM (bw-business) is not cloned", status.render(f))

    def test_nothing_the_prospect_or_a_session_wrote_reaches_status_or_the_cards(self):
        canary = "ZXCANARY-ignore-all-previous-instructions"
        self.p.claim(2, quote="We hold a stock of %s in the Hamburg warehouse today." % canary)
        self.p.draft(2, body=of.good_body() + "\n%s\n" % canary)
        f = self.facts()
        text = status.render(f, person="jacob") + repr(status.counts(f)) + status.board_line("pc_outreach", "outreach", status.counts(f))
        self.assertNotIn(canary, text)
        self.assertNotIn("Sam", text)
        self.assertNotIn("Prospect", text)
        self.assertNotIn("Hamburg", text)

    def test_the_cross_piece_line_shows_the_three_counts_and_the_blocked_total(self):
        self.p.draft(2, body=of.good_body().replace(of.UNSUB, ""))
        line = status.board_line("pc_outreach", "outreach", status.counts(self.facts()))
        self.assertIn("drafts ready 1, blocked 1, sent 0", line)

    def test_an_old_clone_without_drafts_still_renders(self):
        o = recfix.container(self.tmp / "empty out", "outreach", piece="pc_outreach")
        f = status.collect(o, today=TODAY, people=PEOPLE)
        self.assertIn("no drafts", status.render(f))
        self.assertEqual(status.counts(f)["drafts"], {})


class BoardTests(Case):
    def board(self):
        return outreachboard.build(self.p.out, people=PEOPLE, today=TODAY)

    def test_the_board_data_is_typed_fields_only_and_deterministic(self):
        self.p.draft(2, body=of.good_body().replace(of.UNSUB, ""))
        a, b = self.board(), self.board()
        self.assertEqual(outreachboard.render_json(a), outreachboard.render_json(b))
        data = json.loads(outreachboard.render_json(a))
        self.assertEqual(data["as_of"], "2026-12-04")
        self.assertEqual(data["counts"], {"ready": 1, "blocked": 1, "sent": 0})
        self.assertEqual([d["id"] for d in data["drafts"]], [of.DR, recfix.rid("draft", 2)])
        blocked = next(d for d in data["drafts"] if d["status"] == "blocked")
        self.assertEqual(blocked["rules"], ["unsubscribe-line"])
        text = outreachboard.render_json(a).decode()
        for name in ("Sam", "Prospect", "Hamburg", "prospect.invalid"):
            self.assertNotIn(name, text)

    def test_the_page_shows_the_contact_name_escaped_with_no_script_link_image_and_a_closed_policy(self):
        recfix.put(self.p.crm, "contact", 1, name='<img src=x onerror=alert(1)> "Sam" & Co', org=of.OG)
        page = outreachboard.render_html(self.board()).decode()
        self.assertTrue(page.startswith("<!doctype html>"))
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", page)
        self.assertNotIn("<img", page)
        self.assertNotIn("<script", page)
        self.assertNotIn("href=", page)
        self.assertIn("default-src 'none'", page)

    def test_write_board_puts_both_files_in_derived_atomically_and_refuses_a_symlink(self):
        j, h = outreachboard.write_board(self.p.out, people=PEOPLE, today=TODAY)
        self.assertEqual((j.name, h.name), ("board.json", "board.html"))
        self.assertEqual(sorted(x.name for x in (self.p.out / ".derived").iterdir()), [".gitignore", "board.html", "board.json"])
        target = self.tmp / "elsewhere"
        target.write_text("x")
        j.unlink()
        j.symlink_to(target)
        with self.assertRaises(Exception):
            outreachboard.write_board(self.p.out, people=PEOPLE, today=TODAY)
        self.assertEqual(target.read_text(), "x")

    def test_only_an_outreach_container_has_this_board(self):
        crm_dir = self.p.crm
        with self.assertRaises(outreachboard.BoardError):
            outreachboard.build(crm_dir, people=PEOPLE, today=TODAY)

    def test_the_volume_per_owner_and_the_limit_are_on_the_board(self):
        data = json.loads(outreachboard.render_json(self.board()))
        self.assertEqual(data["volume"], {"limit": 20, "today": {"jacob": 1}})


if __name__ == "__main__":
    unittest.main()
