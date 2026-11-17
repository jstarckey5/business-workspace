"""Spec 03 PR2: the cold-reviewer protocol script builds a bundle directory with the diff and the cost note, never the
author's notes (DESIGN 3.4). Real git in a temp repo (paths with a space); no agent is started."""
import json
import os
import unittest
from pathlib import Path

from tests import support
from bwlib import coldreview

MARKER = "AUTHOR-REASONING-MARKER"
COST = ("Cost: one extra file and a longer review.\n"
        "Prevents: a rule being added with no reason and no way out.\n"
        "Prune: delete it when the audit proves the rule is enforced elsewhere.\n")


class Repo(support.TempCase):
    def setUp(self):
        super().setUp()
        self.repo = support.init_repo(self.tmp / "work space", self.env)
        self.write("src/app.txt", "line one\n")
        self.write("docs/progress.md", "progress zero\n")
        self.write("specs/NEXT.md", "next zero\n")
        self.commit("base")
        self.base = self.rev("HEAD")

    def write(self, rel, text):
        p = self.repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg):
        support.git(self.repo, "add", "-A", env=self.env)
        support.git(self.repo, "commit", "-q", "-m", msg, env=self.env)

    def rev(self, ref):
        return support.git(self.repo, "rev-parse", ref, env=self.env).stdout.strip()

    def make_change(self):
        self.write("src/app.txt", "line one\nline two changed\n")
        self.write("docs/progress.md", "progress zero\n%s: why I did it\n" % MARKER)
        self.write("specs/NEXT.md", "next zero\n%s: my plan\n" % MARKER)
        self.write("docs/reviews/round1.md", "%s: review notes\n" % MARKER)
        self.write("pieces-x/lesson-candidates/lc_1.json", '{"note": "%s"}\n' % MARKER)
        self.write("records/handoffs/ho_1.json", '{"note": "%s"}\n' % MARKER)
        self.commit("change\n\n%s: the author explains the reasoning in the commit message" % MARKER)
        self.head = self.rev("HEAD")

    def cost_note(self, text=COST):
        p = self.tmp / "cost note.md"
        p.write_text(text)
        return p

    def build(self, **kw):
        out = self.tmp / "bundle dir"
        kw.setdefault("reviewer", "codex")
        return coldreview.build_bundle(self.repo, self.base, self.head, self.cost_note(kw.pop("cost", COST)), out, env=self.env, **kw)

    def bundle_text(self, bundle):
        return "\n".join(p.read_text(errors="replace") for p in Path(bundle.path).rglob("*") if p.is_file())


