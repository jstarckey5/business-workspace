"""Owner decision 2026-11-18, "no terminal locking and no terminal use": an AGENT SESSION may run every `eng` verb on the owner's
instruction. Nothing asks on a terminal, reads a sentinel or looks at the ancestors of the process. What stays: validation, the
digest the record is bound to, the author identity from the people registry, STALE rules, the two-signature rule, and every refusal
that writes nothing."""
import dataclasses
import re
import unittest
from pathlib import Path

from tests import support, approvefix as fx
from bwlib import approve

SRC = Path(__file__).resolve().parents[2] / "machinery" / "lib" / "bwlib"


class NoTerminalTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.argv = ["--to", str(self.w.room), "--attest", "G3", "nothing else is missing"]

    def test_the_deps_have_no_sentinel_terminal_or_process_table(self):
        names = {f.name for f in dataclasses.fields(approve.Deps)}
        self.assertFalse(names & {"sentinel", "table", "idents", "pid", "open_tty"}, names)
        for gone in ("_confirm", "EXIT_NO_TTY", "EXIT_NOT_CONFIRMED", "CODE_LEN"):
            self.assertFalse(hasattr(approve, gone), gone)

    def test_a_verb_records_with_no_prompt_and_prints_what_it_bound_to(self):
        rc = self.w.run(self.argv)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (rec,) = self.w.records(self.w.room, "approval")
        out = self.w.out.getvalue()
        self.assertIn("Attest gate G3", out)
        digest = re.search(r"Digest: (sha256:[0-9a-f]{64})", out).group(1)
        self.assertIn(digest, rec.read_text())                  # the record is bound to the digest that was shown
        self.assertIn("recorded", out)

    def test_the_refusal_about_an_agent_session_is_gone(self):
        self.w.run(self.argv)
        self.assertNotIn("agent session", self.w.err.getvalue())
        for f in ("cli.py", "adminpieces.py", "close.py", "pin.py", "wallinstall.py", "ops.py", "newpiece.py"):
            self.assertNotIn("started under an agent session", (SRC / f).read_text(), f)

    def test_no_check_that_still_applies_was_weakened(self):
        self.assertEqual(self.w.run(["--to", str(self.w.room), "--attest", "bad id", "x"]), approve.EXIT_USAGE)
        self.assertEqual(self.w.run(["--to", str(self.w.room), "--attest", "G3", ""]), approve.EXIT_USAGE)
        self.assertEqual(self.w.run(["--to", str(self.w.room), "--attest", "G3", "line\nbreak"]), approve.EXIT_USAGE)
        self.assertEqual(self.w.run(["--to", str(self.w.crm), "--attest", "G3", "x"]), approve.EXIT_USAGE)   # wrong container kind
        self.assertEqual(self.w.run(["--yes"] + self.argv), approve.EXIT_USAGE)                              # no flag skips anything
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_the_listing_form_needs_nothing_either(self):
        self.assertEqual(self.w.run(["--to", str(self.w.room)]), 0)

    def test_no_prompt_code_is_left_in_the_approve_module(self):
        text = (SRC / "approve.py").read_text()
        verbs = text[text.index("class Form:"):]           # everything after the legacy `_guard` that only `roomnew` still calls
        self.assertNotIn("started under an agent session", verbs)
        for needle in ("open_tty", "/dev/tty", "terminal.", "sentinel.", "procs.", "_guard("):
            self.assertNotIn(needle, verbs, needle)


if __name__ == "__main__":
    unittest.main()
