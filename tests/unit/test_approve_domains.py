"""Spec 07b: `eng approve --domains` (a person confirms the domains a research fetch may reach: the operator-confirmed per-run
allowlist of blueprint 6). A human-act record written only by the terminal verb, after the typed challenge."""
import datetime
import json
import unittest

from tests import support, approvefix as fx
from bwlib import approvals, approve, clock, records, snapurl, snapshot


class DomainListTests(unittest.TestCase):
    def test_plain_names_are_lowered_deduplicated_and_kept_in_order(self):
        self.assertEqual(snapurl.parse_domains("Vendor.invalid, docs.example-two.invalid  vendor.invalid"),
                         ["vendor.invalid", "docs.example-two.invalid"])

    def test_everything_that_is_not_a_plain_dns_name_is_refused_without_echoing_it(self):
        for bad in ("", "   ", ",", "https://vendor.invalid", "vendor.invalid/path", "*.vendor.invalid", "vendor", "127.0.0.1",
                    "localhost", "vendor.local", "vendor.invalid:443", "ven dor.invalid", "vendör.invalid", "xn--x.invalid",
                    "-a.invalid", "a_b.invalid", "vendor.invalid,", "http://x.invalid", "a" * 70 + ".invalid", None, 3):
            with self.assertRaises(snapurl.UrlRefused, msg=repr(bad)) as cm:
                snapurl.parse_domains(bad)
            if isinstance(bad, str) and bad.strip(", "):
                self.assertNotIn(bad.strip(", "), str(cm.exception))

    def test_a_public_suffix_is_not_a_domain(self):
        for bad in ("co.uk", "com.au", "github.io", "herokuapp.com", "s3.amazonaws.com"):
            with self.assertRaisesRegex(snapurl.UrlRefused, "public suffix", msg=bad):
                snapurl.parse_domains(bad)
        self.assertEqual(snapurl.parse_domains("shop.co.uk"), ["shop.co.uk"])

    def test_at_most_twenty(self):
        snapurl.parse_domains(",".join("d%d.invalid" % i for i in range(20)))
        with self.assertRaises(snapurl.UrlRefused):
            snapurl.parse_domains(",".join("d%d.invalid" % i for i in range(21)))


class DomainsFormTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.argv = ["--to", str(self.w.room), "--domains", "vendor.invalid,docs.example-two.invalid"]

    def test_writes_one_human_act_record_with_the_terminal_verb_and_the_person(self):
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.records(self.w.room, "fetch-allowlist")
        rec = json.loads(p.read_text())
        self.assertEqual(rec["domains"], ["vendor.invalid", "docs.example-two.invalid"])
        self.assertEqual((rec["provenance"]["verb"], rec["provenance"]["person"]), ("eng approve --domains", "jacob"))
        self.assertEqual([x for x in records.validate(self.w.room, "room", people={"jacob", "jake"}) if x.level == "error"], [])
        self.assertEqual(snapshot.current_allowlist(self.w.room), ["vendor.invalid", "docs.example-two.invalid"])

    def test_the_person_sees_every_domain_before_the_challenge(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        shown = "\n".join(self.w.tty.shown)
        self.assertIn("vendor.invalid", shown)
        self.assertIn("docs.example-two.invalid", shown)
        self.assertIn("subdomains", shown)

    def test_the_wrong_challenge_writes_nothing(self):
        rc = self.w.run(self.argv, answers=["00000000"])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(self.w.records(self.w.room, "fetch-allowlist"), [])

    def test_a_bad_list_is_a_usage_error_before_the_terminal_is_touched(self):
        for bad in ("https://vendor.invalid", "co.uk", "127.0.0.1", ""):
            rc = self.w.run(["--to", str(self.w.room), "--domains", bad], answers=[fx.digest_prefix()])
            self.assertEqual(rc, approve.EXIT_USAGE, bad)
            self.assertEqual(self.w.opened, 0)
        self.assertEqual(self.w.records(self.w.room, "fetch-allowlist"), [])

    def test_only_a_room_takes_it(self):
        rc = self.w.run(["--to", str(self.w.crm), "--domains", "vendor.invalid"], answers=[fx.digest_prefix()])
        self.assertEqual(rc, approve.EXIT_USAGE)

    def test_a_newer_list_replaces_the_older_one_and_the_older_stays_as_history(self):
        with clock.frozen(datetime.datetime(2026, 11, 18, 10, 0, 0, tzinfo=datetime.timezone.utc)):
            self.w.run(self.argv, answers=[fx.digest_prefix()])
        with clock.frozen(datetime.datetime(2026, 11, 18, 10, 5, 0, tzinfo=datetime.timezone.utc)):
            self.w.run(["--to", str(self.w.room), "--domains", "other.invalid"], answers=[fx.digest_prefix()])
        self.assertEqual(len(self.w.records(self.w.room, "fetch-allowlist")), 2)
        self.assertEqual(snapshot.current_allowlist(self.w.room), ["other.invalid"])

    def test_the_record_is_not_something_an_attestation_or_a_session_can_write_by_engctl(self):
        from bwlib import engctl
        with self.assertRaises(ValueError):
            engctl.cmd_new_id(["fetch-allowlist"], str(self.w.room))


if __name__ == "__main__":
    unittest.main()
