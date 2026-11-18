"""Cold review of spec 08a, the verbs end to end, after the erasure tooling was replaced by a runbook (WP5, owner decision D1):
`eng status`, `eng open` and `eng doctor` say nothing about tombstones (a stray file in `brain/tombstones` is not read by
anything), while the consent suppression the review required (M3) still shows through every one of them. Synthetic data only."""
import json
import unittest

from tests import support, recfix, crmfix
from tests.integration.test_cli_status_intake import World as StatusWorld
from tests.integration.test_doctor import DoctorCase
from tests.openfix import OpenWorld

CT = recfix.rid("contact", 1)
STRAY = '{"id": "ts_0000aaaa", "kind": "contact", "suppression": "do-not-contact", "digests": ["hmac-sha256:00"]}'


def plant_stray_file(root):
    d = root / "brain" / "tombstones"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ts_0000aaaa.json").write_text(STRAY)


class StatusVerbTests(StatusWorld):
    def test_eng_status_for_the_crm_says_nothing_about_tombstones_even_with_a_stray_file(self):
        recfix.put(self.biz, "organisation", 1)
        recfix.put(self.biz, "contact", 1, name="Pat Prospect")
        crmfix.put_consent(self.biz, 1, CT)
        plant_stray_file(self.root)
        r = self.eng("status", "pc_business")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertNotIn("tombstone", r.stdout.lower())
        self.assertNotIn("another salt", r.stdout)
        self.assertNotRegex(r.stdout, r"pc_business .*consent flags")                   # nothing to flag: a basis is recorded

    def test_a_recorded_unsubscribe_still_counts_as_a_consent_flag_in_the_cross_piece_line(self):
        recfix.put(self.biz, "organisation", 1)
        recfix.put(self.biz, "contact", 1, name="Pat Prospect")
        crmfix.put_consent(self.biz, 1, CT, at="2026-12-01T10:00:00Z")
        crmfix.put_consent(self.biz, 2, CT, kind="unsubscribe", at="2026-12-05T10:00:00Z")
        r = self.eng("status", "pc_business")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertRegex(r.stdout, r"pc_business .*consent flags 1")
        self.assertIn("unsubscribed or do-not-contact: " + CT, r.stdout)


class OpenVerbTests(support.TempCase):
    def test_eng_open_business_prints_no_tombstone_warning_and_the_board_has_no_tombstone_field(self):
        w = OpenWorld(self.tmp)
        (w.c.business / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        recfix.put(w.c.business, "organisation", 1)
        recfix.put(w.c.business, "contact", 1)
        plant_stray_file(w.c.root)
        rc = w.open(["business"], fetch=lambda r: None)
        self.assertEqual(rc, 0, w.err.getvalue())
        self.assertNotIn("tombstone", (w.out.getvalue() + w.err.getvalue()).lower())
        board = json.loads((w.c.business / ".derived" / "board.json").read_text())
        self.assertNotIn("tombstones", board["consent"])
        self.assertNotIn("readded", board["consent"])
        self.assertIn("suppressed", board["consent"])                                   # the suppression view is intact


class DoctorVerbTests(DoctorCase):
    def test_doctor_is_silent_about_tombstones_with_a_stray_file_and_with_none(self):
        self.provision()
        r = self.doctor()
        self.assertNotIn("tombstone", r.stdout.lower())
        plant_stray_file(self.root)
        r = self.doctor()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("tombstone", r.stdout.lower())
        self.assertNotIn("salt", r.stdout.lower())


if __name__ == "__main__":
    unittest.main()
