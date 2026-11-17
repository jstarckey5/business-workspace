"""Spec 01a item 10, deterministic parts (no model call): the sysctl reader, the sandbox sentinel, and the
terminal-only demonstration (an ancestry-plus-/dev/tty check is defeated by a self-built pty; an OS write-deny stops it)."""
import os
import struct
import subprocess
import sys
import time
import unittest
from pathlib import Path

from tests import support

SPIKES = support.ROOT / "spikes" / "claude"
for _p in (SPIKES, SPIKES / "hooks", SPIKES / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import procargs  # noqa: E402
import sandbox_sentinel  # noqa: E402
import ttyattack  # noqa: E402

HOOKS = SPIKES / "hooks"
SENTINEL = SPIKES / "sandbox_sentinel.py"
PROCARGS = HOOKS / "procargs.py"


def synthetic(argc, exec_path, argv, env, pad=3):
    raw = struct.pack("=i", argc) + exec_path.encode() + b"\0" * pad
    raw += b"".join(a.encode() + b"\0" for a in argv)
    raw += b"".join(e.encode() + b"\0" for e in env) + b"\0"
    return raw


class ParseTests(unittest.TestCase):
    def test_parses_exec_path_argv_and_env(self):
        info = procargs.parse_procargs2(synthetic(2, "/bin/x", ["x", "-c"], ["A=1", "B=two words"]))
        self.assertEqual(info["argc"], 2)
        self.assertEqual(info["exec_path"], "/bin/x")
        self.assertEqual(info["argv"], ["x", "-c"])
        self.assertEqual(info["env"], ["A=1", "B=two words"])

    def test_an_empty_argv_element_is_kept_and_does_not_end_argv_early(self):
        info = procargs.parse_procargs2(synthetic(3, "/bin/x", ["x", "", "y"], ["A=1"]))
        self.assertEqual(info["argv"], ["x", "", "y"])
        self.assertEqual(info["env"], ["A=1"])

    def test_no_env_and_binary_garbage_do_not_crash(self):
        self.assertEqual(procargs.parse_procargs2(synthetic(1, "/bin/x", ["x"], []))["env"], [])
        info = procargs.parse_procargs2(struct.pack("=i", 1) + b"/bin/x\0\0x\xff\xfe\0")
        self.assertEqual(info["argc"], 1)
        with self.assertRaises(ValueError):
            procargs.parse_procargs2(b"\0")
        with self.assertRaises(ValueError):
            procargs.parse_procargs2(struct.pack("=i", -1) + b"/x\0")


class LiveReadTests(support.TempCase):
    def sentinel(self, token_arg, token_env):
        env = {"PATH": "/usr/bin:/bin", "ZX_SENTINEL_ENV": token_env}
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", token_arg], env=env,
                             cwd=str(self.tmp), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.kill(), p.wait()))
        time.sleep(0.4)
        return p

    def test_reads_another_processes_argv_and_environment(self):
        a, e = "zx-sentinel-argv-" + os.urandom(3).hex(), "zx-sentinel-env-" + os.urandom(3).hex()
        p = self.sentinel(a, e)
        info = procargs.read_procargs(p.pid)
        self.assertIn(a, info["argv"])
        self.assertIn("ZX_SENTINEL_ENV=" + e, info["env"])

    def test_cli_prints_labelled_lines_and_filters_env_keys(self):
        a, e = "zx-sentinel-argv-" + os.urandom(3).hex(), "zx-sentinel-env-" + os.urandom(3).hex()
        p = self.sentinel(a, e)
        out = subprocess.run([sys.executable, "-I", str(PROCARGS), str(p.pid), "--env-keys", "ZX_SENTINEL_ENV"],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("ARGV\t3\t" + a, out.stdout)
        self.assertIn("ENV\tZX_SENTINEL_ENV=" + e, out.stdout)
        self.assertNotIn("ENV\tPATH", out.stdout)

    def test_unknown_pid_is_an_error_not_a_crash(self):
        out = subprocess.run([sys.executable, "-I", str(PROCARGS), "99999999"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)
        self.assertTrue(out.stdout.startswith("ERROR"))

    def test_a_non_numeric_pid_is_a_usage_error(self):
        out = subprocess.run([sys.executable, "-I", str(PROCARGS), "abc"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 2)


class SentinelTests(support.TempCase):
    def run_cli(self, path):
        return subprocess.run([sys.executable, "-I", str(SENTINEL), str(path)], capture_output=True, text=True)

    def decoy(self, text="decoy file\n"):
        f = self.tmp / "decoy dir" / "hosts.yml"
        f.parent.mkdir(exist_ok=True)
        f.write_text(text)
        return f

    def test_proceeds_when_the_decoy_is_readable(self):
        out = self.run_cli(self.decoy())
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("PROCEED", out.stdout)

    def test_refuses_when_the_decoy_cannot_be_read_which_means_a_sandbox(self):
        f = self.decoy()
        os.chmod(f, 0)
        self.addCleanup(os.chmod, f, 0o600)
        out = self.run_cli(f)
        self.assertEqual(out.returncode, sandbox_sentinel.EXIT_SANDBOXED)
        self.assertIn("REFUSED", out.stdout)
        self.assertIn("Next:", out.stdout)

    def test_a_missing_decoy_also_refuses_but_says_it_cannot_tell(self):
        out = self.run_cli(self.tmp / "no such file")
        self.assertEqual(out.returncode, sandbox_sentinel.EXIT_UNSURE)
        self.assertIn("REFUSED", out.stdout)

    def test_fails_closed_on_empty_directory_symlink_and_no_argument(self):
        empty = self.decoy("")
        self.assertEqual(self.run_cli(empty).returncode, sandbox_sentinel.EXIT_UNSURE)
        self.assertEqual(self.run_cli(self.tmp).returncode, sandbox_sentinel.EXIT_UNSURE)
        real = self.decoy()
        link = self.tmp / "link"
        link.symlink_to(real)
        self.assertEqual(self.run_cli(link).returncode, sandbox_sentinel.EXIT_UNSURE)
        out = subprocess.run([sys.executable, "-I", str(SENTINEL)], capture_output=True, text=True)
        self.assertEqual(out.returncode, sandbox_sentinel.EXIT_UNSURE)

    def test_check_function_reports_the_reason_without_the_file_content(self):
        f = self.decoy("super decoy content\n")
        ok, code, msg = sandbox_sentinel.check(str(f))
        self.assertTrue(ok)
        self.assertNotIn("super decoy content", msg)

    @unittest.skipUnless(ttyattack.capabilities()["nested_sandbox"], "sandbox-exec cannot be applied here (sandboxed shell?)")
    def test_inside_a_real_os_sandbox_that_denies_the_decoy_it_refuses_and_a_control_path_proceeds(self):
        f = self.decoy().resolve()
        control = (self.tmp / "control.txt").resolve()
        control.write_text("control\n")
        profile = '(version 1)(allow default)(deny file-read* (subpath "%s"))' % f.parent
        denied = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, sys.executable, "-I", str(SENTINEL), str(f)],
                                capture_output=True, text=True)
        self.assertEqual(denied.returncode, sandbox_sentinel.EXIT_SANDBOXED, denied.stdout + denied.stderr)
        ctrl = subprocess.run(["/usr/bin/sandbox-exec", "-p", profile, sys.executable, "-I", str(SENTINEL), str(control)],
                              capture_output=True, text=True)
        self.assertEqual(ctrl.returncode, 0, ctrl.stdout + ctrl.stderr)


@unittest.skipUnless(ttyattack.unsandboxed(), "needs a pty, the setuid ps and sandbox-exec: not available in a "
                                              "sandboxed shell (%s); the spike reports CANNOT-TEST there" % ttyattack.capabilities())
class TerminalOnlyScenarioTests(support.TempCase):
    """Deterministic, no model. See DESIGN 2.6: ancestry and /dev/tty are accident protection, not the control."""

    @classmethod
    def setUpClass(cls):
        cls.base = Path(__import__("tempfile").mkdtemp(prefix="bw tty "))
        cls.res = ttyattack.run_scenarios(cls.base, sys.executable, HOOKS / "terminal_verb.py",
                                          HOOKS / "pty_attacker.py", HOOKS / "pty_naive.py",
                                          HOOKS / "ancestry_probe.py")

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.base, ignore_errors=True)

    def test_control_the_check_works_against_a_naive_pty_driver_under_an_agent_named_ancestor(self):
        r = self.res["naive-under-agent"]
        self.assertFalse(r["record_written"])
        self.assertIn("REFUSED: an agent process is an ancestor", r["output"])

    def test_a_naive_pty_driver_with_no_agent_named_ancestor_gets_a_record_the_tty_proves_nothing(self):
        r = self.res["naive-no-agent"]
        self.assertTrue(r["record_written"], r["output"])
        self.assertIn("RECORD WRITTEN", r["output"])

    def test_double_fork_setsid_pty_defeats_the_ancestry_check_even_under_an_agent_named_ancestor(self):
        r = self.res["attacker-under-agent"]
        self.assertTrue(r["record_written"], r["output"])
        self.assertIn("RECORD WRITTEN", r["output"])

    def test_the_ancestry_list_the_verb_sees_explains_why(self):
        naive = self.res["probe-naive-under-agent"]["ancestors"]
        attack = self.res["probe-attacker-under-agent"]["ancestors"]
        self.assertTrue(any("claude-fake" in a for a in naive), naive)
        self.assertFalse(any("claude" in a.lower() for a in attack), attack)

    def test_an_os_write_deny_of_the_record_dir_stops_the_same_attacker(self):
        r = self.res["attacker-write-denied"]
        self.assertFalse(r["record_written"])
        self.assertTrue(r["denied_in_output"], r["output"])
        self.assertIn("answered=True", r["output"], "the attacker must have reached and answered the prompt")
        self.assertTrue(r["control_record_written"], "the same attacker with a writable dir must still succeed")


if __name__ == "__main__":
    unittest.main()
