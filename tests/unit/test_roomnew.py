"""Spec 07a PR1: `eng new` creates a client room (opaque id, registry entry, skeleton, baseline) and commits it. No terminal is
required (owner decision of 2026-11-18): `--name "<name>"` creates the room with no prompt; with no `--name` a person at a terminal
is asked, with no terminal either the verb refuses. The name is never printed back on stdout or stderr."""
import io
import json
import os
import unittest

from tests import support, roomfix, approvefix as fx
from bwlib import records, roomkit, roomnew, roomsettings, rooms, scan, status, container

SKELETON_DIRS = ("records/requirements", "records/tasks", "records/handoffs", "records/meeting-prep",
                 "records/approvals", "records/runs", "records/frames", "messages", "inputs/provenance",
                 "inputs/diagrams", "inputs/summaries", "deliverables", "options")


class CreateTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)

    def test_skeleton_with_the_human_act_and_machine_written_dirs(self):
        room = self.w.new_room()
        self.assertRegex(room.name, r"^rm_[0-9a-f]{8}$")
        self.assertEqual(json.loads((room / ".bw-container.json").read_text()),
                         {"kind": "room", "piece": "pc_clients", "scope": room.name})
        for d in SKELETON_DIRS:
            self.assertTrue((room / d).is_dir(), d)
            self.assertTrue((room / d / ".gitkeep").is_file(), d)

    def test_there_is_no_client_events_directory_or_record_type_cr13(self):
        """CR-13: the recorded client decision is dropped; the client's approval email is an ordinary filed input."""
        room = self.w.new_room()
        self.assertFalse((room / "records" / "client-events").exists())
        self.assertFalse((room / "client-events").exists())
        self.assertNotIn("client-event", records.TYPES)
        self.assertNotIn("client-events", (room / "README.md").read_text())
        self.assertNotIn("meeting-prep", (room / "README.md").read_text())

    def test_every_record_directory_of_every_room_type_exists(self):
        room = self.w.new_room()
        for name, spec in records.TYPES.items():
            if "room" in spec["kinds"] and not spec.get("internal"):
                self.assertTrue((room / spec["dir"]).is_dir(), name)

    def test_the_room_validates_clean_and_its_status_can_be_collected(self):
        room = self.w.new_room()
        self.assertEqual(records.validate(room, "room"), [])
        facts = status.collect(room, people={"jacob", "jake"})
        self.assertEqual(facts["validation"]["error"], 0)

    def test_the_claude_baseline_is_the_rooms_static_settings_byte_for_byte(self):
        room = self.w.new_room()
        tpl = (support.ROOT / "machinery" / "templates" / "claude-project-settings.json").read_text()
        got = (room / ".claude" / "settings.json").read_bytes()
        self.assertEqual(got, roomsettings.committed_text(tpl).encode())
        self.assertEqual(got, roomkit.baseline_files(self.w.root)["settings.json"])
        self.assertEqual(sorted(json.loads(got)["hooks"]), ["Stop", "UserPromptSubmit"])

    def test_the_registry_entry_holds_the_names_and_is_a_complete_g0_entry(self):
        room = self.w.new_room()
        e = rooms.load_entry(self.w.sealed, room.name)
        self.assertEqual(e["aliases"], [self.w.names["alias"], self.w.names["short"]])
        self.assertEqual(e["domains"], [self.w.names["domain"]])
        self.assertEqual(e["canaries"], [self.w.names["canary"]])
        self.assertEqual((e["owner"], e["partner"], e["synthetic"]), ("jacob", "jake", True))
        self.assertEqual(rooms.g0(e, {"jacob", "jake"})[0], [])

    def test_names_live_only_in_the_registry(self):
        room = self.w.new_room()
        needles = [self.w.names[k] for k in ("alias", "short", "domain", "canary", "hex")]
        for base, _dirs, files in os.walk(self.w.sealed):
            if ".git" in base.split(os.sep):
                continue
            for f in files:
                p = os.path.join(base, f)
                text = open(p, encoding="utf-8", errors="replace").read()
                if os.path.relpath(p, self.w.sealed).startswith("registry"):
                    continue
                for n in needles:
                    self.assertNotIn(n, text, p)
        self.assertNotIn(self.w.names["hex"], room.name)

    def test_a_blank_canary_list_gets_a_generated_canary(self):
        sealed = self.w.sealed
        rid = self.w.roomnew.create(self.w.root, sealed, roomfix.answers(self.w.names, canaries=[]), person="jacob",
                                    git=support.GIT, env=self.w.env)
        e = rooms.load_entry(sealed, rid)
        self.assertEqual(len(e["canaries"]), 1)
        self.assertRegex(e["canaries"][0], r"^zx-canary-[0-9a-f]{8}$")

    def test_the_creation_is_committed_with_the_room_and_its_registry_entry(self):
        room = self.w.new_room()
        self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")
        tracked = support.git(self.w.sealed, "ls-files", env=self.w.env).stdout.split()
        self.assertIn("registry/rooms/%s.yaml" % room.name, tracked)
        self.assertIn("%s/.bw-container.json" % room.name, tracked)
        self.assertEqual(support.git(self.w.sealed, "log", "-1", "--format=%ae", env=self.w.env).stdout.strip(), fx.ME)
        subject = support.git(self.w.sealed, "log", "-1", "--format=%s", env=self.w.env).stdout
        self.assertIn(room.name, subject)
        self.assertNotIn(self.w.names["short"], subject)

    def test_a_second_room_has_its_own_id_and_cannot_reuse_an_alias(self):
        first = self.w.new_room()
        n2 = roomfix.fresh_names()
        second = self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(n2), person="jacob", git=support.GIT,
                                       env=self.w.env)
        self.assertNotEqual(first.name, second)
        before = support.git(self.w.sealed, "rev-parse", "HEAD", env=self.w.env).stdout
        with self.assertRaises(roomnew.RoomNewError) as c:
            self.w.roomnew.create(self.w.root, self.w.sealed,
                                  roomfix.answers(roomfix.fresh_names(), aliases=[self.w.names["alias"].lower()]),
                                  person="jacob", git=support.GIT, env=self.w.env)
        self.assertIn("Next:", str(c.exception))
        self.assertNotIn(self.w.names["alias"], str(c.exception))
        self.assertEqual(support.git(self.w.sealed, "rev-parse", "HEAD", env=self.w.env).stdout, before)
        self.assertEqual(sorted(p.name for p in self.w.sealed.glob("rm_*")), sorted([first.name, second]))

    def test_refusals_leave_nothing_behind(self):
        bad = [dict(partner="nobody"), dict(reuse_ceiling="L2"), dict(storage="sibling-repo"), dict(aliases=[]),
               dict(raw_policy="everything"), dict(sensitivity="x")]
        for over in bad:
            with self.assertRaises(roomnew.RoomNewError) as c:
                self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(roomfix.fresh_names(), **over),
                                      person="jacob", git=support.GIT, env=self.w.env)
            self.assertIn("Next:", str(c.exception), over)
            self.assertEqual(list(self.w.sealed.glob("rm_*")), [], over)
            self.assertEqual(list((self.w.sealed / "registry" / "rooms").glob("rm_*")), [], over)
            self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "", over)

    def test_answers_that_are_not_lists_of_text_are_refused_not_crashed_on(self):
        for over in (dict(aliases="one name"), dict(aliases=[5]), dict(domains="x.invalid"), dict(tags=[None]),
                     dict(canaries=[["nested"]])):
            with self.assertRaises(roomnew.RoomNewError) as c:
                self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(roomfix.fresh_names(), **over),
                                      person="jacob", git=support.GIT, env=self.w.env)
            self.assertIn("Next:", str(c.exception), over)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_a_leak_finding_blocks_the_commit_and_removes_what_was_made(self):
        finding = scan.Finding("x", None, "forbidden-filename", "planted")
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="jacob",
                                  git=support.GIT, env=self.w.env, leak=lambda repo, root, git=None, pathspec=None: ([finding], []))
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])
        self.assertEqual(list((self.w.sealed / "registry" / "rooms").glob("rm_*")), [])
        self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")

    def test_a_scanner_that_cannot_run_blocks_too(self):
        def boom(repo, root, git=None, pathspec=None):
            raise RuntimeError("scanner down")
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="jacob",
                                  git=support.GIT, env=self.w.env, leak=boom)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_only_a_registered_person_can_create(self):
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="Not A Person",
                                  git=support.GIT, env=self.w.env)

    def test_the_sealed_path_must_be_a_git_repository(self):
        plain = self.tmp / "plain folder"
        (plain / "registry" / "rooms").mkdir(parents=True)
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, plain, roomfix.answers(self.w.names), person="jacob", git=support.GIT,
                                  env=self.w.env)

    def test_a_symlinked_registry_folder_is_refused(self):
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        import shutil
        shutil.rmtree(self.w.sealed / "registry")
        os.symlink(elsewhere, self.w.sealed / "registry")
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="jacob",
                                  git=support.GIT, env=self.w.env)
        self.assertEqual(list(elsewhere.iterdir()), [])


