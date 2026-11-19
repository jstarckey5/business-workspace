"""Spec 04b: `eng open` (blueprint 3.4): alias resolution by script from the sealed registry AS THE HUMAN, bounded fetch,
the ancestry check (T14a: a rewritten remote refuses), merge-pull, validate, preflight through `launch.build_plan`,
unclosed-session detection (T10a, in-process part), `Next:` on every block. Real git, a local bare origin; the exec is
an injected recorder here (the real exec, the kill of a recorded child pid and W20 run in test_open_exec.py)."""
import json
import unittest

from tests import support, recfix, approvefix as fx
from tests.openfix import OpenWorld
from bwlib import checks, clock, handoff, launcher, records, sessions, status

G = support.git


class OpenBase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)

    def plan(self):
        self.assertEqual(len(self.w.executed), 1, self.w.err.getvalue())
        return self.w.executed[0]


class AliasResolutionTests(OpenBase):
    def test_the_alias_typed_at_the_prompt_resolves_to_an_opaque_room_and_launches_once(self):
        rc = self.w.open([], answers=["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        p = self.plan()
        self.assertEqual((p.profile, p.room), ("room", "rm_0001"))
        self.assertEqual(self.w.opened, 1)
        self.assertEqual(str(p.cwd), str(self.w.room(1)))

    def test_neither_the_alias_nor_the_registry_text_reach_the_agents_argv_or_environment(self):
        self.w.open([], answers=["Canary Co 1"], fetch=lambda r: None)
        p = self.plan()
        blob = json.dumps(p.argv) + json.dumps(p.env)
        for needle in ("Canary Co", "canary1.invalid", self.w.c.canary["room_a"], self.w.c.canary["room_b"]):
            self.assertNotIn(needle, blob)
        for f in p.files:
            self.assertNotIn("Canary Co", f.text)
        self.assertIn("rm_0001", p.argv[1])

    def test_an_alias_given_on_the_command_line_works_but_the_person_is_told_it_is_visible(self):
        rc = self.w.open(["Canary Co 2"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(self.plan().room, "rm_0002")
        self.assertIn("argument list", self.w.err.getvalue())
        self.assertEqual(self.w.opened, 0)

    def test_free_text_that_contains_an_alias_finds_the_room_whatever_the_case_and_spacing(self):
        self.w.open([], answers=["prep for the  CANARY   co 2 call tomorrow"], fetch=lambda r: None)
        self.assertEqual(self.plan().room, "rm_0002")

    def test_two_rooms_in_one_text_ask_which_and_a_typed_number_chooses(self):
        self.w.open([], answers=["canary co 1 and canary co 2", "2"], fetch=lambda r: None)
        self.assertEqual(self.plan().room, "rm_0002")
        shown = "\n".join(self.w.tty.shown)
        self.assertIn("1", shown)
        self.assertIn("2", shown)

    def test_an_ambiguous_choice_that_is_not_a_listed_number_refuses(self):
        rc = self.w.open([], answers=["canary co 1 and canary co 2", "9"], fetch=lambda r: None)
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        self.assertIn("Next:", self.w.err.getvalue())

    def test_an_unknown_name_refuses_with_a_next_line_and_launches_nothing(self):
        rc = self.w.open([], answers=["Nobody Ltd"], fetch=lambda r: None)
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertNotIn("Nobody", self.w.err.getvalue())

    def test_domains_and_canaries_are_not_aliases(self):
        for text in ("canary1.invalid", self.w.c.canary["room_a"], "rm_0001", ""):
            rc = self.w.open([], answers=[text], fetch=lambda r: None)
            self.assertEqual(rc, 1, text)
        self.assertEqual(self.w.executed, [])

    def test_a_missing_or_unreadable_registry_fails_closed(self):
        (self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml").write_text("{not json")
        rc = self.w.open([], answers=["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        self.assertIn("Next:", self.w.err.getvalue())

    def test_a_registry_file_that_is_not_an_object_fails_closed_without_a_crash(self):
        for bad in ("[1, 2]", "\"text\"", "null", '{"room": "rm_0001", "aliases": "not a list"}'):
            (self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml").write_text(bad)
            self.assertEqual(self.w.open([], answers=["Canary Co 2"], fetch=lambda r: None), 1, bad)
        self.assertEqual(self.w.executed, [])

    def test_a_piece_opens_by_its_name_with_its_own_profile_and_no_phase(self):
        (self.w.c.business / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        rc = self.w.open(["business"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        p = self.plan()
        self.assertEqual((p.profile, p.room), ("crm", None))
        self.assertEqual(self.w.opened, 0)
        self.w.executed.clear()
        self.assertEqual(self.w.open(["business", "options"], fetch=lambda r: None), 2)

    def test_the_prompt_needs_a_terminal(self):
        from bwlib import terminal
        deps = self.w.deps(fetch=lambda r: None)
        deps.open_tty = lambda: (_ for _ in ()).throw(terminal.TerminalError("no terminal. Next: x"))
        self.assertEqual(launcher.run([], deps), 4)
        self.assertEqual(self.w.executed, [])


class PhaseAndProfileTests(OpenBase):
    def test_the_default_phase_is_the_first_unpassed_one_and_a_named_phase_is_passed_through(self):
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertIn("frame", self.plan().argv[1])
        self.w.executed.clear()
        self.w.open(["Canary Co 1", "frame"], fetch=lambda r: None)
        self.assertIn("frame", self.plan().argv[1])
        # a phase beyond a gate that has not passed is refused (spec 07a, test_open_phase.py); it opens once G0 to G2 pass

    def test_unknown_phases_are_refused_before_anything_starts(self):
        """07b (CR-9): `research` is no longer refused: it is a name for the options step (see test_open_phase). 07c: `attack` is a
        real phase now (see test_open_phase)."""
        for ph in ("nonsense", "Frame"):
            self.assertEqual(self.w.open(["Canary Co 1", ph], fetch=lambda r: None), 2, ph)
        self.assertEqual(self.w.executed, [])
        self.assertIn("Next:", self.w.err.getvalue())

    def test_free_starts_at_the_workspace_root_with_the_free_profile_and_asks_nothing(self):
        rc = self.w.open(["--free"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        p = self.plan()
        self.assertEqual((p.profile, p.room), ("free", None))
        self.assertEqual(str(p.cwd), str(self.w.c.root))
        self.assertEqual(self.w.opened, 0)

    def test_free_takes_no_alias_and_no_phase(self):
        self.assertEqual(self.w.open(["--free", "Canary Co 1"], fetch=lambda r: None), 2)
        self.assertEqual(self.w.open(["--free", "x", "options"], fetch=lambda r: None), 2)
        self.assertEqual(self.w.executed, [])

    def test_a_session_gets_its_own_git_identity_so_its_commits_are_recognisable(self):
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        env = self.plan().env
        self.assertEqual(env["GIT_AUTHOR_EMAIL"], checks.session_email("jacob"))
        self.assertEqual(env["GIT_COMMITTER_EMAIL"], checks.session_email("jacob"))


class SyncTests(OpenBase):
    def test_a_new_commit_on_the_remote_is_merge_pulled_before_the_session_starts(self):
        self.w.jake_push()
        rc = self.w.open(["Canary Co 1"], answers=["y"])  # Jake pushed just now, so it asks whether to continue
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertTrue((self.w.room(1) / "from-jake.md").exists())
        self.assertEqual(len(self.w.executed), 1)

    def test_it_merges_without_rebase_so_cited_commit_ids_stay_valid(self):
        (self.w.room(1) / "mine.md").write_text("mine\n")
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "mine", env=self.w.env)
        mine = self.w.head()
        self.w.jake_push()
        self.assertEqual(self.w.open(["Canary Co 1"], answers=["y"]), 0, self.w.err.getvalue())
        parents = G(self.w.c.sealed, "rev-list", "--parents", "-n", "1", "HEAD", env=self.w.env).stdout.split()
        self.assertEqual(len(parents), 3)
        self.assertIn(mine, parents)  # the person's own commit is still in the history, not rewritten

    def test_a_rewritten_remote_refuses_and_names_the_old_commit_T14a(self):
        self.assertEqual(self.w.open(["Canary Co 1"]), 0)  # first open: records the last commit this clone saw
        seen = status.seen_get(self.w.c.state_dir, self.w.room(1))
        self.assertEqual(seen, self.w.head())
        self.w.executed.clear()
        # Jake rewrites history: drops the last commit and force-pushes a different one
        G(self.w.jake, "pull", "-q", env=self.w.env)
        G(self.w.jake, "reset", "-q", "--hard", "HEAD~1", env=self.w.env)
        (self.w.jake / "rm_0001" / "rewritten.md").write_text("a different history\n")
        G(self.w.jake, "add", "-A", env=self.w.env)
        G(self.w.jake, "commit", "-q", "-m", "rewritten", env=self.w.env)
        G(self.w.jake, "push", "-q", "--force", "origin", "main", env=self.w.env)
        before = support.tree_hash(self.w.c.sealed, skip=(".git",))
        rc = self.w.open(["Canary Co 1"])
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        err = self.w.err.getvalue()
        self.assertIn(seen[:7], err)
        self.assertIn("eng doctor", err)
        self.assertIn("fresh clone", err)          # recovery is a fresh clone and copying files by path, never a merge
        self.assertEqual(support.tree_hash(self.w.c.sealed, skip=(".git",)), before)  # nothing was merged in
        self.assertEqual(self.w.head(), seen)

    def test_a_conflicting_merge_names_the_file_and_leaves_the_tree_clean(self):
        (self.w.room(1) / "shared.md").write_text("base\n")
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "shared", env=self.w.env)
        G(self.w.c.sealed, "push", "-q", "origin", "main", env=self.w.env)
        G(self.w.jake, "pull", "-q", env=self.w.env)
        self.w.jake_push("shared.md", "jake's line\n")
        (self.w.room(1) / "shared.md").write_text("jacob's line\n")
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "jacob edit", env=self.w.env)
        head = self.w.head()
        rc = self.w.open(["Canary Co 1"])
        self.assertEqual(rc, 1)
        self.assertIn("shared.md", self.w.err.getvalue())
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(self.w.head(), head)
        self.assertEqual(G(self.w.c.sealed, "status", "--porcelain", env=self.w.env).stdout, "")
        self.assertEqual(self.w.executed, [])

    def test_a_merge_refused_by_a_hook_is_not_called_a_conflict_and_changes_nothing(self):
        hook = self.w.c.sealed / ".git" / "hooks" / "pre-merge-commit"
        self.w.jake_push()
        (self.w.room(1) / "mine.md").write_text("mine\n")
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "mine", env=self.w.env)
        hook.write_text("#!/bin/sh\necho 'hook says no' >&2\nexit 1\n")
        hook.chmod(0o755)
        head = self.w.head()
        rc = self.w.open(["Canary Co 1"], answers=["y"])
        self.assertEqual(rc, 1)
        self.assertIn("hook", self.w.err.getvalue())
        self.assertNotIn("(unknown file)", self.w.err.getvalue())
        self.assertEqual(self.w.head(), head)
        self.assertEqual(G(self.w.c.sealed, "status", "--porcelain", env=self.w.env).stdout, "")

    def test_a_dirty_tree_that_must_be_merged_gives_exact_steps_and_changes_nothing(self):
        self.w.jake_push()
        (self.w.room(1) / "notes.md").write_text("uncommitted edit of a tracked file\n")
        rc = self.w.open(["Canary Co 1"])
        self.assertEqual(rc, 1)
        self.assertIn("eng close --checkpoint", self.w.err.getvalue())
        self.assertFalse((self.w.room(1) / "from-jake.md").exists())

    def test_a_dirty_tree_that_is_up_to_date_just_opens(self):
        (self.w.room(1) / "notes.md").write_text("uncommitted edit of a tracked file\n")
        self.assertEqual(self.w.open(["Canary Co 1"]), 0, self.w.err.getvalue())

    def test_an_unreachable_remote_warns_and_opens_from_local_state(self):
        self.assertEqual(self.w.open(["Canary Co 1"], fetch=lambda r: False), 0, self.w.err.getvalue())
        self.assertIn("offline", self.w.err.getvalue().lower())

    def test_a_clone_with_no_remote_opens_with_a_note(self):
        G(self.w.c.sealed, "remote", "remove", "origin", env=self.w.env)
        self.assertEqual(self.w.open(["Canary Co 1"]), 0, self.w.err.getvalue())

    def test_the_last_commit_seen_is_remembered_after_a_successful_open(self):
        self.w.open(["Canary Co 1"])
        self.assertEqual(status.seen_get(self.w.c.state_dir, self.w.room(1)), self.w.head())


class StatusAndHandoffTests(OpenBase):
    def test_status_is_printed_first_and_the_derived_views_are_written(self):
        recfix.put(self.w.room(1), "requirement", 1)
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "req", env=self.w.env)
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        out = self.w.out.getvalue()
        self.assertIn("# STATUS", out)
        self.assertLess(out.index("# STATUS"), out.index("Opening"))
        self.assertTrue((self.w.room(1) / ".derived" / "STATUS.md").is_file())
        self.assertTrue((self.w.room(1) / ".derived" / "index.json").is_file())

    def test_validation_errors_are_shown_with_a_next_line_but_do_not_stop_the_session(self):
        d = self.w.room(1) / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text("{broken")
        self.assertEqual(self.w.open(["Canary Co 1"], fetch=lambda r: None), 0)
        self.assertIn("engctl validate", self.w.out.getvalue() + self.w.err.getvalue())

    def test_a_session_that_died_has_its_factual_handoff_written_by_script_T10a(self):
        sessions.register(self.w.c.state_dir, "room", web=False, pid=999993, start="1.000000", cwd=self.w.room(1))
        rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (p,) = sorted((self.w.room(1) / "records" / "handoffs").glob("ho_*.json"))
        h = json.loads(p.read_text())
        self.assertEqual(h["human_lines"], [])
        self.assertEqual(h["facts"]["recovered_unclosed_sessions"], 1)
        self.assertEqual(h["person"], "jacob")
        self.assertIn("did not close", self.w.out.getvalue())
        self.assertEqual(sessions.unclosed(self.w.c.state_dir), [])
        self.assertIn(p.stem, self.plan().files[2].text)        # the handoff tip is pointed at from the context file

    def test_the_context_file_points_at_status_and_the_handoff_tips_by_id_only(self):
        recs = self.w.room(1) / "records" / "handoffs"
        recs.mkdir(parents=True)
        (recs / "ho_00000001.json").write_text(json.dumps(recfix.make("handoff", 1)))
        G(self.w.c.sealed, "add", "-A", env=self.w.env)
        G(self.w.c.sealed, "commit", "-q", "-m", "handoff", env=self.w.env)
        self.w.open(["Canary Co 1"], fetch=lambda r: None)
        ctx = self.plan().files[2].text
        self.assertIn("ho_00000001", ctx)
        self.assertIn(".derived/STATUS.md", ctx)
        self.assertNotIn("Canary", ctx)

    def test_recent_work_by_the_other_person_is_announced_and_needs_a_yes(self):
        self.w.jake_push()
        now = clock._dt.datetime.now(clock._UTC)
        with clock.frozen(now + clock._dt.timedelta(minutes=40)):
            rc = self.w.open(["Canary Co 1"], answers=["n"])
        self.assertEqual(rc, 1)
        self.assertIn("jake", "\n".join(self.w.tty.shown))
        self.assertEqual(self.w.executed, [])
        with clock.frozen(now + clock._dt.timedelta(minutes=40)):
            self.assertEqual(self.w.open(["Canary Co 1"], answers=["y"]), 0, self.w.err.getvalue())

    def test_old_work_by_the_other_person_does_not_ask(self):
        self.w.jake_push()
        with clock.frozen(clock._dt.datetime.now(clock._UTC) + clock._dt.timedelta(days=3)):
            self.assertEqual(self.w.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertEqual(self.w.opened, 0)


class PreflightTests(OpenBase):
    def test_a_web_session_that_is_live_does_not_refuse_a_sealed_open(self):
        """CR-1 (W22): sessions of one user run together."""
        import os
        pid = os.getpid()
        sessions.register(self.w.c.state_dir, "free", web=True, pid=pid, start=sessions.start_of(pid), cwd=self.w.c.root)
        deps = self.w.deps(fetch=lambda r: None, table=lambda: sessions.ps_table())
        rc = launcher.run(["Canary Co 1"], deps)
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(len(self.w.executed), 1)

    def test_an_unpinned_or_changed_control_plane_refuses_before_any_start(self):
        (self.w.c.root / "machinery" / "lib" / "planted.py").write_text("x = 1\n")
        rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 3)
        self.assertEqual(self.w.executed, [])
        self.assertIn("repin", self.w.err.getvalue())

    def test_a_planted_claude_folder_in_the_room_refuses_before_any_start(self):
        (self.w.room(1) / ".claude").mkdir()
        (self.w.room(1) / ".claude" / "settings.json").write_text("{}")
        rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 3)
        self.assertEqual(self.w.executed, [])

    def test_an_unknown_person_refuses_with_a_next_line(self):
        G(self.w.c.sealed, "config", "--local", "user.email", "stranger@example.invalid", env=self.w.env)
        rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 1)
        self.assertNotIn("stranger@example.invalid", self.w.err.getvalue())
        self.assertIn("Next:", self.w.err.getvalue())

    def test_a_room_folder_that_is_not_a_container_is_refused(self):
        (self.w.room(1) / ".bw-container.json").unlink()
        rc = self.w.open(["Canary Co 1"], fetch=lambda r: None)
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])

    def test_every_refusal_ends_with_a_next_line(self):
        cases = [(["Canary Co 1", "research"], {}), ([], {"answers": ["Nobody"]}), (["--nope"], {})]
        for argv, kw in cases:
            self.w.open(argv, fetch=lambda r: None, **kw)
            self.assertIn("Next:", self.w.err.getvalue(), (argv, kw))


if __name__ == "__main__":
    unittest.main()
