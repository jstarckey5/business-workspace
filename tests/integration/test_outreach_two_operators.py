"""Spec 09a (W12 for the outreach piece, and the wiring): two operators, two clones of each piece, a local bare origin per piece.

- the board is rebuilt at `eng close`, `eng open` and `eng index build`, written into the gitignored `.derived/` and never committed;
- two operators drafting at once never collide (every draft, claim and body is its own file with a random id), and each sees the
  other's drafts after a pull;
- the full loop: a person records the send (`eng approve --sent`), it lands in the outreach AND the CRM working trees, both are
  committed with `eng close`, and the other operator sees the send and the interaction after pulling;
- a consent change made by the other operator in the CRM blocks the draft here as soon as the CRM is pulled;
- the same prospect's draft cannot be sent twice from two clones that both pulled it (the second is refused after a pull).
Real git, a LOCAL bare remote and injected seams; nothing can reach a network. Synthetic data only."""
import json
import unittest

from bwlib import clock, outreachboard, records, status
from tests import outreachfix as of, recfix, support
from tests.outreachworld import TwoOperators

G = support.git
NOW = clock._dt.datetime(2026, 12, 4, 9, 30, tzinfo=clock._UTC)
ENG = [support.PYTHON, "-I", str(support.ROOT / "machinery" / "lib" / "eng.py")]


class WorldCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = TwoOperators(self.tmp)

    def statusof(self, who):
        with clock.frozen(NOW):
            return status.collect(self.w.folder(who), people={"jacob", "jake"}, today=NOW.date())


class BoardWiringTests(WorldCase):
    def test_close_writes_the_board_into_derived_and_it_is_never_committed(self):
        o = self.w.folder("jacob")
        with clock.frozen(NOW):
            rc, out, err = self.w.close("jacob")
        self.assertEqual(rc, 0, err)
        data = json.loads((o / ".derived" / "board.json").read_text())
        self.assertEqual(data["counts"], {"ready": 1, "blocked": 0, "sent": 0})
        self.assertTrue((o / ".derived" / "board.html").read_text().startswith("<!doctype html>"))
        files = G(o, "ls-tree", "-r", "--name-only", "HEAD", env=self.w.env).stdout.split()
        self.assertFalse([f for f in files if f.startswith(".derived")])
        self.assertEqual(G(o, "status", "--porcelain", env=self.w.env).stdout, "")

    def test_eng_index_build_in_an_outreach_folder_writes_the_board_and_the_index(self):
        o = self.w.folder("jacob")
        r = support.run(ENG + ["index", "build", o], env=self.w.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in ("board.json", "board.html", "index.json"):
            self.assertTrue((o / ".derived" / f).is_file(), f)

    def test_the_board_names_nothing_a_prospect_or_a_session_wrote_in_its_data_file(self):
        o = self.w.folder("jacob")
        with clock.frozen(NOW):
            outreachboard.write_board(o, people={"jacob", "jake"}, today=NOW.date())
        text = (o / ".derived" / "board.json").read_text()
        for s in ("Sam", "Prospect", "Hamburg", "warehouse"):
            self.assertNotIn(s, text)


class TwoOperatorsTests(WorldCase):
    def test_both_operators_see_the_seeded_draft_as_ready_and_neither_is_blocked_by_the_other(self):
        for who in ("jacob", "jake"):
            self.assertEqual(status.counts(self.statusof(who))["drafts"], {"ready": 1, "blocked": 0, "sent": 0}, who)

    def test_concurrent_drafting_does_not_conflict_and_each_sees_the_others_drafts_after_a_pull(self):
        pj, pk = self.w.folder("jacob"), self.w.folder("jake")
        for who, n in (("jacob", 20), ("jake", 30)):
            p = of.Pieces(self.tmp / ("scratch " + who), out=self.w.folder(who), crm_dir=self.w.folder(who, "crm"), crm=False)
            p.draft(n, owner=who)
        with clock.frozen(NOW):
            rc1, _, e1 = self.w.close("jacob")
            self.assertEqual(rc1, 0, e1)
            self.w.pull("jake")
            rc2, _, e2 = self.w.close("jake")
        self.assertEqual(rc2, 0, e2)
        self.w.pull("jacob")
        for who in ("jacob", "jake"):
            ids = sorted(p.stem for p in (self.w.folder(who) / "drafts").glob("dr_*.json"))
            self.assertEqual(ids, sorted([recfix.rid("draft", n) for n in (1, 20, 30)]), who)
        self.assertEqual([b for _n, b in self.w.pushed], ["main", "main"])

    def test_the_full_loop_a_person_records_the_send_both_trees_are_committed_and_the_other_operator_sees_it(self):
        with clock.frozen(NOW):
            rc, out, err = self.w.approve(["--to", str(self.w.folder("jacob")), "--sent", of.DR, "--date", "2026-12-04"])
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.w.close("jacob")[0], 0)
            self.assertEqual(self.w.close("jacob", "crm")[0], 0)
            self.w.pull("jake")
            self.w.pull("jake", "crm")
            st = self.statusof("jake")
        self.assertEqual(status.counts(st)["drafts"], {"ready": 0, "blocked": 0, "sent": 1})
        self.assertEqual(st["send_log"], 1)
        crm_jake = self.w.folder("jake", "crm")
        (ix,) = list((crm_jake / "interactions").glob("ix_*.json"))
        rec = json.loads(ix.read_text())
        self.assertEqual((rec["direction"], rec["channel"], rec["sender"], rec["contact"]), ("out", "email", "jacob", of.CT))
        self.assertEqual([x for x in records.validate(crm_jake, "crm", people={"jacob", "jake"}) if x.level == "error"], [])

    def test_a_second_operator_cannot_record_the_same_draft_again_after_pulling_the_first_record(self):
        with clock.frozen(NOW):
            self.assertEqual(self.w.approve(["--to", str(self.w.folder("jacob")), "--sent", of.DR])[0], 0)
            self.w.close("jacob")
            self.w.close("jacob", "crm")
            self.w.pull("jake")
            rc, out, err = self.w.approve(["--to", str(self.w.folder("jake")), "--sent", of.DR])
        self.assertEqual(rc, 1)
        self.assertIn("already exists", err)

    def test_an_unsubscribe_the_other_operator_recorded_blocks_the_draft_here_once_the_crm_is_pulled(self):
        with clock.frozen(NOW):
            rc, out, err = self.w.approve(["--to", str(self.w.folder("jake", "crm")), "--consent", of.CT, "unsubscribe"])
            self.assertEqual(rc, 0, err)
            self.assertEqual(self.w.close("jake", "crm")[0], 0)
            before = self.statusof("jacob")
            self.w.pull("jacob", "crm")
            after = self.statusof("jacob")
        self.assertEqual(status.counts(before)["drafts"]["blocked"], 0)       # not pulled yet: the old CRM says ok
        self.assertEqual(status.counts(after)["drafts"], {"ready": 0, "blocked": 1, "sent": 0})
        self.assertEqual(after["blocked_rules"], {of.DR: ["do-not-contact"]})
        with clock.frozen(NOW):
            rc, out, err = self.w.approve(["--to", str(self.w.folder("jacob")), "--sent", of.DR])
        self.assertEqual(rc, 1)
        self.assertIn("do-not-contact", err)


if __name__ == "__main__":
    unittest.main()
