"""Cold review M4 (spec 08a): tombstone digests are CONSULTED, and losing the salt is LOUD.

Before: the name and address digests that `eng admin erase-contact` writes were read by nothing, so a person erased while
do-not-contact came back as a new contact (new id, same name and address) with no basis flag at all, and a lost or regenerated
salt silently made every earlier tombstone invisible. Now: the board, STATUS, the consent verb, the interaction import and the
draft-check entry (`crm.report_for`) check a contact's name and the addresses of its incoming mail against the tombstones made
with THIS machine's salt; a re-added erased contact comes back suppressed when the erased one was suppressed (or its status is
unknown), flagged either way; and `tombstone.foreign(...) > 0` is surfaced in `eng doctor`, `eng status`, `eng open`, the board
and every verb that creates a salt or imports mail.

A salt-INDEPENDENT key was not built: see specs/NEXT.md (N-08a-1). Anything that survives the loss of a per-machine secret is
either a stored name or address, or a hash under a key kept next to the data, which is the dictionary attack the salt exists to
prevent."""
import io
import json
import os
import unittest

from tests import support, recfix, crmfix, approvefix as fx
from tests.crmfix import CrmWorld, Mail, tok
from bwlib import approve, crm, crmimport, doctor, status, tombstone

PEOPLE = {"jacob", "jake"}
OG = recfix.rid("organisation", 1)
CT, NEW = recfix.rid("contact", 1), recfix.rid("contact", 5)


class ErasedCase(support.TempCase):
    """A CRM in which contact 1 (with a name and one incoming address) has been erased through the real verb."""

    kind = "do-not-contact"

    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")
        self.cfg = self.tmp / "bw config"
        self.name = "Zed Prospect %s" % tok()
        self.addr = "zed.%s@prospect.invalid" % tok()
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1, name=self.name, org=OG)
        recfix.put(self.b, "interaction", 1, contact=CT, direction="in", sender=self.addr, thread_pointer="mid:" + "a" * 32)
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        if self.kind in ("do-not-contact", "unsubscribe"):
            crmfix.put_consent(self.b, 2, CT, kind=self.kind, at="2026-12-05T10:00:00Z")
        self.w.commit("jacob", "fixture")
        self.erase()

    def erase(self, contact=CT):
        deps = self.w.approve_deps("jacob", [fx.digest_prefix()])
        rc = approve.run_admin(["erase-contact", contact, "--to", str(self.b)], deps)
        self.assertEqual(rc, 0, deps.captured[2].getvalue())
        return deps

    def view(self):
        return tombstone.view(self.w.root, self.cfg)

    def readd(self, name=None, addr=None, n=5):
        """The same person comes back: a NEW contact id written directly (a session, or a merge from the other clone)."""
        recfix.put(self.b, "contact", n, name=name or self.name, org=OG)
        if addr:
            recfix.put(self.b, "interaction", 7, contact=recfix.rid("contact", n), direction="in", sender=addr,
                       thread_pointer="mid:" + "b" * 32)
        return recfix.rid("contact", n)

    def report(self, **kw):
        return crm.report_for(self.b, people=PEOPLE, tomb=self.view(), **kw)

    def board(self):
        return crm.build(self.b, people=PEOPLE, tomb=self.view()).data["consent"]


