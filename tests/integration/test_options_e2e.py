"""Spec 07b done-when, end to end with synthetic data: the practice client reaches a priced options pack with sourced claims, using
the real code paths (`engctl` verbs, the snapshot fetch, the verifier with a fake model, the gates, `eng close`), and a late input
afterwards makes everything STALE, holds the client pack back and sends the person to the frame step (W26b).

No network, no real model call: the curl runner, the resolver and the verifier model are injected."""
import contextlib
import datetime
import io
import json
import unittest

from tests import support, recfix, roomfix, optfix, approvefix as fx
from bwlib import clock, close, engctl, gates, records, roomgates, snapshot, status, verifier

G = support.git
PEOPLE = {"jacob", "jake"}
PUBLIC = "93.184.216.34"


def engctl_out(verb, args, room):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = engctl.VERBS[verb](list(args), str(room))
    assert rc == 0, (verb, args)
    return out.getvalue().strip()


class E2E(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp, remote=True)
        self.room = self.w.new_room()
        self.addCleanup(clock.set_clock, None)
        clock.set_clock(datetime.datetime(2026, 11, 20, 10, 0, 0, tzinfo=datetime.timezone.utc))

    def gate(self, gid):
        return {g["id"]: g for g in status.collect(self.room, people=PEOPLE)["gates"]}[gid]

    def deps(self):
        self.out, self.err = io.StringIO(), io.StringIO()
        self.tty = fx.FakeTty(["a session", "options next", "nobody touches the registry"])

        def push(repo, branch):
            r = support.run([support.GIT, "push", "-q", str(self.w.origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.w.env)
            return r.returncode == 0, (r.stderr or r.stdout).strip()
        return close.Deps(root=self.w.root, open_tty=lambda: self.tty, push=push, leak=roomfix.NOLEAK, out=self.out, err=self.err,
                          state_dir=self.tmp / "bw state", env=self.w.env, fetch=None, table=lambda: {})

    def test_the_practice_client_reaches_a_priced_options_pack_with_sourced_claims(self):
        room = self.room
        # 1. the frame step (07a), with a person-confirmed due date
        optfix.frame_the_room(room)
        self.assertEqual(self.gate("G2")["state"], "PASS", self.gate("G2"))
        self.assertEqual(roomgates.default_phase({g["id"]: g["state"] for g in status.collect(room, people=PEOPLE)["gates"]},
                                                 status.collect(room, people=PEOPLE)["late"])[0], "options")

        # 2. a person confirms the domain, then the session fetches ONE page under the URL rules and files it
        recfix.put(room, "fetch-allowlist", 1, domains=["vendor.invalid"])
        names = [self.w.names[k] for k in ("alias", "short", "domain", "canary")]

        def curl(argv):
            with open(argv[argv.index("--output") + 1], "w") as fh:
                fh.write(optfix.PAGE + "<p>%s</p>" % ("padding text " * 30))
            return 0, "200 "
        snap = snapshot.fetch(room, "https://vendor.invalid/pricing", person="jacob", names=names,
                              resolver=lambda h, p: [PUBLIC], run=curl)
        # 3. the session writes a claim that names the snapshot; the verifier is not run yet, so G3 says so
        optfix.write_rates(self.w.sealed)
        recfix.put(room, "source-claim", 1, statement="The vendor charges 20 a month per team", source_type="opened-page",
                   source_url="https://vendor.invalid/pricing", quote=optfix.QUOTE, retrieved="2026-11-20", snapshot=snap["id"])
        claim = recfix.rid("source-claim", 1)
        recfix.put(room, "criteria", 1, revision=0, criteria=[{"name": "cost", "weight": 3}])
        optfix.write_dialbox(room)
        digest = engctl_out("digest", ["requirements"], room)         # the session cannot compute a sha256: engctl prints it
        for i, kind in enumerate(optfix.CODES, 1):
            recfix.put(room, "option", i, label="Option %d" % i, summary="A plain description.", kind=kind,
                       settings=optfix.settings_for(kind), built_from={"requirements_digest": digest},
                       claims=[claim] if kind == "zero-custom-code" else [],
                       linchpins=[{"what": "it costs about 20 a month", "supports": [claim]}] if kind == "zero-custom-code" else [])
        self.assertIn("not checked", self.gate("G3")["note"])

        # 4. the operator runs the verifier (a fake model here): the claim becomes class A and G3 passes
        rows = verifier.run_pages(room, person="jacob", invoke=lambda text, schema: {"verdicts": [
            {"claim": l.split(" | ")[0][2:], "supports": True} for l in text.splitlines() if l.startswith("- sc_")]})
        self.assertEqual([r["state"] for r in rows], ["verified"])
        self.assertEqual(self.gate("G3")["state"], "PASS", self.gate("G3"))

        # 5. the price step: six lines per option, each stamped with the digest engctl prints for its option
        n = 100
        for i, kind in enumerate(optfix.CODES, 1):
            od = engctl_out("digest", ["option", recfix.rid("option", i)], room)
            for line, (payee, unit, lo, li, bd) in optfix.LINE_SPEC.items():
                n += 1
                extra = dict(rate=50, rate_source="rates:rate_band") if line == "build-hours" else {}
                recfix.put(room, "cost-line", n, option=recfix.rid("option", i), line=line, payee=payee, unit=unit, low=lo,
                           likely=li, bad_day=bd, kind="estimate", reference_class="integration", as_of="2026-11-20",
                           priced_against={"option_digest": od}, **extra)
        self.assertEqual(self.gate("G5")["state"], "PASS", self.gate("G5"))
        self.assertEqual(self.gate("G5P")["state"], "PASS", self.gate("G5P"))

        # 6. eng close renders the pack offline and commits it with the room
        rc = close.run(["--to", str(room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertIn("rendered deliverables/options-pack", self.err.getvalue())
        shown = G(self.w.origin, "show", "main:%s/deliverables/options-pack/options-pack.md" % room.name, env=self.w.env).stdout
        self.assertIn("## How sure we are", shown)
        self.assertIn("checked against the page itself", shown)
        self.assertIn("Who receives the money:", shown)
        # nothing of the room is left uncommitted (the rates file is the owner's, in the sealed repo root, outside the room)
        self.assertEqual(G(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "?? rates.yaml")
        self.assertEqual(roomgates.default_phase({g["id"]: g["state"] for g in status.collect(room, people=PEOPLE)["gates"]},
                                                 status.collect(room, people=PEOPLE)["late"])[0], "package")

        # 7. W26b: a late input makes the options and prices STALE, holds the pack back, and the board says so
        roomfix.put_input(room, 2, "A late note: the client also wants credit notes.\n", source="typed")
        f = status.collect(room, people=PEOPLE)
        self.assertEqual(f["late"]["new_inputs"], 1)
        self.assertIn("options", f["late"]["stale"])
        self.assertEqual({g["id"]: g["state"] for g in f["gates"]}["G5P"], "FAIL")
        text = status.render(f)
        self.assertIn("1 new input since the frame", text)
        self.assertIn("STALE until framed again: plan, playback, options, cost lines", text)
        self.assertEqual([g["id"] for g in gates.blocking(f["gates"]) if g["id"] not in ("G7", "G8")], ["G2P", "G5P"])
        rc = close.run(["--to", str(room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())                       # saving is never blocked
        self.assertIn("options pack was NOT rendered", self.err.getvalue())
        self.assertFalse((room / "deliverables" / "options-pack" / "options-pack.md").exists())
        self.assertEqual(roomgates.default_phase({g["id"]: g["state"] for g in f["gates"]}, f["late"])[0], "frame")


if __name__ == "__main__":
    unittest.main()
