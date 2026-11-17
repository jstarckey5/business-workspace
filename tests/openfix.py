"""Fixtures for `eng open` (spec 04b): the canary world (sealed repo with two practice rooms, registry, decoys) plus a
local bare origin for the sealed repo, a second clone for Jake, a fake `claude` that the launcher may exec, the
control-plane pin, and injected seams (terminal, fetch, process table, exec). Synthetic data only."""
import hashlib
import io
import json
import sys
from pathlib import Path

from tests import support, canary, approvefix as fx

G = support.git
FAKE_CLAUDE = """#!%s
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "capture.json"), "w") as fh:
    json.dump({"argv": sys.argv, "env": dict(os.environ), "pid": os.getpid(), "cwd": os.getcwd()}, fh)
"""
FAKE_SLEEPER = FAKE_CLAUDE + "time.sleep(120)\n"


class OpenWorld:
    def __init__(self, tmp, sleeper=False):
        self.tmp = Path(tmp)
        self.c = c = canary.build(tmp)
        self.env = dict(c.env, PATH="/usr/bin:/bin")
        (c.root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        for room in canary.ROOMS:
            (c.sealed / room / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": room}))
            (c.sealed / room / "records" / "requirements").mkdir(parents=True, exist_ok=True)
        support.git(c.sealed, "add", "-A", env=self.env)
        support.git(c.sealed, "commit", "-q", "-m", "markers", env=self.env)
        self.origin = self.tmp / "sealed origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        G(c.sealed, "remote", "add", "origin", str(self.origin), env=self.env)
        G(c.sealed, "push", "-q", "origin", "main", env=self.env)
        self.jake = self.tmp / "jake sealed"
        G(self.tmp, "clone", "-q", str(self.origin), str(self.jake), env=self.env)
        G(self.jake, "config", "--local", "user.name", "jake", env=self.env)
        G(self.jake, "config", "--local", "user.email", fx.OTHER, env=self.env)
        self.bindir = self.tmp / "fake claude dir"
        self.bindir.mkdir()
        self.claude = self.bindir / "claude"
        self.claude.write_text((FAKE_SLEEPER if sleeper else FAKE_CLAUDE) % sys.executable)
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        c.config_dir.mkdir(parents=True, exist_ok=True)
        (c.config_dir / "tools.json").write_text(json.dumps(self.cfg))
        from bwlib import pin
        pin.repin(c.root, c.policy_env().pieces, c.config_dir, "f" * 64, lambda d, s: d[:12])
        self.executed = []
        self.opened = 0
        self.tty = None

    def room(self, n=1):
        return self.c.sealed / ("rm_000%d" % n)

    def head(self):
        return G(self.c.sealed, "rev-parse", "HEAD", env=self.env).stdout.strip()

    def jake_push(self, fname="from-jake.md", text="jake's work\n", room="rm_0001", msg="jake work"):
        d = self.jake / room
        (d / fname).write_text(text)
        G(self.jake, "add", "-A", env=self.env)
        G(self.jake, "commit", "-q", "-m", msg, env=self.env)
        G(self.jake, "push", "-q", "origin", "main", env=self.env)

    def deps(self, answers=(), fetch="real", table=None, execute=None, cfg=None):
        from bwlib import launcher
        self.tty = fx.FakeTty(list(answers))
        self.out, self.err = io.StringIO(), io.StringIO()

        def open_tty():
            self.opened += 1
            return self.tty

        def record(plan, state_dir, **kw):
            self.executed.append(plan)
        kw = dict(root=self.c.root, open_tty=open_tty, out=self.out, err=self.err, state_dir=self.c.state_dir,
                  config_dir=self.c.config_dir, env=self.env, environ=dict(self.env), table=table or (lambda: {}),
                  execute=execute or record, cfg=cfg if cfg is not None else dict(self.cfg))
        if fetch != "real":
            kw["fetch"] = fetch
        return launcher.Deps(**kw)

    def open(self, argv, **kw):
        from bwlib import launcher
        return launcher.run(list(argv), self.deps(**kw))
