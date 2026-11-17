"""Fixtures for `eng close` and `eng open` (spec 04b): a local bare origin, two clones of a sealed-style repo with one
practice room (Jacob and Jake, two identities), a tool root with the people registry, and injected seams (terminal,
push, process table). Nothing leaves the machine: the "remote" is a bare repository in a temp directory."""
import io
import json
from pathlib import Path

from tests import support, recfix, approvefix as fx

G = support.git
SECRET = "gh" + "p_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"  # built from fragments: the scanner is strict


class CloseWorld:
    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.env = support.clean_env(self.tmp)
        self.root = support.init_repo(self.tmp / "work space" / "business-workspace", self.env, email=fx.ME)
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        G(self.root, "add", "-A", env=self.env)
        G(self.root, "commit", "-q", "-m", "init", env=self.env)
        self.origin = self.tmp / "origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        seed = support.init_repo(self.tmp / "seed", self.env, name="seed", email="seed@example.invalid")
        recfix.container(seed / "rm_0001", "room")
        recfix.put(seed / "rm_0001", "requirement", 1)
        (seed / "README.md").write_text("practice sealed repository\n")
        G(seed, "add", "-A", env=self.env)
        G(seed, "commit", "-q", "-m", "seed", env=self.env)
        G(seed, "remote", "add", "origin", str(self.origin), env=self.env)
        G(seed, "push", "-q", "origin", "main", env=self.env)
        self.clones = {"jacob": self.clone("jacob clone", "jacob", fx.ME), "jake": self.clone("jake clone", "jake", fx.OTHER)}
        self.state = self.tmp / "bw state"
        self.state.mkdir(parents=True, exist_ok=True)
        self.pushed = []
        self.opened = 0
        self.tty = None

    def clone(self, name, who, email):
        d = self.tmp / name
        G(self.tmp, "clone", "-q", str(self.origin), str(d), env=self.env)
        G(d, "config", "--local", "user.name", who, env=self.env)
        G(d, "config", "--local", "user.email", email, env=self.env)
        return d

    def room(self, who="jacob"):
        return self.clones[who] / "rm_0001"

    def remote_head(self, branch="main"):
        r = G(self.origin, "rev-parse", "--verify", "-q", "refs/heads/%s" % branch, env=self.env, check=False)
        return r.stdout.strip() if r.returncode == 0 else None

    def remote_branches(self):
        out = G(self.origin, "for-each-ref", "--format=%(refname:short)", "refs/heads", env=self.env).stdout.split()
        return sorted(out)

    def head(self, who="jacob"):
        return G(self.clones[who], "rev-parse", "HEAD", env=self.env).stdout.strip()

    # --- the injected seams ---------------------------------------------------------------------------------
    def local_push(self, repo, branch):
        self.pushed.append(branch)
        r = support.run([support.GIT, "push", "-q", str(self.origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.env)
        return r.returncode == 0, (r.stderr or r.stdout).strip()

    def deps(self, who="jacob", answers=("it was a good session", "next is the playback", "nobody edits the plan"),
             push=None, table=None, leak=None):
        from bwlib import close, sessions
        self.tty = fx.FakeTty(list(answers))
        self.out, self.err = io.StringIO(), io.StringIO()

        def open_tty():
            self.opened += 1
            return self.tty
        kw = dict(root=self.root, open_tty=open_tty, push=push or self.local_push, out=self.out, err=self.err,
                  state_dir=self.state, env=self.env, fetch=None,
                  table=table or (lambda: {}))
        if leak is not None:
            kw["leak"] = leak
        return close.Deps(**kw)

    def close(self, argv=(), who="jacob", **kw):
        from bwlib import close
        full = ["--to", str(self.room(who))] + list(argv)
        return close.run(full, self.deps(who, **kw))

    def handoffs(self, who="jacob"):
        d = self.room(who) / "records" / "handoffs"
        return sorted(d.glob("ho_*.json")) if d.is_dir() else []
