"""Spec 07b, cold review minor 8: `eng intake --snapshot` asks the person at /dev/tty for the first characters of the saved file's own
digest before anything is filed, and the filing is bound to that digest."""
import hashlib
import unittest

from tests import support, approvefix as fx
from bwlib import approve, snapshot, terminal

PAGE = "<html><body><p>Plans start at 20 a month per team.</p></body></html>"


class ConfirmTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.src = self.tmp / "saved page.html"
        self.src.write_text(PAGE)
        self.digest = "sha256:" + hashlib.sha256(PAGE.encode()).hexdigest()

    def confirm(self, answers=(), **kw):
        return approve.confirm_snapshot(self.w.deps(answers=answers, **kw), "https://vendor.invalid/pricing", str(self.src), self.w.room)

    def test_the_right_code_returns_the_files_digest(self):
        self.assertEqual(self.confirm([self.digest.split(":")[1][:8]]), (None, self.digest))

    def test_the_person_sees_the_address_the_size_and_that_it_counts_as_captured_by_a_person(self):
        self.confirm([self.digest.split(":")[1][:8]])
        shown = "\n".join(self.w.tty.shown)
        for needle in ("https://vendor.invalid/pricing", "%d bytes" % len(PAGE), "a page a person captured", self.digest):
            self.assertIn(needle, shown)

    def test_a_wrong_code_files_nothing(self):
        code, digest = self.confirm(["00000000"])
        self.assertEqual((code, digest), (approve.EXIT_NOT_CONFIRMED, None))

    def test_no_terminal_means_no_filing(self):
        code, digest = self.confirm([], tty_error=terminal.TerminalError("no controlling terminal"))
        self.assertEqual((code, digest), (approve.EXIT_NO_TTY, None))
        self.assertIn("REFUSED", self.w.err.getvalue())

    def test_a_file_that_cannot_be_read_or_has_an_instruction_name_is_refused_before_the_terminal(self):
        bad = self.tmp / "CLAUDE.md"
        bad.write_text("x")
        code, _ = approve.confirm_snapshot(self.w.deps(), "https://vendor.invalid/p", str(bad), self.w.room)
        self.assertEqual(code, approve.EXIT_FAIL)
        self.assertEqual(self.w.opened, 0)
        code, _ = approve.confirm_snapshot(self.w.deps(), "https://vendor.invalid/p", str(self.tmp / "nothing.html"), self.w.room)
        self.assertEqual(code, approve.EXIT_FAIL)

    def test_the_filing_is_bound_to_the_confirmed_digest(self):
        """The file is swapped between the challenge and the filing: it is refused."""
        _code, digest = self.confirm([self.digest.split(":")[1][:8]])
        self.src.write_text(PAGE.replace("20", "5"))
        from tests import recfix
        with self.assertRaisesRegex(snapshot.SnapshotError, "changed after you confirmed"):
            snapshot.file_human(self.w.room, "https://vendor.invalid/pricing", self.src, person="jacob",
                                aliases_provider=lambda: {}, expect_sha256=digest)
        self.src.write_text(PAGE)
        res = snapshot.file_human(self.w.room, "https://vendor.invalid/pricing", self.src, person="jacob",
                                  aliases_provider=lambda: {}, expect_sha256=digest)
        self.assertTrue(res["id"].startswith("in_"))


if __name__ == "__main__":
    unittest.main()
