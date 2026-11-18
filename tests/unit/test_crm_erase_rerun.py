"""Cold review minor 8 (spec 08a): `eng admin erase-contact` can be run again after a partial failure.

It used to remove the contact FIRST, so after one dependent could not be deleted "run the verb again" answered "no such
contact" and the dependents (with the sender's address) stayed with no verb to remove them. Now the dependents go first and the
contact LAST (the contact file is the handle a re-run finds); a re-run finishes the set without writing a second tombstone; and
an orphan set left by the old order (the contact gone, its dependents still there) can be finished by naming the contact id."""
import json
import os
import subprocess
import unittest
from unittest import mock

from tests import support, recfix, crmfix, approvefix as fx
from tests.crmfix import CrmWorld, tok
from bwlib import approve, crmerase, tombstone

CT, OTHER = recfix.rid("contact", 1), recfix.rid("contact", 2)
OG = recfix.rid("organisation", 1)
REAL_UNLINK = os.unlink


class RerunCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")
        self.cfg = self.tmp / "bw config"
        self.name = "Zed Prospect %s" % tok()
        self.addr1, self.addr2 = ("zed.%s@prospect.invalid" % tok() for _ in range(2))
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1, name=self.name, org=OG)
        recfix.put(self.b, "interaction", 1, contact=CT, direction="in", sender=self.addr1, thread_pointer="mid:" + "a" * 32)
        recfix.put(self.b, "interaction", 2, contact=CT, direction="in", sender=self.addr2, thread_pointer="mid:" + "b" * 32)
        recfix.put(self.b, "next-action", 1, contact=CT)
        crmfix.put_consent(self.b, 1, CT, at="2026-12-01T10:00:00Z")
        crmfix.put_consent(self.b, 2, CT, kind="do-not-contact", at="2026-12-05T10:00:00Z")
        self.w.commit("jacob", "fixture")

    def run_verb(self, *extra, contact=CT, answers=None):
        deps = self.w.approve_deps("jacob", answers if answers is not None else [fx.digest_prefix()])
        rc = approve.run_admin(["erase-contact", contact, "--to", str(self.b), *extra], deps)
        return rc, deps.captured[1].getvalue(), deps.captured[2].getvalue()

    def path(self, folder, rid):
        return self.b / folder / (rid + ".json")

    def fail_on(self, *paths):
        paths = {str(p) for p in paths}

        def unlink(p, *a, **kw):
            if str(p) in paths:
                raise PermissionError(1, "Operation not permitted")
            return REAL_UNLINK(p, *a, **kw)
        return mock.patch.object(crmerase.os, "unlink", side_effect=unlink)

    def tombs(self):
        return tombstone.load_all(self.w.root)[0]


class OrderTests(RerunCase):
    def test_the_contact_file_is_removed_last(self):
        order = []

        def spy(p, *a, **kw):
            order.append(os.path.basename(str(p)))
            return REAL_UNLINK(p, *a, **kw)
        with mock.patch.object(crmerase.os, "unlink", side_effect=spy):
            rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        names = [n for n in order if n.endswith(".json") and n.startswith(("ct_", "ix_", "na_", "cs_", "og_"))]
        self.assertEqual(names[-1], CT + ".json")
        self.assertEqual(sorted(names[:-1]), sorted(["ix_00000001.json", "ix_00000002.json", "na_00000001.json",
                                                     "cs_00000001.json"]))


class PartialFailureTests(RerunCase):
    def test_the_reviewers_repro_one_dependent_cannot_be_deleted_then_the_rerun_finishes_the_set(self):
        stuck = self.path("interactions", recfix.rid("interaction", 2))
        with self.fail_on(stuck):
            rc, out, err = self.run_verb()
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err)
        self.assertIn("run it again", err)
        self.assertTrue(self.path("contacts", CT).exists(), "the contact is the handle a re-run finds: it goes last")
        self.assertTrue(stuck.exists())
        self.assertEqual(len(self.tombs()), 1)                                           # written first, before any removal
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertFalse(self.path("contacts", CT).exists())
        self.assertEqual(sorted(p.name for p in (self.b / "interactions").glob("ix_*.json")), [])
        self.assertEqual(crmfix.anywhere(self.b, self.addr2), [])
        self.assertEqual(crmfix.anywhere(self.b, self.addr1), [])

    def test_a_rerun_writes_no_second_tombstone_and_the_first_one_holds_every_address(self):
        stuck = self.path("interactions", recfix.rid("interaction", 1))
        with self.fail_on(stuck):
            self.run_verb()
        self.run_verb()
        (t,) = self.tombs()
        salt = tombstone.read_salt(self.cfg)
        for addr in (self.addr1, self.addr2):
            self.assertEqual(tombstone.hits(self.w.root, salt, "address", addr), [t["id"]])
        self.assertEqual(tombstone.hits(self.w.root, salt, "name", self.name), [t["id"]])
        self.assertEqual(t["suppression"], "do-not-contact")                              # computed before anything was removed

    def test_the_contact_itself_being_undeletable_is_survivable_too(self):
        with self.fail_on(self.path("contacts", CT)):
            rc, out, err = self.run_verb()
        self.assertEqual(rc, 1)
        self.assertEqual(sorted(p.name for p in (self.b / "interactions").glob("ix_*.json")), [])   # the dependents are gone
        self.assertTrue(self.path("contacts", CT).exists())
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertFalse(self.path("contacts", CT).exists())
        self.assertEqual(len(self.tombs()), 1)

    def test_an_undeletable_consent_basis_entry_is_survivable_and_the_suppression_survives_both_runs(self):
        stuck = self.path("consent", recfix.rid("consent", 1))
        with self.fail_on(stuck):
            self.assertEqual(self.run_verb()[0], 1)
        self.assertTrue(self.path("consent", recfix.rid("consent", 2)).exists())
        self.assertEqual(self.run_verb()[0], 0)
        self.assertFalse(stuck.exists())
        self.assertTrue(self.path("consent", recfix.rid("consent", 2)).exists())

    def test_the_failure_message_says_how_far_it_got_and_prints_no_value(self):
        stuck = self.path("interactions", recfix.rid("interaction", 2))
        with self.fail_on(stuck):
            rc, out, err = self.run_verb()
        self.assertRegex(err, r"\d+ removal")
        for v in (self.name, self.addr1, self.addr2):
            self.assertNotIn(v, out + err)

    @unittest.skipUnless(os.path.exists("/usr/bin/chflags"), "needs the macOS immutable flag")
    def test_with_a_really_undeletable_file_chflags_uchg(self):
        stuck = self.path("interactions", recfix.rid("interaction", 2))
        subprocess.run(["/usr/bin/chflags", "uchg", str(stuck)], check=True)
        try:
            rc, out, err = self.run_verb()
            self.assertEqual(rc, 1)
            self.assertTrue(self.path("contacts", CT).exists())
        finally:
            subprocess.run(["/usr/bin/chflags", "nouchg", str(stuck)])
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertEqual(crmfix.anywhere(self.b, self.addr2), [])


