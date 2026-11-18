"""Spec 07a PR1: `eng new` creates a client room (opaque id, registry entry, skeleton, baseline) and commits it. Terminal
only: the client's name is typed at a prompt, never on a command line, and never printed back on stdout."""
import io
import json
import os
import unittest

from tests import support, roomfix, approvefix as fx
from bwlib import records, roomnew, rooms, scan, sentinel, status, container

SKELETON_DIRS = ("records/requirements", "records/tasks", "records/handoffs", "records/meeting-prep",
                 "records/approvals", "records/runs", "records/client-events", "records/frames", "inputs/provenance",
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

    def test_the_claude_baseline_is_the_template_byte_for_byte(self):
        room = self.w.new_room()
        tpl = (support.ROOT / "machinery" / "templates" / "claude-project-settings.json").read_bytes()
        self.assertEqual((room / ".claude" / "settings.json").read_bytes(), tpl)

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
                                  git=support.GIT, env=self.w.env, leak=lambda repo, root, git=None: ([finding], []))
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])
        self.assertEqual(list((self.w.sealed / "registry" / "rooms").glob("rm_*")), [])
        self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")

    def test_a_scanner_that_cannot_run_blocks_too(self):
        def boom(repo, root, git=None):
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


class VerbTests(support.TempCase):
    ANSWERS = ["%(alias)s, %(short)s", "%(domain)s", "", "", "", "L1", "", "practice, first", "", "", "yes"]

    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.calls = []

    def deps(self, answers=None, sentinel_result=None, table=None, tty_error=None):
        ans = [a % self.w.names for a in (self.ANSWERS if answers is None else answers)]
        outcome = sentinel_result or (True, sentinel.EXIT_OK, "PROCEED")
        self.tty = fx.FakeTty(ans)
        self.out, self.err = io.StringIO(), io.StringIO()

        def open_tty():
            if tty_error:
                raise tty_error
            return self.tty
        return roomnew.Deps(root=self.w.root, sealed=self.w.sealed, open_tty=open_tty, sentinel=lambda: outcome,
                            leak=roomfix.NOLEAK,
                            table=(lambda: {4242: (4000, "Python"), 4000: (1, "zsh")}) if table is None else (lambda: table),
                            pid=4242, out=self.out, err=self.err, git=support.GIT, env=self.w.env)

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

    def test_a_name_on_the_command_line_is_refused(self):
        d = self.deps()
        self.assertEqual(roomnew.run([self.w.names["alias"]], d), 2)
        self.assertNotIn(self.w.names["alias"], self.err.getvalue())
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_the_sentinel_and_the_agent_ancestor_refuse_before_anything_is_asked_or_written(self):
        d = self.deps(sentinel_result=(False, 6, "REFUSED: sandboxed"))
        self.assertEqual(roomnew.run([], d), 6)
        self.assertEqual(self.tty.shown, [])
        d = self.deps(table={4242: (4000, "Python"), 4000: (1, "claude")})
        self.assertEqual(roomnew.run([], d), 3)
        self.assertEqual(list(self.w.sealed.glob("rm_*")), [])

    def test_no_terminal_means_no_room(self):
        from bwlib import terminal
        d = self.deps(tty_error=terminal.TerminalError("no terminal. Next: run it in a terminal window"))
        self.assertEqual(roomnew.run([], d), 4)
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
