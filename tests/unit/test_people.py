"""Spec 04a PR2: registry/people.yaml (identities) and its loader (the git half is in tests/integration)."""
import copy
import json
import os
import re
import unittest

from tests import support
from bwlib import people

OWNER_NOREPLY = re.compile(r"^\d+\+jstarckey5@users\.noreply\.github\.com$")
GOOD = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]},
                   {"id": "jake", "emails": []}]}


def problems(data):
    return people.validate(copy.deepcopy(data))


class CommittedRegistryTests(unittest.TestCase):
    def test_committed_file_loads_and_has_the_two_people(self):
        ps = people.load(support.ROOT)
        self.assertEqual([p["id"] for p in ps], ["jacob", "jake"])

    def test_no_real_address_other_than_the_owners_noreply_is_committed(self):
        emails = [e for p in people.load(support.ROOT) for e in p["emails"]]
        self.assertTrue(emails)
        for e in emails:
            self.assertRegex(e, OWNER_NOREPLY)
        self.assertEqual(people.load(support.ROOT)[1]["emails"], [])

    def test_committed_file_is_json_with_a_people_key_and_matches_the_schema_file(self):
        import schemacheck
        data = json.loads((support.ROOT / "registry" / "people.yaml").read_text())
        self.assertEqual(list(data), ["people"])
        schema = json.loads((support.ROOT / "machinery" / "schemas" / "people.schema.json").read_text())
        self.assertEqual(schemacheck.validate(data, schema), [])

    def test_schema_file_rejects_what_validate_rejects_structurally(self):
        import schemacheck
        schema = json.loads((support.ROOT / "machinery" / "schemas" / "people.schema.json").read_text())
        for bad in ({"people": [{"id": "x"}]}, {"people": [{"id": "Jacob", "emails": []}]},
                    {"people": [{"id": "a-b", "emails": ["nope"]}]},
                    {"people": [{"id": "ab", "emails": [], "extra": 1}]}, {"other": []}):
            self.assertTrue(schemacheck.validate(bad, schema), bad)


class ValidateTests(unittest.TestCase):
    def test_good_data_is_clean(self):
        self.assertEqual(problems(GOOD), [])

    def test_structural_problems(self):
        for bad in ([], "x", {"people": "x"}, {"people": []}, {"people": [1]}, {"people": [{}]},
                    {"people": [{"id": "jacob"}]}, {"people": [{"emails": []}]},
                    {"people": [{"id": "jacob", "emails": "a@b"}]},
                    {"people": [{"id": "jacob", "emails": [1]}]},
                    {"people": [{"id": "jacob", "emails": [], "role": "x"}]},
                    {"people": [{"id": "jacob", "emails": []}], "extra": 1}):
            self.assertTrue(problems(bad), repr(bad))

    def test_person_id_pattern(self):
        for bad in ("Jacob", "a b", "../x", "x\n", "", "a", "-ab", "a" * 40, "ja_cob", "1abc"):
            d = copy.deepcopy(GOOD)
            d["people"][0]["id"] = bad
            self.assertTrue(problems(d), repr(bad))
        for ok in ("jacob", "zed", "ab", "a-b-2"):
            d = copy.deepcopy(GOOD)
            d["people"][0]["id"] = ok
            self.assertEqual(problems(d), [], ok)

    def test_email_shape(self):
        for bad in ("nope", "a b@c.d", "a@b\n", "@b.c", "a@", " a@b.c", "a@b.c ", "a@@b.c"):
            d = copy.deepcopy(GOOD)
            d["people"][1]["emails"] = [bad]
            self.assertTrue(problems(d), repr(bad))

    def test_duplicate_ids_are_refused(self):
        d = copy.deepcopy(GOOD)
        d["people"][1]["id"] = "jacob"
        self.assertTrue(any("duplicate" in p for p in problems(d)))

    def test_duplicate_emails_across_people_are_refused_case_insensitively(self):
        d = copy.deepcopy(GOOD)
        d["people"][1]["emails"] = ["1+JSTARCKEY5@users.noreply.github.com"]
        self.assertTrue(any("duplicate" in p for p in problems(d)))

    def test_duplicate_emails_inside_one_person_are_refused(self):
        d = copy.deepcopy(GOOD)
        d["people"][0]["emails"] = ["a@b.invalid", "a@b.invalid"]
        self.assertTrue(any("duplicate" in p for p in problems(d)))

    def test_messages_name_the_place_and_rule_never_the_values(self):
        secret = "SENSITIVE-value"
        for mutate in (lambda d: d["people"][0].update(id=secret + " x"),
                       lambda d: d["people"][0].update(emails=[secret]),
                       lambda d: d["people"][1].update(emails=[secret + "@a.invalid", secret + "@A.invalid"]),
                       lambda d: d["people"][1].update(**{secret: 1})):
            d = copy.deepcopy(GOOD)
            mutate(d)
            msgs = problems(d)
            self.assertTrue(msgs)
            self.assertNotIn("SENSITIVE", " ".join(msgs))
            self.assertTrue(all("people" in m for m in msgs), msgs)


class LoadTests(support.TempCase):
    def write(self, text):
        d = self.tmp / "work space" / "registry"
        d.mkdir(parents=True, exist_ok=True)
        (d / "people.yaml").write_text(text)
        return self.tmp / "work space"

    def test_load_returns_validated_entries(self):
        root = self.write(json.dumps(GOOD))
        self.assertEqual([p["id"] for p in people.load(root)], ["jacob", "jake"])
        self.assertEqual(people.ids(root), {"jacob", "jake"})

    def test_missing_file_is_a_clear_refusal_with_next(self):
        with self.assertRaises(people.PeopleError) as c:
            people.load(self.tmp)
        self.assertIn("Next:", str(c.exception))
        self.assertIn("registry/people.yaml", str(c.exception))

    def test_duplicate_keys_and_bad_json_are_refused(self):
        for text in ('{"people": [], "people": []}', "{not json", '!!python/object/apply:os.system ["x"]'):
            with self.assertRaises(people.PeopleError, msg=text):
                people.load(self.write(text))

    def test_invalid_registry_lists_every_problem_in_the_error(self):
        d = copy.deepcopy(GOOD)
        d["people"][1]["emails"] = list(d["people"][0]["emails"])
        with self.assertRaises(people.PeopleError) as c:
            people.load(self.write(json.dumps(d)))
        self.assertIn("duplicate", str(c.exception))
        self.assertNotIn("noreply", str(c.exception))

    def test_a_symlinked_registry_file_is_refused(self):
        root = self.write(json.dumps(GOOD))
        real = root / "registry" / "real.json"
        (root / "registry" / "people.yaml").rename(real)
        os.symlink(real, root / "registry" / "people.yaml")
        with self.assertRaises(people.PeopleError):
            people.load(root)


class LookupTests(unittest.TestCase):
    def test_person_for_email_normalises_case_and_space(self):
        ps = copy.deepcopy(GOOD)["people"]
        self.assertEqual(people.person_for_email(ps, " 1+JStarckey5@users.noreply.github.com\n"), "jacob")
        self.assertIsNone(people.person_for_email(ps, "someone@else.invalid"))
        self.assertIsNone(people.person_for_email(ps, ""))
        self.assertIsNone(people.person_for_email(ps, None))


if __name__ == "__main__":
    unittest.main()
