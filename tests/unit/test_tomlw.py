import math
import tomllib
import unittest

from tests import support  # noqa: F401
import tomlw


def rt(d):
    return tomllib.loads(tomlw.dumps(d))


class RoundTripTests(unittest.TestCase):
    def test_scalars(self):
        d = {"s": "x", "i": 3, "neg": -7, "f": 1.5, "t": True, "n": False, "big": 2**62}
        self.assertEqual(rt(d), d)

    def test_strings_with_hard_characters(self):
        for s in ['q"uote', "back\\slash", "new\nline", "tab\there", "cr\rx", "\x00\x01\x1f\x7f",
                  "é ü 日本 😀", "", ' leading and trailing ', "'single'", '"""', "\\n literal", "a b"]:
            self.assertEqual(rt({"k": s}), {"k": s}, repr(s))

    def test_lists_of_scalars_and_nested(self):
        d = {"l": [1, 2, 3], "ls": ["a", "b"], "empty": [], "ln": [[1, 2], ["a"]], "mixed": [1, "a", True]}
        self.assertEqual(rt(d), d)

    def test_nested_tables(self):
        d = {"top": 1, "a": {"x": 1, "b": {"y": "z", "c": {"deep": [1]}}}, "e": {}}
        self.assertEqual(rt(d), d)

    def test_scalars_before_tables_even_if_dict_order_differs(self):
        d = {"t": {"a": 1}, "s": "after"}
        self.assertEqual(rt(d), d)
        self.assertLess(tomlw.dumps(d).index('s = '), tomlw.dumps(d).index("[t]"))

    def test_tricky_keys(self):
        d = {"a.b": 1, "has space": 2, 'q"k': 3, "ключ": 4, "": 5, "ok-key_1": 6, "t": {"x.y": {"z w": 1}}}
        self.assertEqual(rt(d), d)

    def test_list_of_tables_as_inline_tables(self):
        d = {"servers": [{"name": "a", "args": ["x", "y"]}, {"name": "b", "env": {"K": "v"}}]}
        self.assertEqual(rt(d), d)

    def test_floats(self):
        for f in (0.0, 1e-9, 1e300, -2.5, 3.14159):
            self.assertEqual(rt({"f": f}), {"f": f})

    def test_deterministic(self):
        d = {"b": 1, "a": {"y": 1, "x": 2}}
        self.assertEqual(tomlw.dumps(d), tomlw.dumps(d))

    def test_realistic_codex_style_config(self):
        d = {"model": "m", "sandbox_mode": "workspace-write", "approval_policy": "never",
             "permissions": {"room": {"filesystem": {":minimal": "read", "/a b/c": "none"}}},
             "features": {"multi_agent": False}}
        self.assertEqual(rt(d), d)


class RejectTests(unittest.TestCase):
    def test_rejects_unsupported_values(self):
        for bad in ({"k": None}, {"k": math.nan}, {"k": math.inf}, {"k": object()}, {"k": b"x"},
                    {"k": (1, 2)}, {"k": {1, 2}}, {"k": [None]}):
            with self.assertRaises(tomlw.TomlError, msg=repr(bad)):
                tomlw.dumps(bad)

    def test_rejects_non_string_keys(self):
        with self.assertRaises(tomlw.TomlError):
            tomlw.dumps({1: "a"})

    def test_rejects_lone_surrogates(self):
        with self.assertRaises(tomlw.TomlError):
            tomlw.dumps({"k": "\ud800"})

    def test_top_level_must_be_dict(self):
        with self.assertRaises(tomlw.TomlError):
            tomlw.dumps([1])

    def test_error_does_not_echo_values(self):
        with self.assertRaises(tomlw.TomlError) as cm:
            tomlw.dumps({"k": {"secret-value-123": None}})
        self.assertNotIn("secret-value-123", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
