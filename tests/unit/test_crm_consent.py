"""Spec 08a (W10): the consent state of a contact and the flag for a contact without a basis.

The state is derived from the append-only `consent/` store. A later entry supersedes an earlier one for the same
contact, and "later" is the writer's own stamp (`provenance.at`), NEVER the free `date` field a person types (a
backdated unsubscribe must not lose to an older basis). A tie goes to the safer kind.
"""
import unittest

from tests import support, recfix, crmfix
from bwlib import crm, records

CT = recfix.rid("contact", 1)


def cs(n, kind="basis", at="2026-12-01T10:00:00Z", date="2026-12-01", contact=CT, basis="legitimate-interest"):
    rec = recfix.make("consent", n, contact=contact, kind=kind, date=date, provenance=crmfix.provenance(at))
    if kind == "basis":
        rec["basis"] = basis
    else:
        rec.pop("basis", None)
    return rec["id"], rec


def states(*entries, contacts=(CT,)):
    consents = dict(entries)
    return crm.consent_states(consents, {c: recfix.make("contact", 1) for c in contacts})


class StateTests(unittest.TestCase):
    def test_a_contact_with_no_consent_entry_has_no_basis(self):
        self.assertEqual(states()[CT]["state"], "none")

    def test_a_basis_entry_gives_that_basis(self):
        s = states(cs(1, basis="existing-relationship"))[CT]
        self.assertEqual((s["state"], s["basis"]), ("basis", "existing-relationship"))

    def test_a_later_entry_supersedes_an_earlier_one(self):
        s = states(cs(1, at="2026-12-01T10:00:00Z"), cs(2, "unsubscribe", at="2026-12-02T10:00:00Z"))[CT]
        self.assertEqual(s["state"], "unsubscribed")

    def test_do_not_contact_is_its_own_state(self):
        self.assertEqual(states(cs(1), cs(2, "do-not-contact", at="2026-12-03T00:00:00Z"))[CT]["state"], "do-not-contact")

    def test_order_is_the_writers_stamp_not_the_typed_date(self):
        """A person records an unsubscribe today but types an old date: it must still win over the older basis."""
        s = states(cs(1, at="2026-12-01T10:00:00Z", date="2026-12-01"),
                   cs(2, "unsubscribe", at="2026-12-05T10:00:00Z", date="2026-01-01"))[CT]
        self.assertEqual(s["state"], "unsubscribed")

    def test_a_tie_goes_to_the_safer_kind_in_any_order(self):
        for first in ((1, "basis"), (2, "unsubscribe")):
            entries = [cs(1, "basis"), cs(2, "unsubscribe")]
            if first[0] == 2:
                entries.reverse()
            self.assertEqual(states(*entries)[CT]["state"], "unsubscribed")
        self.assertEqual(states(cs(1, "unsubscribe"), cs(2, "do-not-contact"), cs(3, "basis"))[CT]["state"],
                         "do-not-contact")

    def test_a_basis_after_an_unsubscribe_relists_and_says_so(self):
        s = states(cs(1, "unsubscribe", at="2026-12-01T10:00:00Z"), cs(2, at="2026-12-09T10:00:00Z"))[CT]
        self.assertEqual(s["state"], "basis")
        self.assertTrue(s["relisted"])
        self.assertFalse(states(cs(1))[CT]["relisted"])

    def test_entries_are_per_contact(self):
        other = recfix.rid("contact", 2)
        st = crm.consent_states(dict([cs(1), cs(2, "unsubscribe", contact=other)]),
                                {CT: recfix.make("contact", 1), other: recfix.make("contact", 2, name="Pat")})
        self.assertEqual((st[CT]["state"], st[other]["state"]), ("basis", "unsubscribed"))

    def test_a_suppression_for_a_contact_that_no_longer_exists_survives(self):
        gone = recfix.rid("contact", 9)
        st = crm.consent_states(dict([cs(1, "do-not-contact", contact=gone), cs(2, contact=gone, at="2026-11-01T00:00:00Z")]),
                                {CT: recfix.make("contact", 1)})
        self.assertEqual(st[gone]["state"], "do-not-contact")

    def test_an_untrusted_entry_cannot_grant_a_basis_but_can_still_suppress(self):
        """A stamp that fails its check (a forged verb, a session author) is safe to honour only in one direction."""
        grant, other = cs(1), cs(2, "unsubscribe", at="2026-12-02T10:00:00Z")
        contacts = {CT: recfix.make("contact", 1)}
        self.assertEqual(crm.consent_states(dict([grant]), contacts, untrusted={grant[0]})[CT]["state"], "none")
        self.assertEqual(crm.consent_states(dict([grant, other]), contacts, untrusted={other[0]})[CT]["state"],
                         "unsubscribed")

    def test_an_unknown_kind_is_never_read_as_consent(self):
        rec = cs(1)[1]
        rec["kind"] = "something-else"
        self.assertEqual(crm.consent_states({rec["id"]: rec}, {CT: recfix.make("contact", 1)})[CT]["state"], "none")


