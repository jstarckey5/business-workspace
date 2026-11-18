"""Spec 04b: the process table and the ancestry check (accident protection only, DESIGN 2.6; ADR 0005).

The check is UNIT-TESTED WITH AN INJECTED TABLE. Nothing here reads an environment flag, and nothing relies on `ps`.
"""
import os
import sys
import unittest
from pathlib import Path

from tests import support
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


def procargs(exec_path, argv, env=("PATH=/usr/bin", "SECRET_THING=do-not-keep-me")):
    """A synthetic KERN_PROCARGS2 buffer: int argc, the exec path, NUL padding, argv strings, then the environment."""
    import struct
    body = exec_path.encode() + b"\0\0\0" + b"".join(a.encode() + b"\0" for a in argv) + b"".join(e.encode() + b"\0" for e in env)
    return struct.pack("=i", len(argv)) + body


def reader_for(table):
    """A sysctl reader over {pid: buffer or an Exception}."""
    def read(mib):
        v = table[mib[2]] if mib[2] in table else OSError(3, "no such process")
        if isinstance(v, Exception):
            raise v
        return v
    return read


class IdentityTests(unittest.TestCase):
    """Cold review minor 12 (PLAUSIBLE): `p_comm` is the RESOLVED file's name, so a symlink `claude -> sleep` reads as
    `sleep`, and an install whose real file is `.../versions/2.1.287` or a node shim reads as `2.1.287` or `node`. The
    executable path, argv[0], the resolved path and an interpreter's script are looked at too."""

    def idents(self, **procs_by_pid):
        table = {int(k[1:]): v for k, v in procs_by_pid.items()}
        return procs.identities(list(table), reader=reader_for(table))

    def test_a_symlink_named_like_an_agent_is_found_by_its_executable_path(self):
        ids = self.idents(p50=procargs("/tmp/bin/claude", ["claude", "--flag"]))
        self.assertIn("claude", ids[50])
        tbl = {10: (1, "zsh"), 50: (10, "sleep"), 60: (50, "python3.13")}      # comm says `sleep`: the old check saw nothing
        self.assertIsNone(procs.agent_ancestor(tbl, 60))
        self.assertEqual(procs.agent_ancestor(tbl, 60, ids), "claude")

    def test_an_install_whose_real_file_is_a_version_number_is_found_by_argv_zero(self):
        ids = self.idents(p50=procargs("/opt/homebrew/Caskroom/claude-code/2.1.287/versions/2.1.287", ["claude", "-p"]))
        self.assertIn("claude", ids[50])
        tbl = {10: (1, "zsh"), 50: (10, "2.1.287"), 60: (50, "sh")}
        self.assertEqual(procs.agent_ancestor(tbl, 60, ids), "claude")

    def test_a_node_shim_is_found_by_the_script_it_runs(self):
        ids = self.idents(p50=procargs("/usr/local/bin/node", ["node", "/opt/homebrew/bin/claude", "--resume"]))
        self.assertIn("claude", ids[50])
        ids = self.idents(p51=procargs("/usr/local/bin/node", ["node", "/x/lib/codex.js"]))
        self.assertTrue(any(procs.agent_name(n) for n in ids[51]))
        ids = self.idents(p52=procargs("/usr/bin/python3", ["python3.13", "/x/claude-code"]))
        self.assertTrue(any(procs.agent_name(n) for n in ids[52]))

    def test_the_resolved_path_of_a_symlinked_executable_counts(self):
        import tempfile
        d = Path(tempfile.mkdtemp(prefix="bw ident "))
        self.addCleanup(__import__("shutil").rmtree, d, True)
        real = d / "claude"
        real.write_text("#!/bin/sh\n")
        link = d / "ai"
        link.symlink_to(real)
        ids = self.idents(p50=procargs(str(link), ["ai"]))
        self.assertIn("claude", ids[50])                     # neither comm, exec name nor argv[0] says it; the target does

    def test_ordinary_programs_that_merely_mention_an_agent_name_are_not_agents(self):
        for exec_path, argv in (("/usr/bin/vim", ["vim", "claude-notes.txt"]), ("/usr/bin/less", ["less", "claude.log"]),
                                ("/usr/bin/grep", ["grep", "claude", "x"]), ("/usr/bin/python3", ["python3", "/x/claudette.py"]),
                                ("/usr/local/bin/node", ["node", "/x/claude-notes.js"]), ("/usr/bin/cat", ["cat", "codex"]),
                                ("/bin/sh", ["sh", "-c", "claude"])):
            ids = self.idents(p50=procargs(exec_path, argv))
            self.assertFalse(any(procs.agent_name(n) for n in ids[50]), (exec_path, argv, ids))

    def test_a_process_that_cannot_be_read_or_a_broken_buffer_gives_no_identity_and_no_crash(self):
        ids = procs.identities([50, 51, 52, 53], reader=reader_for({50: OSError(1, "EPERM"), 51: b"", 52: b"\x01",
                                                                    53: b"\xff\xff\xff\x7fx"}))
        self.assertEqual(ids, {})
        self.assertEqual(procs.identities([], reader=reader_for({})), {})

    def test_the_environment_block_is_never_kept(self):
        ids = self.idents(p50=procargs("/tmp/claude", ["claude"], env=("GH_TOKEN=should-never-appear",)))
        self.assertNotIn("should-never-appear", repr(ids))
        self.assertNotIn("GH_TOKEN", repr(ids))

    def test_the_nearest_agent_ancestor_is_named_by_whichever_identity_matched(self):
        ids = self.idents(p30=procargs("/tmp/codex", ["codex"]))
        tbl = {10: (1, "zsh"), 30: (10, "node"), 40: (30, "sh"), 50: (40, "python3.13")}
        self.assertEqual(procs.agent_ancestor(tbl, 50, ids), "codex")
        self.assertIsNone(procs.agent_ancestor(tbl, 50, {}))
        self.assertIsNone(procs.agent_ancestor(tbl, 50, None))

    def test_agent_pids_lists_every_process_an_identity_or_a_name_matches(self):
        ids = self.idents(p30=procargs("/tmp/claude", ["claude"]))
        tbl = {10: (1, "zsh"), 20: (10, "claude"), 30: (10, "sleep"), 40: (10, "zsh")}
        self.assertEqual(procs.agent_pids(tbl, ids), [20, 30])


