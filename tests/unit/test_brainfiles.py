"""Spec 03: the small parsers behind lenses, memory notes, skills and the Issue type."""
import os
import unittest

from tests import support
from bwlib import brainfiles


class IssueTests(unittest.TestCase):
    def test_line_names_level_code_place_and_message(self):
        i = brainfiles.Issue("lens", "brain/lenses/a.md", "missing 'Question'")
        self.assertEqual(i.level, "fail")
        self.assertEqual(i.line(), "FAIL lens brain/lenses/a.md: missing 'Question'")
        w = brainfiles.Issue("expired-fact", "brain/facts/x.json", "expired", level="warn", next="eng audit")
        self.assertEqual(w.line(), "WARN expired-fact brain/facts/x.json: expired\nNext: eng audit")

    def test_control_characters_in_a_message_are_neutralised(self):
        i = brainfiles.Issue("lens", "a\nb", "x\x1b[31m")
        self.assertNotIn("\n", i.line().split(": ", 1)[0])
        self.assertNotIn("\x1b", i.line())


class LabelledTests(unittest.TestCase):
    def test_title_and_fields(self):
        t, f = brainfiles.parse_labelled("# First principles\nQuestion: What is true?\nOutput field: x.y\n")
        self.assertEqual(t, "First principles")
        self.assertEqual(f, {"Question": "What is true?", "Output field": "x.y"})

    def test_blank_lines_are_ignored(self):
        t, f = brainfiles.parse_labelled("\n# T\n\nA: 1\n\nB: 2\n\n")
        self.assertEqual((t, f), ("T", {"A": "1", "B": "2"}))

    def test_missing_title_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.parse_labelled("Question: x\n")

    def test_duplicate_key_refused(self):
        with self.assertRaises(brainfiles.BrainFileError) as cm:
            brainfiles.parse_labelled("# T\nA: 1\nA: 2\n")
        self.assertIn("duplicate", str(cm.exception))

    def test_a_line_that_is_not_a_field_is_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.parse_labelled("# T\nA: 1\nfree prose that is not a field\n")

    def test_error_does_not_echo_the_offending_line(self):
        with self.assertRaises(brainfiles.BrainFileError) as cm:
            brainfiles.parse_labelled("# T\nsecret-ish prose here\n")
        self.assertNotIn("secret-ish", str(cm.exception))

    def test_empty_value_is_kept_as_empty_string(self):
        self.assertEqual(brainfiles.parse_labelled("# T\nA:\n")[1], {"A": ""})


class FrontmatterTests(unittest.TestCase):
    def test_fields_lists_booleans_and_body(self):
        f, body = brainfiles.parse_frontmatter(
            "---\nname: router\ntags: [a, b]\nread_only: true\n---\nBody line\n")
        self.assertEqual(f, {"name": "router", "tags": ["a", "b"], "read_only": True})
        self.assertEqual(body, "Body line\n")

    def test_no_frontmatter_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.parse_frontmatter("name: x\n")

    def test_unterminated_frontmatter_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.parse_frontmatter("---\nname: x\n")

    def test_duplicate_key_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.parse_frontmatter("---\nname: x\nname: y\n---\n")


class ReadTextTests(support.TempCase):
    def test_reads_a_plain_file(self):
        p = self.tmp / "a b.md"
        p.write_text("hello\n")
        self.assertEqual(brainfiles.read_text(p), "hello\n")

    def test_symlink_refused(self):
        real = self.tmp / "real.md"
        real.write_text("x")
        link = self.tmp / "link.md"
        os.symlink(real, link)
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.read_text(link)

    def test_oversize_refused(self):
        p = self.tmp / "big.md"
        p.write_text("x" * 100)
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.read_text(p, max_bytes=10)

    def test_not_utf8_refused(self):
        p = self.tmp / "bin.md"
        p.write_bytes(b"\xff\xfe\x00bad")
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.read_text(p)

    def test_missing_refused(self):
        with self.assertRaises(brainfiles.BrainFileError):
            brainfiles.read_text(self.tmp / "nope.md")

    def test_list_dir_sorted_and_skips_symlinks_and_other_suffixes(self):
        d = self.tmp / "d"
        d.mkdir()
        (d / "b.md").write_text("b")
        (d / "a.md").write_text("a")
        (d / "c.txt").write_text("c")
        os.symlink(d / "a.md", d / "z.md")
        names = [p.name for p in brainfiles.list_files(d, ".md")]
        self.assertEqual(names, ["a.md", "b.md"])
        self.assertEqual(brainfiles.list_files(self.tmp / "absent", ".md"), [])


if __name__ == "__main__":
    unittest.main()
