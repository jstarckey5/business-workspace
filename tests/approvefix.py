"""Fixtures for the human-act verbs (spec 04b): a tool root with a people registry, a git-backed room, CRM and
outreach container. Synthetic data only.
"""
import io
import json
from pathlib import Path

from tests import support, recfix
from bwlib import approve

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
    def deps(self, **_ignored):
        """The verbs take no terminal, sentinel or process table any more (owner decision 2026-11-18); keyword arguments that
        configured them are accepted and ignored so older call sites keep working."""
        self.out, self.err = io.StringIO(), io.StringIO()
        return approve.Deps(root=self.root, fetch=None, out=self.out, err=self.err, env=self.env)

    def run(self, argv, **kw):
        return approve.run(argv, self.deps(**kw))

    # --- helpers --------------------------------------------------------------------------------------------
    def records(self, container, typ):
        from bwlib import records
        d = Path(container) / records.TYPES[typ]["dir"]
        return sorted(p for p in d.glob("*.json")) if d.is_dir() else []

    def tree(self, container):
        return support.tree_hash(container)
