"""Cold review of spec 08a, the verbs end to end (the unit tests of the same findings are tests/unit/test_crm_*): a tombstone this
machine cannot recognise is announced by `eng status`, `eng open`, `eng doctor` and the import verb; an import for an erased,
suppressed contact is refused through the verb's own entry point. Synthetic data only."""
import json
import unittest

from tests import support, recfix, crmfix
from tests.crmfix import CrmWorld, Mail, tok
from tests.integration.test_cli_status_intake import World as StatusWorld
from tests.integration.test_crm_intake_cli import RunCase
from tests.integration.test_doctor import DoctorCase
from tests.openfix import OpenWorld
from bwlib import tombstone

OTHER_MACHINES_SALT = bytes(range(32))
CT = recfix.rid("contact", 1)


def plant_foreign_tombstone(root, suppression="do-not-contact", name="Zed Foreign"):
    """A tombstone made on ANOTHER machine: this one holds no matching salt."""
    d = tombstone.digest(OTHER_MACHINES_SALT, "name", name)
    return tombstone.write(root, "contact", "ct_0000aaaa", [d], OTHER_MACHINES_SALT, "jake", suppression=suppression)


class StatusVerbTests(StatusWorld):
    def test_eng_status_for_the_crm_says_when_a_tombstone_cannot_be_recognised_here(self):
        recfix.put(self.biz, "organisation", 1)
        recfix.put(self.biz, "contact", 1, name="Pat Prospect")
        crmfix.put_consent(self.biz, 1, CT)                                              # so the only flag is the tombstone one
        plant_foreign_tombstone(self.root)
        r = self.eng("status", "pc_business")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("1 of 1 tombstone(s) were made with another salt", r.stdout)
        self.assertIn("Next: eng doctor", r.stdout)
        self.assertRegex(r.stdout, r"pc_business .*consent flags 1")                    # and the cross-piece line counts it

    def test_nothing_is_said_when_there_are_no_tombstones(self):
        recfix.put(self.biz, "organisation", 1)
        recfix.put(self.biz, "contact", 1, name="Pat Prospect")
        r = self.eng("status", "pc_business")
        self.assertNotIn("another salt", r.stdout)


class OpenVerbTests(support.TempCase):
    def test_eng_open_business_prints_the_warning_before_the_session_starts(self):
        w = OpenWorld(self.tmp)
        (w.c.business / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        recfix.put(w.c.business, "organisation", 1)
        recfix.put(w.c.business, "contact", 1)
        (w.c.root / "brain" / "tombstones").mkdir(parents=True, exist_ok=True)
        plant_foreign_tombstone(w.c.root)
        rc = w.open(["business"], fetch=lambda r: None)
        self.assertEqual(rc, 0, w.err.getvalue())
        self.assertIn("tombstone(s) were made with another salt", w.out.getvalue())
        board = json.loads((w.c.business / ".derived" / "board.json").read_text())
        self.assertEqual(board["consent"]["tombstones"], {"total": 1, "foreign": 1})


class DoctorVerbTests(DoctorCase):
    def test_doctor_warns_with_a_next_line_and_still_passes(self):
        self.provision()
        plant_foreign_tombstone(self.root)
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("WARN 1 of 1 tombstone(s) were made with another salt", r.stdout)
        self.assertRegex(r.stdout, r"Next: copy the tombstone-salt file")

    def test_doctor_says_ok_when_this_machine_holds_the_salt(self):
        self.provision()
        salt = tombstone.ensure_salt(self.cfg)
        tombstone.write(self.root, "contact", "ct_0000aaaa", [tombstone.digest(salt, "name", "Zed Here")], salt, "jacob",
                        suppression="none")
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all 1 tombstone(s) can be recognised", r.stdout)

    def test_doctor_is_silent_about_tombstones_when_there_are_none(self):
        self.provision()
        r = self.doctor()
        self.assertNotIn("tombstone", r.stdout)


class ImportVerbTests(RunCase):
    def tomb_view_note(self):
        return tombstone.view(self.w.root, self.tmp / "bw config")

    def test_an_import_with_a_foreign_tombstone_succeeds_and_warns_on_stderr(self):
        recfix.put(self.b, "contact", 1)
        plant_foreign_tombstone(self.w.root)
        f = self.stage(Mail().bytes())
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        self.assertIn("another salt", err)
        self.assertIn("cannot be recognised", err)
        self.assertNotIn("another salt", out)

    def test_a_lost_salt_re_import_is_never_silent_and_a_new_salt_is_announced_by_the_verb_that_makes_it(self):
        recfix.put(self.b, "contact", 1)
        plant_foreign_tombstone(self.w.root)
        cal = crmfix.Cal()
        f = self.stage(cal.bytes(), "meeting.ics")
        rc, out, err = self.run_form(["--ics", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        self.assertIn("1 earlier tombstone(s) were made with another salt", err)       # `ensure_salt` made one: said so

    def test_an_import_for_an_erased_suppressed_contacts_address_is_refused_through_the_verb(self):
        salt = tombstone.ensure_salt(self.tmp / "bw config")
        m = Mail()
        tombstone.write(self.w.root, "contact", "ct_0000aaaa", [tombstone.digest(salt, "address", m.sender)], salt, "jacob",
                        suppression="do-not-contact")
        recfix.put(self.b, "contact", 1, name="Somebody Re-added")
        f = self.stage(m.bytes())
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 1)
        self.assertIn("erased", err)
        self.assertIn("Next:", err)
        self.assertNotIn(m.sender, out + err)
        self.assertEqual(self.interactions(), [])


if __name__ == "__main__":
    unittest.main()
