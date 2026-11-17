"""Spec 04b: the /dev/tty challenge. Two handles (ADR 0005 bug 1: open('/dev/tty','r+') raises 'not seekable' on
Python 3.13 even with a controlling terminal)."""
import io
import unittest

from bwlib import terminal


class OpenTests(unittest.TestCase):
    def test_two_handles_never_a_read_write_mode(self):
        calls = []

        def opener(path, mode="r", *a, **k):
            calls.append((path, mode))
            return io.StringIO("typed\n") if mode == "r" else io.StringIO()
        tty = terminal.open_tty(opener=opener)
        self.assertEqual([c[0] for c in calls], ["/dev/tty", "/dev/tty"])
        self.assertEqual(sorted(c[1] for c in calls), ["r", "w"])
        self.assertNotIn("r+", [c[1] for c in calls])
        self.assertEqual(tty.ask("q? "), "typed")

    def test_no_controlling_terminal_is_a_terminal_error_not_a_crash(self):
        def opener(path, mode="r", *a, **k):
            raise OSError(6, "Device not configured")
        with self.assertRaises(terminal.TerminalError) as cm:
            terminal.open_tty(opener=opener)
        self.assertIn("terminal", str(cm.exception).lower())

    def test_io_unsupported_operation_is_also_caught(self):
        def opener(path, mode="r", *a, **k):
            raise io.UnsupportedOperation("not seekable")
        with self.assertRaises(terminal.TerminalError):
            terminal.open_tty(opener=opener)

    def test_the_first_handle_is_closed_when_the_second_cannot_open(self):
        first = io.StringIO()

        def opener(path, mode="r", *a, **k):
            if mode == "r":
                return first
            raise OSError(1, "nope")
        with self.assertRaises(terminal.TerminalError):
            terminal.open_tty(opener=opener)
        self.assertTrue(first.closed)

    def test_end_of_input_is_a_terminal_error(self):
        tty = terminal.Tty(io.StringIO(""), io.StringIO())
        with self.assertRaises(terminal.TerminalError):
            tty.ask("q? ")

    def test_ask_writes_the_prompt_and_strips_the_answer(self):
        out = io.StringIO()
        tty = terminal.Tty(io.StringIO("  abc123  \n"), out)
        self.assertEqual(tty.ask("code: "), "abc123")
        self.assertIn("code: ", out.getvalue())


class ChallengeTests(unittest.TestCase):
    def test_exact_match_passes_anything_else_fails(self):
        for typed, want in (("abcd1234", True), ("abcd1235", False), ("", False), ("ABCD1234", False),
                            ("abcd1234 extra", False), ("abcd123", False)):
            tty = terminal.Tty(io.StringIO(typed + "\n"), io.StringIO())
            self.assertEqual(terminal.challenge(tty, ["summary line"], "abcd1234", "type it"), want, typed)

    def test_the_summary_is_shown_before_the_question(self):
        out = io.StringIO()
        tty = terminal.Tty(io.StringIO("x\n"), out)
        terminal.challenge(tty, ["SUMMARY-LINE-ONE", "SUMMARY-LINE-TWO"], "abcd1234", "type it")
        text = out.getvalue()
        self.assertLess(text.index("SUMMARY-LINE-ONE"), text.index("type it"))

    def test_no_second_chance(self):
        rd = io.StringIO("wrong\nabcd1234\n")
        tty = terminal.Tty(rd, io.StringIO())
        self.assertFalse(terminal.challenge(tty, [], "abcd1234", "q"))
        self.assertEqual(rd.readline().strip(), "abcd1234")  # the second line was never consumed


if __name__ == "__main__":
    unittest.main()
