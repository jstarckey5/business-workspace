"""Spec 07b, cold review minor 8 / owner decision 2026-11-18: `eng intake --snapshot` prints the address, the size and the saved file's own
digest (no prompt, no terminal), and the filing is bound to that digest."""
import hashlib
import unittest

from tests import support, approvefix as fx
from bwlib import approve, snapshot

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

    def test_it_returns_the_files_digest_without_asking_anything(self):
        self.assertEqual(self.confirm(), (None, self.digest))
        self.assertNotIn("Type the first", self.w.out.getvalue())

    def test_the_person_sees_the_address_the_size_and_that_it_counts_as_captured_by_a_person(self):
        self.confirm()
        shown = self.w.out.getvalue()
        for needle in ("https://vendor.invalid/pricing", "%d bytes" % len(PAGE), "a page a person captured", self.digest):
            self.assertIn(needle, shown)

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
        _code, digest = self.confirm()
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
