import json
import unittest

from tests import support
import jsonload
from bwlib import jsonio


class LoadsTests(unittest.TestCase):
    def test_plain_documents_load(self):
        self.assertEqual(jsonload.loads('{"a": [1, 2, {"b": null}], "c": "d"}'),
                         {"a": [1, 2, {"b": None}], "c": "d"})
        self.assertEqual(jsonload.loads("[]"), [])
        self.assertEqual(jsonload.loads('"x"'), "x")

    def test_duplicate_top_level_key_rejected(self):
        with self.assertRaises(jsonload.DuplicateKeyError) as cm:
            jsonload.loads('{"a": 1, "a": 2}')
        self.assertIn("'a'", str(cm.exception))

    def test_duplicate_nested_key_rejected(self):
        with self.assertRaises(jsonload.DuplicateKeyError):
            jsonload.loads('{"x": [{"k": 1, "k": 1}]}')

    def test_duplicate_error_does_not_echo_values(self):
        secret = "zx-canary-91"
        with self.assertRaises(jsonload.DuplicateKeyError) as cm:
            jsonload.loads('{"k": "%s", "k": "%s"}' % (secret, secret))
        self.assertNotIn(secret, str(cm.exception))

    def test_same_key_in_different_objects_is_fine(self):
        self.assertEqual(len(jsonload.loads('[{"k":1},{"k":2}]')), 2)

    def test_non_finite_numbers_rejected(self):
        for bad in ("NaN", "Infinity", "-Infinity", '{"a": NaN}', "1e999", "[-1e999]"):
            with self.assertRaises(ValueError, msg=bad):
                jsonload.loads(bad)

    def test_yaml_object_tag_is_just_invalid_and_runs_nothing(self):
        sentinel = support.ROOT / "tests" / "unit" / "SENTINEL_SHOULD_NOT_EXIST"
        text = '!!python/object/apply:os.system ["touch %s"]' % sentinel
        with self.assertRaises(ValueError):
            jsonload.loads(text)
        self.assertFalse(sentinel.exists())

    def test_bom_and_trailing_garbage_rejected(self):
        for bad in ("﻿{}", "{} x", "{'a': 1}", ""):
            with self.assertRaises(ValueError, msg=repr(bad)):
                jsonload.loads(bad)

    def test_bytes_must_be_utf8(self):
        with self.assertRaises(ValueError):
            jsonload.loads(b"\xff\xfe{}")
        self.assertEqual(jsonload.loads('{"é": 1}'.encode()), {"é": 1})

    def test_non_string_input_type_rejected(self):
        with self.assertRaises(TypeError):
            jsonload.loads(5)


class LoadFileTests(support.TempCase):
    def test_load_file_with_space_in_path(self):
        p = self.tmp / "a dir" / "f.json"
        p.parent.mkdir()
        p.write_text(json.dumps({"x": 1}))
        self.assertEqual(jsonload.load(p), {"x": 1})
        self.assertEqual(jsonio.load_json(p), {"x": 1})

    def test_load_file_duplicate_error_names_the_file(self):
        p = self.tmp / "d.json"
        p.write_text('{"a":1,"a":2}')
        with self.assertRaises(jsonload.DuplicateKeyError) as cm:
            jsonload.load(p)
        self.assertIn("d.json", str(cm.exception))

    def test_missing_file_raises_oserror(self):
        with self.assertRaises(OSError):
            jsonload.load(self.tmp / "nope.json")


if __name__ == "__main__":
    unittest.main()
