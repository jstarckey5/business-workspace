"""Spec 04a PR2 with real git: T13a (freshness line; cheap gates recomputed, nothing stored), T5 additions (two clones
concurrently: the index and the board come out identical), the digest, review branches, `.derived/` ignored."""
import datetime as dt
import json
import os
import stat
import time
import unittest
from pathlib import Path

from tests import support, recfix
from bwlib import clock, gates, index, records, status

D = dt.date


class Remote(support.TempCase):
    """A bare remote with two clones of one room-shaped repo (the room is the repo root)."""

    def setUp(self):
        super().setUp()
        self.bare = self.tmp / "remote dir" / "room.git"
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.bare), env=self.env)
        self.a = self.clone("clone a", "jacob@example.invalid")
        recfix.container(self.a, "room", "rm_7f3a")
        (self.a / ".gitignore").write_text(".derived/\n")
        self.commit(self.a, "init")
        support.git(self.a, "push", "-q", "origin", "HEAD:main", env=self.env)
        self.b = self.clone("clone b", "jake@example.invalid")

    def clone(self, name, email):
        d = self.tmp / name
        support.git(self.tmp, "clone", "-q", str(self.bare), str(d), env=self.env)
        support.git(d, "config", "--local", "user.name", name, env=self.env)
        support.git(d, "config", "--local", "user.email", email, env=self.env)
        return d

    def commit(self, repo, msg):
        support.git(repo, "add", "-A", env=self.env)
        support.git(repo, "commit", "-q", "-m", msg, env=self.env)

    def sync(self, repo):
        support.git(repo, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.env)
        support.git(repo, "push", "-q", "origin", "HEAD:main", env=self.env)

    def head(self, repo, n=7):
        return support.git(repo, "rev-parse", "--short=%d" % n, "HEAD", env=self.env).stdout.strip()

    def fresh(self, repo, **kw):
        return status.freshness_line(repo, env=self.env, **kw)


