"""Spec 04b: `eng admin repin` wraps 02a's repin with the same guard as every human-act verb (sentinel, ancestry,
typed challenge on /dev/tty through two handles). `eng repin` is the same code path, so no unguarded door remains."""
import io
import json
import re
import unittest

from tests import support, canary, approvefix as fx
from bwlib import approve, sentinel


class RepinTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        (self.c.config_dir / "tools.json").write_text(json.dumps({"python": {"sha256": "f" * 64}}))
        self.w = fx.World(self.tmp / "aux")
        self.manifest = self.c.config_dir / "pin-manifest.json"

    def deps(self, answers=(), **kw):
        d = self.w.deps(answers=answers, **kw)
        d.root = self.c.root
        d.config_dir = self.c.config_dir
        return d

    def twelve(self):
        def answer(shown):
            hits = re.findall(r"first 12 characters of ([0-9a-f]{64})", "\n".join(shown))
            return hits[-1][:12] if hits else ""
        return answer

    def test_pins_the_control_plane_after_the_typed_confirmation(self):
        rc = approve.run_admin(["repin"], self.deps(answers=[self.twelve()]))
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertTrue(self.manifest.exists())
        self.assertIn("pinned", self.w.out.getvalue())

    def test_the_diff_is_shown_before_the_question(self):
        approve.run_admin(["repin"], self.deps(answers=[self.twelve()]))
        shown = "\n".join(self.w.tty.shown)
        self.assertIn("added:", shown)
        self.assertLess(shown.index("added:"), shown.index("first 12 characters"))

    def test_a_wrong_confirmation_pins_nothing(self):
        rc = approve.run_admin(["repin"], self.deps(answers=["000000000000"]))
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertFalse(self.manifest.exists())

    def test_sandboxed_and_agent_runs_pin_nothing_and_never_open_the_terminal(self):
        rc = approve.run_admin(["repin"], self.deps(sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED. Next: x")))
        self.assertEqual(rc, sentinel.EXIT_SANDBOXED)
        rc = approve.run_admin(["repin"], self.deps(table={4242: (3, "Python"), 3: (2, "claude"), 2: (1, "x")}))
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertEqual(self.w.opened, 0)
        self.assertFalse(self.manifest.exists())

    def test_no_terminal_pins_nothing(self):
        from bwlib import terminal
        rc = approve.run_admin(["repin"], self.deps(tty_error=terminal.TerminalError("no controlling terminal. Next: x")))
        self.assertEqual(rc, approve.EXIT_NO_TTY)
        self.assertFalse(self.manifest.exists())

    def test_unknown_tasks_and_arguments_are_usage_errors_and_unbuilt_tasks_say_which_spec(self):
        d = self.deps(answers=[self.twelve()])
        self.assertEqual(approve.run_admin([], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["repin", "--yes"], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["no-such-task"], d), approve.EXIT_USAGE)
        self.assertEqual(approve.run_admin(["convert-prospect"], d), approve.EXIT_USAGE)
        self.assertIn("08b", d.err.getvalue())
        self.assertFalse(self.manifest.exists())


if __name__ == "__main__":
    unittest.main()
