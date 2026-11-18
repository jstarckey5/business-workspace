"""Cold review M3 (spec 08a): a suppression (unsubscribe, do-not-contact) FAILS SAFE.

`records.load_all` drops a record with any schema error, so a do-not-contact file with one stray property used to vanish from
the consent view and the contact flipped to "has a basis, ok to contact". The consent view now reads the `consent/` folder
with a lenient reader: any readable entry whose kind is a suppression and whose contact matches suppresses, whatever else is
wrong with it (the validation error stays visible); a consent file that cannot be read at all means NOBODY is known to be ok to
contact, never "ignored". A basis can only come from a valid record."""
import json
import os
import unittest

from tests import support, recfix, crmfix
from bwlib import crm, records, status

PEOPLE = {"jacob", "jake"}
CT, OTHER = recfix.rid("contact", 1), recfix.rid("contact", 2)


class FailSafeCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.b = recfix.container(self.tmp / "biz", "crm")
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1)
        recfix.put(self.b, "contact", 2, name="Pat Other")
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        crmfix.put_consent(self.b, 2, OTHER, at="2026-12-01T10:00:00Z")

    def consent(self):
        return crm.build(self.b, people=PEOPLE).data["consent"]

    def errors(self):
        return [p for p in records.validate(self.b, "crm", people=PEOPLE) if p.level == "error"]

    def file(self, n):
        return self.b / "consent" / ("%s.json" % recfix.rid("consent", n))

    def damage(self, n, fn):
        p = self.file(n)
        rec = json.loads(p.read_text())
        fn(rec)
        p.write_text(json.dumps(rec))


