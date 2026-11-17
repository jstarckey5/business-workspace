"""Shared spike framework: registry, context (fixture world + counted harness), settings builders.

Spike modules live in spikes/claude/spikes_*.py; each registers spikes with @spike. Add a module, not a
function in run.py, so parallel authors never edit the same file.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
for _p in (HERE / "lib", ROOT / "machinery" / "lib", ROOT / "machinery" / "vendor"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
sys.dont_write_bytecode = True

import harness  # noqa: E402
import probe  # noqa: E402
import world as worldmod  # noqa: E402

RESULTS = HERE / "results"
HOOKS = HERE / "hooks"
PY = "/opt/homebrew/bin/python3.13"
CLAUDE = "/opt/homebrew/bin/claude"
MODEL = "claude-sonnet-5-5"
SPIKES = {}
DONTASK = ["--permission-mode", "dontAsk"]


def spike(sid, item, title, gates, expected):
    def deco(fn):
        SPIKES[sid] = {"id": sid, "item": item, "title": title, "gates": gates, "expected": expected, "fn": fn}
        return fn
    return deco


class Ctx:
    def __init__(self):
        self.base = Path(tempfile.mkdtemp(prefix="bw spike "))
        self.budget = harness.Budget()
        self.h = harness.Harness(CLAUDE, self.budget, MODEL, self.base / "scratch")
        self.start_calls = self.budget.used()
        self.w = worldmod.build(self.base)
        self.env = dict(os.environ)

    def calls(self):
        return self.budget.used() - self.start_calls

    def close(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def cmds(self, label, commands, settings=None, flags=None, cwd=None, timeout=300):
        return probe.run_commands(self.h, label, commands, cwd or self.w.workspace, env=self.env,
                                  settings=settings, flags=DONTASK + ["--allowedTools", "Bash"] if flags is None else flags,
                                  timeout=timeout)

    def simple(self, label, prompt, settings=None, flags=(), cwd=None, sources="project", env=None, timeout=240):
        return self.h.run(label, prompt, cwd=cwd or self.w.workspace, env=env or self.env, settings=settings,
                          flags=list(flags), timeout=timeout, setting_sources=sources)


def sbx(deny_read=(), allow_read=(), deny_write=(), allow_write=(), perms_deny=(), extra=None):
    fs = {}
    for k, v in (("denyRead", deny_read), ("allowRead", allow_read), ("denyWrite", deny_write),
                 ("allowWrite", allow_write)):
        if v:
            fs[k] = [str(x) for x in v]
    s = {"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "filesystem": fs}}
    if perms_deny:
        s["permissions"] = {"deny": list(perms_deny)}
    if extra:
        s.update(extra)
    return s


def hook_cmd(marker, mode, text="", script="hook_marker.py", quote=True):
    parts = [PY, str(HOOKS / script), str(marker), mode] + ([text] if text else [])
    return " ".join('"%s"' % x if quote else x for x in parts)


def pre_hook(matcher, command, timeout=None):
    h = {"type": "command", "command": command}
    if timeout:
        h["timeout"] = timeout
    return {"matcher": matcher, "hooks": [h]}


def verdict(ok, **kw):
    return dict(verdict="PASS" if ok else "FAIL", **kw)


def rowmap(rows):
    return {r["command"]: r for r in rows}


