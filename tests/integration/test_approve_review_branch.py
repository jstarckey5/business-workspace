"""Spec 04b / T15 basics: `eng approve <review-branch>` (the non-author approves; `--no-ff` merge with `Approved-by:`).

Real git, a local bare origin, two clones with two identities (Jacob and Jake). Nothing leaves the machine."""
import json
import unittest
from pathlib import Path

from tests import support, approvefix as fx, recfix
from bwlib import approve, clock

G = support.git


class ReviewBase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)  # tool root with people.yaml (jacob, jake) and the injected seams
        self.origin = self.tmp / "origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.w.env)
        self.jake = self.clone("jake clone", "jake", fx.OTHER)
        (self.jake / "README.md").write_text("base\n")
        G(self.jake, "add", "-A", env=self.w.env)
        G(self.jake, "commit", "-q", "-m", "base", env=self.w.env)
        G(self.jake, "push", "-q", "origin", "main", env=self.w.env)
        self.jacob = self.clone("jacob clone", "jacob", fx.ME)

    def clone(self, name, who, email):
        d = self.tmp / name
        G(self.tmp, "clone", "-q", str(self.origin), str(d), env=self.w.env)
        G(d, "config", "--local", "user.name", who, env=self.w.env)
        G(d, "config", "--local", "user.email", email, env=self.w.env)
        return d

    def push_branch(self, name="review/jake/x1", fname="change.txt", text="change\n", who=None):
        repo = self.jake
        G(repo, "checkout", "-q", "-b", name, "main", env=self.w.env)
        (repo / fname).write_text(text)
        G(repo, "add", "-A", env=self.w.env)
        G(repo, "commit", "-q", "-m", "work for review", env=self.w.env)
        G(repo, "push", "-q", "origin", name, env=self.w.env)
        G(repo, "checkout", "-q", "main", env=self.w.env)
        G(self.jacob, "fetch", "-q", "origin", env=self.w.env)

    def head(self, repo=None):
        return G(repo or self.jacob, "rev-parse", "HEAD", env=self.w.env).stdout.strip()

    def approve(self, branch="review/jake/x1", repo=None, **kw):
        kw.setdefault("answers", [fx.digest_prefix()])
        return self.w.run(["--to", str(repo or self.jacob), branch], **kw)