class LenientDependentsTests(RerunCase):
    """Dependents are found with a lenient read: damage must not leave a record behind, and must not delete a suppression."""

    def test_a_dependent_with_a_stray_property_is_removed_with_its_contact(self):
        p = self.path("interactions", recfix.rid("interaction", 1))
        rec = json.loads(p.read_text())
        rec["note"] = "stray"
        rec["extra"] = {"anything": 1}
        p.write_text(json.dumps(rec))
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertFalse(p.exists())
        self.assertEqual(crmfix.anywhere(self.b, self.addr1), [])

    def test_a_consent_entry_of_an_unknown_kind_is_kept_because_it_may_be_a_mangled_suppression(self):
        p = self.path("consent", recfix.rid("consent", 2))
        rec = json.loads(p.read_text())
        rec["kind"] = "do-not-contactt"
        p.write_text(json.dumps(rec))
        rc, out, err = self.run_verb()
        self.assertTrue(p.exists(), "only an entry that says it is a basis is removed")
        self.assertFalse(self.path("consent", recfix.rid("consent", 1)).exists())

    def test_a_contact_record_that_cannot_be_read_is_still_erased_and_the_name_is_said_to_be_unknown(self):
        self.path("contacts", CT).write_text("{not json")
        deps = self.w.approve_deps("jacob", [fx.digest_prefix()])
        rc = approve.run_admin(["erase-contact", CT, "--to", str(self.b)], deps)
        self.assertEqual(rc, 0, deps.captured[2].getvalue())
        self.assertIn("name is unknown", "\n".join(deps.captured[0].shown))
        self.assertFalse(self.path("contacts", CT).exists())
        (t,) = self.tombs()                                                                # the addresses are still digested
        self.assertEqual(len(t["digests"]), 2)


class OrphanSetTests(RerunCase):
    """What the OLD order left behind: the contact file gone, its dependents still there."""

    def orphan(self):
        os.unlink(self.path("contacts", CT))

    def test_naming_the_id_finishes_an_orphan_set_and_leaves_a_tombstone_of_the_addresses(self):
        self.orphan()
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertEqual(sorted(p.name for p in (self.b / "interactions").glob("ix_*.json")), [])
        self.assertEqual(sorted(p.name for p in (self.b / "next-actions").glob("na_*.json")), [])
        self.assertEqual(crmfix.anywhere(self.b, self.addr1), [])
        (t,) = self.tombs()
        salt = tombstone.read_salt(self.cfg)
        self.assertEqual(tombstone.hits(self.w.root, salt, "address", self.addr1), [t["id"]])
        self.assertIn("name is unknown", out)                                             # honest: no name to digest any more
        self.assertTrue(self.path("consent", recfix.rid("consent", 2)).exists())
        self.assertFalse(self.path("consent", recfix.rid("consent", 1)).exists())

    def test_an_orphan_run_reuses_an_existing_tombstone_instead_of_writing_another(self):
        with self.fail_on(self.path("interactions", recfix.rid("interaction", 2))):
            self.run_verb()
        self.orphan()                                                                     # and the contact file is lost by hand
        rc, out, err = self.run_verb()
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.tombs()), 1)

    def test_a_contact_that_is_gone_and_has_nothing_left_is_still_refused(self):
        self.assertEqual(self.run_verb()[0], 0)
        rc, out, err = self.run_verb()
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertIn("Next:", err)

    def test_an_orphan_run_needs_the_same_typed_confirmation_and_changes_nothing_without_it(self):
        self.orphan()
        before = support.tree_hash(self.b)
        rc, out, err = self.run_verb(answers=["00000000"])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(support.tree_hash(self.b), before)
        self.assertEqual(self.tombs(), [])


if __name__ == "__main__":
    unittest.main()