class ReAddedAfterDoNotContactTests(ErasedCase):
    def test_the_reviewers_repro_a_re_added_contact_comes_back_suppressed_not_merely_without_a_basis(self):
        new = self.readd()
        rep = self.report()
        self.assertEqual(rep["states"][new]["state"], "do-not-contact")
        self.assertEqual(rep["states"][new]["source"], "tombstone")
        c = rep["overview"]
        self.assertEqual((c["suppressed"], c["readded"], c["missing"]), ([new], [new], []))
        self.assertNotIn(new, c["contactable"])
        self.assertEqual(self.board()["suppressed"], [new])

    def test_it_is_found_by_the_address_of_its_incoming_mail_even_when_the_name_differs(self):
        new = self.readd(name="Someone Else Entirely", addr=self.addr)
        self.assertEqual(self.report()["states"][new]["state"], "do-not-contact")

    def test_it_is_found_by_name_alone_case_and_spacing_insensitive(self):
        new = self.readd(name="  " + self.name.upper() + " ")
        self.assertEqual(self.report()["states"][new]["state"], "do-not-contact")

    def test_an_unrelated_contact_is_untouched(self):
        other = self.readd(name="Pat Unrelated", addr="pat.%s@other.invalid" % tok())
        rep = self.report()
        self.assertEqual(rep["states"][other]["state"], "none")
        self.assertEqual(rep["overview"]["readded"], [])
        self.assertEqual(rep["overview"]["missing"], [other])

    def test_the_same_day_basis_does_not_lift_it_but_a_basis_on_a_later_day_does_and_says_so(self):
        new = self.readd()
        created = self.view().records[0]["created"]
        crmfix.put_consent(self.b, 8, new, at=created + "T10:00:00Z")
        self.assertEqual(self.report()["states"][new]["state"], "do-not-contact")        # a tie goes to the safer kind
        crmfix.put_consent(self.b, 9, new, at="2099-01-01T00:00:00Z")
        st = self.report()["states"][new]
        self.assertEqual((st["state"], st["relisted"]), ("basis", True))
        self.assertIn(new, self.report()["overview"]["relisted"])
        self.assertIn(new, self.report()["overview"]["readded"])                          # and it stays flagged as re-added

    def test_a_forged_or_untrusted_basis_cannot_lift_it(self):
        new = self.readd()
        p = crmfix.put_consent(self.b, 9, new, at="2099-01-01T00:00:00Z")
        rec = json.loads(p.read_text())
        rec["provenance"]["verb"] = "eng approve --sent"
        p.write_text(json.dumps(rec))
        self.assertEqual(self.report()["states"][new]["state"], "do-not-contact")

    def test_the_status_and_the_html_page_flag_it(self):
        new = self.readd()
        facts = status.collect(self.b, people=PEOPLE, tomb=self.view())
        text = status.render(facts, person="jacob")
        self.assertIn("re-added after an erasure", text)
        self.assertIn(new, text.split("re-added after an erasure")[1].splitlines()[0])
        html = crm.render_html(crm.build(self.b, people=PEOPLE, tomb=self.view())).decode()
        self.assertIn("erased", html)

    def test_without_a_view_nothing_changes_for_callers_that_do_not_pass_one(self):
        new = self.readd()
        self.assertEqual(crm.build(self.b, people=PEOPLE).data["consent"]["missing"], [new])


class UnsubscribeErasedTests(ErasedCase):
    kind = "unsubscribe"

    def test_an_erased_unsubscribe_comes_back_unsubscribed(self):
        new = self.readd()
        self.assertEqual(self.report()["states"][new]["state"], "unsubscribed")

    def test_the_tombstone_says_unsubscribe(self):
        self.assertEqual([t["suppression"] for t in self.view().records], ["unsubscribe"])


class DoNotContactTombstoneTests(ErasedCase):
    def test_the_tombstone_says_what_the_erased_contact_was(self):
        self.assertEqual([t["suppression"] for t in self.view().records], ["do-not-contact"])


class BasisOnlyErasedTests(ErasedCase):
    kind = "basis"

    def test_an_erased_contact_with_only_a_basis_comes_back_flagged_but_not_suppressed(self):
        new = self.readd()
        rep = self.report()
        self.assertEqual(rep["states"][new]["state"], "none")
        self.assertEqual(rep["overview"]["readded"], [new])
        self.assertEqual(rep["overview"]["suppressed"], [])

    def test_the_tombstone_says_none(self):
        self.assertEqual([t["suppression"] for t in self.view().records], ["none"])

    def test_a_tombstone_that_does_not_say_what_the_erased_contact_was_is_treated_as_do_not_contact(self):
        """Tombstones written before the field existed: fail safe."""
        (t,) = self.view().records
        p = self.w.root / "brain" / "tombstones" / (t["id"] + ".json")
        rec = json.loads(p.read_text())
        rec.pop("suppression")
        p.write_text(json.dumps(rec))
        new = self.readd()
        self.assertEqual(self.report()["states"][new]["state"], "do-not-contact")

    def test_an_import_for_such_a_contact_goes_through_with_a_loud_note(self):
        new = self.readd()
        r = crmimport.import_eml(self.b, Mail().bytes(), contact=new, person="jacob", registry=lambda: {},
                                 tomb_root=self.w.root, salt=tombstone.read_salt(self.cfg))
        self.assertIn("erased contact", " ".join(r["warnings"]))


