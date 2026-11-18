"""Fixtures for the trust step (spec 07c): a practice client with a GOOD options pack (tests/optfix) plus a rendered package, and the
two developers' terminals (jacob, jake) on one checkout. Synthetic data only; nothing here is a client.

`TrustWorld` makes a room through the real code, fills it with `optfix.good_pack`, and offers:
  `sign(who)`  run `eng approve --pack package` as that person at a fake terminal (the repo-local git email is switched),
  `deps(...)`  an `approve.Deps` with every seam faked (sentinel, process table, terminal),
  `package(...)` write the package source records and render the proposal the way `eng close` does.
"""
import io
import json
from pathlib import Path

from tests import approvefix as fx, optfix, recfix, roomfix, support
from bwlib import approve, records

G = support.git


class TrustWorld(roomfix.ClientWorld):
    def __init__(self, tmp, **kw):
        super().__init__(tmp, **kw)
        self.room = self.new_room()
        self.pack = optfix.good_pack(self.room, self.sealed)

    # --- the two terminals ---------------------------------------------------------------------------------------
    def as_person(self, who):
        email = {"jacob": fx.ME, "jake": fx.OTHER}[who]
        G(self.sealed, "config", "--local", "user.email", email, env=self.env)
        G(self.sealed, "config", "--local", "user.name", who, env=self.env)

    def deps(self, answers=()):
        self.tty = fx.FakeTty(list(answers))
        self.out, self.err = io.StringIO(), io.StringIO()
        return approve.Deps(root=self.root, sentinel=lambda: (True, 0, "PROCEED"),
                            table=lambda: {4242: (4000, "Python"), 4000: (3000, "zsh"), 3000: (1, "Terminal")},
                            pid=4242, open_tty=lambda: self.tty, fetch=None, out=self.out, err=self.err, env=self.env,
                            idents=lambda pids: {})

    def approve(self, who, argv, answers=None):
        self.as_person(who)
        return approve.run(["--to", str(self.room)] + list(argv), self.deps(answers if answers is not None else [fx.digest_prefix()]))

    def sign(self, who, slug="package"):
        return self.approve(who, ["--pack", slug])

    # --- the package ---------------------------------------------------------------------------------------------
    def package(self, n=1, render=True, panel=True, **over):
        """The package playbook's output on top of the good options pack: the source record (stamped with the CURRENT digests, as
        `engctl digest` gives them), the proposal rendered the way `eng close` renders it, and the panel's runs on what it rendered
        (the run records `eng admin attack` leaves). Keyword arguments override fields of the package record."""
        from bwlib import optionsmodel as M, packagedoc
        recs, _ = records.load_all(self.room, "room")
        fields = dict(revision=n, recommendation=recfix.rid("recommendation", 1), recommendation_revision=1,
                      built_from={"requirements_digest": records.digest_requirements(recs["requirement"]),
                                  "options_digest": M.options_digest(recs["option"]), "cost_digest": M.cost_digest(recs["cost-line"])},
                      summary="We recommend ready-made tools only, kept simple and easy to leave.",
                      facts=[{"text": "The vendor publishes a flat monthly price for each team.", "refs": [self.pack.claim]},
                             {"text": "You told us the monthly invoice export must land in the shared drive.",
                              "refs": [recfix.rid("requirement", 1)]}],
                      judgements=[{"text": "We think this is the simplest way to meet what you described."}],
                      rank_why={"text": "Keeping things as they are does not meet the need you described.",
                                "requirements": [recfix.rid("requirement", 1)]})
        fields.update(over)
        fields = {k: v for k, v in fields.items() if v is not None}
        recfix.put(self.room, "package", n, **fields)
        if render:
            res = packagedoc.render_room(self.room)
            assert res.written, (res.held_back, res.problems)
            if panel:
                self.panel()

    def panel(self, roles=None, findings=()):
        """Store the panel's run records on the CURRENT inputs (what `eng admin attack` leaves), and the given findings."""
        from bwlib import attack, gates
        recs, _ = records.load_all(self.room, "room")
        digest = attack.attack_digest(self.room, recs)
        for role in (roles or attack.ROSTER):
            attack.file_findings(self.room, role, digest, [f[1] for f in findings if f[0] == role], "jacob")
        return digest

    def records(self, typ):
        d = self.room / records.TYPES[typ]["dir"]
        return sorted(d.glob("*.json")) if d.is_dir() else []

    def load(self, p):
        return json.loads(Path(p).read_text())
