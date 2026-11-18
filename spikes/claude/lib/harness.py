"""Spike harness: runs the pinned `claude` headlessly, counts every call, parses stream-json.

Assertions must read TOOL RESULTS and `permission_denials`, never model prose (spec 01a).
Every run is counted BEFORE the process starts, so a crash cannot hide a call; a refused run starts nothing.
"""
import fcntl
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_LIMIT = 225  # D4, raised from 150 to 200 and then 225 by the owner on 2026-11-17
def default_counter():
    """One counter shared by every worktree and every parallel session: the per-machine state directory."""
    base = os.environ.get("BW_STATE_DIR") or str(Path.home() / ".local" / "state" / "business-workspace")
    return Path(base) / "headless-calls.json"


class BudgetError(Exception):
    pass


class BudgetExceeded(BudgetError):
    pass


class Budget:
    def __init__(self, path=None, limit=DEFAULT_LIMIT):
        self.path, self.limit = Path(path or default_counter()), limit

    def _load(self):
        if not self.path.exists():
            return {"limit": self.limit, "used": 0, "calls": []}
        try:
            data = json.loads(self.path.read_text())
            if not isinstance(data.get("used"), int) or not isinstance(data.get("calls"), list):
                raise ValueError("bad shape")
            return data
        except ValueError as e:
            raise BudgetError("call counter %s is corrupt (%s); refusing to run rather than reset it"
                              % (self.path, e)) from None

    def used(self):
        return self._load()["used"]

    def remaining(self):
        return self.limit - self.used()

    def reserve(self, label):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(self.path) + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # parallel agents must not lose or double-count a call
            data = self._load()
            if data["used"] >= self.limit:
                raise BudgetExceeded("headless-call budget of %d is used up; ask the owner before more" % self.limit)
            data["used"] += 1
            data["limit"] = self.limit
            data["calls"].append({"n": data["used"], "label": label})
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps(data, indent=1) + "\n")
            os.replace(tmp, self.path)


@dataclass
class Call:
    id: str
    name: str
    input: dict
    output: object = None
    is_error: bool = False

    @property
    def command(self):
        for k in ("command", "file_path", "path", "pattern", "prompt"):
            if k in self.input:
                return self.input[k]
        return json.dumps(self.input, sort_keys=True)


def _text(content):
    if content is None:
        return None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return json.dumps(content)


@dataclass
class RunResult:
    events: list = field(default_factory=list)
    returncode: object = None
    stderr: str = ""
    timed_out: bool = False
    wall_s: float = 0.0

    @property
    def init(self):
        return next((e for e in self.events if e.get("type") == "system" and e.get("subtype") == "init"), {})

    @property
    def result_event(self):
        return next((e for e in reversed(self.events) if e.get("type") == "result"), None)

    @property
    def final_text(self):
        r = self.result_event
        return (r or {}).get("result") or ""

    @property
    def version(self):
        return self.init.get("claude_code_version")

    @property
    def permission_denials(self):
        return (self.result_event or {}).get("permission_denials") or []

    def mcp_tool_count(self):
        return sum(1 for t in self.init.get("tools", []) if str(t).startswith("mcp__"))

    def tool_calls(self):
        calls, order = {}, []
        for e in self.events:
            msg = e.get("message") if isinstance(e.get("message"), dict) else {}
            content = msg.get("content")
            if not isinstance(content, list):
                continue
            for b in content:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use":
                    calls[b["id"]] = Call(b["id"], b.get("name", ""), b.get("input") or {})
                    order.append(b["id"])
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in calls:
                    c = calls[b["tool_use_id"]]
                    c.output = _text(b.get("content"))
                    c.is_error = bool(b.get("is_error"))
        return [calls[i] for i in order]

    def tool_text(self):
        return "\n".join(c.output or "" for c in self.tool_calls())

    def leaked(self, needle):
        """True if the string appears in any TOOL RESULT. Model prose never counts."""
        return needle in self.tool_text()


def parse_events(lines):
    r = RunResult()
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            r.events.append(e)
    return r


class Harness:
    def __init__(self, claude, budget, model, scratch):
        self.claude, self.budget, self.model = str(claude), budget, model
        self.scratch = Path(scratch)
        self._n = 0

    def _scratch_file(self, name, text):
        self.scratch.mkdir(parents=True, exist_ok=True)
        self._n += 1
        p = self.scratch / ("%03d-%s" % (self._n, name))
        p.write_text(text)
        return str(p)

    def command(self, prompt, settings=None, flags=(), setting_sources="project", model=None):
        cmd = [self.claude, "-p", prompt, "--output-format", "stream-json", "--verbose",
               "--model", model or self.model, "--no-session-persistence",
               "--setting-sources", setting_sources, "--strict-mcp-config",
               "--mcp-config", self._scratch_file("mcp.json", json.dumps({"mcpServers": {}}))]
        if settings is not None:
            cmd += ["--settings", self._scratch_file("settings.json", json.dumps(settings))]
        return cmd + list(flags)

    def run(self, label, prompt, cwd, env=None, settings=None, flags=(), timeout=300, setting_sources="project"):
        cmd = self.command(prompt, settings, flags, setting_sources)
        self.budget.reserve(label)  # counted before the process exists
        t0 = time.time()
        timed_out = False
        # own process group, so a timeout can kill sandboxed grandchildren that would hold the pipes open
        proc = subprocess.Popen(cmd, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            out, err = proc.communicate(timeout=timeout)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, 9)
            except OSError:
                proc.kill()
            out, err = proc.communicate()
            rc = None
        r = parse_events(out.splitlines())
        r.returncode, r.stderr, r.timed_out, r.wall_s = rc, err, timed_out, time.time() - t0
        return r