class SaltLossIsLoudTests(ErasedCase):
    def other_salt_view(self):
        return tombstone.view(self.w.root, self.tmp / "another machine")                # a machine with no salt at all

    def test_a_machine_without_the_salt_sees_every_tombstone_as_foreign(self):
        v = self.other_salt_view()
        self.assertEqual((v.total, v.foreign), (1, 1))
        self.assertIn("1 of 1", v.note())
        self.assertIn("Next:", v.note())

    def test_a_machine_with_a_different_salt_sees_them_as_foreign_and_matches_nothing(self):
        tombstone.ensure_salt(self.tmp / "another machine")
        v = self.other_salt_view()
        self.assertEqual(v.foreign, 1)
        self.assertEqual(v.match_contact(self.name, [self.addr]), [])

    def test_this_machine_sees_none_as_foreign(self):
        v = self.view()
        self.assertEqual((v.total, v.foreign, v.note()), (1, 0, None))

    def test_the_board_and_status_say_it_when_there_is_a_foreign_tombstone(self):
        v = self.other_salt_view()
        c = crm.build(self.b, people=PEOPLE, tomb=v).data["consent"]
        self.assertEqual(c["tombstones"], {"total": 1, "foreign": 1})
        text = status.render(status.collect(self.b, people=PEOPLE, tomb=v), person="jacob")
        self.assertIn("tombstone(s) were made with another salt", text)
        html = crm.render_html(crm.build(self.b, people=PEOPLE, tomb=v)).decode()
        self.assertIn("another salt", html)
        self.assertEqual(status.counts(status.collect(self.b, people=PEOPLE, tomb=v))["consent_flags"], 1)

    def test_nothing_is_said_when_there_is_nothing_to_say(self):
        c = crm.build(self.b, people=PEOPLE, tomb=self.view()).data["consent"]
        self.assertEqual(c["tombstones"], {"total": 1, "foreign": 0})
        self.assertNotIn("another salt", status.render(status.collect(self.b, people=PEOPLE, tomb=self.view()), person="jacob"))

    def test_a_regenerated_salt_is_announced_by_the_verb_that_creates_it(self):
        (self.cfg / tombstone.SALT_NAME).unlink()                                         # the config directory was rebuilt
        salt, note = tombstone.ensure_salt_noting(self.cfg, self.w.root)
        self.assertEqual(len(salt), 32)
        self.assertIn("1 earlier tombstone", note)
        self.assertIn("Next:", note)
        # the note repeats for as long as tombstones exist that this salt cannot check: it is not a one-off
        self.assertEqual(tombstone.ensure_salt_noting(self.cfg, self.w.root)[1], note)

    def test_a_first_salt_with_no_tombstones_says_nothing(self):
        fresh = tombstone.ensure_salt_noting(self.tmp / "fresh machine", self.tmp / "empty root")
        self.assertEqual(fresh[1], "")

    def test_the_doctor_warns_with_the_next_step(self):
        rep = doctor.Report()
        crm.check_tombstones(rep, self.w.root, self.tmp / "another machine")
        self.assertIn("WARN", rep.text())
        self.assertIn("another salt", rep.text())
        self.assertIn("Next:", rep.text())
        self.assertFalse(rep.failed)
        ok = doctor.Report()
        crm.check_tombstones(ok, self.w.root, self.cfg)
        self.assertNotIn("WARN", ok.text())
        self.assertIn("OK", ok.text())
        none = doctor.Report()
        crm.check_tombstones(none, self.tmp / "empty root", self.cfg)
        self.assertNotIn("WARN", none.text())

    def test_an_unreadable_tombstone_file_is_a_doctor_warning_not_a_silent_skip(self):
        (self.w.root / "brain" / "tombstones" / "ts_0000000f.json").write_text("{not json")
        rep = doctor.Report()
        crm.check_tombstones(rep, self.w.root, self.cfg)
        self.assertIn("WARN", rep.text())
        self.assertIn("ts_0000000f.json", rep.text())

    def test_the_lost_salt_re_import_of_a_client_thread_is_allowed_but_never_silent(self):
        """The reviewer's X18: a thread marked as a client imported again after the salt was lost, without a word."""
        salt = tombstone.ensure_salt(self.cfg)
        m = Mail()
        recfix.put(self.b, "contact", 6, name="Fresh Person", org=OG)
        c6 = recfix.rid("contact", 6)
        r = crmimport.import_eml(self.b, m.bytes(), contact=c6, person="jacob", registry=lambda: {}, tomb_root=self.w.root,
                                 salt=salt)
        crmimport.mark_client(self.b, r["id"], person="jacob", tomb_root=self.w.root, salt=salt)
        with self.assertRaises(crmimport.ImportRefused):
            crmimport.import_eml(self.b, m.bytes(), contact=c6, person="jacob", registry=lambda: {}, tomb_root=self.w.root,
                                 salt=salt)
        (self.cfg / tombstone.SALT_NAME).unlink()
        salt2 = tombstone.ensure_salt(self.cfg)
        again = crmimport.import_eml(self.b, m.bytes(), contact=c6, person="jacob", registry=lambda: {},
                                     tomb_root=self.w.root, salt=salt2)
        self.assertTrue(again["warnings"])
        self.assertIn("cannot be recognised", " ".join(again["warnings"]))
        self.assertIn("Next:", " ".join(again["warnings"]))


