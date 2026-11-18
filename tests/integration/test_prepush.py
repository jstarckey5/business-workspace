"""Spec 04b: the git pre-push hook (T4 part, leak failures block even wip, integrity failures block only main, W12: the
collaborator check skips GitHub-only calls for file remotes). Real git, a local bare origin, the hook installed through
`core.hooksPath` exactly as setup.sh does it; the tool tree is a COPY so the wrapper runs this tree's code."""
import json
import os
import shutil
import stat
import sys
import unittest
from pathlib import Path

from tests import support, recfix, approvefix as fx
from tests.closefix import SECRET
from bwlib import prepush, wrapper

G = support.git


class PushWorld(support.TempCase):
    def setUp(self):
        super().setUp()
        self.env = support.clean_env(self.tmp)
        self.tool = self.tmp / "work space" / "tool tree"
        support.copy_tool_tree(self.tool)
        (self.tool / "registry").mkdir(parents=True, exist_ok=True)
        (self.tool / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        wrapper.write(self.tool / "machinery" / "bin" / "eng", sys.executable, str(self.tool))
        self.origin = self.tmp / "origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        self.repo = self.clone("jacob clone", "jacob", fx.ME)
        recfix.container(self.repo / "rm_0001", "room")
        recfix.put(self.repo / "rm_0001", "requirement", 1)
        self.commit("seed")
        self.cfg = Path(self.env["BW_CONFIG_DIR"])
        self.cfg.mkdir(parents=True, exist_ok=True)
        self.marker = self.tmp / "marker file"
        self.base_env = dict(self.env, BW_HOOK_MARKER=str(self.marker))
        self.push_env = self.base_env

    def clone(self, name, who, email):
        d = self.tmp / name
        G(self.tmp, "init", "-q", "-b", "main", str(d), env=self.env)
        G(d, "remote", "add", "origin", str(self.origin), env=self.env)
        for k, v in (("user.name", who), ("user.email", email), ("core.hooksPath", str(self.tool / ".githooks"))):
            G(d, "config", "--local", k, v, env=self.env)
        return d

    def commit(self, msg, repo=None, files=None):
        repo = repo or self.repo
        for rel, text in (files or {}).items():
            p = repo / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        G(repo, "add", "-A", env=self.env)
        r = support.run([support.GIT, "commit", "-q", "-m", msg], cwd=repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def push(self, ref="HEAD", to="main", repo=None):
        return support.run([support.GIT, "push", "-q", "origin", "%s:refs/heads/%s" % (ref, to)], cwd=repo or self.repo,
                           env=self.push_env)

    def remote(self, branch):
        r = G(self.origin, "rev-parse", "--verify", "-q", "refs/heads/%s" % branch, env=self.env, check=False)
        return r.stdout.strip() or None

    def tools_json(self, **kw):
        (self.cfg / "tools.json").write_text(json.dumps(kw))


class PushPolicyTests(PushWorld):
    def test_a_clean_main_push_goes_through_and_the_marker_proves_the_hook_ran(self):
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.remote("main"), G(self.repo, "rev-parse", "HEAD", env=self.env).stdout.strip())
        self.assertIn("pre-push fired", self.marker.read_text())

    def test_a_leak_blocks_main_wip_and_review_alike_and_prints_the_path_never_the_value(self):
        # the hook that guards pushes is the same scanner as the commit hook; commit past it to test the push layer
        (self.repo / "inputs").mkdir()
        (self.repo / "inputs" / "notes.md").write_text("key = %s\n" % SECRET)
        G(self.repo, "add", "-A", env=self.env)
        r = support.run([support.GIT, "commit", "-q", "-m", "leaky", "--no-verify"], cwd=self.repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        for branch in ("main", "wip/jacob/rm_0001", "review/jacob/rm_0001-aaaaaa"):
            r = self.push(to=branch)
            self.assertNotEqual(r.returncode, 0, branch)
            self.assertIn("inputs/notes.md", r.stderr, branch)
            self.assertIn("leak", r.stderr.lower(), branch)
            self.assertNotIn(SECRET, r.stdout + r.stderr, branch)
            self.assertIsNone(self.remote(branch), branch)

    def test_a_secret_added_and_removed_again_in_the_same_push_is_still_caught_in_history(self):
        (self.repo / "inputs").mkdir()
        (self.repo / "inputs" / "n.md").write_text("key = %s\n" % SECRET)
        G(self.repo, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "leaky", "--no-verify"], cwd=self.repo, env=self.env)
        (self.repo / "inputs" / "n.md").write_text("clean now\n")
        G(self.repo, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "removed", "--no-verify"], cwd=self.repo, env=self.env)
        r = self.push(to="wip/jacob/rm_0001")
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(self.remote("wip/jacob/rm_0001"))

    def test_an_integrity_failure_blocks_main_only_and_the_same_work_still_goes_to_wip(self):
        d = self.repo / "rm_0001" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        self.commit("bad record")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("integrity", r.stderr.lower())
        self.assertIn("wip/", r.stderr)                                      # points at where the work should go
        self.assertIsNone(self.remote("main"))
        r = self.push(to="wip/jacob/rm_0001")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIsNotNone(self.remote("wip/jacob/rm_0001"))

    def test_a_nested_repository_is_not_this_repositorys_records(self):
        """pieces/clients and friends are separate repositories inside the main tree: their records are validated by their
        own hooks, never by the main repository's push (and never read by it)."""
        nested = self.repo / "pieces" / "clients"
        G(self.tmp, "init", "-q", "-b", "main", str(nested), env=self.env)
        recfix.container(nested / "rm_0009", "room")
        d = nested / "rm_0009" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        (self.repo / ".gitignore").write_text("pieces/*\n")
        self.commit("ignore the pieces")
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_main_is_pushed_only_from_the_checked_out_commit_so_its_records_can_be_validated(self):
        self.commit("second", files={"rm_0001/notes.md": "x\n"})
        r = self.push(ref="HEAD~1")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("checked-out", r.stderr)

    def test_main_is_not_pushed_from_a_dirty_tree_because_the_records_checked_would_not_be_the_records_sent(self):
        """The integrity check reads the working tree. A committed bad record 'fixed' by an uncommitted edit would pass it
        while the commit that is pushed is still broken."""
        d = self.repo / "rm_0001" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        self.commit("bad record")
        (d / "tk_00000001.json").write_text(json.dumps(recfix.make("task", 1)))      # fixed, but not committed
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("uncommitted", r.stderr)
        self.assertIn("Next:", r.stderr)
        self.assertIsNone(self.remote("main"))
        self.assertEqual(self.push(to="wip/jacob/rm_0001").returncode, 0)             # wip is not asked for integrity
        G(self.repo, "add", "-A", env=self.env)
        self.commit("fix it")
        self.assertEqual(self.push().returncode, 0)

    def test_an_untracked_file_in_the_tree_also_blocks_main_and_a_gitignored_one_does_not(self):
        (self.repo / ".gitignore").write_text("scratch.log\n.derived/\n")
        self.commit("ignore")
        (self.repo / "scratch.log").write_text("ignored\n")
        (self.repo / ".derived").mkdir()
        (self.repo / ".derived" / "STATUS.md").write_text("derived\n")
        self.assertEqual(self.push().returncode, 0)                                  # ignored files do not count
        self.commit("second", files={"rm_0001/more.md": "more\n"})
        (self.repo / "stray.md").write_text("untracked\n")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("uncommitted", r.stderr)
        self.assertEqual(self.push(to="wip/jacob/x").returncode, 0)                  # wip is not asked for integrity

    def test_deleting_main_on_the_remote_is_refused_but_deleting_a_wip_branch_is_not(self):
        self.assertEqual(self.push().returncode, 0)
        self.assertEqual(self.push(to="wip/jacob/rm_0001").returncode, 0)
        r = support.run([support.GIT, "push", "-q", "origin", ":refs/heads/main"], cwd=self.repo, env=self.push_env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNotNone(self.remote("main"))
        r = support.run([support.GIT, "push", "-q", "origin", ":refs/heads/wip/jacob/rm_0001"], cwd=self.repo, env=self.push_env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_missing_wrapper_blocks_the_push_instead_of_waving_it_through(self):
        (self.tool / "machinery" / "bin" / "eng").unlink()
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", r.stderr)
        self.assertIsNone(self.remote("main"))

    def test_an_unreadable_people_registry_blocks_main_with_a_next_line_and_not_wip(self):
        (self.tool / "registry" / "people.yaml").write_text("{not json")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", r.stderr)
        self.assertEqual(self.push(to="wip/jacob/rm_0001").returncode, 0)    # integrity is for main only

    def test_a_new_branch_is_scanned_against_everything_the_remote_does_not_have(self):
        self.assertEqual(self.push().returncode, 0)
        (self.repo / "inputs").mkdir()
        (self.repo / "inputs" / "n.md").write_text("key = %s\n" % SECRET)
        G(self.repo, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "leaky", "--no-verify"], cwd=self.repo, env=self.env)
        self.assertNotEqual(self.push(to="wip/jacob/other").returncode, 0)


class MergeInheritedContentTests(PushWorld):
    """A merge of main into a branch carries content that is ALREADY on the remote: it must not be scanned again as if the
    branch added it (a once-published false positive would block every later branch), but a blob that appears in no parent
    (an evil merge) is the merge's own and is still scanned."""

    def publish_leaky_file_to_main_from_a_second_clone(self):
        self.assertEqual(self.push().returncode, 0)
        other = self.clone("jake clone", "jake", fx.OTHER)
        G(other, "pull", "-q", "origin", "main", env=self.env)
        (other / "notes").mkdir()
        (other / "notes" / "n.md").write_text("key = %s\n" % SECRET)
        G(other, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "already public", "--no-verify"], cwd=other, env=self.env)
        r = support.run([support.GIT, "push", "-q", "--no-verify", "origin", "HEAD:refs/heads/main"], cwd=other, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_merge_that_only_brings_in_what_the_remote_already_has_is_not_scanned_again(self):
        self.publish_leaky_file_to_main_from_a_second_clone()
        G(self.repo, "checkout", "-q", "-b", "feat", env=self.env)
        self.commit("branch work", files={"rm_0001/records/note.txt": "plain\n"})
        G(self.repo, "fetch", "-q", "origin", env=self.env)
        # --no-verify: the pre-merge-commit hook still scans what a merge stages; this test is about what the PUSH rescans
        r = support.run([support.GIT, "merge", "-q", "--no-edit", "--no-verify", "origin/main"], cwd=self.repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.push(to="feat").returncode, 0)

    def test_updating_an_existing_remote_branch_does_not_rescan_commits_main_already_has(self):
        """The range of an UPDATE is `old..new`: after a merge of main it also holds every commit of main since `old`, which are
        already on the remote under another ref and are not sent again."""
        G(self.repo, "checkout", "-q", "-b", "feat", env=self.env)
        self.commit("branch work", files={"rm_0001/records/note.txt": "plain\n"})
        self.assertEqual(self.push(to="feat").returncode, 0)
        self.publish_leaky_file_to_main_from_a_second_clone()
        G(self.repo, "fetch", "-q", "origin", env=self.env)
        r = support.run([support.GIT, "merge", "-q", "--no-edit", "--no-verify", "origin/main"], cwd=self.repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.push(to="feat").returncode, 0)

    def test_an_evil_merge_that_adds_its_own_secret_is_still_blocked(self):
        self.publish_leaky_file_to_main_from_a_second_clone()
        G(self.repo, "checkout", "-q", "-b", "feat", env=self.env)
        self.commit("branch work", files={"rm_0001/records/note.txt": "plain\n"})
        G(self.repo, "fetch", "-q", "origin", env=self.env)
        support.run([support.GIT, "merge", "-q", "--no-commit", "--no-ff", "origin/main"], cwd=self.repo, env=self.env)
        (self.repo / "evil.md").write_text("key = %s\n" % SECRET.replace("aB3", "xY7"))
        G(self.repo, "add", "-A", env=self.env)
        support.run([support.GIT, "commit", "-q", "-m", "evil merge", "--no-verify"], cwd=self.repo, env=self.env)
        self.assertNotEqual(self.push(to="feat").returncode, 0)


class ApprovedByTests(PushWorld):
    """Once two collaborators are expected, a control-plane change on main needs a non-author Approved-by (DESIGN 2.5)."""

    def commit_plane(self, trailer=None, author_env=None):
        (self.repo / "registry").mkdir(exist_ok=True)
        (self.repo / "registry" / "note.txt").write_text("a control-plane file\n")
        G(self.repo, "add", "-A", env=self.env)
        msg = "change the registry" + ("\n\nApproved-by: %s\n" % trailer if trailer else "")
        r = support.run([support.GIT, "commit", "-q", "-m", msg], cwd=self.repo, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_not_enforced_while_one_collaborator_is_expected(self):
        self.tools_json(expected_collaborators=1)
        self.commit_plane()
        self.assertEqual(self.push().returncode, 0)

    def test_enforced_at_two_without_a_trailer_with_a_self_approval_and_with_an_unregistered_approver(self):
        self.assertEqual(self.push().returncode, 0)
        self.tools_json(expected_collaborators=2)
        self.commit_plane()
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Approved-by", r.stderr)
        G(self.repo, "reset", "-q", "--hard", "HEAD~1", env=self.env)
        for who in ("jacob", "nobody"):
            self.commit_plane(trailer=who)
            self.assertNotEqual(self.push().returncode, 0, who)
            G(self.repo, "reset", "-q", "--hard", "HEAD~1", env=self.env)

    def test_a_registered_other_person_as_approver_passes_and_wip_is_never_asked(self):
        self.assertEqual(self.push().returncode, 0)
        self.tools_json(expected_collaborators=2)
        self.commit_plane()
        self.assertEqual(self.push(to="wip/jacob/rm_0001").returncode, 0)
        G(self.repo, "reset", "-q", "--hard", "HEAD~1", env=self.env)
        self.commit_plane(trailer="jake")
        self.assertEqual(self.push().returncode, 0)

    def test_the_setting_is_per_repo_with_a_default(self):
        self.assertEqual(prepush.expected_collaborators({"expected_collaborators": 2}, "any"), 2)
        cfg = {"expected_collaborators": {"business-workspace": 2, "*": 1}}
        self.assertEqual(prepush.expected_collaborators(cfg, "business-workspace"), 2)
        self.assertEqual(prepush.expected_collaborators(cfg, "bw-clients"), 1)
        for junk in (None, {}, {"expected_collaborators": "two"}, {"expected_collaborators": 0},
                     {"expected_collaborators": True}, {"expected_collaborators": {"x": "y"}}):
            self.assertEqual(prepush.expected_collaborators(junk, "x"), 1, junk)


class CollaboratorCheckTests(PushWorld):
    """W12 part: report-only, and no GitHub-only call for a file remote."""

    def deps(self, **kw):
        import io
        base = dict(root=self.tool, repo=self.repo, env=self.env, cfg={"expected_collaborators": 2}, out=io.StringIO(),
                    err=io.StringIO())
        base.update(kw)
        return prepush.Deps(**base)

    def test_a_file_remote_makes_no_github_call_at_all(self):
        calls = []
        d = self.deps(collaborators=lambda o, r: calls.append((o, r)) or ["a"])
        for url in (str(self.origin), "file://%s" % self.origin, "/some/path.git", "", None):
            self.assertIsNone(prepush.collaborator_note(d, url), url)
        self.assertEqual(calls, [])

    def test_the_real_hook_on_a_file_remote_never_runs_gh(self):
        log = self.tmp / "gh calls"
        fake = self.tmp / "fake gh"
        fake.write_text("#!/bin/sh\necho called >> '%s'\nexit 1\n" % log)
        fake.chmod(0o755)
        self.tools_json(gh={"path": str(fake)}, expected_collaborators=2)
        self.assertEqual(self.push().returncode, 0)
        self.assertFalse(log.exists())

    def test_on_a_github_remote_a_mismatch_is_a_note_never_a_block_and_a_failure_is_a_note_too(self):
        url = "https://github.com/jstarckey5/bw-clients.git"
        d = self.deps(collaborators=lambda o, r: ["jstarckey5", "someone"], cfg={"expected_collaborators": {"bw-clients": 1}})
        note = prepush.collaborator_note(d, url)
        self.assertIn("2 collaborator", note)
        self.assertIn("report only", note)
        d = self.deps(collaborators=lambda o, r: ["jstarckey5"], cfg={"expected_collaborators": {"bw-clients": 1}})
        self.assertIsNone(prepush.collaborator_note(d, url))
        d = self.deps(collaborators=lambda o, r: (_ for _ in ()).throw(RuntimeError("down")))
        self.assertIn("not checked", prepush.collaborator_note(d, url))
        d = self.deps(collaborators=lambda o, r: None)
        self.assertIn("not checked", prepush.collaborator_note(d, url))

    def test_a_crash_inside_the_hook_blocks_with_a_next_line(self):
        d = self.deps(git="/nonexistent/git")
        code = prepush.run("origin", str(self.origin), "refs/heads/main %s refs/heads/main %s\n" % ("a" * 40, "0" * 40), d)
        self.assertEqual(code, 1)
        self.assertIn("Next:", d.err.getvalue())

    def test_a_ref_list_that_is_not_in_the_expected_form_blocks(self):
        d = self.deps()
        self.assertEqual(prepush.run("origin", "u", "garbage line\n", d), 1)


if __name__ == "__main__":
    unittest.main()
