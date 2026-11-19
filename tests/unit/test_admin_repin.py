"""Spec 04b / owner decision 2026-11-18: `eng admin repin` prints the control-plane diff and its digest, then pins, with no prompt, no
sentinel and no ancestry check. `--dry-run` prints the same and pins nothing. `eng repin` is the same code path."""
import json
import re
import unittest

from tests import support, canary, approvefix as fx
from bwlib import approve


class RepinTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        (self.c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        self.w = fx.World(self.tmp / "aux")
        self.manifest = self.c.config_dir / "pin-manifest.json"

    def deps(self, **kw):
        d = self.w.deps(**kw)
        d.root = self.c.root
        d.config_dir = self.c.config_dir
        return d

    def test_pins_the_control_plane_and_prints_the_diff_and_digest(self):
        rc = approve.run_admin(["repin"], self.deps())
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertTrue(self.manifest.exists())
        out = self.w.out.getvalue()
        self.assertIn("pinned", out)
        self.assertIn("added:", out)
        digest = re.search(r"Digest: ([0-9a-f]{64})", out).group(1)
        self.assertEqual(json.loads(self.manifest.read_text())["digest"], digest)     # the digest shown is the one pinned
        self.assertLess(out.index("added:"), out.index("pinned."))

    def test_dry_run_shows_the_diff_and_digest_and_pins_nothing(self):
        rc = approve.run_admin(["repin", "--dry-run"], self.deps())
        self.assertEqual(rc, 0, self.w.err.getvalue())
        out = self.w.out.getvalue()
        self.assertIn("added:", out)
        self.assertRegex(out, r"Digest: [0-9a-f]{64}")
        self.assertIn("nothing was changed", out)
        self.assertFalse(self.manifest.exists())

    def test_there_is_no_terminal_or_agent_refusal(self):
        rc = approve.run_admin(["repin"], self.deps())
        self.assertEqual(rc, 0)
        self.assertNotIn("agent session", self.w.err.getvalue())
        self.assertTrue(self.manifest.exists())

    def test_unknown_tasks_and_arguments_are_usage_errors_and_unbuilt_tasks_say_which_spec(self):
        d = self.deps()
        self.assertEqual(approve.run_admin([], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["repin", "--yes"], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["no-such-task"], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["convert-prospect"], d), approve.EXIT_USAGE)
        self.assertIn("08b", d.err.getvalue())
        self.assertFalse(self.manifest.exists())


if __name__ == "__main__":
    unittest.main()
