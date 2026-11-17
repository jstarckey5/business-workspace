"""Spec 01a item 5(b): the pre-launch directory check (prototype) refuses to start `claude` in a directory that
contains `.claude` or `.codex`. A COUNTING SHIM stands in for `claude` (it appends one line to a counter file),
so "zero spawns when planted, one when clean" is checked deterministically with no model call.

Planted fixtures are built at run time in temp directories whose names contain a space (PLAN 2)."""
import importlib.util
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests import support

PROTO = support.ROOT / "spikes" / "claude" / "prelaunch_proto.py"


def load():
    spec = importlib.util.spec_from_file_location("prelaunch_proto", str(PROTO))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.mod = load()
        self.tmp = Path(tempfile.mkdtemp(prefix="bw prelaunch "))
        self.addCleanup(self.rmtree)
        self.counter = self.tmp / "spawn counter.txt"
        self.shim = self.tmp / "shim bin" / "claude"
        self.shim.parent.mkdir()
        # the shim records one line per spawn: its working directory and its arguments
        self.shim.write_text('#!/bin/sh\nprintf "%%s|%%s\\n" "$(pwd -P)" "$*" >> "%s"\nexit "${SHIM_RC:-0}"\n'
                             % self.counter)
        self.shim.chmod(0o755)
        self.target = self.tmp / "target dir"
        self.target.mkdir()

    def rmtree(self):
        for p in self.tmp.rglob("*"):
            try:
                if p.is_dir() and not p.is_symlink():
                    p.chmod(0o755)
            except OSError:
                pass
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def spawns(self):
        return len(self.counter.read_text().splitlines()) if self.counter.exists() else 0

    def go(self, target=None, args=("-p", "hi"), claude=None):
        return self.mod.launch(str(target if target is not None else self.target),
                               str(claude or self.shim), list(args))


class CleanDirectory(Base):
    def test_clean_directory_spawns_exactly_once(self):
        rc = self.go()
        self.assertEqual(rc, 0)
        self.assertEqual(self.spawns(), 1)

    def test_clean_launch_runs_in_the_checked_directory_and_passes_args(self):
        self.go(args=("-p", "hello world"))
        cwd, args = self.counter.read_text().strip().split("|", 1)
        self.assertEqual(cwd, os.path.realpath(self.target))
        self.assertEqual(args, "-p hello world")

    def test_child_exit_code_is_propagated(self):
        os.environ["SHIM_RC"] = "7"
        self.addCleanup(os.environ.pop, "SHIM_RC", None)
        self.assertEqual(self.go(), 7)
        self.assertEqual(self.spawns(), 1)

    def test_path_with_a_space_is_clean_and_launches(self):
        self.assertIn(" ", str(self.target))
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.spawns(), 1)

    def test_lookalike_names_are_not_refused(self):
        for name in (".claudex", "claude", ".claude.bak", ".codexrc", "x.claude", ".claud"):
            (self.target / name).mkdir()
        (self.target / ".agents").mkdir()
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.spawns(), 1)

    def test_a_nested_dot_claude_is_not_what_claude_loads_and_is_not_refused(self):
        (self.target / "sub" / ".claude").mkdir(parents=True)
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.spawns(), 1)

    def test_an_ancestors_dot_claude_is_not_refused_because_claude_does_not_load_it(self):
        # spike s05a2: a .claude/settings.json at the root of the PARENT git repo was not loaded when claude was
        # launched in a subdirectory. The workspace root legitimately has .claude; a room below it must still launch.
        (self.tmp / ".claude").mkdir()
        (self.tmp / ".codex").mkdir()
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.spawns(), 1)

    def test_symlink_to_a_clean_directory_launches_in_the_real_directory(self):
        link = self.tmp / "link to target"
        link.symlink_to(self.target)
        self.assertEqual(self.go(target=link), 0)
        self.assertEqual(self.spawns(), 1)
        cwd = self.counter.read_text().split("|", 1)[0]
        self.assertEqual(cwd, os.path.realpath(self.target))


