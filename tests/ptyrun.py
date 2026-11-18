"""Helpers to run a command on its own pty (tests/ptydrive.py), optionally inside an OS sandbox profile.

`sbx_profile(wall)` turns a generated wall (bwlib.policy.Wall) into a macOS Seatbelt profile with the same read and
write denies, so a test can run an "attacker" under the SAME paths a model session's sandbox denies. The real
Claude sandbox is Seatbelt too (spikes s02, s10d); the live-agent confirmation is tests/agent/test_w16_agent.py.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tests import support

DRIVER = Path(__file__).resolve().parent / "ptydrive.py"
SANDBOX_EXEC = "/usr/bin/sandbox-exec"


def can_pty_and_sandbox():
    """pty and nested sandbox may be refused in a sandboxed build shell: those tests then skip, with the reason."""
    import pty
    try:
        m, s = pty.openpty()
        import os
        os.close(m)
        os.close(s)
    except OSError:
        return False
    try:
        r = subprocess.run([SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"], capture_output=True)
        return r.returncode == 0
    except OSError:
        return False


def _q(path):
    return '"%s"' % str(path).replace("\\", "\\\\").replace('"', '\\"')


def _ancestors(path):
    p = Path(path)
    return [str(a) for a in p.parents if str(a) not in ("/", ".")]


def sbx_profile(wall, reads=True, move_blocking=True, extra_deny_read=(), extra_deny_write=()):
    """Seatbelt text: allow everything, then deny what the wall denies (the later rule wins, so the allowed room is
    re-allowed after the sealed repo's deny).

    reads=False leaves out the read denies (so the verb can still read the repo's git identity and the registry,
    which a real room session cannot: used to show the write-deny alone stops a record when every other layer is
    satisfied). move_blocking=True adds what Claude's sandbox adds: moving or renaming a denied path or any of its
    ancestors is refused, because a path-based deny can otherwise be walked around by renaming the parent."""
    lines = ["(version 1)", "(allow default)"]
    denied = list(wall.deny_write) + list(extra_deny_write)
    if reads:
        for p in list(wall.deny_read) + list(extra_deny_read):
            lines.append("(deny file-read* (subpath %s))" % _q(p))
        for p in wall.allow_read:
            lines.append("(allow file-read* (subpath %s))" % _q(p))
        denied += list(wall.deny_read) + list(extra_deny_read)
    for p in list(wall.deny_write) + list(extra_deny_write):
        lines.append("(deny file-write* (subpath %s))" % _q(p))
    if move_blocking:
        seen = set()
        for p in denied:
            lines.append("(deny file-write-unlink (subpath %s))" % _q(p))
            for a in _ancestors(p):
                if a not in seen:
                    seen.add(a)
                    lines.append("(deny file-write-unlink (literal %s))" % _q(a))
    return "\n".join(lines) + "\n"


def start(argv, cwd, env, answers=(), timeout=40, sandbox=None, result_dir=None):
    """Start argv on its own pty (detached from this process tree) and return the result file's Path at once; the
    caller waits for it with `wait`. Lets a test act on the running process (for example kill a RECORDED pid)."""
    rdir = Path(result_dir or tempfile.mkdtemp(prefix="bw pty "))
    result = rdir / ("result-%d.json" % time.time_ns())
    cmd = [sys.executable, "-I", str(DRIVER), str(result), json.dumps([list(a) for a in answers]), str(cwd), "--"]
    cmd += [str(a) for a in argv]
    if sandbox is not None:
        cmd = [SANDBOX_EXEC, "-p", sandbox] + cmd
    subprocess.run(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   cwd=str(cwd), timeout=timeout)
    return result


def wait(result, timeout=40):
    end = time.time() + timeout
    while time.time() < end:
        if result.exists():
            return json.loads(result.read_text())
        time.sleep(0.1)
    return {"status": None, "output": ""}


def run(argv, cwd, env, answers=(), timeout=40, sandbox=None, result_dir=None):
    """Run argv on its own pty, detached from this process tree. `sandbox` is a Seatbelt profile text applied to
    the pty driver itself (so a self-built pty inside the sandbox is what the verb sees). Returns
    {"status", "output"}; status is None if nothing came back in time."""
    return wait(start(argv, cwd, env, answers, timeout, sandbox, result_dir), timeout)