class ApproveReviewBranchTests(ReviewBase):
    def test_merges_no_ff_with_the_approved_by_trailer(self):
        self.push_branch()
        base = self.head()
        rc = self.approve()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        parents = G(self.jacob, "rev-list", "--parents", "-n", "1", "HEAD", env=self.w.env).stdout.split()
        self.assertEqual(len(parents), 3)  # the merge commit and two parents: --no-ff
        self.assertEqual(parents[1], base)
        msg = G(self.jacob, "log", "-1", "--format=%B", env=self.w.env).stdout
        self.assertIn("review/jake/x1", msg)
        self.assertRegex(msg, r"(?m)^Approved-by: jacob$")
        self.assertEqual((self.jacob / "change.txt").read_text(), "change\n")
        self.assertEqual(G(self.jacob, "status", "--porcelain", env=self.w.env).stdout, "")

    def test_a_branch_that_could_fast_forward_still_gets_a_merge_commit(self):
        self.push_branch()
        self.approve()
        self.assertEqual(len(G(self.jacob, "rev-list", "--parents", "-n", "1", "HEAD", env=self.w.env).stdout.split()), 3)

    def test_the_author_cannot_approve_their_own_review_branch(self):
        self.push_branch()
        G(self.jake, "fetch", "-q", "origin", env=self.w.env)
        before = self.head(self.jake)
        rc = self.w.run(["--to", str(self.jake), "review/jake/x1"], answers=[fx.digest_prefix()])
        self.assertEqual(rc, 1)
        self.assertIn("author", self.w.err.getvalue().lower())
        self.assertEqual(self.head(self.jake), before)
        self.assertEqual(self.w.opened, 0)

    def test_the_branch_name_does_not_decide_who_the_author_is_the_commits_do(self):
        """A branch named after Jake whose commits Jacob wrote is Jacob's work: Jacob may not approve it."""
        repo = self.jacob
        G(repo, "checkout", "-q", "-b", "review/jake/x9", "main", env=self.w.env)
        (repo / "mine.txt").write_text("mine\n")
        G(repo, "add", "-A", env=self.w.env)
        G(repo, "commit", "-q", "-m", "jacob wrote this", env=self.w.env)
        G(repo, "checkout", "-q", "main", env=self.w.env)
        before = self.head()
        rc = self.approve("review/jake/x9")
        self.assertEqual(rc, 1)
        self.assertEqual(self.head(), before)

    def test_a_branch_that_is_not_a_review_branch_is_a_usage_error(self):
        for name in ("main", "wip/jake/x1", "review/jake", "review/Jake/x1", "review/jake/x1/../x", "-x", "review/jake/x 1"):
            self.assertEqual(self.approve(name), approve.EXIT_USAGE, name)

    def test_a_missing_branch_says_how_to_fetch(self):
        rc = self.approve("review/jake/none")
        self.assertEqual(rc, 1)
        self.assertIn("Next:", self.w.err.getvalue())

    def test_a_remote_only_branch_is_found_after_a_fetch(self):
        self.push_branch()
        self.assertEqual(G(self.jacob, "branch", "--list", "review/jake/x1", env=self.w.env).stdout.strip(), "")
        self.assertEqual(self.approve(), 0)

    def test_a_dirty_working_tree_and_a_wrong_branch_are_refused(self):
        self.push_branch()
        (self.jacob / "README.md").write_text("dirty\n")
        before = self.head()
        self.assertEqual(self.approve(), 1)
        G(self.jacob, "checkout", "-q", "--", "README.md", env=self.w.env)
        G(self.jacob, "checkout", "-q", "-b", "side", env=self.w.env)
        self.assertEqual(self.approve(), 1)
        self.assertEqual(self.head(), before)

    def test_a_wrong_challenge_merges_nothing(self):
        self.push_branch()
        before = self.head()
        rc = self.approve(answers=["00000000"])
        self.assertEqual(rc, approve.EXIT_NOT_CONFIRMED)
        self.assertEqual(self.head(), before)
        self.assertFalse((self.jacob / "change.txt").exists())

    def test_the_merge_is_of_the_commit_that_was_shown_not_of_the_branch_name(self):
        """TOCTOU: the branch moves after the digest is shown; the typed answer binds the commit the person saw."""
        self.push_branch()
        shown_sha = G(self.jacob, "rev-parse", "origin/review/jake/x1", env=self.w.env).stdout.strip()

        def move_then_answer(shown):
            repo = self.jake
            G(repo, "checkout", "-q", "review/jake/x1", env=self.w.env)
            (repo / "sneaky.txt").write_text("added after the digest was shown\n")
            G(repo, "add", "-A", env=self.w.env)
            G(repo, "commit", "-q", "-m", "sneaky", env=self.w.env)
            G(repo, "push", "-q", "origin", "review/jake/x1", env=self.w.env)
            G(self.jacob, "fetch", "-q", "origin", env=self.w.env)
            return fx.digest_prefix()(shown)
        rc = self.approve(answers=[move_then_answer])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        parents = G(self.jacob, "rev-list", "--parents", "-n", "1", "HEAD", env=self.w.env).stdout.split()
        self.assertEqual(parents[2], shown_sha)
        self.assertFalse((self.jacob / "sneaky.txt").exists())

    def test_an_already_merged_branch_is_refused(self):
        self.push_branch()
        self.assertEqual(self.approve(), 0)
        self.assertEqual(self.approve(), 1)

    def test_a_conflict_leaves_the_tree_clean_and_says_so(self):
        self.push_branch(fname="README.md", text="jake's version\n")
        (self.jacob / "README.md").write_text("jacob's version\n")
        G(self.jacob, "add", "-A", env=self.w.env)
        G(self.jacob, "commit", "-q", "-m", "diverge", env=self.w.env)
        before = self.head()
        rc = self.approve()
        self.assertEqual(rc, 1)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(self.head(), before)
        self.assertEqual(G(self.jacob, "status", "--porcelain", env=self.w.env).stdout, "")

    def test_the_digest_shown_names_paths_only_never_file_contents(self):
        self.push_branch(text="PRIVATE-CONTENT-LINE\n")
        self.approve()
        self.assertNotIn("PRIVATE-CONTENT-LINE", "\n".join(self.w.tty.shown) + self.w.out.getvalue() + self.w.err.getvalue())
        self.assertIn("change.txt", "\n".join(self.w.tty.shown))

    def test_nothing_is_pushed(self):
        self.push_branch()
        remote_before = G(self.origin, "rev-parse", "main", env=self.w.env).stdout
        self.approve()
        self.assertEqual(G(self.origin, "rev-parse", "main", env=self.w.env).stdout, remote_before)


