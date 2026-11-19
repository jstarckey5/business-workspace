"""Spec 04b: `eng close` (T14a part, T16 basics, W12 part): validate, factual handoff by script plus three human lines,
commit, push to main only if the integrity checks pass else to wip/<person>/<slug>; leak failures block even wip.
A LOCAL BARE REMOTE and an injected push seam: nothing here can reach GitHub."""
import json
import os
import unittest
from unittest import mock

from tests import support, recfix, approvefix as fx
from tests.closefix import CloseWorld, SECRET
from bwlib import approve, checks, clock, close, records, sessions, status

G = support.git


class CloseBase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CloseWorld(self.tmp)

    def clients_repo(self, who="jacob"):
        """Client-only security (D-B): the leak scan runs in the clients repo only, so these tests make this clone the clients repo
        (the tools file's `sealed_repo_path` in a throwaway config folder, for this process)."""
        cfg = self.tmp / "clients cfg"
        cfg.mkdir(exist_ok=True)
        (cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(self.w.clones[who])}))
        patch = mock.patch.dict(os.environ, {"BW_CONFIG_DIR": str(cfg)})
        patch.start()
        self.addCleanup(patch.stop)

    def handoff(self, who="jacob", n=-1):
        return json.loads(self.w.handoffs(who)[n].read_text())


