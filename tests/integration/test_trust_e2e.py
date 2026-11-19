"""Spec 07c done-when, end to end with synthetic data: the practice client reaches BUILD-READY through the real code paths: the proposal
rendered by `eng close`, the attack panel (a fake model), the triage and fix of a finding, both developers' signatures at fake
terminals, the client's approval email filed as a plain file, and `eng open <room> implement` refused until both signatures are
current (T33). A pack with one signature cannot pass; a late input afterwards makes both signatures STALE (T32, CR-7).

No network, no real model call."""
import io
import unittest

from tests import approvefix as fx, optfix, recfix, roomfix, support, trustfix
from tests.unit.test_attack import FakeInvoke, finding
from bwlib import attack, close, intake, launcher, roomgates, status

G = support.git
PEOPLE = {"jacob", "jake"}


class BuildReadyTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = trustfix.TrustWorld(self.tmp, remote=True)
        self.room = self.w.room

    def facts(self):
        return status.collect(self.room, people=PEOPLE)

    def gate(self, gid):
        return {g["id"]: g for g in self.facts()["gates"]}[gid]

    def route(self):
        f = self.facts()
        return roomgates.default_phase({g["id"]: g["state"] for g in f["gates"]}, f["late"])[0]

    def close(self):
        out, err = io.StringIO(), io.StringIO()
        tty = fx.FakeTty(["a session", "package next", "nobody touches the registry"])

        def push(repo, branch):
            r = support.run([support.GIT, "push", "-q", str(self.w.origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.w.env)
            return r.returncode == 0, (r.stderr or r.stdout).strip()
        rc = close.run(["--to", str(self.room)], close.Deps(root=self.w.root, open_tty=lambda: tty, push=push, leak=roomfix.NOLEAK,
                                                            out=out, err=err, state_dir=self.tmp / "bw state", env=self.w.env,
                                                            fetch=None, table=lambda: {}))
        self.assertEqual(rc, 0, err.getvalue())
        return err.getvalue()

    def test_the_practice_client_reaches_build_ready(self):
        # 1. the package is written (the package playbook); eng close renders the proposal and commits it
        self.w.package(render=False)
        notes = self.close()
        self.assertIn("rendered deliverables/package", notes)
        shown = G(self.w.origin, "show", "main:%s/deliverables/package/proposal.md" % self.room.name, env=self.w.env).stdout
        for head in ("## Our judgement", "## What we earn, and what you should know about it", "## How sure we are"):
            self.assertIn(head, shown)
        self.assertEqual(self.gate("G7")["state"], "PASS", self.gate("G7"))
        self.assertEqual(self.route(), "attack")

        # 2. nobody can sign before the panel ran: the send-time check re-runs G6
        self.assertEqual(self.w.sign("jacob"), 1)
        self.assertIn("attack panel has not run", self.w.err.getvalue())

        # 3. the panel finds a major problem; one signature is still refused while it is open
        attack.run_panel(self.room, person="jacob", invoke=FakeInvoke({"advocate": [finding("major", "conflict", "understated")]}),
                         bundle_parent=self.tmp)
        self.assertEqual(self.gate("G6")["state"], "FAIL")
        self.assertEqual(self.w.sign("jacob"), 1)
        self.assertIn("blocker or major", self.w.err.getvalue())

        # 4. the operator triages it (accepted), the package is fixed, the proposal is rendered again and a fresh panel reviews the fix
        (fid,) = list(records_of(self.room, "finding"))
        recfix.put(self.room, "triage", 1, finding=fid, person="jacob", disposition="accepted")
        self.w.package(n=2, render=False, judgements=[{"text": "We think this is simplest, and we say plainly what we earn from it."}])
        self.close()
        self.assertEqual(self.gate("G7")["state"], "PASS", self.gate("G7"))
        self.assertEqual(self.gate("G6")["state"], "FAIL")                  # every earlier run is STALE: nothing reviewed the fix yet
        attack.run_panel(self.room, person="jacob", invoke=FakeInvoke(), bundle_parent=self.tmp, continue_=True)
        self.assertEqual(self.gate("G6")["state"], "PASS", self.gate("G6"))
        self.assertEqual(self.route(), "package")                            # the signing step

        # 5. ONE signature cannot pass; BOTH complete it (an author may sign)
        self.assertEqual(self.w.sign("jacob"), 0, self.w.err.getvalue())
        self.assertEqual(self.gate("G8")["state"], "FAIL")
        self.assertIn("jake", self.gate("G8")["note"])
        with self.assertRaises(launcher.Refusal):
            launcher._phase_for("implement", self.facts(), lambda line: None)       # T33: Implement is refused
        self.assertEqual(self.w.sign("jake"), 0, self.w.err.getvalue())
        g8 = self.gate("G8")
        self.assertEqual(g8["state"], "PASS", g8)
        self.assertIn("warning", g8["note"])                                  # the client's email is not filed yet

        # 6. the client's approval email is filed as a plain file: the warning goes, nothing else changes
        reply = self.tmp / "reply.txt"
        reply.write_text("Yes, please go ahead with the ready-made tools.\n")
        intake.file_client_approval(self.room, reply, person="jacob", aliases_provider=lambda: intake.registry_aliases(self.w.sealed))
        g8 = self.gate("G8")
        self.assertEqual(g8["state"], "PASS")
        self.assertNotIn("warning", g8["note"])
        self.assertEqual(self.route(), "implement")
        with self.assertRaises(launcher.UsageError) as e:                    # build-ready: the step itself is the deferred 07f
            launcher._phase_for("implement", self.facts(), lambda line: None)
        self.assertIn("07f", str(e.exception))

        # 7. CR-7: a late client input makes both signatures STALE, the package STALE, and sends the person to the frame step
        roomfix.put_input(self.room, 70, "A late note: the client also wants credit notes.\n", source="typed")
        self.assertEqual(self.gate("G8")["state"], "FAIL")
        self.assertIn("STALE", self.gate("G8")["note"])
        self.assertEqual(self.gate("G7")["state"], "FAIL")
        self.assertEqual(self.route(), "frame")
        with self.assertRaises(launcher.Refusal):
            launcher._phase_for("implement", self.facts(), lambda line: None)
        text = status.render(self.facts())
        self.assertIn("STALE until framed again: plan, playback, options, cost lines, package, signatures", text)


def records_of(room, typ):
    from bwlib import records
    return records.load_all(room, "room")[0][typ]


if __name__ == "__main__":
    unittest.main()
