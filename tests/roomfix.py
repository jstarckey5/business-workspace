"""Fixtures for the clients piece (spec 07a): a PRACTICE CLIENT generated at test time.

Nothing here is a literal client name: the alias, its spellings, the domain, the canary and the room id come from
`secrets` on every run (`fresh_names`), in a temp directory whose path contains a space. The practice client never
appears in any file of the main repo: it exists only inside the temp sealed repo these fixtures build.

`ClientWorld` is a tool root (people registry, templates, skills source) plus a sealed-style repo that has a local
bare origin and two clones with two identities (Jacob and Jake), no GitHub.
"""
import hashlib
import io
import json
import secrets
import shutil
from pathlib import Path

from tests import support, recfix, approvefix as fx

G = support.git
STAMP = "2026-11-17"


def NOLEAK(repo, root, git=None, pathspec=None):
    """The leak scan seam for fixtures whose tool root has no cloned sealed repo (the real scan has its own tests)."""
    return [], []


class _RoomNew:
    """`bwlib.roomnew` with the leak seam defaulted to a no-op (fixtures only)."""

    def __getattr__(self, name):
        from bwlib import roomnew
        return getattr(roomnew, name)

    def create(self, *a, **kw):
        from bwlib import roomnew
        kw.setdefault("leak", NOLEAK)
        return roomnew.create(*a, **kw)


def fresh_names():
    h = secrets.token_hex(3)
    return {"alias": "Praxis %s Ltd" % h, "short": "praxis%s" % h, "domain": "praxis-%s.invalid" % h,
            "canary": "zx-canary-%s" % secrets.token_hex(4), "hex": h}


def answers(names, **over):
    a = {"aliases": [names["alias"], names["short"]], "domains": [names["domain"]], "canaries": [names["canary"]],
         "partner": "jake", "sensitivity": "normal", "reuse_ceiling": "L1", "raw_policy": "summaries-only",
         "storage": "in-repo", "tags": ["practice"], "referenceable": False, "synthetic": True}
    a.update(over)
    return a


def put_input(room, n, text, name="notes.md", **extra):
    """File one input the way intake does (a provenance record plus the file), with whatever extra typed fields."""
    rid = recfix.rid("intake", n)
    ext = name.rsplit(".", 1)[-1]
    stored = extra.pop("stored_as", "inputs/%s.%s" % (rid, ext))
    path = Path(room) / stored
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode()
    path.write_bytes(data)
    rec = recfix.make("intake", n, original_name=name, stored_as=stored, size=len(data),
                      sha256="sha256:" + hashlib.sha256(data).hexdigest(), **extra)
    recfix.put(room, "intake", n, rec=rec)
    return rid


def put_prep(room, n=1, **over):
    """An ordinary meeting-prep note (CR-4: no consent role, not a human-act record)."""
    fields = dict(meeting="kickoff", participants=["alex"], capture_method="notes")
    fields.update(over)
    return recfix.put(room, "meeting-prep", n, **fields)


def stamp_frame(room, n=1, **over):
    """Re-stamp frame n with the room's CURRENT requirements digest and its filed-input manifest (what the frame playbook does
    with `engctl digest requirements` and `engctl digest inputs`), keeping every other field."""
    from bwlib import records
    path = Path(room) / recfix.path_of("frame", n)
    rec = json.loads(path.read_text())
    recs, _ = records.load_all(room, "room")
    rec["requirements_digest"] = records.digest_requirements(recs["requirement"])
    rec["inputs"] = sorted(recs["intake"])
    rec.update(over)
    path.write_text(json.dumps(rec, indent=1) + "\n")
    return path


class ClientWorld:
    def __init__(self, tmp, templates=True, remote=False):
        self.tmp = Path(tmp)
        self.names = fresh_names()
        self.env = support.clean_env(self.tmp)
        self.root = support.init_repo(self.tmp / "work space" / "business-workspace", self.env, email=fx.ME)
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        (self.root / "registry" / "pieces.yaml").write_text(json.dumps([
            {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients",
             "owner": "jstarckey5", "seal": True, "pending": False}]))
        if templates:
            for rel in ("machinery/templates", "machinery/schemas", "brain/skills", "brain/lenses"):
                shutil.copytree(support.ROOT / rel, self.root / rel, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__", "eng"))
        self.origin = self.tmp / "sealed origin.git"
        if remote:
            G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
            seed = support.init_repo(self.tmp / "seed", self.env, name="seed", email="seed@example.invalid")
            self._seed(seed)
            G(seed, "remote", "add", "origin", str(self.origin), env=self.env)
            G(seed, "push", "-q", "origin", "main", env=self.env)
            self.clones = {"jacob": self.clone("jacob clone", "jacob", fx.ME),
                           "jake": self.clone("jake clone", "jake", fx.OTHER)}
        else:
            only = support.init_repo(self.tmp / "jacob clone", self.env, name="jacob", email=fx.ME)
            self._seed(only)
            self.clones = {"jacob": only}
        self.sealed = self.clones["jacob"]
        self.roomnew = _RoomNew()

    def _seed(self, repo):
        (repo / "registry" / "rooms").mkdir(parents=True)
        (repo / "registry" / "rooms" / ".gitkeep").write_text("")
        (repo / "README.md").write_text("practice sealed repository\n")
        G(repo, "add", "-A", env=self.env)
        G(repo, "commit", "-q", "-m", "seed", env=self.env)

    def clone(self, name, who, email):
        d = self.tmp / name
        G(self.tmp, "clone", "-q", str(self.origin), str(d), env=self.env)
        G(d, "config", "--local", "user.name", who, env=self.env)
        G(d, "config", "--local", "user.email", email, env=self.env)
        return d

    def new_room(self, who="jacob", **over):
        """Create a room through the real code (not a hand-built folder). Returns the room's folder."""
        sealed = self.clones[who]
        rid = self.roomnew.create(self.root, sealed, answers(self.names, **over), person=who, git=support.GIT,
                                  env=self.env)
        return sealed / rid

    def push(self, who="jacob"):
        G(self.clones[who], "push", "-q", "origin", "HEAD:refs/heads/main", env=self.env)

    def pull(self, who):
        G(self.clones[who], "pull", "-q", "--no-rebase", "origin", "main", env=self.env)


def fake_tty(answers_):
    return fx.FakeTty(list(answers_))


def out_err():
    return io.StringIO(), io.StringIO()
