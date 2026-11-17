import unittest

from tests import support  # noqa: F401
import schemacheck as sc


def errs(instance, schema):
    return sc.validate(instance, schema)


class TypeTests(unittest.TestCase):
    def test_each_type(self):
        good = {"string": "a", "integer": 3, "number": 3.5, "boolean": True, "null": None,
                "array": [], "object": {}}
        for t, v in good.items():
            self.assertEqual(errs(v, {"type": t}), [], t)
        for t, v in (("string", 1), ("integer", "1"), ("number", "1"), ("boolean", 0),
                     ("null", 0), ("array", {}), ("object", [])):
            self.assertEqual(len(errs(v, {"type": t})), 1, t)

    def test_bool_is_not_an_integer_or_number(self):
        self.assertEqual(len(errs(True, {"type": "integer"})), 1)
        self.assertEqual(len(errs(False, {"type": "number"})), 1)

    def test_integer_accepts_whole_floats_no(self):
        self.assertEqual(len(errs(1.0, {"type": "integer"})), 1)
        self.assertEqual(errs(1, {"type": "number"}), [])

    def test_type_list(self):
        self.assertEqual(errs(None, {"type": ["string", "null"]}), [])
        self.assertEqual(len(errs(3, {"type": ["string", "null"]})), 1)


class KeywordTests(unittest.TestCase):
    def test_required(self):
        s = {"type": "object", "required": ["a", "b"]}
        self.assertEqual(errs({"a": 1, "b": 2}, s), [])
        e = errs({"a": 1}, s)
        self.assertEqual(len(e), 1)
        self.assertIn("b", e[0])

    def test_enum(self):
        s = {"enum": ["prospect", "active"]}
        self.assertEqual(errs("active", s), [])
        self.assertEqual(len(errs("closed", s)), 1)
        self.assertEqual(len(errs(1, s)), 1)

    def test_enum_does_not_confuse_true_and_one(self):
        self.assertEqual(len(errs(True, {"enum": [1]})), 1)
        self.assertEqual(len(errs(1, {"enum": [True]})), 1)

    def test_pattern_uses_search_and_only_for_strings(self):
        s = {"pattern": r"^rm_[0-9a-f]{4}$"}
        self.assertEqual(errs("rm_7f3a", s), [])
        self.assertEqual(len(errs("xrm_7f3a", s)), 1)
        self.assertEqual(len(errs("rm_7f3a\n", {"pattern": r"^rm_[0-9a-f]{4}\Z"})), 1)
        self.assertEqual(errs(5, s), [])  # pattern applies to strings only

    def test_properties_and_nested_paths(self):
        s = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "integer"}}}}}
        e = errs({"a": {"b": "x"}}, s)
        self.assertEqual(len(e), 1)
        self.assertTrue(e[0].startswith("$.a.b:"))

    def test_additional_properties_false(self):
        s = {"type": "object", "properties": {"a": {}}, "additionalProperties": False}
        self.assertEqual(errs({"a": 1}, s), [])
        e = errs({"a": 1, "zzz": 2}, s)
        self.assertEqual(len(e), 1)
        self.assertIn("zzz", e[0])

    def test_additional_properties_default_allows(self):
        self.assertEqual(errs({"x": 1}, {"type": "object", "properties": {}}), [])

    def test_items_and_array_paths(self):
        s = {"type": "array", "items": {"type": "string"}}
        e = errs(["a", 2, "c", 4], s)
        self.assertEqual([x.split(":")[0] for x in e], ["$[1]", "$[3]"])

    def test_multiple_errors_collected(self):
        s = {"type": "object", "required": ["a"], "properties": {"b": {"type": "string"}}}
        self.assertEqual(len(errs({"b": 1}, s)), 2)

    def test_annotation_keywords_ignored(self):
        self.assertEqual(errs(1, {"type": "integer", "description": "d", "title": "t", "$schema": "x"}), [])

    def test_unknown_keyword_fails_closed(self):
        with self.assertRaises(sc.SchemaError):
            errs(1, {"minimum": 5})

    def test_unknown_type_name_fails_closed(self):
        with self.assertRaises(sc.SchemaError):
            errs(1, {"type": "float"})

    def test_empty_schema_accepts_anything(self):
        self.assertEqual(errs({"a": [1]}, {}), [])


class NoValueEchoTests(unittest.TestCase):
    VALUE = "zx-canary-91" + "-offending-value"

    def test_errors_never_contain_the_offending_value(self):
        cases = [
            (self.VALUE, {"type": "integer"}),
            (self.VALUE, {"enum": ["a"]}),
            (self.VALUE, {"pattern": "^never$"}),
            ({"k": self.VALUE}, {"type": "object", "additionalProperties": False}),
            ([self.VALUE], {"type": "array", "items": {"type": "integer"}}),
            ({self.VALUE: 1}, {"type": "object", "additionalProperties": False}),
        ]
        for inst, schema in cases:
            for e in errs(inst, schema):
                if isinstance(inst, dict) and self.VALUE in inst:
                    continue  # a key NAME is part of the structure and is reported
                self.assertNotIn(self.VALUE, e)

    def test_unexpected_key_names_are_reported_but_values_are_not(self):
        e = errs({"extra": self.VALUE}, {"type": "object", "additionalProperties": False})
        self.assertIn("extra", e[0])
        self.assertNotIn(self.VALUE, e[0])


if __name__ == "__main__":
    unittest.main()