class BundleTests(Repo):
    def test_the_bundle_holds_the_diff_and_the_cost_note_and_nothing_of_the_authors(self):
        self.make_change()
        b = self.build()
        text = self.bundle_text(b)
        self.assertNotIn(MARKER, text)
        self.assertIn("line two changed", (Path(b.path) / "diff.patch").read_text())
        self.assertEqual((Path(b.path) / "cost-note.md").read_text(), COST)
        self.assertEqual(sorted(p.name for p in Path(b.path).iterdir()), ["MANIFEST.json", "REVIEW.md", "cost-note.md", "diff.patch"])

    def test_the_commit_message_is_never_included(self):
        self.make_change()
        b = self.build()
        self.assertNotIn("the author explains", self.bundle_text(b))
        self.assertNotIn("commit ", (Path(b.path) / "diff.patch").read_text().split("\n", 1)[0])

    def test_notes_paths_are_excluded_by_name_and_the_manifest_says_how_many_not_what(self):
        self.make_change()
        m = json.loads((Path(self.build().path) / "MANIFEST.json").read_text())
        self.assertEqual(m["base"], self.base)
        self.assertEqual(m["head"], self.head)
        self.assertEqual(m["files_in_diff"], ["src/app.txt"])
        self.assertEqual(m["author_note_paths_excluded"], 5)
        self.assertNotIn("progress", json.dumps(m))
        self.assertEqual(m["reviewer"], "codex")

    def test_review_md_tells_the_reviewer_what_it_may_and_may_not_rely_on(self):
        self.make_change()
        text = (Path(self.build().path) / "REVIEW.md").read_text()
        for phrase in ("diff.patch", "cost-note.md", "not the author's reasoning", "codex"):
            self.assertIn(phrase, text)

    def test_reviewer_is_configurable_and_a_same_family_reviewer_is_flagged(self):
        self.make_change()
        m = json.loads((Path(self.build(reviewer="claude", author="claude").path) / "MANIFEST.json").read_text())
        self.assertEqual(m["reviewer"], "claude")
        self.assertIn("same family", m["note"])

    def test_the_other_family_is_not_flagged(self):
        self.make_change()
        m = json.loads((Path(self.build(reviewer="codex", author="claude").path) / "MANIFEST.json").read_text())
        self.assertNotIn("same family", m["note"])

    def test_untracked_and_uncommitted_work_is_not_in_the_bundle(self):
        self.make_change()
        self.write("src/secret-draft.txt", "UNCOMMITTED-DRAFT\n")
        self.write("src/app.txt", "line one\nline two changed\nUNCOMMITTED-EDIT\n")
        b = self.build()
        self.assertNotIn("UNCOMMITTED", self.bundle_text(b))

    def test_a_change_that_only_touches_notes_gives_an_empty_diff_and_says_so(self):
        self.write("docs/progress.md", "progress zero\n%s: more\n" % MARKER)
        self.commit("notes only")
        self.head = self.rev("HEAD")
        b = self.build()
        self.assertEqual((Path(b.path) / "diff.patch").read_text(), "")
        self.assertNotIn(MARKER, self.bundle_text(b))
        self.assertIn("no reviewable", (Path(b.path) / "REVIEW.md").read_text())

    def test_the_bundle_has_no_git_directory_and_no_rooms(self):
        self.make_change()
        b = self.build()
        self.assertEqual([p for p in Path(b.path).rglob(".git")], [])
        self.assertEqual(oct(os.stat(b.path).st_mode & 0o777), "0o700")

    def test_a_bundle_into_a_non_empty_directory_is_refused(self):
        self.make_change()
        out = self.tmp / "bundle dir"
        out.mkdir()
        (out / "x").write_text("x")
        with self.assertRaises(coldreview.ColdReviewError):
            coldreview.build_bundle(self.repo, self.base, self.head, self.cost_note(), out, reviewer="codex", env=self.env)

    def test_refs_that_look_like_options_or_do_not_exist_are_refused(self):
        self.make_change()
        for base in ("--output=/tmp/x", "-p", "no-such-ref", "HEAD;rm", ""):
            with self.subTest(base=base), self.assertRaises(coldreview.ColdReviewError):
                coldreview.build_bundle(self.repo, base, self.head, self.cost_note(), self.tmp / "o", reviewer="codex", env=self.env)

    def test_cost_note_must_have_cost_prevents_and_prune_lines(self):
        self.make_change()
        for bad in ("just some thoughts\n", "Cost: x\nPrevents: y\n", "Cost: x\nPrevents:\nPrune: z\n"):
            with self.subTest(bad=bad), self.assertRaises(coldreview.ColdReviewError):
                self.build(cost=bad)

    def test_an_oversized_cost_note_is_refused_because_it_may_be_the_authors_notes(self):
        self.make_change()
        with self.assertRaises(coldreview.ColdReviewError):
            self.build(cost=COST + "x" * 3000)

    def test_a_symlinked_cost_note_is_refused(self):
        self.make_change()
        real = self.cost_note()
        link = self.tmp / "link.md"
        os.symlink(real, link)
        with self.assertRaises(coldreview.ColdReviewError):
            coldreview.build_bundle(self.repo, self.base, self.head, link, self.tmp / "o2", reviewer="codex", env=self.env)

    def test_reviewer_label_is_a_slug(self):
        self.make_change()
        with self.assertRaises(coldreview.ColdReviewError):
            self.build(reviewer="Some Agent; rm -rf")

    def test_a_cost_note_that_quotes_a_notes_path_is_not_followed(self):
        self.make_change()
        b = self.build(cost=COST + "See docs/progress.md.\n")
        self.assertNotIn(MARKER, self.bundle_text(b))

    def test_binary_files_are_listed_but_not_embedded(self):
        self.make_change()
        (self.repo / "img.bin").write_bytes(b"\x00\x01\x02\xff" * 10)
        self.commit("binary")
        self.head = self.rev("HEAD")
        diff = (Path(self.build().path) / "diff.patch").read_text()
        self.assertIn("Binary files", diff)


if __name__ == "__main__":
    unittest.main()
