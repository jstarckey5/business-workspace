import hashlib
import os
import unittest

from tests import support
from bwlib import tools, pieces


class DescribeToolTests(support.TempCase):
    def test_records_path_real_path_sha_and_version(self):
        d = tools.describe_tool(support.PYTHON)
        self.assertEqual(d["path"], support.PYTHON)
        self.assertEqual(d["real_path"], os.path.realpath(support.PYTHON))
        with open(d["real_path"], "rb") as fh:
            self.assertEqual(d["sha256"], hashlib.sha256(fh.read()).hexdigest())
        self.assertIn("Python 3", d["version"])

    def test_script_tool_with_space_in_path(self):
        f = self.tmp / "my tool"
        f.write_text("#!/bin/bash\necho 'mytool 1.2.3'\necho second line\n")
        f.chmod(0o755)
        d = tools.describe_tool(str(f))
        self.assertEqual(d["version"], "mytool 1.2.3")

    def test_version_failure_is_null_not_an_error(self):
        f = self.tmp / "bad"
        f.write_text("#!/bin/bash\nexit 3\n")
        f.chmod(0o755)
        self.assertIsNone(tools.describe_tool(str(f))["version"])

    def test_missing_or_relative_path_raises(self):
        with self.assertRaises(ValueError):
            tools.describe_tool("relative/tool")
        with self.assertRaises(ValueError):
            tools.describe_tool(str(self.tmp / "nope"))


class MergeTests(unittest.TestCase):
    FRESH = {"python": {"path": "/p"}, "git": {"path": "/g"}, "gh": {"path": "/h"}, "jq": {"path": "/j"},
             "claude": None, "codex": None}

    def test_defaults_on_first_run(self):
        m = tools.merge_config({}, self.FRESH, email="e@x.invalid", model_pin=None)
        self.assertEqual(m["expected_collaborators"], 1)
        self.assertEqual(m["github_owner"], "jstarckey5")
        self.assertEqual(m["commit_email"], "e@x.invalid")
        self.assertIsNone(m["model_pin"])
        self.assertEqual(m["pin"], {"control_plane_sha256": None})
        self.assertEqual(m["schema_version"], 1)

    def test_user_set_keys_survive(self):
        old = {"expected_collaborators": 2, "sealed_repo_path": "/s", "effort": "high", "model_pin": "m",
               "commit_email": "old@x.invalid", "pin": {"control_plane_sha256": "abc"}}
        m = tools.merge_config(old, self.FRESH, email=None, model_pin=None)
        self.assertEqual((m["expected_collaborators"], m["sealed_repo_path"], m["effort"], m["model_pin"]),
                         (2, "/s", "high", "m"))
        self.assertEqual(m["commit_email"], "old@x.invalid")
        self.assertEqual(m["pin"]["control_plane_sha256"], "abc")

    def test_explicit_values_override(self):
        m = tools.merge_config({"model_pin": "old", "commit_email": "o@x.invalid"}, self.FRESH,
                               email="new@x.invalid", model_pin="new")
        self.assertEqual((m["model_pin"], m["commit_email"]), ("new", "new@x.invalid"))

    def test_tools_are_replaced_not_merged(self):
        old = {"python": {"path": "/old", "sha256": "x"}}
        self.assertEqual(tools.merge_config(old, self.FRESH, email="e@x.invalid", model_pin=None)["python"],
                         {"path": "/p"})

    def test_serialisation_is_deterministic_and_sorted(self):
        m = tools.merge_config({}, self.FRESH, email="e@x.invalid", model_pin=None)
        self.assertEqual(tools.dumps(m), tools.dumps(dict(reversed(list(m.items())))))
        self.assertTrue(tools.dumps(m).endswith("\n"))

    def test_email_validation(self):
        for good in ("a@b.invalid", "1+x@users.noreply.github.com"):
            self.assertTrue(tools.valid_email(good))
        for bad in ("", "a b@c", "a@b\nc", "nope", "a@", "@b", "a@b@c"):
            self.assertFalse(tools.valid_email(bad), bad)


class WriteTests(support.TempCase):
    def test_atomic_write_sets_mode_600_and_roundtrips(self):
        f = self.tmp / "cfg dir" / "tools.json"
        tools.write_config(f, {"b": 1, "a": 2})
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertEqual(tools.read_config(f), {"a": 2, "b": 1})

    def test_read_missing_returns_empty(self):
        self.assertEqual(tools.read_config(self.tmp / "none.json"), {})

    def test_read_duplicate_keys_raises(self):
        f = self.tmp / "t.json"
        f.write_text('{"a":1,"a":2}')
        with self.assertRaises(ValueError):
            tools.read_config(f)


class PiecesTests(support.TempCase):
    def test_defaults_match_formats_md(self):
        d = pieces.default_pieces()
        self.assertEqual([p["id"] for p in d], ["pc_clients", "pc_business", "pc_outreach"])
        self.assertEqual(d[0]["kind"], "sealed-repo")
        self.assertTrue(d[0]["seal"])
        self.assertNotIn("b_prime", d[0])
        self.assertEqual(d[1]["b_prime"], ["**"])
        self.assertTrue(all(p["owner"] == "jstarckey5" and p["pending"] for p in d))
        self.assertEqual([p["repo"] for p in d], ["bw-clients", "bw-business", "bw-outreach"])

    def test_ensure_registry_creates_once_and_never_overwrites(self):
        pieces.ensure_registry(self.tmp)
        f = self.tmp / "registry" / "pieces.yaml"
        first = f.read_bytes()
        f.write_text(first.decode().replace('"pending": true', '"pending": false', 1))
        changed = f.read_bytes()
        pieces.ensure_registry(self.tmp)
        self.assertEqual(f.read_bytes(), changed)

    def test_destinations_honour_sealed_override_and_reject_tabs(self):
        pieces.ensure_registry(self.tmp)
        rows = pieces.destinations(self.tmp, {"sealed_repo_path": "/x y/clients"})
        self.assertEqual(rows[0][2], "/x y/clients")
        self.assertEqual(rows[1][2], str(self.tmp / "pieces" / "business"))
        with self.assertRaises(ValueError):
            pieces.destinations(self.tmp, {"sealed_repo_path": "/x\ty"})
        with self.assertRaises(ValueError):
            pieces.destinations(self.tmp, {"sealed_repo_path": "relative"})

    def test_registry_with_duplicate_keys_is_refused(self):
        (self.tmp / "registry").mkdir()
        (self.tmp / "registry" / "pieces.yaml").write_text('[{"id":"a","id":"b"}]')
        with self.assertRaises(ValueError):
            pieces.destinations(self.tmp, {})


if __name__ == "__main__":
    unittest.main()