class PlainCloseTests(CloseBase):
    def test_writes_the_handoff_commits_and_pushes_main_when_the_checks_pass(self):
        base = self.w.remote_head()
        rc = self.w.close()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = self.w.handoffs()
        h = json.loads(p.read_text())
        self.assertEqual(h["person"], "jacob")
        self.assertEqual(h["human_lines"], ["it was a good session", "next is the playback", "nobody edits the plan"])
        self.assertEqual(h["based_on_head"], base)
        self.assertEqual(h["based_on_handoffs"], [])
        self.assertIn("counts", h["facts"])
        self.assertEqual(self.w.remote_head(), self.w.head())          # pushed to main
        self.assertNotEqual(self.w.head(), base)
        self.assertEqual(self.w.pushed, ["main"])
        self.assertEqual(G(self.w.clones["jacob"], "status", "--porcelain", env=self.w.env).stdout, "")
        self.assertIn(p.stem, self.w.out.getvalue())

    def test_only_the_closed_folder_is_committed_what_the_person_staged_elsewhere_stays_staged(self):
        repo = self.w.clones["jacob"]
        (repo / "README.md").write_text("a staged edit that belongs to something else\n")
        (repo / "other.txt").write_text("staged, and carries a secret: %s\n" % SECRET)
        G(repo, "add", "README.md", "other.txt", env=self.w.env)
        rc = self.w.close()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        committed = G(repo, "show", "--name-only", "--format=", "HEAD", env=self.w.env).stdout.split()
        self.assertTrue(all(p.startswith("rm_0001/") for p in committed), committed)
        staged = G(repo, "diff", "--cached", "--name-only", env=self.w.env).stdout.split()
        self.assertEqual(sorted(staged), ["README.md", "other.txt"])
        self.assertNotIn(SECRET, self.w.err.getvalue() + self.w.out.getvalue())
        self.assertEqual(self.w.pushed, ["main"])

    def test_the_commit_names_the_person_and_the_opaque_scope_only(self):
        self.w.close()
        msg = G(self.w.clones["jacob"], "log", "-1", "--format=%B", env=self.w.env).stdout
        self.assertEqual(msg.strip(), "close: jacob rm_0001")

    def test_the_facts_are_typed_counts_never_record_prose(self):
        recfix.put(self.w.room(), "task", 1, outcome="ZXCANARY outcome text")
        self.w.close()
        text = self.w.handoffs()[0].read_text()
        self.assertNotIn("ZXCANARY", text)
        facts = self.handoff()["facts"]
        self.assertEqual(set(facts), {"head", "branch", "counts"})
        self.assertEqual(facts["counts"]["open"], 1)

    def test_derived_views_are_rebuilt_and_the_last_seen_commit_is_remembered(self):
        self.w.close()
        self.assertTrue((self.w.room() / ".derived" / "index.json").is_file())
        self.assertTrue((self.w.room() / ".derived" / "STATUS.md").is_file())
        self.assertEqual(status.seen_get(self.w.state, self.w.room()), self.w.head())
        self.assertNotIn(".derived", G(self.w.clones["jacob"], "ls-files", env=self.w.env).stdout)  # never committed

    def test_a_second_close_supersedes_the_first_handoff(self):
        self.w.close()
        first = self.w.handoffs()[0].stem
        self.assertEqual(self.w.close(), 0, self.w.err.getvalue())
        second = [p for p in self.w.handoffs() if p.stem != first]
        self.assertEqual(len(second), 1)
        self.assertEqual(json.loads(second[0].read_text())["based_on_handoffs"], [first])

    def test_two_operators_closing_apart_leave_two_tips_and_the_next_close_supersedes_both(self):
        self.assertEqual(self.w.close(who="jake"), 0)
        jake_h = self.w.handoffs("jake")[0].stem
        # Jacob has not pulled: his close finds no push conflict only if he merges first, so he works on his own copy
        # main moved under him: the push of main is refused (not a fast-forward), so the work goes to wip, nothing is lost
        self.assertEqual(self.w.close(who="jacob"), 0, self.w.err.getvalue())
        self.assertIn("wip/jacob/rm_0001", self.w.remote_branches())
        self.assertIn("main was not pushed", self.w.out.getvalue())
        G(self.w.clones["jacob"], "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.w.env)
        ids = sorted(p.stem for p in self.w.handoffs("jacob"))
        self.assertEqual(len(ids), 2)  # both handoffs are present: two tips
        from bwlib import handoff
        recs = records.load_all(self.w.room("jacob"), "room")[0]["handoff"]
        self.assertEqual(handoff.tips(recs), ids)
        before = {p.stem for p in self.w.handoffs("jacob")}
        self.assertEqual(self.w.close(who="jacob"), 0, self.w.err.getvalue())
        (new,) = [p for p in self.w.handoffs("jacob") if p.stem not in before]
        self.assertEqual(json.loads(new.read_text())["based_on_handoffs"], ids)
        self.assertIn(jake_h, ids)


class RefusalTests(CloseBase):
    def test_three_human_lines_are_required_and_nothing_is_written_without_them(self):
        before = support.tree_hash(self.w.clones["jacob"])
        for answers in (("", "b", "c"), ("a", "   ", "c"), ("a", "b", "x" * 301), ("a", "b", "tab\there")):
            self.assertEqual(self.w.close(answers=answers), 2, answers)
        self.assertEqual(support.tree_hash(self.w.clones["jacob"]), before)
        self.assertEqual(self.w.pushed, [])

    def test_without_a_terminal_it_refuses_and_points_at_checkpoint(self):
        from bwlib import terminal
        deps = self.w.deps()
        deps.open_tty = lambda: (_ for _ in ()).throw(terminal.TerminalError("no terminal. Next: x"))
        rc = close.run(["--to", str(self.w.room())], deps)
        self.assertEqual(rc, 2)
        self.assertIn("--checkpoint", self.w.err.getvalue())
        self.assertIn("--did", self.w.err.getvalue())               # an agent passes the three lines as flags
        self.assertEqual(self.w.handoffs(), [])

    def test_the_three_lines_as_flags_need_no_terminal(self):
        from bwlib import terminal
        deps = self.w.deps()
        deps.open_tty = lambda: (_ for _ in ()).throw(terminal.TerminalError("no terminal. Next: x"))
        rc = close.run(["--to", str(self.w.room()), "--did", "built the playback", "--next", "frame the options",
                        "--dont-touch", "the plan"], deps)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (h,) = self.w.handoffs()
        text = h.read_text()
        for line in ("built the playback", "frame the options", "the plan"):
            self.assertIn(line, text)

    def test_a_missing_flag_is_asked_on_a_terminal_when_there_is_one_and_a_bad_flag_is_a_usage_error(self):
        self.assertEqual(self.w.close(["--did", "x"], answers=("next one", "keep off")), 0, self.w.err.getvalue())
        self.assertEqual(self.w.close(["--did", "", "--next", "b", "--dont-touch", "c"]), 2)
        self.assertEqual(self.w.close(["--did", "a\tb", "--next", "b", "--dont-touch", "c"]), 2)
        self.assertEqual(self.w.close(["--checkpoint", "--did", "a"]), 2)

    def test_a_folder_that_is_not_a_container_and_an_unknown_person_are_refused(self):
        plain = self.tmp / "plain"
        plain.mkdir()
        self.assertEqual(close.run(["--to", str(plain)], self.w.deps()), 2)
        G(self.w.clones["jacob"], "config", "--local", "user.email", "stranger@example.invalid", env=self.w.env)
        self.assertEqual(self.w.close(), 1)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertNotIn("stranger@example.invalid", self.w.err.getvalue())

    def test_a_merge_in_progress_and_a_detached_head_are_refused(self):
        repo = self.w.clones["jacob"]
        G(repo, "checkout", "-q", "--detach", env=self.w.env)
        self.assertEqual(self.w.close(), 1)
        G(repo, "checkout", "-q", "main", env=self.w.env)
        (repo / ".git" / "MERGE_HEAD").write_text(self.w.head() + "\n")
        self.assertEqual(self.w.close(), 1)
        self.assertEqual(self.w.handoffs(), [])

    def test_unknown_options_and_incompatible_forms_are_usage_errors(self):
        for argv in (["--nope"], ["--checkpoint", "--for-review"], ["--checkpoint", "--away", "2099-01-01"],
                     ["--delegate", "logistics"], ["--trap"], ["--away"], ["stray"]):
            self.assertEqual(self.w.close(argv), 2, argv)
        self.assertEqual(self.w.pushed, [])


class WhereItGoesTests(CloseBase):
    def test_a_failing_integrity_check_still_pushes_to_wip_and_never_to_main(self):
        d = self.w.room() / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{this is not json")
        base = self.w.remote_head()
        rc = self.w.close()
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(self.w.remote_head(), base)                     # main untouched
        self.assertEqual(self.w.remote_head("wip/jacob/rm_0001"), self.w.head())
        self.assertEqual(self.w.pushed, ["wip/jacob/rm_0001"])
        self.assertIn("integrity", self.w.out.getvalue().lower())
        self.assertIn("wip/jacob/rm_0001", self.w.out.getvalue())

    def test_a_leak_failure_blocks_even_wip_and_commits_nothing(self):
        self.clients_repo()
        (self.w.room() / "inputs").mkdir()
        (self.w.room() / "inputs" / "notes.md").write_text("api key = %s\n" % SECRET)
        before_head = self.w.head()
        rc = self.w.close()
        self.assertEqual(rc, close.EXIT_LEAK)
        self.assertEqual(self.w.head(), before_head)
        self.assertEqual(self.w.pushed, [])
        self.assertEqual(self.w.remote_branches(), ["main"])
        err = self.w.err.getvalue()
        self.assertIn("inputs/notes.md", err)
        self.assertNotIn(SECRET, err + self.w.out.getvalue())          # the value is never printed
        self.assertEqual(G(self.w.clones["jacob"], "diff", "--cached", "--name-only", env=self.w.env).stdout, "")

    def test_a_leak_failure_blocks_a_checkpoint_too(self):
        self.clients_repo()
        (self.w.room() / "n.md").write_text("token = %s\n" % SECRET)
        self.assertEqual(self.w.close(["--checkpoint"]), close.EXIT_LEAK)
        self.assertEqual(self.w.pushed, [])

    def test_a_leak_outside_the_clients_repo_does_not_block_a_close(self):
        (self.w.room() / "n.md").write_text("token = %s\n" % SECRET)
        cfg = self.tmp / "other cfg"
        cfg.mkdir()
        (cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(self.tmp / "elsewhere")}))
        with mock.patch.dict(os.environ, {"BW_CONFIG_DIR": str(cfg)}):
            self.assertEqual(self.w.close(["--checkpoint"]), 0, self.w.err.getvalue())

    def test_a_scanner_that_crashes_blocks_everything(self):
        def boom(repo, root, **kw):
            raise RuntimeError("scanner down")
        self.assertEqual(self.w.close(leak=boom), close.EXIT_LEAK)
        self.assertEqual(self.w.pushed, [])
        self.assertIn("Next:", self.w.err.getvalue())

    def test_a_checkpoint_is_the_five_second_push_of_unfinished_work_to_wip(self):
        (self.w.room() / "notes.md").write_text("half done\n")
        rc = self.w.close(["--checkpoint"], answers=())
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(self.w.opened, 0)                              # no questions
        self.assertEqual(self.w.handoffs(), [])                         # no handoff
        self.assertEqual(self.w.pushed, ["wip/jacob/rm_0001"])
        self.assertEqual(self.w.remote_head("wip/jacob/rm_0001"), self.w.head())
        self.assertNotEqual(self.w.remote_head(), self.w.head())

    def test_for_review_pushes_a_review_branch_the_partner_can_approve(self):
        (self.w.room() / "notes.md").write_text("for review\n")
        rc = self.w.close(["--for-review"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (branch,) = [b for b in self.w.remote_branches() if b.startswith("review/")]
        self.assertRegex(branch, r"^review/jacob/rm_0001-[0-9a-f]{6}$")
        self.assertEqual(self.w.remote_head(branch), self.w.head())
        self.assertEqual(self.w.pushed, [branch])
        # T15 end to end: the non-author approves it with the verb from PR 1
        jake = self.w.clones["jake"]
        G(jake, "fetch", "-q", "origin", env=self.w.env)
        d = self.w.deps("jake")
        a = fx.World(self.tmp / "aux")
        deps = a.deps(answers=[fx.digest_prefix()])
        deps.root = self.w.root
        deps.env = self.w.env
        self.assertEqual(approve.run(["--to", str(jake), branch], deps), 0, a.err.getvalue())
        msg = G(jake, "log", "-1", "--format=%B", env=self.w.env).stdout
        self.assertIn("Approved-by: jake", msg)

    def test_main_refused_by_the_push_guard_falls_back_to_wip_and_says_so(self):
        def guarded(repo, branch):
            if branch == "main":
                self.w.pushed.append(branch)
                return False, "bw-push: refused: never push 'main'"
            return self.w.local_push(repo, branch)
        rc = self.w.close(push=guarded)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(self.w.pushed, ["main", "wip/jacob/rm_0001"])
        self.assertIn("never push", self.w.out.getvalue() + self.w.err.getvalue())
        self.assertIn("main was not pushed", self.w.out.getvalue())

    def test_a_push_that_fails_everywhere_keeps_the_commit_and_says_how_to_retry(self):
        rc = self.w.close(push=lambda repo, branch: (False, "network down"))
        self.assertEqual(rc, 1)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(len(self.w.handoffs()), 1)                      # the work is committed locally
        self.assertEqual(G(self.w.clones["jacob"], "status", "--porcelain", env=self.w.env).stdout, "")


class AuthorCheckTests(CloseBase):
    """Review item 1: the second layer for human-act records is the git author of the commit that added them. The OS
    write-deny stays the control; a record added by a session's identity is an integrity failure (wip only)."""

    def forge(self, email):
        room = self.w.room()
        recfix.put(room, "approval", 1)  # a perfectly valid approval record
        env = dict(self.w.env, GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_EMAIL=email)
        G(self.w.clones["jacob"], "add", "-A", env=env)
        G(self.w.clones["jacob"], "commit", "-q", "-m", "session wrote an approval", env=env)

    def test_a_human_act_record_added_by_a_session_identity_keeps_close_off_main(self):
        self.forge(checks.session_email("jacob"))
        base = self.w.remote_head()
        self.assertEqual(self.w.close(), 0, self.w.err.getvalue())
        self.assertEqual(self.w.remote_head(), base)
        self.assertEqual(self.w.pushed, ["wip/jacob/rm_0001"])
        self.assertIn("model session", self.w.out.getvalue() + self.w.err.getvalue())

    def test_the_same_record_added_by_a_person_is_fine(self):
        self.forge(fx.ME)
        self.assertEqual(self.w.close(), 0, self.w.err.getvalue())
        self.assertEqual(self.w.pushed, ["main"])

    def test_the_helper_names_the_session_identity_per_person(self):
        self.assertEqual(checks.session_email("jacob"), "jacob+session@session.bw.invalid")
        self.assertEqual(checks.session_emails(["jacob", "jake"]),
                         {"jacob+session@session.bw.invalid", "jake+session@session.bw.invalid"})


class TrapAndAwayTests(CloseBase):
    def test_trap_files_a_lesson_candidate_that_is_committed(self):
        rc = self.w.close(["--trap", "Check the plan against the requirements before the playback"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        files = sorted((self.w.room() / "lesson-candidates").glob("lc_*.json"))
        self.assertEqual(len(files), 1)
        rec = json.loads(files[0].read_text())
        self.assertEqual(rec["person"], "jacob")
        self.assertIn("Check the plan", rec["line"])
        self.assertIn("lesson-candidates/" + files[0].name, G(self.w.clones["jacob"], "ls-files", env=self.w.env).stdout)

    def test_a_trap_must_be_one_short_plain_line(self):
        for bad in ("", "  ", "two\nlines", "x" * 241):
            self.assertEqual(self.w.close(["--trap", bad]), 2, bad)
        self.assertEqual(self.w.pushed, [])

    def test_away_records_when_back_and_what_may_be_delegated_in_the_handoff(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 1, 9, 0, tzinfo=clock._UTC)):
            rc = self.w.close(["--away", "2026-12-10", "--delegate", "logistics only: scheduling and receipts"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        away = self.handoff()["facts"]["away"]
        self.assertEqual(away, {"until": "2026-12-10", "delegate": "logistics only: scheduling and receipts"})

    def test_away_without_delegate_has_no_delegate_entry(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 1, 9, 0, tzinfo=clock._UTC)):
            self.assertEqual(self.w.close(["--away", "2026-12-03"]), 0)
        self.assertEqual(self.handoff()["facts"]["away"], {"until": "2026-12-03"})

    def test_a_bad_away_date_is_refused_before_anything_is_written(self):
        with clock.frozen(clock._dt.datetime(2026, 12, 1, 9, 0, tzinfo=clock._UTC)):
            for bad in ("2026-12-01", "2026-11-30", "2026-02-30", "soon", "2027-06-01"):  # not future, impossible, too far
                self.assertEqual(self.w.close(["--away", bad]), 2, bad)
        self.assertEqual(self.w.handoffs(), [])


class UnclosedSessionTests(CloseBase):
    def test_a_launcher_session_that_died_is_noted_in_the_handoff_and_cleared(self):
        sessions.register(self.w.state, "room", web=False, pid=999991, start="1.000000", cwd=self.w.room())
        self.assertEqual(self.w.close(), 0, self.w.err.getvalue())
        self.assertEqual(self.handoff()["facts"]["recovered_unclosed_sessions"], 1)
        self.assertEqual(sessions.unclosed(self.w.state), [])
        self.assertEqual(list((self.w.state / "sessions").glob("*.json")), [])

    def test_a_session_of_another_folder_is_left_alone(self):
        sessions.register(self.w.state, "room", web=False, pid=999992, start="1.000000", cwd=self.tmp / "elsewhere")
        self.assertEqual(self.w.close(), 0)
        self.assertNotIn("recovered_unclosed_sessions", self.handoff()["facts"])
        self.assertEqual(len(sessions.unclosed(self.w.state)), 1)

    def test_a_session_that_is_still_alive_is_never_touched(self):
        import os
        pid = os.getpid()
        sessions.register(self.w.state, "room", web=False, pid=pid, start=sessions.start_of(pid), cwd=self.w.room())
        live_table = lambda: sessions.ps_table()  # noqa: E731
        deps = self.w.deps(table=live_table)
        rc = close.run(["--to", str(self.w.room())], deps)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(len(list((self.w.state / "sessions").glob("*.json"))), 1)


if __name__ == "__main__":
    unittest.main()
