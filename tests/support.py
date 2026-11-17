"""Shared test helpers. Every temp directory contains a space (PLAN 2)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _p in (ROOT / "machinery" / "lib", ROOT / "machinery" / "vendor"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
PYTHON = sys.executable
GIT = shutil.which("git") or "/usr/bin/git"


def clean_env(tmp, extra=None):
    """An environment that cannot read the owner's real git or bw config."""
    tmp = Path(tmp)
    home = tmp / "home dir"
    home.mkdir(exist_ok=True)
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "BW_CONFIG_DIR": str(tmp / "bw config"),
        "BW_STATE_DIR": str(tmp / "bw state"),
        "LC_ALL": "C",
    }
    if extra:
        env.update(extra)
    return env


def run(cmd, cwd=None, env=None, input=None, check=False):
    return subprocess.run(
        [str(c) for c in cmd], cwd=None if cwd is None else str(cwd), env=env,
        input=input, capture_output=True, text=True, check=check,
    )


def git(cwd, *args, env=None, check=True):
    return run([GIT, *args], cwd=cwd, env=env, check=check)


def init_repo(path, env, name="jstarckey5", email="1+jstarckey5@users.noreply.github.com"):
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main", env=env)
    git(path, "config", "--local", "user.name", name, env=env)
    git(path, "config", "--local", "user.email", email, env=env)
    return path


def copy_tool_tree(dest):
    """Copy the committed tool files (not tests, not .git) into dest."""
    dest = Path(dest)
    for rel in (".githooks", "machinery"):
        src = ROOT / rel
        if src.exists():
            shutil.copytree(src, dest / rel, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "eng"))
    # `eng` (the generated wrapper) is ignored above only when it is the bin/eng file
    return dest


class TempCase(unittest.TestCase):
    """Gives each test a fresh temp directory whose path contains a space."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="bw test ")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.env = clean_env(self.tmp)