class ImportConsultsTheTombstonesTests(ErasedCase):
    def setUp(self):
        super().setUp()
        self.salt = tombstone.read_salt(self.cfg)

    def imp(self, contact, mail, **kw):
        return crmimport.import_eml(self.b, mail.bytes(), contact=contact, person="jacob", registry=lambda: {},
                                    tomb_root=self.w.root, salt=self.salt, **kw)

    def tree(self):
        return support.tree_hash(self.b)

    def test_mail_from_an_address_that_was_erased_while_do_not_contact_is_refused_for_the_re_added_contact(self):
        new = self.readd(name="Renamed Person")
        before = self.tree()
        with self.assertRaises(crmimport.ImportRefused) as cm:
            self.imp(new, Mail(sender=self.addr))
        msg = str(cm.exception)
        self.assertIn("erased", msg)
        self.assertIn("Next:", msg)
        self.assertNotIn(self.addr, msg)
        self.assertNotIn(self.name, msg)
        self.assertEqual(self.tree(), before)

    def test_an_import_for_a_contact_whose_name_matches_is_refused_the_same_way(self):
        new = self.readd()
        with self.assertRaises(crmimport.ImportRefused):
            self.imp(new, Mail())

    def test_once_a_person_records_a_fresh_basis_on_a_later_day_the_import_goes_through(self):
        new = self.readd()
        crmfix.put_consent(self.b, 9, new, at="2099-01-01T00:00:00Z")
        r = self.imp(new, Mail())
        self.assertTrue(r["path"].is_file())

    def test_an_unrelated_sender_for_an_unrelated_contact_imports_normally_with_no_warning(self):
        other = self.readd(name="Pat Unrelated", n=6)
        r = self.imp(other, Mail())
        self.assertEqual(r["warnings"], [])


class ConsentVerbWarnsTests(ErasedCase):
    def test_recording_a_basis_for_a_re_added_contact_shows_the_person_what_they_are_overriding(self):
        new = self.readd()
        deps = self.w.approve_deps("jacob", [fx.digest_prefix()])
        rc = approve.run(["--to", str(self.b), "--consent", new, "basis", "--basis", "consent"], deps)
        self.assertEqual(rc, 0, deps.captured[2].getvalue())
        shown = "\n".join(deps.captured[0].shown)
        self.assertIn("matches an erased contact", shown)
        self.assertIn("do-not-contact", shown)

    def test_an_ordinary_contact_gets_no_such_line(self):
        recfix.put(self.b, "contact", 6, name="Pat Unrelated", org=OG)
        deps = self.w.approve_deps("jacob", [fx.digest_prefix()])
        rc = approve.run(["--to", str(self.b), "--consent", recfix.rid("contact", 6), "basis", "--basis", "consent"], deps)
        self.assertEqual(rc, 0, deps.captured[2].getvalue())
        self.assertNotIn("erased contact", "\n".join(deps.captured[0].shown))


if __name__ == "__main__":
    unittest.main()
