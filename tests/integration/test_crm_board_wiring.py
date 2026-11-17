"""Spec 08a (W10 part, "both operators can add, update and see the board"): the board is rebuilt where the other derived
views are (`eng close`, `eng open`, `eng index build`) and is never committed. Real git, a LOCAL bare remote and
injected seams; nothing can reach a network."""
import json
import unittest

from tests import support, recfix, crmfix
from tests.crmfix import CrmWorld
from tests.openfix import OpenWorld
from bwlib import crm

G = support.git
ENG = [support.PYTHON, "-I", str(support.ROOT / "machinery" / "lib" / "eng.py")]


class CloseWiringTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)

    def add_work(self, who="jacob"):
        b = self.w.crm(who)
        recfix.put(b, "organisation", 1)
        recfix.put(b, "contact", 1)
        recfix.put(b, "next-action", 1, owner=who, due="2020-01-01")                  # long overdue
        return b

    def test_close_writes_the_board_into_derived_and_it_is_never_committed(self):
        b = self.add_work()
        rc, out, err = self.w.close("jacob")
        self.assertEqual(rc, 0, err)
        data = json.loads((b / ".derived" / "board.json").read_text())
        self.assertEqual(data["overdue"]["jacob"][0]["id"], recfix.rid("next-action", 1))
        self.assertTrue((b / ".derived" / "board.html").read_text().startswith("<!doctype html>"))
        self.assertNotIn(".derived", G(b, "ls-files", env=self.w.env).stdout)
        self.assertEqual(G(b, "status", "--porcelain", env=self.w.env).stdout, "")
        self.assertEqual(self.w.pushed, ["main"])

    def test_the_pushed_commit_holds_records_and_no_derived_view_and_no_name_in_a_view(self):
        b = self.add_work()
        self.w.close("jacob")
        files = G(b, "ls-tree", "-r", "--name-only", "HEAD", env=self.w.env).stdout.split()
        self.assertFalse([f for f in files if f.startswith(".derived") or f.endswith(".html")])
        self.assertIn("contacts/%s.json" % recfix.rid("contact", 1), files)

    def test_a_validation_error_still_gets_a_board_and_goes_to_wip(self):
        b = self.add_work()
        recfix.put(b, "contact", 2, stage="customer")                                 # outside the closed enum
        rc, out, err = self.w.close("jacob")
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads((b / ".derived" / "board.json").read_text())["validation"]["error"], 1)
        self.assertIn("wip/jacob/", out)


class IndexBuildTests(support.TempCase):
    def test_eng_index_build_in_a_crm_writes_the_board_too_and_a_room_does_not(self):
        env = support.clean_env(self.tmp)
        crm_dir = recfix.container(self.tmp / "biz", "crm")
        recfix.put(crm_dir, "organisation", 1)
        recfix.put(crm_dir, "contact", 1)
        r = support.run(ENG + ["index", "build", crm_dir], env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((crm_dir / ".derived" / "board.json").is_file())
        self.assertTrue((crm_dir / ".derived" / "board.html").is_file())
        self.assertTrue((crm_dir / ".derived" / "index.json").is_file())
        room = recfix.container(self.tmp / "a room", "room", "rm_7f3a")
        r = support.run(ENG + ["index", "build", room], env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((room / ".derived" / "board.json").exists())


class OpenWiringTests(support.TempCase):
    def test_eng_open_business_rebuilds_the_board_before_the_session_starts(self):
        w = OpenWorld(self.tmp)
        biz = w.c.business
        (biz / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        recfix.put(biz, "organisation", 1)
        recfix.put(biz, "contact", 1)
        rc = w.open(["business"], fetch=lambda r: None)
        self.assertEqual(rc, 0, w.err.getvalue())
        data = json.loads((biz / ".derived" / "board.json").read_text())
        self.assertEqual(data["consent"]["missing"], [recfix.rid("contact", 1)])
        self.assertIn("## CONSENT", w.out.getvalue())                                 # the terminal STATUS names the flag
        self.assertIn(recfix.rid("contact", 1), w.out.getvalue())


class RebuildAfterConsentTests(support.TempCase):
    """The consent verb (04b) is used here against a fixture CRM: the flag disappears at the next rebuild."""

    def test_a_contact_without_a_basis_is_flagged_until_eng_approve_consent_records_one(self):
        w = CrmWorld(self.tmp)
        b = w.crm("jacob")
        recfix.put(b, "organisation", 1)
        recfix.put(b, "contact", 1)
        ct = recfix.rid("contact", 1)
        self.assertEqual(crm.build(b, people={"jacob", "jake"}).data["consent"]["missing"], [ct])
        rc, out, err = w.consent("jacob", ct, "basis", "--basis", "legitimate-interest")
        self.assertEqual(rc, 0, err)
        (rec,) = list((b / "consent").glob("cs_*.json"))
        self.assertEqual(json.loads(rec.read_text())["provenance"]["person"], "jacob")
        board = crm.build(b, people={"jacob", "jake"}).data
        self.assertEqual((board["consent"]["missing"], board["consent"]["ok"]), ([], 1))
        rc, out, err = w.consent("jacob", ct, "unsubscribe")
        self.assertEqual(rc, 0, err)
        self.assertEqual(crm.build(b, people={"jacob", "jake"}).data["consent"]["suppressed"], [ct])


if __name__ == "__main__":
    unittest.main()
