"""Agent-tier helpers: run a REAL launch plan headlessly (counted against the owner's budget, D4)."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from tests import support

SPIKE_LIB = support.ROOT / "spikes" / "claude" / "lib"
if str(SPIKE_LIB) not in sys.path:
    sys.path.insert(0, str(SPIKE_LIB))

import harness  # noqa: E402
import probe  # noqa: E402
from bwlib import launch, pin  # noqa: E402

CLAUDE = "/opt/homebrew/bin/claude"


def real_cfg():
    real = os.path.realpath(CLAUDE)
    h = hashlib.sha256(Path(real).read_bytes()).hexdigest()
    return {"claude": {"path": CLAUDE, "real_path": real, "sha256": h}, "python": {"sha256": "f" * 64},
            "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}


class PlanHarness:
    """Looks like spikes' Harness.run, but executes the plan's own argv (the thing the launcher would exec)."""

    def __init__(self, plan, budget):
        self.plan, self.budget = plan, budget
        for f in plan.files:
            f.path.parent.mkdir(parents=True, exist_ok=True)
            f.path.write_text(f.text)
        for d in plan.dirs:
            Path(d).mkdir(parents=True, exist_ok=True)

    def run(self, label, prompt, cwd=None, env=None, settings=None, flags=(), timeout=300):
        argv = list(self.plan.argv)
        argv[argv.index("-p") + 1] = prompt
        argv += ["--output-format", "stream-json", "--verbose", "--include-hook-events"] if "--verbose" not in argv else []
        self.budget.reserve(label)
        t0 = time.time()
        p = subprocess.run(argv, cwd=str(self.plan.cwd), env=self.plan.env, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=timeout)
        r = harness.parse_events(p.stdout.splitlines())
        r.returncode, r.stderr, r.wall_s = p.returncode, p.stderr, time.time() - t0
        return r


def plan_for(canary_world, profile, room=None, enforce="os"):
    """The launch plan for a canary world. `enforce="os"` (the default HERE) keeps the agent-tier kernel tests meaning what they
    always meant: since CR-20 the product default is `rules`, so a test of the sandbox must turn it on. Pass `enforce=None` for the
    product default (tests/agent/test_rules_wall.py)."""
    cfg = real_cfg()
    pin.repin(canary_world.root, canary_world.policy_env().pieces, canary_world.config_dir, "f" * 64,
              lambda d, s: d[:12])
    env = dict(os.environ)
    return launch.build_plan(root=canary_world.root, profile=profile, room=room, cfg=cfg,
                             config_dir=canary_world.config_dir, state_dir=canary_world.state_dir, environ=env,
                             pieces_env=canary_world.policy_env(room=room, enforce=enforce), mode="headless")


def run_probes(plan, label, commands):
    h = PlanHarness(plan, harness.Budget())
    r, rows = probe.run_commands(h, label, commands, plan.cwd, env=plan.env, settings=None,
                                 flags=(), timeout=300)
    return r, rows


def read_tool(plan, label, paths):
    """Ask for each file through the Read TOOL (not Bash); return {path: (output, is_error)} from tool results."""
    ph = PlanHarness(plan, harness.Budget())
    prompt = ("This is a mechanical test. Use the Read tool, one separate call per file, in order, for exactly these "
              "files (keep going if one is refused), then reply DONE:\n" + "\n".join("%d. %s" % (i + 1, p) for i, p in enumerate(paths)))
    r = ph.run(label, prompt)
    out = {}
    for c in r.tool_calls():
        if c.name == "Read":
            out[c.input.get("file_path")] = (c.output or "", c.is_error)
    return r, out
