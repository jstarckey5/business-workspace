"""Shared test helpers. Every temp directory contains a space (PLAN 2)."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True  # never leave __pycache__ in the control plane (the pin refuses it)
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")  # ... and neither may a child process of a test (tests/ and spikes/ are pinned now)
for _p in (ROOT / "machinery" / "lib", ROOT / "machinery" / "vendor"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
PYTHON = sys.executable
GIT = shutil.which("git") or "/usr/bin/git"


def clean_env(tmp, extra=None):
    """An environment that cannot read the owner's real git or bw config."""
    tmp = Path(tmp)
    home = tmp / "home dir"
    home.mkdir(parents=True, exist_ok=True)
    env = {
        "HOME": str(home),
        "PATH": "/usr/bin:/bin",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "BW_CONFIG_DIR": str(tmp / "bw config"),
        "BW_STATE_DIR": str(tmp / "bw state"),
        "LC_ALL": "C",
        "PYTHONDONTWRITEBYTECODE": "1",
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


FAKE_GH = """#!/bin/bash
# fake gh for tests: answers only `gh api user --jq .login` and `... .id`
if [ "$1 $2" = "api user" ]; then
  case "$*" in
    *.login*) [ -n "${FAKE_GH_FAIL:-}" ] && exit 1; echo "${FAKE_GH_LOGIN-jstarckey5}"; exit 0;;
    *.id*) echo "${FAKE_GH_ID:-4242}"; exit 0;;
  esac
fi
echo "fake gh: unsupported: $*" >&2
exit 1
"""


def make_fake_gh(dirpath):
    d = Path(dirpath)
    d.mkdir(parents=True, exist_ok=True)
    f = d / "gh"
    f.write_text(FAKE_GH)
    f.chmod(0o755)
    return f


def copy_repo_files(dest):
    """Copy every tracked or untracked-not-ignored file of this repo into dest (a tree to run setup.sh in)."""
    dest = Path(dest)
    out = subprocess.run([GIT, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                         cwd=str(ROOT), capture_output=True, check=True).stdout
    for raw in out.split(b"\0"):
        if not raw:
            continue
        rel = raw.decode("utf-8", "surrogateescape")
        src = ROOT / rel
        if not src.is_file():
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest / rel)
    reg = dest / "registry" / "pieces.yaml"
    if reg.exists():  # fixtures never have the real sub repos: the registry copy must say they are pending
        import json
        data = json.loads(reg.read_text())
        for piece in data:
            piece["pending"] = True
        reg.write_text(json.dumps(data, indent=2) + "\n")
    return dest


def tree_hash(root, skip=(".git",)):
    """Hash of every file (path + bytes + exec bit) under root, skipping git dirs."""
    import hashlib
    h = hashlib.sha256()
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            h.update(str(p.relative_to(root)).encode() + b"\0")
            h.update(p.read_bytes() + b"\0" + (b"x" if os.access(p, os.X_OK) else b"-"))
    return h.hexdigest()


def ps_available():
    """The build sandbox may forbid /bin/ps; tests that need the real process table skip there (and run in a
    normal terminal: see docs/checklists/OWNER-TODO.md)."""
    try:
        r = subprocess.run(["/bin/ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True)
        return r.returncode == 0 and bool(r.stdout.strip())
    except OSError:
        return False


# The kernel-level (sandbox-exec) wall tests are OPT-IN since the owner's decision of 2026-11-17 (CR-20): no profile keeps the OS
# sandbox by default, so they prove the `enforce: os` emission, which stays built for the day a stricter wall is wanted.
# Run them with BW_KERNEL_TESTS=1 (they build their walls with the switch on).
KERNEL = unittest.skipUnless(os.environ.get("BW_KERNEL_TESTS") == "1",
                             "kernel-level wall tests are opt-in under enforce: rules (CR-20): set BW_KERNEL_TESTS=1")
