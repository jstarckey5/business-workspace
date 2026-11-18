"""Spec 04b / W16 (unit part): every human-act verb runs the checks in order, and every refusal writes NOTHING.

Order: sandbox sentinel, then ancestry (accident protection, an INJECTED process table), then the form's own
validation, then the typed challenge on /dev/tty, then the record. Accident protection plus two-developer review (CR-20,
DESIGN 2.6): the ancestry check and the sentinel are never relied on as a seal; under the opt-in `enforce: os` the OS write-deny
adds one (tests/integration/test_w16_writedeny.py, `BW_KERNEL_TESTS=1`)."""
import unittest

from tests import support, approvefix as fx
from bwlib import approve, sentinel, terminal

AGENT_CHAIN = {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (2000, "claude"), 2000: (1, "Code Helper")}


class GuardTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.argv = ["--to", str(self.w.room), "--attest", "G1", "nothing else is missing"]
        self.before = self.w.tree(self.w.room)

    def assertNothingHappened(self, rc, code):
        self.assertEqual(rc, code)
        self.assertEqual(self.w.tree(self.w.room), self.before)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_a_sandboxed_run_refuses_before_anything_else(self):
        rc = self.w.run(self.argv, sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED: looks sandboxed. Next: x"))
        self.assertNothingHappened(rc, sentinel.EXIT_SANDBOXED)
        self.assertEqual(self.w.calls, ["sentinel"])  # not even the process table was read
        self.assertEqual(self.w.opened, 0)
        self.assertIn("sandboxed", self.w.err.getvalue())

    def test_nothing_in_the_config_directory_is_read_before_the_sentinel_passes(self):
        deps = self.w.deps(sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED: looks sandboxed. Next: x"))
        self.assertIsNone(deps.git)  # the git path comes from the tools file, which is read only after the guard
        approve.run(self.argv, deps)
        self.assertIsNone(deps.git)

    def test_a_sentinel_that_cannot_tell_refuses_too(self):
        rc = self.w.run(self.argv, sentinel_result=(False, sentinel.EXIT_UNSURE, "REFUSED: cannot tell. Next: x"))
        self.assertNothingHappened(rc, sentinel.EXIT_UNSURE)
        self.assertEqual(self.w.opened, 0)

    def test_an_agent_ancestor_refuses_before_the_terminal_is_opened(self):
        rc = self.w.run(self.argv, table=AGENT_CHAIN)
        self.assertNothingHappened(rc, approve.EXIT_AGENT)
        self.assertEqual(self.w.calls, ["sentinel", "table"])
        self.assertEqual(self.w.opened, 0)
        self.assertIn("Next:", self.w.err.getvalue())

    def test_an_agent_known_only_by_its_executable_identity_is_refused_too(self):
        """Cold review minor 12: p_comm is the RESOLVED file's name, so an agent reached through a symlink, a version-numbered
        real file or a node shim has an innocent-looking name. The identities (path, argv[0], resolved path, script) count."""
        benign = {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (2000, "sleep"), 2000: (1, "launchd")}
        rc = self.w.run(self.argv, table=benign, idents={3000: ["claude", "sleep"]})
        self.assertNothingHappened(rc, approve.EXIT_AGENT)
        self.assertEqual(self.w.opened, 0)
        self.assertNotRegex(self.w.err.getvalue(), r"\b(2000|3000|4000|4242)\b")

    def test_identities_are_read_only_for_the_ancestors_and_only_after_the_sentinel_and_the_table(self):
        self.w.run(self.argv, answers=[fx.digest_prefix()])
        self.assertEqual(self.w.calls[:3], ["sentinel", "table", "idents"])
        self.assertEqual(self.w.idents_asked, [[4000, 3000]])             # the ancestors of 4242, never the whole table
        self.w.calls.clear()
        self.w.run(self.argv, sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED. Next: x"))
        self.assertEqual(self.w.calls, ["sentinel"])                      # a sandboxed run reads nothing else

    def test_other_verbs_that_share_the_guard_with_their_own_deps_work_without_an_idents_field(self):
        """`eng new`, the admin pieces and the CRM erase verb call `approve._guard` with their own Deps objects. Without an
        `idents` field, executable identities are read ONLY with the real process table, never with an injected one (the
        fake pids of a test could be real pids on the machine)."""
        import io
        import types
        from unittest import mock
        from bwlib import procs
        asked = []
        benign = {4242: (4000, "Python"), 4000: (1, "zsh")}

        def deps(table):
            return types.SimpleNamespace(sentinel=lambda: (True, sentinel.EXIT_OK, "PROCEED"), table=table, pid=4242,
                                         out=io.StringIO(), err=io.StringIO())
        with mock.patch.object(procs, "identities", lambda pids: asked.append(list(pids)) or {}):
            self.assertIsNone(approve._guard(deps(lambda: benign)))              # an injected table: nothing real is read
            self.assertEqual(asked, [])
            with mock.patch.object(procs, "table", lambda: benign):
                self.assertIsNone(approve._guard(deps(procs.table)))              # the real-table path reads the ancestors
            self.assertEqual(asked, [[4000]])
        with mock.patch.object(procs, "identities", lambda pids: {4000: ["codex"]}):
            with mock.patch.object(procs, "table", lambda: benign):
                self.assertEqual(approve._guard(deps(procs.table)), approve.EXIT_AGENT)

    def test_an_identity_that_matches_nothing_does_not_refuse(self):
        rc = self.w.run(self.argv, answers=[fx.digest_prefix()], idents={4000: ["zsh"], 3000: ["Terminal"]})
        self.assertEqual(rc, 0)

    def test_an_identity_reader_that_fails_is_accident_protection_failing_open_with_a_note(self):
        deps = self.w.deps(answers=[fx.digest_prefix()])
        deps.idents = lambda pids: (_ for _ in ()).throw(OSError("denied"))
        rc = approve.run(self.argv, deps)
        self.assertEqual(rc, 0)
        self.assertIn("ancestry", self.w.err.getvalue().lower())

    def test_the_agent_message_names_no_process_id_or_path(self):
        self.w.run(self.argv, table=AGENT_CHAIN)
        self.assertNotRegex(self.w.err.getvalue(), r"\b(2000|3000|4000|4242)\b")

    def test_an_unreadable_process_table_warns_and_continues_because_it_is_only_accident_protection(self):
        rc = self.w.run(self.argv, table=OSError("no table"), answers=[fx.digest_prefix()])
        self.assertEqual(rc, 0)
        self.assertIn("ancestry", self.w.err.getvalue().lower())

    def test_no_terminal_refuses(self):
        rc = self.w.run(self.argv, tty_error=terminal.TerminalError("no controlling terminal. Next: run it yourself"))
        self.assertNothingHappened(rc, approve.EXIT_NO_TTY)

    def test_a_wrong_typed_answer_refuses(self):
        rc = self.w.run(self.argv, answers=["deadbeef"])
        self.assertNothingHappened(rc, approve.EXIT_NOT_CONFIRMED)

    def test_an_empty_answer_and_end_of_input_refuse(self):
        self.assertNothingHappened(self.w.run(self.argv, answers=[""]), approve.EXIT_NOT_CONFIRMED)
        self.assertNothingHappened(self.w.run(self.argv, answers=[]), approve.EXIT_NO_TTY)

    def test_the_checks_run_in_order(self):
        order = []
        w = self.w
        deps = w.deps(answers=[fx.digest_prefix()])
        real_sent, real_table, real_open = deps.sentinel, deps.table, deps.open_tty
        deps.sentinel = lambda: (order.append("sentinel"), real_sent())[1]
        deps.table = lambda: (order.append("table"), real_table())[1]
        deps.open_tty = lambda: (order.append("tty"), real_open())[1]
        self.assertEqual(approve.run(self.argv, deps), 0)
        self.assertEqual(order, ["sentinel", "table", "tty"])

    def test_there_is_no_option_to_move_the_sentinel_or_skip_a_check(self):
        for opt in (["--sentinel", "/tmp/x"], ["--no-sentinel"], ["--yes"], ["--force"], ["--skip-checks"]):
            rc = self.w.run(opt + self.argv)
            self.assertEqual(rc, approve.EXIT_USAGE, opt)
        self.assertEqual(self.w.records(self.w.room, "approval"), [])

    def test_the_listing_form_also_runs_the_sentinel(self):
        rc = self.w.run(["--to", str(self.w.room)], sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED. Next: x"))
        self.assertEqual(rc, sentinel.EXIT_SANDBOXED)


if __name__ == "__main__":
    unittest.main()
