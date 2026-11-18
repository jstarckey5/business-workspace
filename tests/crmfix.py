"""Fixtures for the CRM piece (spec 08a): synthetic contacts and consent records and two operators with a local bare
remote. EVERYTHING is generated at run time in a temp directory whose path contains a space; no value here is a real
person, a real domain or a real mail (`.invalid` domains only), and the aliases, domains and canaries that stand in
for a client are random per run (they never appear in a repository file).
"""
import io
import json
import secrets
from pathlib import Path

from tests import support, recfix, approvefix as fx

G = support.git


def tok(n=3):
    return secrets.token_hex(n)


def provenance(at="2026-12-01T10:00:00Z", person="jacob", verb="eng approve --consent"):
    return {"verb": verb, "person": person, "at": at}


def put_consent(root, n, contact, kind="basis", basis="legitimate-interest", at="2026-12-01T10:00:00Z", date="2026-12-01",
                person="jacob"):
    """A consent record as the terminal verb would have written it (the verb itself is tested in 04b)."""
    kw = dict(contact=contact, kind=kind, date=date, provenance=provenance(at, person))
    rec = recfix.make("consent", n, **kw)
    if kind == "basis":
        rec["basis"] = basis
    else:
        rec.pop("basis", None)
    return recfix.put(root, "consent", n, rec=rec)


def write_room_registry(sealed, room, domains, aliases=None, canaries=None):
    """One synthetic `registry/rooms/<room>.yaml` in a sealed-repo folder (the only place a client's domains live)."""
    f = Path(sealed) / "registry" / "rooms" / ("%s.yaml" % room)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"room": room, "aliases": aliases or ["Client %s" % tok()], "domains": list(domains),
                             "canaries": canaries or ["zx-%s" % tok()], "owner": "jacob", "synthetic": True}) + "\n")
    return f


class CrmWorld:
    """Two operators and one CRM: a tool root with the people registry, a local bare origin seeded with an empty CRM
    (marker only), a clone each for Jacob and Jake with their own repo-local identity and their own state directory,
    and a sealed-repo folder that may hold one synthetic client registry file. Nothing can reach a network."""

    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.env = support.clean_env(self.tmp)
        self.root = support.init_repo(self.tmp / "work space" / "business-workspace", self.env, email=fx.ME)
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        G(self.root, "add", "-A", env=self.env)
        G(self.root, "commit", "-q", "-m", "init", env=self.env)
        self.sealed = support.init_repo(self.tmp / "work space" / "sealed clients", self.env, email=fx.ME)
        self.origin = self.tmp / "crm origin.git"
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        seed = support.init_repo(self.tmp / "crm seed", self.env, name="seed", email="seed@example.invalid")
        recfix.container(seed, "crm")
        (seed / ".gitignore").write_text(".derived/\n")
        for d in ("contacts", "organisations", "interactions", "next-actions", "consent"):
            (seed / d).mkdir()
            (seed / d / ".gitkeep").write_text("")
        G(seed, "add", "-A", env=self.env)
        G(seed, "commit", "-q", "-m", "seed", env=self.env)
        G(seed, "remote", "add", "origin", str(self.origin), env=self.env)
        G(seed, "push", "-q", "origin", "main", env=self.env)
        self.clones = {"jacob": self.clone("jacob crm", "jacob", fx.ME), "jake": self.clone("jake crm", "jake", fx.OTHER)}
        self.states = {"jacob": self.tmp / "jacob state", "jake": self.tmp / "jake state"}
        for s in self.states.values():
            s.mkdir()
        self.pushed = []

    def clone(self, name, who, email):
        d = self.tmp / name
        G(self.tmp, "clone", "-q", str(self.origin), str(d), env=self.env)
        G(d, "config", "--local", "user.name", who, env=self.env)
        G(d, "config", "--local", "user.email", email, env=self.env)
        return d

    def crm(self, who="jacob"):
        return self.clones[who]

    def local_push(self, repo, branch):
        self.pushed.append(branch)
        r = support.run([support.GIT, "push", "-q", str(self.origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.env)
        return r.returncode == 0, (r.stderr or r.stdout).strip()

    def close(self, who="jacob", lines=("worked on the pipeline", "follow-ups next", "nothing to avoid")):
        from bwlib import close
        tty = fx.FakeTty(list(lines))
        out, err = io.StringIO(), io.StringIO()
        deps = close.Deps(root=self.root, open_tty=lambda: tty, push=self.local_push, out=out, err=err,
                          state_dir=self.states[who], env=self.env, fetch=None, table=lambda: {})
        rc = close.run(["--to", str(self.crm(who))], deps)
        return rc, out.getvalue(), err.getvalue()

    def pull(self, who):
        G(self.crm(who), "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.env)

    def approve_deps(self, who, answers, sentinel_result=None, table=None, tty_error=None, **extra):
        """Deps for `approve.run` / `run_admin` as `who`: a fake terminal, a sentinel that passes unless told otherwise,
        no agent ancestor unless told otherwise, and a throwaway per-machine config directory."""
        from bwlib import approve, sentinel
        tty = fx.FakeTty(answers)
        out, err = io.StringIO(), io.StringIO()
        outcome = sentinel_result or (True, sentinel.EXIT_OK, "PROCEED")
        tbl = {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")} if table is None else table

        def open_tty():
            if tty_error:
                raise tty_error
            return tty
        kw = dict(root=self.root, sentinel=lambda: outcome, table=lambda: tbl, pid=4242, open_tty=open_tty, fetch=None,
                  out=out, err=err, env=self.env, config_dir=self.tmp / "bw config")
        kw.update(extra)
        deps = approve.Deps(**kw)
        deps.captured = (tty, out, err)
        return deps

    def consent(self, who, contact, *args):
        """`eng approve --consent <contact> ...` as `who` through the real verb; returns (rc, stdout, stderr)."""
        from bwlib import approve
        deps = self.approve_deps(who, [fx.digest_prefix()])
        rc = approve.run(["--to", str(self.crm(who)), "--consent", contact, *args], deps)
        _tty, out, err = deps.captured
        return rc, out.getvalue(), err.getvalue()

    def commit(self, who, msg="work"):
        G(self.crm(who), "add", "-A", env=self.env)
        G(self.crm(who), "commit", "-q", "-m", msg, env=self.env)
