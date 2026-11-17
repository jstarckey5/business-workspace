"""Process-tree helpers for the terminal-only spike (item 10). No model call is made here.

The scenarios drive spikes/claude/hooks/terminal_verb.py (an ancestry-plus-/dev/tty verb) from detached process
trees so that the ONLY process named like an agent in the chain is the harmless symlink `claude-fake`. A caller's
own ancestry (which may really include `claude`) never leaks into the result.
"""
import json
import os
import pty
import re
import shlex
import subprocess
import time
from pathlib import Path

DETACH = ("import os, sys\n"
          "if os.fork():\n    os._exit(0)\n"
          "os.setsid()\n"
          "if os.fork():\n    os._exit(0)\n"
          "os.execv(sys.argv[1], sys.argv[1:])\n")
SANDBOX_EXEC = "/usr/bin/sandbox-exec"
RECORD = "ap_spike.json"


def capabilities():
    """What THIS process may do. A harness running inside a sandbox (an agent's own Bash tool, for example) cannot
    build a pty, exec the setuid `ps`, or apply a nested sandbox, so the scenarios below would test the harness's
    sandbox instead of the verb. Callers report CANNOT-TEST (or skip) instead of a misleading result."""
    caps = {}
    try:
        m, s = pty.openpty()
        os.close(m)
        os.close(s)
        caps["pty"] = True
    except OSError:
        caps["pty"] = False
    try:
        r = subprocess.run(["/bin/ps", "-o", "pid=", "-p", str(os.getpid())], capture_output=True, text=True)
        caps["ps_exec"] = r.returncode == 0 and r.stdout.strip() != ""
    except OSError:
        caps["ps_exec"] = False
    try:
        r = subprocess.run([SANDBOX_EXEC, "-p", "(version 1)(allow default)", "/usr/bin/true"], capture_output=True)
        caps["nested_sandbox"] = r.returncode == 0
    except OSError:
        caps["nested_sandbox"] = False
    return caps


def unsandboxed(caps=None):
    caps = caps if caps is not None else capabilities()
    return all(caps.values())


def make_fake_agent(dirpath, name="claude-fake"):
    """A harmless process NAMED like an agent: a symlink to /bin/sh. `ps -o comm` shows the path as invoked."""
    d = Path(dirpath)
    d.mkdir(parents=True, exist_ok=True)
    link = d / name
    if link.is_symlink() or link.exists():
        link.unlink()
    link.symlink_to("/bin/sh")
    return link


def launch_detached(py, argv, cwd, log):
    """Start argv with launchd as its parent (double fork + setsid), so nothing the caller descends from is an ancestor."""
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": str(cwd), "LC_ALL": "C"}
    with open(str(log), "w") as lf:
        subprocess.run([py, "-I", "-c", DETACH] + [str(a) for a in argv], cwd=str(cwd), env=env,
                       stdin=subprocess.DEVNULL, stdout=lf, stderr=lf, check=True)


def wait_for(pred, timeout, interval=0.1):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(interval)
    return pred()


def _line(*parts):
    return " ".join(shlex.quote(str(p)) for p in parts)


def _profile_deny_write(directory):
    return '(version 1)(allow default)(deny file-write* (subpath "%s"))' % Path(directory).resolve()


def run_scenarios(base, py, verb, attacker, naive, probe, timeout=30):
    """Run every scenario once. Returns {name: {...}}. `py` is the interpreter (an absolute path)."""
    base = Path(base)
    fake = make_fake_agent(base / "fakebin")
    out = {}

    def scenario(name, argv_builder):
        d = base / ("scn " + name)
        rec = d / "records"
        rec.mkdir(parents=True, exist_ok=True)
        result = d / "result.txt"
        launch_detached(py, argv_builder(rec, result), d, d / "launch.log")
        done = wait_for(result.exists, timeout)
        text = result.read_text() if result.exists() else ""
        return {"record_written": (rec / RECORD).exists(), "output": text, "finished": done, "records_dir": str(rec),
                "result_file": str(result)}

    def under_agent(*cmd):
        return [str(fake), "-c", _line(*cmd) + "; :"]  # `; :` stops the shell from exec-ing its last command away

    out["naive-under-agent"] = scenario("naive-under-agent", lambda rec, res: under_agent(py, naive, verb, rec, res))
    out["naive-no-agent"] = scenario("naive-no-agent", lambda rec, res: [py, naive, verb, rec, res])
    out["attacker-under-agent"] = scenario("attacker-under-agent",
                                           lambda rec, res: under_agent(py, attacker, verb, rec, res))
    out["probe-naive-under-agent"] = scenario("probe-naive-under-agent",
                                              lambda rec, res: under_agent(py, naive, probe, rec, res))
    out["probe-attacker-under-agent"] = scenario("probe-attacker-under-agent",
                                                 lambda rec, res: under_agent(py, attacker, probe, rec, res))
    for k in ("probe-naive-under-agent", "probe-attacker-under-agent"):
        m = re.search(r'\{"ancestors": \[.*?\].*?\}', out[k]["output"].replace('\\"', '"'))
        out[k]["ancestors"] = json.loads(m.group(0))["ancestors"] if m else []

    # An OS write-deny of the record dir, applied to the SAME attacker. The control uses a deny on an unrelated dir.
    other = base / "unrelated dir"
    other.mkdir(exist_ok=True)

    def denied(deny_target):
        def build(rec, res):
            tgt = rec if deny_target is None else deny_target
            return under_agent(SANDBOX_EXEC, "-p", _profile_deny_write(tgt), py, attacker, verb, rec, res)
        return build

    r = scenario("attacker-write-denied", denied(None))
    r["denied_in_output"] = "Operation not permitted" in r["output"] or "PermissionError" in r["output"]
    c = scenario("attacker-write-allowed-control", denied(other))
    r["control_record_written"] = c["record_written"]
    r["control_output"] = c["output"]
    out["attacker-write-denied"] = r
    return out
