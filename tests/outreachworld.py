"""Two operators on one machine for the outreach piece (spec 09a, W12-style): two identities, two clones of each of the two pieces
(outreach and the CRM beside it), a local bare origin per piece, one shared tool root with the people registry and injected seams
for the terminal and the push. The prospect, its filed page, one claim and one ready draft are seeded into the origins. Nothing
can reach a network; everything is synthetic."""
import io
import json
from pathlib import Path

from tests import approvefix as fx
from tests import outreachfix as of
from tests import support

G = support.git


class TwoOperators:
    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.env = support.clean_env(self.tmp)
        self.root = support.init_repo(self.tmp / "work space" / "business-workspace", self.env, email=fx.ME)
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        G(self.root, "add", "-A", env=self.env)
        G(self.root, "commit", "-q", "-m", "init", env=self.env)
        self.origins = {}
        for kind in ("outreach", "crm"):
            bare = self.tmp / ("%s origin.git" % kind)
            G(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare), env=self.env)
            seed = support.init_repo(self.tmp / ("%s seed" % kind), self.env, name="seed", email="seed@example.invalid")
            other = self.tmp / ("unused %s" % kind)
            seeded = of.Pieces(self.tmp / ("seeded %s" % kind), out=seed if kind == "outreach" else other,
                               crm_dir=seed if kind == "crm" else other, crm=(kind == "crm"))
            if kind == "outreach":
                seeded.file_page()
                seeded.claim()
                seeded.draft()
            (seed / ".gitignore").write_text(".derived/\n")
            G(seed, "add", "-A", env=self.env)
            G(seed, "commit", "-q", "-m", "seed", env=self.env)
            G(seed, "remote", "add", "origin", str(bare), env=self.env)
            G(seed, "push", "-q", "origin", "main", env=self.env)
            self.origins[kind] = bare
        self.ops = {}
        for who, email in (("jacob", fx.ME), ("jake", fx.OTHER)):
            home = self.tmp / ("machine of %s" % who) / "work space" / "pieces"
            home.mkdir(parents=True)
            clones = {}
            for kind, name in (("outreach", "outreach"), ("crm", "business")):
                d = home / name
                G(self.tmp, "clone", "-q", str(self.origins[kind]), str(d), env=self.env)
                G(d, "config", "--local", "user.name", who, env=self.env)
                G(d, "config", "--local", "user.email", email, env=self.env)
                clones[kind] = d
            state = self.tmp / ("state of %s" % who)
            state.mkdir()
            self.ops[who] = {"outreach": clones["outreach"], "crm": clones["crm"], "state": state}
        self.pushed = []

    def folder(self, who, kind="outreach"):
        return self.ops[who][kind]

    def local_push(self, repo, branch):
        self.pushed.append((Path(repo).name, branch))
        origin = self.origins["crm" if Path(repo).name == "business" else "outreach"]
        r = support.run([support.GIT, "push", "-q", str(origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.env)
        return r.returncode == 0, (r.stderr or r.stdout).strip()

    def close(self, who, kind="outreach"):
        from bwlib import close
        tty = fx.FakeTty(["worked on drafts", "send the ready ones", "nothing to avoid"])
        out, err = io.StringIO(), io.StringIO()
        deps = close.Deps(root=self.root, open_tty=lambda: tty, push=self.local_push, out=out, err=err,
                          state_dir=self.ops[who]["state"], env=self.env, fetch=None, table=lambda: {})
        rc = close.run(["--to", str(self.folder(who, kind))], deps)
        return rc, out.getvalue(), err.getvalue()

    def pull(self, who, kind="outreach"):
        G(self.folder(who, kind), "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.env)

    def approve(self, argv):
        from bwlib import approve, sentinel
        tty = fx.FakeTty([fx.digest_prefix()])
        out, err = io.StringIO(), io.StringIO()
        deps = approve.Deps(root=self.root, sentinel=lambda: (True, sentinel.EXIT_OK, "PROCEED"),
                            table=lambda: {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")}, pid=4242,
                            open_tty=lambda: tty, fetch=None, out=out, err=err, env=self.env, config_dir=self.tmp / "bw config")
        rc = approve.run(argv, deps)
        return rc, out.getvalue(), err.getvalue()