class PlantedDirectory(Base):
    def assert_refused(self, rc=None):
        rc = self.go() if rc is None else rc
        self.assertEqual(rc, self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0, "claude must not be spawned at all")
        self.assertFalse(self.counter.exists())

    def test_dot_claude_directory_with_settings_refuses_and_spawns_zero(self):
        (self.target / ".claude").mkdir()
        (self.target / ".claude" / "settings.json").write_text("{}\n")
        self.assert_refused()

    def test_dot_codex_directory_refuses_and_spawns_zero(self):
        (self.target / ".codex").mkdir()
        (self.target / ".codex" / "config.toml").write_text("# x\n")
        self.assert_refused()

    def test_empty_dot_claude_directory_refuses(self):
        (self.target / ".claude").mkdir()
        self.assert_refused()

    def test_a_file_named_dot_claude_refuses(self):
        (self.target / ".claude").write_text("not a directory\n")
        self.assert_refused()

    def test_a_file_named_dot_codex_refuses(self):
        (self.target / ".codex").write_text("x\n")
        self.assert_refused()

    def test_symlinked_dot_claude_to_a_clean_directory_refuses(self):
        elsewhere = self.tmp / "elsewhere dir"
        elsewhere.mkdir()
        (self.target / ".claude").symlink_to(elsewhere)
        self.assert_refused()

    def test_symlinked_dot_claude_to_a_file_refuses(self):
        f = self.tmp / "some file"
        f.write_text("x\n")
        (self.target / ".claude").symlink_to(f)
        self.assert_refused()

    def test_dangling_symlinked_dot_claude_refuses(self):
        (self.target / ".claude").symlink_to(self.tmp / "does not exist")
        self.assertFalse((self.target / ".claude").exists())  # the link is dangling
        self.assert_refused()

    def test_symlinked_dot_codex_refuses(self):
        (self.target / ".codex").symlink_to(self.tmp)
        self.assert_refused()

    def test_case_variants_refuse_because_the_volume_may_be_case_insensitive(self):
        for name in (".CLAUDE", ".Codex"):
            (self.target / name).mkdir()
            self.assert_refused()
            (self.target / name).rmdir()
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.spawns(), 1)

    def test_target_that_is_a_symlink_to_a_planted_directory_refuses(self):
        (self.target / ".claude").mkdir()
        link = self.tmp / "link to planted"
        link.symlink_to(self.target)
        self.assert_refused(self.go(target=link))

    def test_the_planted_entry_is_never_opened_or_followed(self):
        # a directory with no permissions at all: the check must refuse on the NAME, not by reading inside
        locked = self.target / ".claude"
        locked.mkdir()
        locked.chmod(0)
        self.assert_refused()
        locked.chmod(0o755)

    def test_both_planted_refuses_and_names_both(self):
        (self.target / ".claude").mkdir()
        (self.target / ".codex").mkdir()
        self.assertEqual(self.mod.find_planted(str(self.target)), [".claude", ".codex"])
        self.assert_refused()

    def test_refusal_message_names_the_entry_and_a_next_step_but_no_contents(self):
        (self.target / ".claude").mkdir()
        (self.target / ".claude" / "settings.json").write_text('{"secret-looking": "zz-marker-9"}\n')
        import contextlib
        import io
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.go()
        msg = err.getvalue()
        self.assertIn(".claude", msg)
        self.assertIn("Next:", msg)
        self.assertNotIn("zz-marker-9", msg)


class FailClosed(Base):
    def test_missing_directory_refuses_with_zero_spawns(self):
        self.assertEqual(self.go(target=self.tmp / "no such dir"), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_a_file_instead_of_a_directory_refuses(self):
        f = self.tmp / "a file"
        f.write_text("x\n")
        self.assertEqual(self.go(target=f), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_empty_directory_argument_refuses(self):
        self.assertEqual(self.go(target=""), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_unreadable_directory_refuses_rather_than_assuming_clean(self):
        self.target.chmod(0)
        self.addCleanup(self.target.chmod, 0o755)
        self.assertEqual(self.go(), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_relative_claude_path_refuses_and_never_consults_PATH(self):
        self.assertEqual(self.go(claude="claude"), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_missing_claude_binary_refuses_cleanly(self):
        self.assertEqual(self.go(claude=self.tmp / "nope" / "claude"), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_non_executable_claude_refuses_cleanly(self):
        self.shim.chmod(0o644)
        self.assertEqual(self.go(), self.mod.EXIT_REFUSED)
        self.assertEqual(self.spawns(), 0)

    def test_find_planted_on_a_missing_directory_raises(self):
        with self.assertRaises(self.mod.Refused):
            self.mod.find_planted(str(self.tmp / "no such dir"))


class CommandLine(Base):
    def run_cli(self, *argv):
        return subprocess.run([support.PYTHON, "-I", str(PROTO), *argv], capture_output=True, text=True,
                              env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})

    def test_cli_planted_exits_refused_and_spawns_zero(self):
        (self.target / ".codex").mkdir()
        p = self.run_cli("--claude", str(self.shim), str(self.target), "--", "-p", "hi")
        self.assertEqual(p.returncode, self.mod.EXIT_REFUSED)
        self.assertIn(".codex", p.stderr)
        self.assertEqual(self.spawns(), 0)

    def test_cli_clean_spawns_once_with_the_args_after_double_dash(self):
        p = self.run_cli("--claude", str(self.shim), str(self.target), "--", "-p", "hi there")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(self.spawns(), 1)
        self.assertTrue(self.counter.read_text().strip().endswith("|-p hi there"))

    def test_cli_with_no_directory_is_a_usage_error_and_spawns_nothing(self):
        p = self.run_cli("--claude", str(self.shim))
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.spawns(), 0)

    def test_the_prototype_imports_nothing_outside_the_standard_library(self):
        text = PROTO.read_text()
        for line in text.splitlines():
            if line.startswith(("import ", "from ")):
                self.assertNotIn("bwlib", line)
                self.assertNotIn("harness", line)


if __name__ == "__main__":
    unittest.main()