class FreshnessTests(Remote):
    def test_up_to_date_clone_says_so(self):
        self.assertEqual(self.fresh(self.b, fetch=None), "as of %s, 0 behind, 0 unpushed (not fetched)" % self.head(self.b))

    def test_unpushed_and_behind_are_counted_from_git(self):
        recfix.put(self.a, "task", 1)
        self.commit(self.a, "t1")
        recfix.put(self.a, "task", 2)
        self.commit(self.a, "t2")
        self.assertEqual(self.fresh(self.a, fetch=None),
                         "as of %s, 0 behind, 2 unpushed (not fetched)" % self.head(self.a))
        self.sync(self.a)
        self.assertEqual(self.fresh(self.a, fetch=lambda repo: True), "as of %s, 0 behind, 0 unpushed" % self.head(self.a))
        # b does not know yet: with the fetch off it is optimistic and says it did not look
        self.assertIn("0 behind", self.fresh(self.b, fetch=None))
        self.assertIn("not fetched", self.fresh(self.b, fetch=None))
        # with the real bounded fetch the board learns it is behind
        line = self.fresh(self.b, fetch=status.bounded_fetch)
        self.assertEqual(line, "as of %s, 2 behind, 0 unpushed" % self.head(self.b))

    def test_behind_and_ahead_at_once(self):
        recfix.put(self.a, "task", 1)
        self.commit(self.a, "a1")
        self.sync(self.a)
        recfix.put(self.b, "task", 2)
        self.commit(self.b, "b1")
        self.assertEqual(self.fresh(self.b, fetch=status.bounded_fetch),
                         "as of %s, 1 behind, 1 unpushed" % self.head(self.b))

    def test_a_failed_fetch_is_reported_and_falls_back_to_last_known(self):
        line = self.fresh(self.b, fetch=lambda repo: False)
        self.assertEqual(line, "as of %s, 0 behind, 0 unpushed (fetch failed: last known state)" % self.head(self.b))

    def test_no_upstream_and_no_commits_are_said_plainly(self):
        lone = support.init_repo(self.tmp / "lone", self.env)
        self.assertEqual(self.fresh(lone, fetch=None), "as of (no commits yet), no upstream")
        (lone / "f").write_text("x")
        self.commit(lone, "c")
        self.assertEqual(self.fresh(lone, fetch=None), "as of %s, no upstream to compare (unpushed unknown)" % self.head(lone))

    def test_not_a_repo_is_said_not_raised(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertIn("not a git repository", self.fresh(plain, fetch=None))

    def test_the_default_fetch_is_the_real_bounded_one_and_tests_turn_it_off_by_a_seam_not_a_flag(self):
        import inspect
        sig = inspect.signature(status.freshness_line)
        self.assertIs(sig.parameters["fetch"].default, status.bounded_fetch)

    def test_a_hanging_fetch_is_cut_off_at_the_timeout(self):
        slow = self.tmp / "fake bin" / "git"
        slow.parent.mkdir()
        slow.write_text("#!/bin/bash\nexec sleep 30\n")
        slow.chmod(0o755)
        t0 = time.time()
        ok = status.bounded_fetch(self.b, git=str(slow), timeout=1, env=self.env)
        self.assertFalse(ok)
        self.assertLess(time.time() - t0, 10)

    def test_a_fetch_for_a_repo_without_a_remote_is_not_attempted(self):
        lone = support.init_repo(self.tmp / "lone", self.env)
        self.assertIsNone(status.bounded_fetch(lone, env=self.env))

    def test_the_fetch_changes_remote_tracking_refs_only(self):
        recfix.put(self.a, "task", 1)
        self.commit(self.a, "a1")
        self.sync(self.a)
        before_head = self.head(self.b)
        status.bounded_fetch(self.b, env=self.env)
        self.assertEqual(self.head(self.b), before_head)
        self.assertEqual(support.git(self.b, "status", "--porcelain", env=self.env).stdout, "")


class CheapGatesRecomputedTests(Remote):
    """T13a: change a record, the status changes; nothing is stored."""

    def board(self):
        return status.render(status.collect(self.a, today=D(2026, 11, 17), people={"jacob", "jake"},
                                            gate_set=gates.example_gates()),
                             freshness=self.fresh(self.a, fetch=None))

    def test_changing_a_record_changes_the_status_and_stores_nothing(self):
        recfix.put(self.a, "requirement", 1)
        recfix.put(self.a, "task", 1, requirements_digest=records.requirements_digest(self.a))
        self.commit(self.a, "plan")
        porcelain = lambda: support.git(self.a, "status", "--porcelain", env=self.env).stdout
        before_tree = support.tree_hash(self.a)
        first = self.board()
        self.assertIn("X1 PASS", first)
        self.assertEqual(porcelain(), "")
        self.assertEqual(support.tree_hash(self.a), before_tree)            # nothing stored by looking
        recfix.put(self.a, "requirement", 2, statement="an extra need")
        second = self.board()
        self.assertIn("X1 FAIL", second)                                     # recomputed, not remembered
        self.assertNotEqual(first, second)
        recfix.put(self.a, "task", 1, requirements_digest=records.requirements_digest(self.a))
        self.assertIn("X1 PASS", self.board())
        # a status render left no gate state in the git index or in any file
        support.git(self.a, "add", "-A", env=self.env)
        self.assertNotIn("X1", support.git(self.a, "diff", "--cached", env=self.env).stdout)

    def test_derived_files_are_gitignored_so_open_and_close_never_dirty_the_tree(self):
        recfix.put(self.a, "task", 1)
        self.commit(self.a, "t")
        index.write(self.a)
        status.write(self.a, self.board())
        self.assertEqual(support.git(self.a, "status", "--porcelain", env=self.env).stdout, "")
        self.assertTrue((self.a / ".derived" / "index.json").is_file())
        self.assertTrue((self.a / ".derived" / "STATUS.md").is_file())

    def test_the_main_repo_gitignore_ignores_derived(self):
        lines = (support.ROOT / ".gitignore").read_text().splitlines()
        self.assertIn(".derived/", [l.strip() for l in lines])


class SelfIgnoringDerivedTests(support.TempCase):
    def test_a_repo_with_no_gitignore_still_never_sees_derived_files(self):
        repo = support.init_repo(self.tmp / "sub repo", self.env)
        room = recfix.container(repo / "rm_7f3a", "room", "rm_7f3a")
        recfix.put(room, "task")
        support.git(repo, "add", "-A", env=self.env)
        support.git(repo, "commit", "-q", "-m", "room", env=self.env)
        index.write(room)
        status.write(room, status.render(status.collect(room, today=D(2026, 11, 17))))
        self.assertEqual(support.git(repo, "status", "--porcelain", env=self.env).stdout, "")
        support.git(repo, "add", "-A", env=self.env)
        self.assertEqual(support.git(repo, "diff", "--cached", "--name-only", env=self.env).stdout, "")


class DigestTests(Remote):
    def test_digest_lists_changed_records_by_id_since_the_last_seen_commit(self):
        seen = self.head(self.a, 40)
        recfix.put(self.a, "task", 1)
        recfix.put(self.a, "requirement", 1)
        (self.a / "inputs").mkdir()
        (self.a / "inputs" / "SENSITIVE name.md").write_text("ZXCANARY")
        self.commit(self.a, "work")
        recfix.put(self.a, "task", 1, status="done")
        (self.a / recfix.path_of("requirement", 1)).unlink()
        self.commit(self.a, "more")
        lines = status.digest_lines(self.a, seen, env=self.env)
        text = "\n".join(lines)
        self.assertIn("+ task tk_00000001", text)
        self.assertNotIn("ZXCANARY", text)
        self.assertNotIn("SENSITIVE", text)
        self.assertIn("inputs/", text)                       # other paths are summarised by directory only
        self.assertEqual(lines, status.digest_lines(self.a, seen, env=self.env))   # deterministic

    def test_modified_and_removed_records_are_marked(self):
        recfix.put(self.a, "task", 1)
        recfix.put(self.a, "task", 2)
        self.commit(self.a, "two tasks")
        seen = self.head(self.a, 40)
        recfix.put(self.a, "task", 1, status="done")
        (self.a / recfix.path_of("task", 2)).unlink()
        self.commit(self.a, "edit")
        text = "\n".join(status.digest_lines(self.a, seen, env=self.env))
        self.assertIn("~ task tk_00000001", text)
        self.assertIn("- task tk_00000002", text)

    def test_first_look_and_an_unknown_last_seen_commit_are_said_plainly(self):
        self.assertIn("first look", " ".join(status.digest_lines(self.a, None, env=self.env)).lower())
        self.assertIn("not in this clone", " ".join(status.digest_lines(self.a, "f" * 40, env=self.env)))
        self.assertIn("not in this clone", " ".join(status.digest_lines(self.a, "--output=/x", env=self.env)))

    def test_nothing_new_since_head(self):
        self.assertEqual(status.digest_lines(self.a, self.head(self.a, 40), env=self.env), ["nothing changed since then"])

    def test_the_list_is_capped(self):
        seen = self.head(self.a, 40)
        for n in range(1, 60):
            recfix.put(self.a, "task", n)
        self.commit(self.a, "many")
        lines = status.digest_lines(self.a, seen, env=self.env)
        self.assertLessEqual(len(lines), 25)
        self.assertIn("more", lines[-1])

    def test_seen_store_round_trip_is_private_and_confined(self):
        state = self.tmp / "bw state"
        self.assertIsNone(status.seen_get(state, self.a))
        status.seen_set(state, self.a, self.head(self.a, 40))
        self.assertEqual(status.seen_get(state, self.a), self.head(self.a, 40))
        f = next((state / "seen").iterdir())
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((state / "seen").stat().st_mode), 0o700)
        with self.assertRaises(ValueError):
            status.seen_set(state, self.a, "not a sha; rm -rf")