class ReviewListingTests(ReviewBase):
    """Minor 9 of the cold review: only the first 40 changed paths were listed, alphabetically, so a control-plane path could
    sit behind 40 benign names and the approver confirmed a digest without seeing it. EVERY control-plane path is listed (and
    marked); only the benign ones are capped, and the number not shown is said."""

    def push_files(self, files, name="review/jake/x1", symlinks=()):
        repo = self.jake
        G(repo, "checkout", "-q", "-b", name, "main", env=self.w.env)
        for rel, text in files.items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        G(repo, "add", "-A", env=self.w.env)
        G(repo, "commit", "-q", "-m", "work for review", env=self.w.env)
        G(repo, "push", "-q", "origin", name, env=self.w.env)
        G(repo, "checkout", "-q", "main", env=self.w.env)
        G(self.jacob, "fetch", "-q", "origin", env=self.w.env)

    def shown(self):
        return "\n".join(self.w.tty.shown)

    def many_benign(self, n):
        return {"a_%03d.txt" % i: "x\n" for i in range(n)}

    def test_a_control_plane_path_behind_many_benign_names_is_still_listed_and_marked(self):
        files = self.many_benign(60)
        files["registry/zz-late.json"] = "{}\n"                      # sorts after every benign name
        files["machinery/lib/zz.py"] = "x = 1\n"
        files["rm_0001/deep/CLAUDE.md"] = "an instruction file, nested\n"
        self.push_files(files)
        self.assertEqual(self.approve(), 0, self.w.err.getvalue())
        text = self.shown()
        for path in ("registry/zz-late.json", "machinery/lib/zz.py", "rm_0001/deep/CLAUDE.md"):
            self.assertIn(path, text)
        self.assertEqual(len([l for l in text.splitlines() if "CONTROL PLANE" in l and l.strip().startswith("CONTROL PLANE")]), 3)
        self.assertIn("3 in the control plane", text)

    def test_only_the_benign_paths_are_capped_and_the_hidden_count_is_exact(self):
        files = self.many_benign(60)
        files["registry/zz-late.json"] = "{}\n"
        self.push_files(files)
        self.approve()
        text = self.shown()
        benign_lines = [l for l in text.splitlines() if l.strip()[:1] in ("A", "M", "D") and "a_0" in l]
        self.assertEqual(len(benign_lines), 40)
        self.assertIn("and 20 more benign path(s) not shown", text)
        self.assertIn("61 changed path(s)", text)

    def test_a_branch_with_no_control_plane_path_says_so_and_marks_nothing(self):
        self.push_files(self.many_benign(3))
        self.approve()
        text = self.shown()
        self.assertIn("no control-plane path", text)
        self.assertNotIn("CONTROL PLANE", text.replace("no control-plane path", ""))

    def test_fifty_control_plane_paths_are_all_listed_none_is_summarised(self):
        files = {"registry/f_%02d.json" % i: "{}\n" for i in range(50)}
        files.update(self.many_benign(45))
        self.push_files(files)
        self.assertEqual(self.approve(), 0, self.w.err.getvalue())
        text = self.shown()
        for i in range(50):
            self.assertIn("registry/f_%02d.json" % i, text)
        self.assertNotIn("more control-plane", text)

    def test_more_control_plane_paths_than_can_be_shown_refuses_instead_of_hiding_some(self):
        files = {"registry/f_%04d.json" % i: "{}\n" for i in range(approve.MAX_CONTROL_LISTED + 1)}
        self.push_files(files)
        before = self.head()
        rc = self.approve()
        self.assertEqual(rc, 1)
        self.assertIn("control-plane", self.w.err.getvalue())
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(self.head(), before)
        self.assertEqual(self.w.opened, 0)                            # never asked a question about what it could not show

    def test_terminal_escapes_and_newlines_in_a_path_cannot_forge_or_hide_a_line(self):
        evil = {"x\x1b[2K\x1b[1Aregistry-looking.txt": "x\n", "y\nCONTROL PLANE  M  registry/not-real.json": "x\n",
                "registry/real.json": "{}\n"}
        self.push_files(evil)
        self.approve()
        text = self.shown()
        self.assertNotIn("\x1b", text)
        self.assertEqual(len([l for l in text.splitlines() if l.strip().startswith("CONTROL PLANE")]), 1)   # only the real one
        self.assertIn("registry/real.json", text)

    def test_a_very_long_path_shows_both_its_beginning_and_its_end(self):
        long_name = "registry/" + "/".join(["d" * 100] * 4) + "/CLAUDE.md"          # ~420 characters, components under 255
        self.push_files({long_name: "x\n"})
        self.approve()
        line = next(l for l in self.shown().splitlines() if l.strip().startswith("CONTROL PLANE"))
        self.assertIn("registry/", line)
        self.assertIn("CLAUDE.md", line)
        self.assertLess(len(line), 400)

    def test_the_typed_code_still_binds_the_commit_and_names_only_are_shown_never_contents(self):
        self.push_files({"registry/a.json": "PRIVATE-CONTENT-LINE\n"})
        self.approve()
        self.assertNotIn("PRIVATE-CONTENT-LINE", self.shown() + self.w.out.getvalue() + self.w.err.getvalue())

    def test_the_predicate_is_the_one_the_push_hook_uses(self):
        from bwlib import approvals, prepush
        for path in ("registry/people.yaml", "machinery/lib/x.py", "AGENTS.md", "rm_0001/CLAUDE.md", "a/.claude/settings.json",
                     "b/.codex/x", "pieces/outreach/AGENTS.md", ".githooks/pre-push", "brain/policy/room.yaml",
                     # code and text the person runs or every session reads, unsandboxed (cold review B1: now CONTROL_PLANE)
                     "docs/x.md", "tests/unit/test_x.py", "spikes/owner/x.py", "design/DESIGN.md", "CONTEXT.md"):
            self.assertTrue(approvals.is_control_plane_path(path), path)
        for path in ("rm_0001/notes.md", "records/tasks/tk_00000001.json", "claudette.md", "my-claude.md",
                     "rm_0001/.bw-container.json", "deliverables/CLAUDE.md.txt", "pieces/outreach/drafts/dr_00000001.md"):
            self.assertFalse(approvals.is_control_plane_path(path), path)


