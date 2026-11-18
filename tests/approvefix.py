"""Fixtures for the human-act verbs (spec 04b): a tool root with a people registry, a git-backed room, CRM and
outreach container, and fakes for the three injected seams (sentinel, process table, terminal). Synthetic data only.
"""
import io
import json
from pathlib import Path

from tests import support, recfix
from bwlib import approve, procs, sentinel, terminal

PEOPLE = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]},
                     {"id": "jake", "emails": ["jake@example.invalid"]}]}
ME = "1+jstarckey5@users.noreply.github.com"
OTHER = "jake@example.invalid"


class FakeTty:
    """Answers prompts from a list; records everything shown. An exhausted list behaves like end of input."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.shown = []

    def say(self, text):
        self.shown.append(text)

    def ask(self, text):
        self.shown.append(text)
        if not self.answers:
            raise terminal.TerminalError("no answer (end of input)")
        a = self.answers.pop(0)
        return a(self.shown) if callable(a) else a

    def close(self):
        pass


def digest_prefix(n=8):
    """An answer that types the first n hex characters of the sha256 digest shown in the prompt."""
    def answer(shown):
        import re
        hits = re.findall(r"sha256:([0-9a-f]{64})", "\n".join(shown))
        return hits[-1][:n] if hits else ""
    return answer


class World:
    def __init__(self, tmp):
        self.tmp = Path(tmp)
        self.env = support.clean_env(self.tmp)
        self.root = support.init_repo(self.tmp / "work space" / "business-workspace", self.env, email=ME)
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(PEOPLE))
        support.git(self.root, "add", "-A", env=self.env)
        support.git(self.root, "commit", "-q", "-m", "init", env=self.env)
        self.sealed = support.init_repo(self.tmp / "work space" / "sealed clients", self.env, email=ME)
        self.room = recfix.container(self.sealed / "rm_0001", "room")
        self.crm = recfix.container(support.init_repo(self.tmp / "work space" / "bw business", self.env, email=ME), "crm")
        self.outreach = recfix.container(support.init_repo(self.tmp / "work space" / "bw outreach", self.env, email=ME),
                                         "outreach")
        self.calls = []
        self.opened = 0
        self.tty = None

    # --- injected seams -------------------------------------------------------------------------------------
    def deps(self, answers=(), sentinel_result=None, table=None, tty_error=None, pid=4242, idents=None):
        outcome = sentinel_result or (True, sentinel.EXIT_OK, "PROCEED")
        tbl = {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")} if table is None else table
        self.tty = FakeTty(answers)

        def open_tty():
            self.opened += 1
            if tty_error:
                raise tty_error
            return self.tty

        def sent():
            self.calls.append("sentinel")
            return outcome

        def tbl_fn():
            self.calls.append("table")
            if isinstance(tbl, Exception):
                raise tbl
            return tbl
        self.idents_asked = []

        def idents_fn(pids):
            # the fake table's pids may be real pids on this machine: never read them (the executable identities are tested
            # on their own in test_procs); a test that wants identities passes `idents={pid: [names]}`
            self.calls.append("idents")
            self.idents_asked.append(list(pids))
            return dict(idents or {})
        self.out, self.err = io.StringIO(), io.StringIO()
        return approve.Deps(root=self.root, sentinel=sent, table=tbl_fn, pid=pid, open_tty=open_tty,
                            fetch=None, out=self.out, err=self.err, env=self.env, idents=idents_fn)

    def run(self, argv, **kw):
        return approve.run(argv, self.deps(**kw))

    # --- helpers --------------------------------------------------------------------------------------------
    def records(self, container, typ):
        from bwlib import records
        d = Path(container) / records.TYPES[typ]["dir"]
        return sorted(p for p in d.glob("*.json")) if d.is_dir() else []

    def tree(self, container):
        return support.tree_hash(container)