class DomainsAndCommitScopeTests(support.TempCase):
    """Cold review minor 5: dead domain spellings, and `eng new` must not sweep unrelated staged work into its commit."""

    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)

    def create(self, **over):
        return self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names, **over), person="jacob",
                                     git=support.GIT, env=self.w.env)

    def test_benign_domain_spellings_are_stored_in_the_canonical_form_and_deduplicated(self):
        rid = self.create(domains=["@Acme-%s.Example" % self.w.names["hex"], "https://acme-%s.example/path" % self.w.names["hex"],
                                   "*.beta-%s.example" % self.w.names["hex"]])
        e = rooms.load_entry(self.w.sealed, rid)
        self.assertEqual(e["domains"], ["acme-%s.example" % self.w.names["hex"], "beta-%s.example" % self.w.names["hex"]])
        self.assertEqual(rooms.g0(e, {"jacob", "jake"})[0], [])

    def test_a_domain_that_can_never_match_is_refused_with_next_and_leaves_nothing(self):
        for bad in ("acme", "acme .example", "https://", "a..example"):
            with self.assertRaises(roomnew.RoomNewError) as c:
                self.create(domains=[bad])
            self.assertIn("Next:", str(c.exception), bad)
            self.assertEqual(list(self.w.sealed.glob("rm_*")), [], bad)
            self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "", bad)

    def test_an_unrelated_file_staged_in_the_sealed_repo_is_not_committed_with_the_new_room(self):
        (self.w.sealed / "unrelated.txt").write_text("someone else's work in progress\n")
        support.git(self.w.sealed, "add", "unrelated.txt", env=self.w.env)
        rid = self.create()
        committed = support.git(self.w.sealed, "show", "--name-only", "--format=", "HEAD", env=self.w.env).stdout.split()
        self.assertNotIn("unrelated.txt", committed)
        self.assertTrue(all(p == "registry/rooms/%s.yaml" % rid or p.startswith(rid + "/") for p in committed), committed)
        status = support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout
        self.assertIn("A  unrelated.txt", status)                       # still staged, untouched

    def test_the_leak_scan_looks_only_at_the_new_rooms_paths(self):
        seen = []

        def spy(repo, root, git=None, pathspec=None):
            seen.append(list(pathspec or []))
            return [], []
        rid = self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="jacob",
                                    git=support.GIT, env=self.w.env, leak=spy)
        self.assertEqual(seen, [[rid, "registry/rooms/%s.yaml" % rid]])

    def test_a_blocked_creation_leaves_an_unrelated_staged_file_staged(self):
        (self.w.sealed / "unrelated.txt").write_text("work in progress\n")
        support.git(self.w.sealed, "add", "unrelated.txt", env=self.w.env)
        finding = scan.Finding("x", None, "forbidden-filename", "planted")
        with self.assertRaises(roomnew.RoomNewError):
            self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(self.w.names), person="jacob",
                                  git=support.GIT, env=self.w.env, leak=lambda *a, **k: ([finding], []))
        self.assertIn("A  unrelated.txt", support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])


