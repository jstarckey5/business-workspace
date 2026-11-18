"""Spec 04b: the process table and the ancestry check (accident protection only, DESIGN 2.6; ADR 0005).

The check is UNIT-TESTED WITH AN INJECTED TABLE. Nothing here reads an environment flag, and nothing relies on `ps`.
"""
import os
import unittest

from bwlib import procs

# {pid: (ppid, process name)}
HUMAN = {100: (90, "Python"), 90: (80, "zsh"), 80: (70, "login"), 70: (1, "Terminal"), 1: (0, "launchd")}
UNDER_CLAUDE = {100: (90, "Python"), 90: (80, "zsh"), 80: (70, "claude"), 70: (1, "Code Helper"), 1: (0, "launchd")}


class AncestryTests(unittest.TestCase):
    def test_a_human_terminal_chain_has_no_agent(self):
        self.assertIsNone(procs.agent_ancestor(HUMAN, 100))

    def test_claude_anywhere_up_the_chain_is_found(self):
        self.assertEqual(procs.agent_ancestor(UNDER_CLAUDE, 100), "claude")

    def test_codex_is_found_and_matching_is_by_name_not_case(self):
        t = {5: (4, "python3.13"), 4: (3, "CODEX"), 3: (1, "zsh")}
        self.assertEqual(procs.agent_ancestor(t, 5), "CODEX")

    def test_helper_names_that_start_with_an_agent_name_count(self):
        t = {5: (4, "sh"), 4: (3, "claude-code"), 3: (1, "x")}
        self.assertEqual(procs.agent_ancestor(t, 5), "claude-code")
        t = {5: (4, "sh"), 4: (3, "Codex Helper"), 3: (1, "x")}
        self.assertEqual(procs.agent_ancestor(t, 5), "Codex Helper")

    def test_a_longer_word_that_merely_contains_the_name_is_not_an_agent(self):
        t = {5: (4, "sh"), 4: (3, "claudette"), 3: (1, "x")}
        self.assertIsNone(procs.agent_ancestor(t, 5))

    def test_the_process_itself_is_not_its_own_ancestor(self):
        t = {5: (4, "claude"), 4: (1, "zsh")}
        self.assertIsNone(procs.agent_ancestor(t, 5))

    def test_a_pinned_path_is_not_needed_only_the_name(self):
        t = {5: (4, "sh"), 4: (3, "claude"), 3: (1, "x")}  # wherever the binary lives, the name is what the kernel gives
        self.assertEqual(procs.agent_ancestor(t, 5), "claude")

    def test_after_a_double_fork_and_setsid_the_agent_is_invisible(self):
        """The reason this check is cosmetic: an attacker's process is re-parented to launchd (ADR 0005)."""
        t = {5: (1, "Python"), 1: (0, "launchd"), 70: (1, "claude")}
        self.assertIsNone(procs.agent_ancestor(t, 5))

    def test_a_cycle_in_the_table_terminates(self):
        t = {5: (4, "a"), 4: (5, "b")}
        self.assertIsNone(procs.agent_ancestor(t, 5))

    def test_a_missing_parent_entry_stops_the_walk(self):
        t = {5: (4, "a")}
        self.assertEqual(procs.ancestors(t, 5), [])

    def test_ancestors_lists_pid_and_name_nearest_first(self):
        self.assertEqual(procs.ancestors(HUMAN, 100), [(90, "zsh"), (80, "login"), (70, "Terminal")])

    def test_depth_is_bounded(self):
        t = {i: (i - 1, "x") for i in range(2, 500)}
        self.assertLessEqual(len(procs.ancestors(t, 499)), procs.MAX_DEPTH)


class RealTableTests(unittest.TestCase):
    def test_the_real_table_sees_this_process_with_its_real_parent(self):
        try:
            t = procs.table()
        except OSError as e:
            self.skipTest("the process table cannot be read in this environment (%s)" % e)
        self.assertEqual(t[os.getpid()][0], os.getppid())
        self.assertTrue(t[os.getpid()][1])

    def test_a_table_whose_layout_does_not_match_is_refused_not_trusted(self):
        """If the kernel record layout ever differs, our own entry would not match: say so instead of guessing."""
        def bad_reader(mib):
            raw = bytearray(procs.KINFO_SIZE)
            raw[40:44] = (os.getpid()).to_bytes(4, "little")
            raw[560:564] = (os.getppid() + 12345).to_bytes(4, "little")
            return bytes(raw)
        with self.assertRaises(OSError):
            procs.table(reader=bad_reader)


if __name__ == "__main__":
    unittest.main()
