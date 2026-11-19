"""Spec 04b: the git pre-push hook (T4 part, leak failures block even wip, integrity failures block only main, W12: the
no GitHub call for file remotes). Real git, a local bare origin, the hook installed through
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
from bwlib import approve, pieces as pieces_mod, prepush, wrapper

G = support.git


class PushWorld(support.TempCase):
    def setUp(self):
        super().setUp()
        self.env = support.clean_env(self.tmp)
        self.tool = self.tmp / "work space" / "tool tree"
        support.copy_tool_tree(self.tool)
        (self.tool / "registry").mkdir(parents=True, exist_ok=True)
        (self.tool / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        reg = pieces_mod.default_pieces()                      # the registered pieces (pieces/clients ...) the walk skips
        for p in reg:
            p["pending"] = p["id"] == "pc_clients"             # the sealed repo is not cloned here: pending, so no fail-closed scan
        (self.tool / "registry" / "pieces.yaml").write_text(json.dumps(reg, indent=2) + "\n")
        wrapper.write(self.tool / "machinery" / "bin" / "eng", sys.executable, str(self.tool))
        self.origin = self.tmp / "origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        self.repo = self.clone("jacob clone", "jacob", fx.ME)
        recfix.container(self.repo / "rm_0001", "room")
        recfix.put(self.repo / "rm_0001", "requirement", 1)
        self.commit("seed")
        self.cfg = Path(self.env["BW_CONFIG_DIR"])
        self.cfg.mkdir(parents=True, exist_ok=True)
        # client-only security (D-B): the leak scan runs in the clients repo only, so this clone stands for it; the scope tests
        # (tests/integration/test_scan_scope.py) point `sealed_repo_path` elsewhere
        self.tools_json(sealed_repo_path=str(self.repo))
        self.marker = self.tmp / "marker file"
        # every push that is meant to happen comes through bw-push, which sets this marker (the main-push tests need it)
        self.base_env = dict(self.env, BW_HOOK_MARKER=str(self.marker), BW_PUSH_VIA="bw-push")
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


class MainNeedsTheBwPushMarkerTests(PushWorld):
    """Round 3 of the cold review, M1: a plain `git push origin HEAD:main` from a session authenticates as the owner through the
    repo-local credential helper. The hook refuses `main` unless `bw-push` (which never pushes it) set its marker."""

    def unmarked(self):
        self.push_env = {k: v for k, v in self.base_env.items() if k != "BW_PUSH_VIA"}

    def test_a_main_push_without_the_marker_is_refused_and_nothing_reaches_the_remote(self):
        self.unmarked()
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("never by a push from this machine", r.stderr)
        self.assertIn("bw-push", r.stderr)
        self.assertIsNone(self.remote("main"))

    def test_wip_and_review_pushes_without_the_marker_still_work(self):
        self.unmarked()
        for branch in ("wip/jacob/rm_0001", "review/jacob/rm_0001-aaaaaa", "feature-x"):
            r = self.push(to=branch)
            self.assertEqual(r.returncode, 0, (branch, r.stderr))
            self.assertIsNotNone(self.remote(branch))

    def test_deleting_main_without_the_marker_is_refused_too(self):
        self.push()                                        # with the marker: main exists
        self.unmarked()
        r = support.run([support.GIT, "push", "-q", "origin", ":refs/heads/main"], cwd=self.repo, env=self.push_env)
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNotNone(self.remote("main"))

    def test_the_marker_alone_is_not_a_pass_the_integrity_checks_still_run(self):
        """With the marker set, main goes on to the same integrity checks as before (the other tests of this module)."""
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stderr)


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

    def test_an_empty_dot_git_folder_inside_a_room_does_not_hide_its_bad_records(self):
        """Minor 1 of the cold review: the walk skipped ANY folder holding a `.git` entry, and a room session can
        `mkdir <room>/.git` (git ignores an empty one and still commits the room's files). Only registered pieces are skipped."""
        d = self.repo / "rm_0001" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        self.commit("bad record")
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("integrity", r.stderr.lower())
        (self.repo / "rm_0001" / ".git").mkdir()
        self.assertEqual(G(self.repo, "status", "--porcelain", env=self.env).stdout, "")     # git sees nothing new
        r = self.push()
        self.assertNotEqual(r.returncode, 0, "an empty .git folder hid a bad record")
        self.assertIn("integrity", r.stderr.lower())
        self.assertIsNone(self.remote("main"))

    def test_a_dot_git_file_or_a_folder_at_a_non_piece_path_is_not_a_skip_either(self):
        d = self.repo / "rm_0001" / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        self.commit("bad record")
        (self.repo / "rm_0001" / ".git").write_text("gitdir: /nowhere\n")                 # a `.git` FILE (a worktree link)
        r = self.push()
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(self.remote("main"))

    def test_the_registered_piece_paths_are_exactly_what_is_skipped(self):
        reg = json.loads((self.tool / "registry" / "pieces.yaml").read_text())
        paths = {p["path"] for p in reg}
        self.assertTrue({"pieces/clients", "pieces/business", "pieces/outreach"} <= paths)
        nested = self.repo / "pieces" / "business"
        G(self.tmp, "init", "-q", "-b", "main", str(nested), env=self.env)
        recfix.container(nested, "crm")
        t = nested / "records" / "tasks"
        t.mkdir(parents=True)
        (t / "tk_00000001.json").write_text("{broken")
        (self.repo / ".gitignore").write_text("pieces/*\n")
        self.commit("ignore the pieces")
        self.assertEqual(self.push().returncode, 0)                                      # a registered piece: its own hooks judge it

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


class ControlPlaneNeedsNoApprovalTests(PushWorld):
    """Item 5 of the client-only handoff (D-C): the only approval either operator gives is `eng approve` (phase gates, --pack,
    --consent, --sent). A control-plane change reaches main without an `Approved-by`, a reviewed merge or a collaborator count."""

    PLANE = {"registry/note.txt": "a control-plane file\n", "machinery/lib/x.py": "print(1)\n", "AGENTS.md": "# rules\n"}

    def setUp(self):
        super().setUp()
        self.assertEqual(self.push().returncode, 0)

    def test_a_direct_control_plane_commit_reaches_main_with_no_trailer_whatever_the_old_setting_says(self):
        for setting in ({}, {"expected_collaborators": 2}, {"expected_collaborators": {"business-workspace": 2, "*": 2}}):
            self.tools_json(**setting)
            self.commit("change the plane %s" % len(setting), files=self.PLANE)
            r = self.push()
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.remote("main"), G(self.repo, "rev-parse", "HEAD", env=self.env).stdout.strip())
            self.PLANE = {k: v + "x" for k, v in self.PLANE.items()}

    def test_a_trailer_naming_anyone_is_never_read(self):
        self.tools_json(expected_collaborators=2)
        self.commit("change the plane\n\nApproved-by: nobody", files=self.PLANE)
        self.assertEqual(self.push().returncode, 0)

    def test_the_approval_rule_and_the_collaborator_count_are_gone_from_the_module(self):
        for name in ("approval_problems", "expected_collaborators", "collaborator_note", "_gh_collaborators", "_control_paths",
                     "_commit_meta"):
            self.assertFalse(hasattr(prepush, name), name)
        self.assertNotIn("collaborators", prepush.Deps.__dataclass_fields__)

    def test_a_real_eng_approve_review_merge_still_works_and_pushes(self):
        """`eng approve <branch>` itself is kept; it is simply not required."""
        G(self.repo, "checkout", "-q", "-b", "review/jake/x", "main", env=self.env)
        env = dict(self.env, GIT_AUTHOR_NAME="jake", GIT_AUTHOR_EMAIL=fx.OTHER, GIT_COMMITTER_NAME="jake", GIT_COMMITTER_EMAIL=fx.OTHER)
        (self.repo / "machinery" / "lib").mkdir(parents=True, exist_ok=True)
        (self.repo / "machinery" / "lib" / "x.py").write_text("print(1)\n")
        G(self.repo, "add", "-A", env=self.env)
        r = support.run([support.GIT, "commit", "-q", "-m", "jake: change"], cwd=self.repo, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        G(self.repo, "checkout", "-q", "main", env=self.env)
        a = fx.World(self.tmp / "aux")
        deps = a.deps(answers=[fx.digest_prefix()])
        deps.root, deps.env = self.tool, self.env
        self.assertEqual(approve.run(["--to", str(self.repo), "review/jake/x"], deps), 0, a.err.getvalue())
        r = self.push()
        self.assertEqual(r.returncode, 0, r.stderr)


class PushCrashTests(PushWorld):
    """A hook that cannot run blocks; a push to a file remote makes no GitHub call at all."""

    def deps(self, **kw):
        import io
        base = dict(root=self.tool, repo=self.repo, env=self.env, cfg={}, out=io.StringIO(),
                    err=io.StringIO())
        base.update(kw)
        return prepush.Deps(**base)

    def test_the_real_hook_on_a_file_remote_never_runs_gh(self):
        log = self.tmp / "gh calls"
        fake = self.tmp / "fake gh"
        fake.write_text("#!/bin/sh\necho called >> '%s'\nexit 1\n" % log)
        fake.chmod(0o755)
        self.tools_json(gh={"path": str(fake)})
        self.assertEqual(self.push().returncode, 0)
        self.assertFalse(log.exists())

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
