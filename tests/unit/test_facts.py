"""Spec 03: brain/facts schema (URL, quote, as-of, expiry) and the contradiction helper."""
import datetime as dt
import unittest

from tests import brainfix, support
from bwlib import facts

TODAY = dt.date(2026, 11, 17)


def good(**kw):
    rec = {"id": "ft_0a1b2c3d", "subject": "tool-limit", "value": "limit is ten", "claim": "The tool allows ten items.",
           "source_url": "https://docs.example.invalid/limits", "quote": "At most ten items are allowed per call.",
           "as_of": "2026-11-01", "expires": "2027-02-01", "tags": ["tools"]}
    rec.update(kw)
    return rec


class ValidateTests(unittest.TestCase):
    def test_good_record(self):
        self.assertEqual(facts.validate_record(good()), [])

    def test_every_field_is_required(self):
        for k in good():
            with self.subTest(field=k):
                rec = good()
                del rec[k]
                self.assertTrue(facts.validate_record(rec), k)

    def test_unknown_field_refused(self):
        self.assertTrue(facts.validate_record(good(extra="x")))

    def test_url_rules(self):
        bad = ("http://docs.example.invalid/x", "https://docs.example.invalid/x?q=1", "https://docs.example.invalid/x#f",
               "https://user@docs.example.invalid/x", "https:///nohost", "https://docs.example.invalid/a b",
               "ftp://docs.example.invalid/x", "docs.example.invalid/x", "https://")
        for u in bad:
            with self.subTest(url=u):
                self.assertTrue(facts.validate_record(good(source_url=u)), u)

    def test_quote_must_be_present_and_short(self):
        self.assertTrue(facts.validate_record(good(quote="")))
        self.assertTrue(facts.validate_record(good(quote=" ".join(["w"] * 61))))
        self.assertEqual(facts.validate_record(good(quote=" ".join(["w"] * 60))), [])

    def test_dates(self):
        self.assertTrue(facts.validate_record(good(as_of="2026-13-01")))
        self.assertTrue(facts.validate_record(good(as_of="yesterday")))
        self.assertTrue(facts.validate_record(good(expires="2026-10-01")))          # expiry before as-of
        self.assertTrue(facts.validate_record(good(expires="2026-11-01")))          # expiry equal to as-of

    def test_id_and_subject_and_tags_shapes(self):
        self.assertTrue(facts.validate_record(good(id="ft_XYZ")))
        self.assertTrue(facts.validate_record(good(id="cl_0a1b2c3d")))
        self.assertTrue(facts.validate_record(good(subject="Has Spaces")))
        self.assertTrue(facts.validate_record(good(tags=[])))
        self.assertTrue(facts.validate_record(good(tags=["Bad Tag"])))

    def test_messages_never_echo_values(self):
        rec = good(quote="", source_url="http://leak-canary-value.example.invalid/x")
        for p in facts.validate_record(rec):
            self.assertNotIn("leak-canary-value", p)


class CheckTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        (self.root / "brain" / "facts").mkdir(parents=True)

    def put(self, rec, name=None):
        return brainfix.put_json(self.root / "brain" / "facts" / ((name or rec["id"]) + ".json"), rec)

    def test_clean_and_expired(self):
        self.put(good())
        self.put(good(id="ft_00000002", subject="other", expires="2026-11-10", as_of="2026-10-01"))
        got = facts.check(self.root, today=TODAY)
        self.assertEqual([(i.code, i.level) for i in got], [("expired-fact", "warn")])
        self.assertIn("ft_00000002", got[0].where)

    def test_invalid_record_is_a_fail_with_the_file(self):
        self.put(good(quote=""))
        got = facts.check(self.root, today=TODAY)
        self.assertEqual([i.code for i in got], ["fact"])
        self.assertIn("ft_0a1b2c3d.json", got[0].where)

    def test_id_must_match_file_name(self):
        self.put(good(), name="ft_ffffffff")
        self.assertTrue(any("file name" in i.message for i in facts.check(self.root, today=TODAY)))

    def test_a_bad_json_file_is_reported_not_a_crash(self):
        brainfix.write(self.root / "brain" / "facts" / "ft_deadbeef.json", "{not json")
        self.assertEqual([i.code for i in facts.check(self.root, today=TODAY)], ["fact"])

    def test_non_fact_files_are_ignored(self):
        brainfix.put_json(self.root / "brain" / "facts" / "rules.json", {"rules": []})
        brainfix.write(self.root / "brain" / "facts" / "README.md", "# x\n")
        self.assertEqual(facts.check(self.root, today=TODAY), [])

    def test_a_fact_from_the_future_is_refused(self):
        self.put(good(as_of="2027-01-01", expires="2027-06-01"))
        self.assertTrue(any("future" in i.message for i in facts.check(self.root, today=TODAY)))

    def test_contradictions_same_subject_different_value(self):
        a = good()
        b = good(id="ft_00000002", value="limit is twenty")
        c = good(id="ft_00000003", subject="unrelated", value="x")
        pairs = facts.contradictions([a, b, c], today=TODAY)
        self.assertEqual([(x["id"], y["id"]) for x, y in pairs], [("ft_00000002", "ft_0a1b2c3d")])

    def test_no_contradiction_when_values_agree_or_one_is_expired(self):
        a = good()
        b = good(id="ft_00000002")
        self.assertEqual(facts.contradictions([a, b], today=TODAY), [])
        old = good(id="ft_00000004", value="limit is five", expires="2026-11-02", as_of="2026-10-01")
        self.assertEqual(facts.contradictions([a, old], today=TODAY), [])


class RealFactsTests(unittest.TestCase):
    def test_real_facts_dir_is_clean(self):
        self.assertEqual([i for i in facts.check(support.ROOT, today=TODAY) if i.level == "fail"], [])


if __name__ == "__main__":
    unittest.main()