class OverviewTests(unittest.TestCase):
    def test_missing_suppressed_relisted_and_erased_are_listed_by_id(self):
        c2, c3, c4 = (recfix.rid("contact", n) for n in (2, 3, 4))
        gone = recfix.rid("contact", 8)
        contacts = {CT: recfix.make("contact", 1), c2: recfix.make("contact", 2, name="B"),
                    c3: recfix.make("contact", 3, name="C"), c4: recfix.make("contact", 4, name="D")}
        consents = dict([cs(1), cs(2, "unsubscribe", contact=c2), cs(3, contact=c3, at="2026-12-01T00:00:00Z"),
                         cs(4, "unsubscribe", contact=c3, at="2026-11-01T00:00:00Z"),
                         cs(5, "do-not-contact", contact=gone)])
        o = crm.consent_overview(consents, contacts)
        self.assertEqual(o["missing"], [c4])
        self.assertEqual(o["suppressed"], [c2])
        self.assertEqual(o["relisted"], [c3])
        self.assertEqual(o["erased_suppressed"], 1)
        self.assertEqual(o["ok"], 2)


class ValidateFlagTests(support.TempCase):
    """`records.validate` for a CRM: the flag is a warning (the record is fine, the person must act)."""

    def setUp(self):
        super().setUp()
        self.b = recfix.container(self.tmp / "biz", "crm")
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1)

    def problems(self):
        return records.validate(self.b, "crm")

    def flags(self):
        return [p for p in self.problems() if "consent basis" in p.message]

    def test_a_contact_without_a_consent_basis_is_flagged_with_the_next_step(self):
        (f,) = self.flags()
        self.assertEqual((f.level, f.path), ("warn", "contacts/%s.json" % CT))
        self.assertIn("Next: eng approve --consent %s basis --basis" % CT, f.message)
        self.assertFalse(f.blocks)

    def test_a_recorded_basis_clears_the_flag(self):
        crmfix.put_consent(self.b, 1, CT)
        self.assertEqual(self.flags(), [])

    def test_an_unsubscribe_is_not_a_missing_basis_but_a_state(self):
        crmfix.put_consent(self.b, 1, CT, kind="unsubscribe")
        self.assertEqual(self.flags(), [])

    def test_the_flag_never_names_the_contact(self):
        recfix.put(self.b, "contact", 2, name="ZXCANARY Prospect")
        self.assertNotIn("ZXCANARY", " ".join(p.message + p.path for p in self.problems()))

    def test_a_basis_entry_without_a_basis_is_an_error(self):
        rec = recfix.make("consent", 1, contact=CT, kind="basis", provenance=crmfix.provenance())
        rec.pop("basis", None)
        recfix.put(self.b, "consent", 1, rec=rec)
        errs = [p for p in self.problems() if p.level == "error"]
        self.assertEqual([p.path for p in errs], ["consent/%s.json" % rec["id"]])
        self.assertIn("basis", errs[0].message)

    def test_a_suppression_that_carries_a_stray_basis_warns_but_still_suppresses_and_is_still_indexed(self):
        recfix.put(self.b, "consent", 1, contact=CT, kind="unsubscribe", basis="consent", provenance=crmfix.provenance())
        stray = [p for p in self.problems() if "only a basis entry" in p.message]
        self.assertEqual([(p.level, p.blocks) for p in stray], [("warn", False)])
        self.assertEqual([p for p in self.problems() if p.level == "error"], [])
        self.assertEqual(crm.consent_overview(records.load_all(self.b, "crm")[0]["consent"],
                                              records.load_all(self.b, "crm")[0]["contact"])["suppressed"], [CT])

    def test_dangling_references_warn_but_never_block(self):
        recfix.put(self.b, "interaction", 1, contact=recfix.rid("contact", 7))
        recfix.put(self.b, "next-action", 1, contact=recfix.rid("contact", 7))
        recfix.put(self.b, "contact", 3, org=recfix.rid("organisation", 7), name="Orphan")
        crmfix.put_consent(self.b, 1, recfix.rid("contact", 7))
        dang = [p for p in self.problems() if "unknown" in p.message]
        self.assertEqual(len(dang), 4)
        self.assertTrue(all(p.level == "warn" and not p.blocks for p in dang))

    def test_a_suppression_for_an_erased_contact_is_not_a_dangling_reference(self):
        crmfix.put_consent(self.b, 1, recfix.rid("contact", 7), kind="do-not-contact")
        self.assertEqual([p for p in self.problems() if "unknown" in p.message], [])

    def test_a_forged_consent_stamp_is_still_an_error(self):
        rec = recfix.make("consent", 1, contact=CT, provenance=crmfix.provenance(verb="eng approve --sent"))
        recfix.put(self.b, "consent", 1, rec=rec)
        self.assertTrue([p for p in self.problems() if "terminal verb" in p.message])


if __name__ == "__main__":
    unittest.main()