class ReviewBranchTests(Remote):
    def test_review_branches_are_found_from_remote_refs(self):
        for name in ("review/jake/abc", "review/jacob/xyz", "wip/jake/not-review", "review/jake/def"):
            support.git(self.a, "push", "-q", "origin", "HEAD:refs/heads/" + name, env=self.env)
        support.git(self.b, "fetch", "-q", "origin", env=self.env)
        got = status.review_branches(self.b, env=self.env)
        self.assertEqual(got, ["review/jacob/xyz", "review/jake/abc", "review/jake/def"])


class TwoClonesBoardTests(Remote):
    """T5 addition + 'Done when': two clones work concurrently with no conflicts and the board is correct."""

    def test_concurrent_clones_converge_to_the_same_index_and_board(self):
        support.git(self.b, "pull", "-q", "origin", "main", env=self.env)
        for i in range(1, 6):
            recfix.put(self.a, "task", i, assignee="jacob", due="2026-11-10", due_confirmed_by="jacob")
        for i in range(11, 14):
            recfix.put(self.b, "task", i, assignee="jake", due="2026-11-30", due_confirmed_by="jake")
        recfix.put(self.b, "finding", 21)
        self.commit(self.a, "a work")
        self.commit(self.b, "b work")
        self.sync(self.a)
        self.sync(self.b)
        support.git(self.a, "pull", "-q", "--no-rebase", "origin", "main", env=self.env)
        self.assertEqual(support.git(self.a, "status", "--porcelain", env=self.env).stdout, "")
        for repo in (self.a, self.b):
            index.write(repo)
        self.assertEqual((self.a / ".derived" / "index.json").read_bytes(), (self.b / ".derived" / "index.json").read_bytes())
        facts = [status.collect(r, today=D(2026, 11, 17), people={"jacob", "jake"}) for r in (self.a, self.b)]
        self.assertEqual(status.counts(facts[0]), status.counts(facts[1]))
        c = status.counts(facts[0])
        self.assertEqual((c["open"], c["overdue"], c["findings_open"], c["validation_errors"]), (8, 5, 1, 0))
        self.assertEqual(c["overdue_by_person"], {"jacob": 5})
        text = [status.render(f, person="jacob") for f in facts]
        self.assertEqual(text[0], text[1])


if __name__ == "__main__":
    unittest.main()