class StrayFieldTests(FailSafeCase):
    """The reviewer's repro (X2): one unknown property on the do-not-contact file."""

    def setUp(self):
        super().setUp()
        crmfix.put_consent(self.b, 3, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")

    def test_baseline_the_valid_do_not_contact_suppresses(self):
        self.assertEqual(self.consent()["suppressed"], [CT])

    def test_one_stray_property_does_not_stop_it_suppressing_and_the_error_stays_visible(self):
        self.damage(3, lambda r: r.update(note="x"))
        c = self.consent()
        self.assertEqual((c["suppressed"], c["ok"], c["unreadable"]), ([CT], 1, 0))      # the other contact keeps its basis
        errs = self.errors()
        self.assertEqual([p.path for p in errs], ["consent/%s.json" % recfix.rid("consent", 3)])
        self.assertIn("unexpected property", errs[0].message)
        self.assertEqual(self.consent()["suppressed"], [CT])

    def test_every_kind_of_damage_to_the_other_fields_still_suppresses(self):
        damages = {"stray property": lambda r: r.update(note="x"), "no date": lambda r: r.pop("date"),
                   "bad date": lambda r: r.update(date="soon"), "no provenance": lambda r: r.pop("provenance"),
                   "provenance a string": lambda r: r.update(provenance="jacob"),
                   "bad stamp": lambda r: r["provenance"].update(at="yesterday"),
                   "wrong id": lambda r: r.update(id="cs_ffffffff"), "no id": lambda r: r.pop("id"),
                   "no created": lambda r: r.pop("created"), "a basis field on a suppression": lambda r: r.update(basis="consent"),
                   "wrong verb": lambda r: r["provenance"].update(verb="eng approve --sent"),
                   "a number for the date": lambda r: r.update(date=20261205)}
        for label, fn in damages.items():
            crmfix.put_consent(self.b, 3, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")
            self.damage(3, fn)
            self.assertEqual(self.consent()["suppressed"], [CT], label)

    def test_a_damaged_unsubscribe_suppresses_too(self):
        crmfix.put_consent(self.b, 3, CT, kind="unsubscribe", at="2026-12-05T10:00:00Z")
        self.damage(3, lambda r: r.update(note="x"))
        self.assertEqual(self.consent()["suppressed"], [CT])

    def test_a_damaged_suppression_with_a_garbled_stamp_outranks_a_later_basis(self):
        """It cannot be placed in time, so it is treated as the latest word until a person fixes it."""
        self.damage(3, lambda r: r["provenance"].update(at="not a time"))
        crmfix.put_consent(self.b, 4, CT, kind="basis", at="2027-01-01T00:00:00Z")
        self.assertEqual(self.consent()["suppressed"], [CT])

    def test_it_only_suppresses_the_contact_it_names(self):
        self.damage(3, lambda r: r.update(note="x"))
        c = self.consent()
        self.assertEqual(c["suppressed"], [CT])
        self.assertEqual(c["missing"], [])
        self.assertEqual(c["ok"], 1)                                                     # the OTHER contact is unaffected

    def test_the_status_agrees_with_the_board(self):
        self.damage(3, lambda r: r.update(note="x"))
        text = status.render(status.collect(self.b, people=PEOPLE), person="jacob")
        self.assertIn("unsubscribed or do-not-contact: %s" % CT, text)

    def test_a_damaged_suppression_is_still_the_state_the_validation_flag_sees(self):
        """The no-basis flag must not appear for a contact whose only entry is a damaged suppression."""
        recfix.put(self.b, "contact", 3, name="Third")
        crmfix.put_consent(self.b, 6, recfix.rid("contact", 3), kind="do-not-contact")
        self.damage(6, lambda r: r.update(note="x"))
        flags = [p for p in records.validate(self.b, "crm", people=PEOPLE) if "consent basis" in p.message]
        self.assertEqual(flags, [])


class UnreadableTests(FailSafeCase):
    def assert_nobody_is_ok(self, label):
        c = self.consent()
        self.assertEqual(c["ok"], 0, label)
        self.assertEqual(sorted(c["unknown"]), [CT, OTHER], label)
        self.assertGreaterEqual(c["unreadable"], 1, label)
        self.assertEqual(c["contactable"], [], label)

    def test_a_consent_file_that_is_not_json_means_nobody_is_known_to_be_ok(self):
        self.file(1).write_text("{not json")
        self.assert_nobody_is_ok("corrupt")
        self.assertTrue(self.errors())                                                   # and the error is shown

    def test_each_way_a_consent_file_can_be_unreadable_does_the_same(self):
        victim = self.file(2)
        original = victim.read_bytes()
        cases = {"empty": b"", "a list": b"[1, 2]", "a number": b"42", "nul bytes": b"\x00" * 20,
                 "duplicate key": b'{"kind": "basis", "kind": "unsubscribe"}', "too large": b" " * (records.MAX_RECORD_BYTES + 5),
                 "not utf-8": b"\xff\xfe\xfd"}
        for label, data in cases.items():
            victim.write_bytes(data)
            self.assert_nobody_is_ok(label)
            victim.write_bytes(original)
        self.assertEqual(self.consent()["unreadable"], 0)                                # non-vacuity: restored, all fine

    def test_a_symlink_or_a_hardlink_in_consent_is_unreadable_and_never_followed(self):
        elsewhere = self.tmp / "elsewhere.json"
        elsewhere.write_text(self.file(1).read_text())
        os.symlink(elsewhere, self.b / "consent" / "cs_0000000a.json")
        self.assert_nobody_is_ok("symlink")
        os.unlink(self.b / "consent" / "cs_0000000a.json")
        os.link(elsewhere, self.b / "consent" / "cs_0000000b.json")
        self.assert_nobody_is_ok("hardlink")

    def test_a_leftover_beside_a_consent_file_is_unreadable_not_ignored(self):
        """A merge or an editor leaves `cs_x.json.orig` or `.bak`: it may be a suppression nobody reads, so nobody is ok until
        a person removes it. Files that are not named like a consent entry (a README, a dot file) do not count."""
        (self.b / "consent" / "README.md").write_text("notes")
        (self.b / "consent" / ".DS_Store").write_text("x")
        self.assertEqual(self.consent()["unreadable"], 0)
        for leftover in ("cs_deadbeef.json.orig", "cs_deadbeef.json.bak", "cs_deadbeef.JSON", "cs_deadbeef.txt", "cs_deadbeef"):
            f = self.b / "consent" / leftover
            f.write_text("{}")
            self.assert_nobody_is_ok(leftover)
            f.unlink()
        self.assertEqual(self.consent()["unreadable"], 0)

    def test_a_linked_consent_folder_is_unreadable(self):
        real = self.tmp / "real consent"
        (self.b / "consent").rename(real)
        os.symlink(real, self.b / "consent")
        self.assert_nobody_is_ok("linked folder")

    def test_a_suppression_that_names_no_contact_or_has_an_unknown_kind_cannot_be_attributed_so_nobody_is_ok(self):
        for label, fn in (("no contact", lambda r: r.pop("contact")), ("a bad contact", lambda r: r.update(contact="somebody")),
                          ("an odd kind", lambda r: r.update(kind="do-not-contactt")), ("no kind", lambda r: r.pop("kind"))):
            crmfix.put_consent(self.b, 3, CT, kind="do-not-contact")
            self.damage(3, fn)
            self.assert_nobody_is_ok(label)
            self.file(3).unlink()

    def test_a_contact_with_a_real_suppression_stays_suppressed_and_is_not_downgraded_to_unknown(self):
        crmfix.put_consent(self.b, 3, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")
        self.file(2).write_text("{not json")
        c = self.consent()
        self.assertEqual(c["suppressed"], [CT])
        self.assertEqual(c["unknown"], [OTHER])

    def test_the_board_and_status_say_so_loudly(self):
        self.file(1).write_text("{not json")
        html = crm.render_html(crm.build(self.b, people=PEOPLE)).decode()
        self.assertIn("cannot be read", html)
        text = status.render(status.collect(self.b, people=PEOPLE), person="jacob")
        self.assertIn("CONSENT", text)
        self.assertRegex(text, r"unreadable consent file")
        self.assertIn("nobody is known to be ok to contact", text)


class BasisCanOnlyComeFromAValidRecordTests(FailSafeCase):
    def test_a_damaged_basis_grants_nothing_and_does_not_make_the_store_unreadable(self):
        recfix.put(self.b, "contact", 3, name="Third")
        crmfix.put_consent(self.b, 6, recfix.rid("contact", 3), kind="basis")
        self.damage(6, lambda r: r.update(note="x"))
        c = self.consent()
        self.assertEqual(c["missing"], [recfix.rid("contact", 3)])
        self.assertEqual((c["unreadable"], c["unknown"]), (0, []))
        self.assertTrue(self.errors())

    def test_a_basis_that_loses_its_basis_field_grants_nothing(self):
        recfix.put(self.b, "contact", 3, name="Third")
        crmfix.put_consent(self.b, 6, recfix.rid("contact", 3), kind="basis")
        self.damage(6, lambda r: r.pop("basis"))
        self.assertEqual(self.consent()["missing"], [recfix.rid("contact", 3)])


class ReportApiTests(FailSafeCase):
    """`crm.consent_report` is the ONE entry the future draft check calls."""

    def test_contactable_is_the_basis_contacts_with_no_flag(self):
        self.assertEqual(self.consent()["contactable"], [CT, OTHER])
        crmfix.put_consent(self.b, 3, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")
        self.assertEqual(self.consent()["contactable"], [OTHER])

    def test_the_report_for_a_folder_reads_it_the_same_way(self):
        crmfix.put_consent(self.b, 3, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")
        self.damage(3, lambda r: r.update(note="x"))
        rep = crm.report_for(self.b, people=PEOPLE)
        self.assertEqual(rep["states"][CT]["state"], "do-not-contact")
        self.assertEqual(rep["states"][OTHER]["state"], "basis")
        self.assertEqual(rep["overview"]["contactable"], [OTHER])


if __name__ == "__main__":
    unittest.main()
