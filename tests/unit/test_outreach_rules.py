"""Spec 09a: the outreach rules file (`machinery/outreach/rules.json`) and its loader. The numbers (volume guard, host allowlist,
the unsubscribe line) live in ONE file in the control plane, so a session cannot edit them and a test can read them."""
import json
import unittest

from bwlib import outreachrules as rr
from tests import support


class ShippedRulesTests(unittest.TestCase):
    def test_the_shipped_file_loads_and_holds_the_documented_defaults(self):
        r = rr.load()
        self.assertEqual(r.volume_per_day, 20)
        self.assertGreaterEqual(len(r.unsubscribe_lines), 1)
        for line in r.unsubscribe_lines:
            self.assertIn("unsubscribe", line.casefold())
        self.assertEqual(r.own_domains, ())          # the owner adds the business's own domains in a reviewed change (ADR 0009)
        self.assertGreater(r.max_body_bytes, 1000)
        self.assertEqual(rr.load(), r)

    def test_the_file_is_inside_machinery_so_it_is_pinned_and_write_denied_to_every_session(self):
        self.assertEqual(rr.RULES_PATH.relative_to(support.ROOT).parts[:2], ("machinery", "outreach"))


class LoaderTests(support.TempCase):
    def write(self, **over):
        data = {"version": 1, "volume_per_day": 20, "max_body_bytes": 20000, "max_path_chars": 80,
                "unsubscribe_lines": ["Reply unsubscribe and I will stop."], "own_domains": ["us.invalid"], "own_terms": ["Acme"]}
        data.update(over)
        p = self.tmp / "rules.json"
        p.write_text(json.dumps(data))
        return p

    def test_a_valid_file_loads_with_its_values(self):
        r = rr.load(self.write())
        self.assertEqual((r.own_domains, r.own_terms), (("us.invalid",), ("Acme",)))

    def test_every_malformed_file_is_refused_never_defaulted(self):
        bad = [dict(volume_per_day=0), dict(volume_per_day=-1), dict(volume_per_day="20"), dict(volume_per_day=True),
               dict(volume_per_day=10001), dict(max_body_bytes=10), dict(max_path_chars=0), dict(unsubscribe_lines=[]),
               dict(unsubscribe_lines=["no word here"]), dict(unsubscribe_lines=[""]), dict(unsubscribe_lines="x"),
               dict(own_domains=["https://us.invalid"]), dict(own_domains=["US.invalid"]), dict(own_domains=["xn--a.invalid"]),
               dict(own_domains=["a b.invalid"]), dict(own_domains=[1]), dict(own_terms=[1]), dict(own_terms=["two words"]),
               dict(version=2), dict(extra_key=1)]
        for over in bad:
            with self.assertRaises(rr.RulesError, msg=repr(over)):
                rr.load(self.write(**over))

    def test_a_missing_key_a_duplicate_key_a_symlink_and_a_non_object_are_refused(self):
        p = self.write()
        data = json.loads(p.read_text())
        del data["volume_per_day"]
        p.write_text(json.dumps(data))
        with self.assertRaises(rr.RulesError):
            rr.load(p)
        p.write_text('{"version": 1, "version": 1}')
        with self.assertRaises(rr.RulesError):
            rr.load(p)
        p.write_text("[]")
        with self.assertRaises(rr.RulesError):
            rr.load(p)
        link = self.tmp / "link.json"
        link.symlink_to(self.write())
        with self.assertRaises(rr.RulesError):
            rr.load(link)
        with self.assertRaises(rr.RulesError):
            rr.load(self.tmp / "missing.json")

    def test_messages_never_echo_a_value_from_the_file(self):
        try:
            rr.load(self.write(own_domains=["SECRETVALUE.invalid"]))
        except rr.RulesError as e:
            self.assertNotIn("SECRETVALUE", str(e))
        else:
            self.fail("expected a refusal")


if __name__ == "__main__":
    unittest.main()