class ApproveReviewInARoomTests(ReviewBase):
    """In a room the merge commit also carries the `sign` approval record, bound to the reviewed commit."""

    def setUp(self):
        super().setUp()
        (self.jake / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": "rm_0001"}))
        G(self.jake, "add", "-A", env=self.w.env)
        G(self.jake, "commit", "-q", "-m", "container", env=self.w.env)
        G(self.jake, "push", "-q", "origin", "main", env=self.w.env)
        G(self.jacob, "pull", "-q", "origin", "main", env=self.w.env)

    def test_a_sign_record_is_part_of_the_merge_commit(self):
        self.push_branch()
        rc = self.approve()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        files = G(self.jacob, "show", "--name-only", "--format=", "HEAD", env=self.w.env).stdout.split()
        recs = [f for f in files if f.startswith("records/approvals/ap_")]
        self.assertEqual(len(recs), 1)
        rec = json.loads((self.jacob / recs[0]).read_text())
        self.assertEqual((rec["kind"], rec["subject"]), ("sign", "review/jake/x1"))
        self.assertEqual(rec["provenance"]["verb"], "eng approve")
        self.assertEqual(rec["provenance"]["person"], "jacob")
        sha = G(self.jacob, "rev-parse", "HEAD^2", env=self.w.env).stdout.strip()
        self.assertIn(sha[:12], rec["text"])


if __name__ == "__main__":
    unittest.main()
