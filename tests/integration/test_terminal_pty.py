"""Spec 04b: the two-handle /dev/tty reader works on a REAL controlling terminal on this interpreter (ADR 0005 bug 1:
`open('/dev/tty', 'r+')` raises 'not seekable' on Python 3.13 / macOS even with a tty, and `eng repin` shipped with it).

The terminal is a pty owned by the test harness (tests/ptydrive.py), not a person: a person at a real terminal is the
owner-run checklist (docs/checklists/04b.md)."""
import sys
import unittest

from tests import support, ptyrun

LIB = support.ROOT / "machinery" / "lib"
VENDOR = support.ROOT / "machinery" / "vendor"


@unittest.skipUnless(ptyrun.can_pty_and_sandbox(), "needs a pty (a sandboxed build shell has none)")
class RealTerminalTests(support.TempCase):
    def run_py(self, code, answers):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.tmp), "LC_ALL": "C"}
        return ptyrun.run([sys.executable, "-I", "-c", "import sys; sys.path[:0]=[%r, %r]\n%s" % (str(LIB), str(VENDOR), code)],
                          self.tmp, env, answers)

    def test_two_handles_read_a_typed_line_from_a_controlling_terminal(self):
        res = self.run_py("from bwlib import terminal\nt = terminal.open_tty()\nprint('GOT:' + t.ask('name? '))\n",
                          [("name? ", "ada")])
        self.assertEqual(res["status"], 0, res["output"])
        self.assertIn("GOT:ada", res["output"])

    def test_the_old_read_write_mode_really_fails_here_so_the_fix_is_not_vacuous(self):
        res = self.run_py("try:\n    open('/dev/tty', 'r+')\n    print('OPENED')\nexcept Exception as e:\n"
                          "    print('FAILED', type(e).__name__)\n", [])
        self.assertEqual(res["status"], 0, res["output"])
        if "OPENED" in res["output"]:
            self.skipTest("this interpreter opens /dev/tty in r+ mode; the fix is harmless there")
        self.assertIn("FAILED", res["output"])

    def test_challenge_round_trip_on_a_real_terminal(self):
        res = self.run_py("from bwlib import terminal\nt = terminal.open_tty()\n"
                          "ok = terminal.challenge(t, ['summary'], 'abcd1234', 'type it: ')\nprint('RESULT', ok)\n",
                          [("type it: ", "abcd1234")])
        self.assertIn("RESULT True", res["output"], res["output"])

    def test_no_controlling_terminal_is_reported_not_crashed(self):
        import subprocess
        code = ("import sys; sys.path[:0]=[%r, %r]\nfrom bwlib import terminal\ntry:\n    terminal.open_tty()\n"
                "    print('OPENED')\nexcept terminal.TerminalError as e:\n    print('NO-TTY')\n") % (str(LIB), str(VENDOR))
        r = subprocess.run([sys.executable, "-I", "-c", code], stdin=subprocess.DEVNULL, capture_output=True,
                           text=True, start_new_session=True, env={"PATH": "/usr/bin:/bin"})
        self.assertIn("NO-TTY", r.stdout, r.stderr)


if __name__ == "__main__":
    unittest.main()