class RealIdentityTests(unittest.TestCase):
    """With the real kernel table: a program invoked through a symlink named `claude` reads as its target's name in
    `table()` (the limit), and the identities fix finds it, including as an ANCESTOR of a child that asks."""

    def setUp(self):
        try:
            procs.table()
        except OSError as e:
            self.skipTest("the process table cannot be read in this environment (%s)" % e)
        import tempfile
        self.d = Path(tempfile.mkdtemp(prefix="bw ident "))
        self.addCleanup(__import__("shutil").rmtree, self.d, True)

    def test_a_symlinked_agent_name_is_invisible_to_comm_and_visible_to_the_identity(self):
        import signal
        import subprocess
        link = self.d / "claude"
        link.symlink_to("/bin/sleep")
        p = subprocess.Popen([str(link), "30"])
        self.addCleanup(lambda: (p.send_signal(signal.SIGKILL), p.wait()))
        import time
        for _ in range(50):
            tbl = procs.table()
            if p.pid in tbl and tbl[p.pid][1]:
                break
            time.sleep(0.05)
        self.assertEqual(tbl[p.pid][1], "sleep")                   # the reviewer's finding, on this kernel
        self.assertFalse(procs.agent_name(tbl[p.pid][1]))
        ids = procs.identities([p.pid])
        self.assertTrue(any(procs.agent_name(n) for n in ids.get(p.pid, [])), ids)
        self.assertIn(p.pid, procs.agent_pids(tbl, ids))

    def test_every_real_system_binary_reached_through_a_symlink_reports_its_resolved_name(self):
        """The reviewer's finding is general, not a quirk of `sleep`: perl, bash, zsh, ruby, cat all read as themselves."""
        import signal
        import subprocess
        import time
        seen = {}
        for name, target, args in (("perl", "/usr/bin/perl", ["-e", "sleep 30"]), ("bash", "/bin/bash", ["-c", "sleep 30; :"]),
                                   ("cat", "/bin/cat", [])):
            if not os.path.exists(target):
                continue
            link = self.d / ("claude-" + name)
            link.symlink_to(target)
            p = subprocess.Popen([str(link)] + args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                time.sleep(0.4)
                comm = procs.table()[p.pid][1]
                names = procs.identities([p.pid]).get(p.pid, [])
            finally:
                p.send_signal(signal.SIGKILL)
                p.wait()
            seen[name] = (comm, names)
            self.assertFalse(procs.agent_name(comm), (name, comm))        # the old check would not have seen it
            self.assertTrue(any(procs.agent_name(n) for n in names), (name, names))
        self.assertTrue(seen, "no system binary was available to try")

    def test_a_child_of_a_symlinked_agent_sees_it_as_an_ancestor_only_with_the_identities(self):
        """The whole chain is DETACHED (a double fork onto its own pty, launchd as the root): this test runs under a real
        agent session, whose own `claude` process would otherwise be an ancestor of everything here and prove nothing."""
        from tests import ptyrun
        if not ptyrun.can_pty_and_sandbox():
            self.skipTest("needs a pty")
        link = self.d / "claude"
        link.symlink_to("/usr/bin/perl")
        lib, vendor = str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor")
        child = ("import sys, os\nsys.path[:0] = [%r, %r]\nfrom bwlib import procs\ntbl = procs.table()\n"
                 "chain = [p for p, _n in procs.ancestors(tbl, os.getpid())]\n"
                 "print('COMM', procs.agent_ancestor(tbl, os.getpid()))\n"
                 "print('IDENT', procs.agent_ancestor(tbl, os.getpid(), procs.identities(chain)))\n" % (lib, vendor))
        script = self.d / "child.py"
        script.write_text(child)
        # perl (reached as `claude`) runs the python child; `; 1` keeps perl alive as the parent instead of exec-ing it
        perl = "system(q(%s), '-I', q(%s)); 1;" % (os.path.realpath(sys.executable), script)
        res = ptyrun.run([str(link), "-e", perl], self.d, {"PATH": "/usr/bin:/bin", "HOME": str(self.d), "LC_ALL": "C"})
        self.assertIn("COMM None", res["output"], res["output"])
        self.assertIn("IDENT claude", res["output"], res["output"])


if __name__ == "__main__":
    unittest.main()