class VerbTests(support.TempCase):
    ANSWERS = ["%(alias)s, %(short)s", "%(domain)s", "", "", "", "L1", "", "practice, first", "", "", "yes"]
    NO_TTY = object()

    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.calls = []

    def deps(self, answers=None, tty_error=None):
        ans = [a % self.w.names for a in (self.ANSWERS if answers is None else answers)]
        self.tty = fx.FakeTty(ans)
        self.out, self.err = io.StringIO(), io.StringIO()

        def open_tty():
            if tty_error:
                raise tty_error
            return self.tty
        return roomnew.Deps(root=self.w.root, sealed=self.w.sealed, open_tty=open_tty, leak=roomfix.NOLEAK,
                            out=self.out, err=self.err, git=support.GIT, env=self.w.env)

    def test_creates_a_room_from_answers_typed_on_the_terminal(self):
        rc = roomnew.run(["--synthetic"], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        rooms_made = [p.name for p in self.w.sealed.glob("rm_*")]
        self.assertEqual(len(rooms_made), 1)
        e = rooms.load_entry(self.w.sealed, rooms_made[0])
        self.assertEqual((e["reuse_ceiling"], e["tags"], e["synthetic"], e["partner"]), ("L1", ["practice", "first"], True, "jake"))
        self.assertEqual(rooms.g0(e, {"jacob", "jake"})[0], [])

    def test_without_the_synthetic_flag_the_room_is_not_synthetic(self):
        self.assertEqual(roomnew.run([], self.deps()), 0, self.err.getvalue())
        rid = [p.name for p in self.w.sealed.glob("rm_*")][0]
        self.assertFalse(rooms.load_entry(self.w.sealed, rid)["synthetic"])

    def test_stdout_and_stderr_never_carry_the_name_only_the_opaque_id(self):
        roomnew.run(["--synthetic"], self.deps())
        shown = self.out.getvalue() + self.err.getvalue()
        for k in ("alias", "short", "domain", "canary"):
            self.assertNotIn(self.w.names[k], shown)
        self.assertRegex(shown, r"rm_[0-9a-f]{8}")
        self.assertIn("Next:", self.out.getvalue())

    # ---- --name: no prompt, no terminal (an agent can run it)
    def run_named(self, *extra, name=None, tty_error="no terminal"):
        from bwlib import terminal
        name = self.w.names["alias"] if name is None else name
        d = self.deps(tty_error=terminal.TerminalError(tty_error))     # any attempt to open a terminal would fail the run
        return roomnew.run([*extra, "--name", name], d)

    def test_name_creates_the_room_with_no_prompt_and_no_terminal(self):
        rc = self.run_named("--synthetic")
        self.assertEqual(rc, 0, self.err.getvalue())
        (rid,) = [p.name for p in self.w.sealed.glob("rm_*")]
        e = rooms.load_entry(self.w.sealed, rid)
        self.assertEqual((e["aliases"], e["domains"], e["synthetic"], e["owner"], e["partner"], e["sensitivity"], e["reuse_ceiling"],
                          e["raw_policy"]),
                         ([self.w.names["alias"]], [], True, "jacob", "jake", "normal", "none", "summaries-only"))
        self.assertEqual(e["tags"], ["unsorted"])
        self.assertEqual(rooms.g0(e, {"jacob", "jake"})[0], [])
        self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")

    def test_tags_name_the_room_and_belong_with_name(self):
        self.assertEqual(self.run_named("--tags", "practice, first"), 0, self.err.getvalue())
        (rid,) = [p.name for p in self.w.sealed.glob("rm_*")]
        self.assertEqual(rooms.load_entry(self.w.sealed, rid)["tags"], ["practice", "first"])
        self.assertEqual(roomnew.run(["--tags", "x"], self.deps()), 2)

    def test_name_takes_comma_separated_short_names_and_the_equals_spelling(self):
        d = self.deps()
        self.assertEqual(roomnew.run(["--name=%s, %s" % (self.w.names["alias"], self.w.names["short"])], d), 0, self.err.getvalue())
        (rid,) = [p.name for p in self.w.sealed.glob("rm_*")]
        self.assertEqual(rooms.load_entry(self.w.sealed, rid)["aliases"], [self.w.names["alias"], self.w.names["short"]])
        self.assertEqual(self.tty.shown, [])          # nothing was asked

    def test_name_run_prints_the_opaque_id_and_the_folder_and_the_cd_hint_never_the_name(self):
        self.run_named()
        shown = self.out.getvalue() + self.err.getvalue()
        for k in ("alias", "short", "domain", "canary", "hex"):
            self.assertNotIn(self.w.names[k], shown)
        (rid,) = [p.name for p in self.w.sealed.glob("rm_*")]
        self.assertIn(rid, shown)
        self.assertIn(str(self.w.sealed / rid), self.out.getvalue())
        self.assertIn('cd "%s" && claude' % (self.w.sealed / rid), self.out.getvalue())

    def test_name_run_leaves_the_name_out_of_the_commit_and_every_file_outside_the_registry(self):
        self.run_named()
        (rid,) = [p.name for p in self.w.sealed.glob("rm_*")]
        log = support.git(self.w.sealed, "log", "-1", "--format=%an %ae %s%n%b", env=self.w.env).stdout
        self.assertNotIn(self.w.names["hex"], log)
        for base, _d, files in os.walk(self.w.sealed / rid):
            for f in files:
                self.assertNotIn(self.w.names["hex"], open(os.path.join(base, f), encoding="utf-8", errors="replace").read())

    def test_no_name_and_no_terminal_refuses_and_says_how_to_pass_the_name(self):
        from bwlib import terminal
        d = self.deps(tty_error=terminal.TerminalError("no terminal. Next: run it in a terminal window"))
        self.assertEqual(roomnew.run([], d), 4)
        self.assertIn('Next: eng new --name "<name>"', self.err.getvalue())
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_bad_name_arguments_are_usage_errors_and_create_nothing(self):
        for argv in (["--name"], ["--name", ""], ["--name", " , "], ["--name=", "--synthetic"], ["--name", "a", "--name", "b"],
                     ["a name"], ["--synthetic", "--synthetic", "--name", "x"], ["--name", "x", "--tags", "a", "--tags", "b"]):
            self.assertEqual(roomnew.run(argv, self.deps()), 2, argv)
            self.assertIn("--name", self.err.getvalue())
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_a_name_another_room_uses_is_refused_with_next_and_leaves_nothing(self):
        self.assertEqual(self.run_named(), 0)
        before = support.git(self.w.sealed, "rev-parse", "HEAD", env=self.w.env).stdout
        self.err.seek(0), self.err.truncate()
        self.assertEqual(self.run_named(name=self.w.names["alias"].lower()), 1)
        self.assertIn("Next:", self.err.getvalue())
        self.assertNotIn(self.w.names["alias"], self.err.getvalue())
        self.assertEqual(support.git(self.w.sealed, "rev-parse", "HEAD", env=self.w.env).stdout, before)
        self.assertEqual(len(list(self.w.sealed.glob("rm_*"))), 1)

    def test_a_person_with_no_registered_identity_cannot_create_even_with_a_name(self):
        support.git(self.w.sealed, "config", "--local", "user.email", "nobody@example.invalid", env=self.w.env)
        self.assertEqual(self.run_named(), 1)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_anything_but_yes_cancels_and_writes_nothing(self):
        ans = self.ANSWERS[:-1] + ["no"]
        self.assertEqual(roomnew.run([], self.deps(ans)), 5)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])
        self.assertEqual(list((self.w.sealed / "registry" / "rooms").glob("rm_*")), [])

    def test_a_bad_answer_is_a_refusal_with_next_and_no_room(self):
        ans = list(self.ANSWERS)
        ans[5] = "L3"
        rc = roomnew.run([], self.deps(ans))
        self.assertEqual(rc, 1)
        self.assertIn("Next:", self.err.getvalue())
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_a_domain_typed_in_a_dead_spelling_is_stored_in_the_canonical_one(self):
        ans = list(self.ANSWERS)
        ans[1] = "@%(domain)s, https://%(domain)s/x"
        self.assertEqual(roomnew.run([], self.deps(ans)), 0, self.err.getvalue())
        rid = [p.name for p in self.w.sealed.glob("rm_*")][0]
        self.assertEqual(rooms.load_entry(self.w.sealed, rid)["domains"], [self.w.names["domain"]])

    def test_a_domain_that_can_never_match_is_a_refusal_and_no_room(self):
        ans = list(self.ANSWERS)
        ans[1] = "acme"
        self.assertEqual(roomnew.run([], self.deps(ans)), 1)
        self.assertIn("Next:", self.err.getvalue())
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_the_partner_defaults_to_the_other_registered_person(self):
        ans = list(self.ANSWERS)
        ans[3] = ""
        self.assertEqual(roomnew.run([], self.deps(ans)), 0, self.err.getvalue())
        rid = [p.name for p in self.w.sealed.glob("rm_*")][0]
        self.assertEqual(rooms.load_entry(self.w.sealed, rid)["partner"], "jake")

    def test_unknown_flags_are_usage_errors(self):
        self.assertEqual(roomnew.run(["--bogus"], self.deps()), 2)
        self.assertEqual(roomnew.run(["--synthetic", "--synthetic"], self.deps()), 2)


class ContainerMarkerTests(support.TempCase):
    def test_the_marker_reads_as_a_sealed_room_container(self):
        w = roomfix.ClientWorld(self.tmp)
        room = w.new_room()
        info = container.read(room)
        self.assertEqual((info.kind, info.scope, info.sealed, info.piece), ("room", room.name, True, "pc_clients"))


if __name__ == "__main__":
    unittest.main()
