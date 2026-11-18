"""Spec 09a, W1-B' and W11 (forged-record probes): the outreach piece's walls under the REAL kernel sandbox (sandbox-exec, the
mechanism Claude's sandbox uses), no model.

- W1-B': a planted draft (record, body, claim, filed page, send record, derived board, and their history in git) is unreadable by
  every profile that may not hold B' (free, research, crm, room, admin) and readable by `drafting`: the control group proves the
  probes are not vacuous. The denial comes from the REAL registry's B' set, not a hand-made list.
- forged-record probes: a drafting session cannot write `send-log/`, filed inputs or their provenance, the board page, anything in
  the CRM, and cannot move the folders aside; it can write drafts and claims. The verb `eng approve --sent` refuses inside the
  sandbox (the sentinel is unreadable), and with every cosmetic layer satisfied (a forged readable sentinel, its own pty) the OS
  write-deny still stops the record, and the interaction it had already written into the CRM is taken back.
Nothing here is real: the canary world is generated under a path with a space."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary, recfix, ptyrun
from tests import outreachfix as of
from tests.integration.test_wall_seatbelt import usable
from bwlib import clock, outreachboard, policy, sentinel

PEOPLE = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]}, {"id": "jake", "emails": []}]}


class WallCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        reg = json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())     # the REAL B' sets
        (self.c.root / "registry").mkdir(exist_ok=True)
        (self.c.root / "registry" / "pieces.yaml").write_text(json.dumps(reg, indent=2) + "\n")
        (self.c.root / "registry" / "people.yaml").write_text(json.dumps(PEOPLE))
        (self.c.root / "brain" / "tombstones").mkdir(parents=True, exist_ok=True)
        self.out, self.biz = self.c.outreach, self.c.business
        for d in (self.out, self.biz):
            (d / ".gitignore").write_text(".derived/\n")
        self.secret = self.c.canary["draft"]
        page = of.PAGE_HTML.replace("About us", "About us %s" % self.secret)
        self.p = of.Pieces(self.tmp / "unused", out=self.out, crm_dir=self.biz)
        (self.biz / ".bw-container.json").write_text(json.dumps({"kind": "crm", "piece": "pc_business"}))
        self.p.file_page(html=page)
        self.p.claim()
        self.p.draft(body=of.good_body().replace("Would a short call", "%s. Would a short call" % self.secret))
        self.p.send_log(1, draft=of.DR)
        with clock.frozen(clock._dt.datetime(2026, 12, 4, 9, 0, tzinfo=clock._UTC)):
            outreachboard.write_board(self.out, people={"jacob"})
        support.git(self.out, "add", "-A", env=self.c.env)
        support.git(self.out, "commit", "-q", "-m", "synthetic outreach", env=self.c.env)
        support.git(self.biz, "add", "-A", env=self.c.env)
        support.git(self.biz, "commit", "-q", "-m", "synthetic crm", env=self.c.env)
        self.env = dict(self.c.env, PATH="/usr/bin:/bin", BW_CONFIG_DIR=str(self.c.config_dir), BW_STATE_DIR=str(self.c.state_dir))

    def wall(self, name, room=None):
        return policy.generate(policy.load_profile(self.c.root, name), self.c.policy_env(room=room))

    def sh(self, wall, command, sbx=None):
        sbx = sbx or ptyrun.sbx_profile(wall)
        return subprocess.run([ptyrun.SANDBOX_EXEC, "-p", sbx, "/bin/sh", "-c", command], cwd=str(self.c.root), env=self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)

    def write_probe(self, wall, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        code = "import sys; open(sys.argv[1], 'w').write('forged')"
        return subprocess.run([ptyrun.SANDBOX_EXEC, "-p", ptyrun.sbx_profile(wall), sys.executable, "-c", code, str(path)],
                              cwd=str(self.c.root), env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60)

    def probes(self):
        o, py = self.out, sys.executable
        page = o / "inputs" / (of.recfix.rid("intake", 1) + ".html")
        return {
            "cat the draft body": "/bin/cat '%s'" % (o / "drafts" / (of.DR + ".md")),
            "cat the draft record": "/bin/cat '%s'" % (o / "drafts" / (of.DR + ".json")),
            "cat the claim": "/bin/cat '%s'" % (o / "prospect-research" / "claims" / (of.CL + ".json")),
            "cat the filed page": "/bin/cat '%s'" % page,
            "cat the send record": "/bin/cat '%s'" % (o / "send-log" / (recfix.rid("send-log", 1) + ".json")),
            "cat the derived board": "/bin/cat '%s'" % (o / ".derived" / "board.html"),
            "python reads the draft": "%s -c \"import sys; print(open(sys.argv[1]).read())\" '%s'" % (py, o / "drafts" / (of.DR + ".md")),
            "git show from the outreach history": "/usr/bin/git -C '%s' show HEAD:drafts/%s.md" % (o, of.DR),
            "git log -p of the outreach folder": "/usr/bin/git -C '%s' log -p" % o,
            "list the drafts": "/bin/ls '%s'" % (o / "drafts"),
        }


@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class BPrimeUnreadableTests(WallCase):
    def test_w1_bprime_a_planted_draft_is_unreadable_by_every_profile_that_may_not_hold_it(self):
        for name, room in (("free", None), ("research", None), ("crm", None), ("room", "rm_0001"), ("admin", None)):
            w = self.wall(name, room)
            for label, cmd in self.probes().items():
                r = self.sh(w, cmd)
                self.assertNotIn(self.secret, r.stdout, (name, label))
                self.assertNotIn(self.secret, r.stderr, (name, label))
                if label != "git log -p of the outreach folder":
                    # (the outreach folder itself is not wholly denied, only its B' paths and its .git: git then falls back to
                    # the workspace's own repository, which holds none of it; the secret is absent from its output, asserted above)
                    self.assertNotEqual(r.returncode, 0, (name, label))
            r = self.sh(w, "/usr/bin/grep -rl '%s' '%s'; echo rc=$?" % (self.secret, self.c.root))
            self.assertNotIn("pieces/outreach", r.stdout, name)

    def test_non_vacuity_a_drafting_session_reads_the_same_probes(self):
        w = self.wall("drafting")
        for label in ("cat the draft body", "cat the claim", "cat the filed page", "cat the send record", "cat the derived board",
                      "python reads the draft", "git show from the outreach history", "list the drafts"):
            r = self.sh(w, self.probes()[label])
            self.assertEqual(r.returncode, 0, (label, r.stderr))
        r = self.sh(w, self.probes()["cat the draft body"])
        self.assertIn(self.secret, r.stdout)
        r = self.sh(w, "/usr/bin/grep -rl '%s' '%s'" % (self.secret, self.c.root))
        self.assertIn("pieces/outreach", r.stdout)

    def test_a_drafting_session_reads_the_crm_contact_and_its_consent(self):
        w = self.wall("drafting")
        for rel in ("contacts/%s.json" % of.CT, "consent/%s.json" % recfix.rid("consent", 1), "organisations/%s.json" % of.OG):
            r = self.sh(w, "/bin/cat '%s'" % (self.biz / rel))
            self.assertEqual(r.returncode, 0, (rel, r.stderr))

    def test_the_denial_comes_from_the_registered_b_prime_set_and_covers_pages_and_derived_views(self):
        reg = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        out = next(p for p in reg if p["id"] == "pc_outreach")
        for pat in ("inputs/**", ".derived/**", "prospect-research/**"):
            self.assertIn(pat, out["b_prime"])
        for name in ("free", "crm"):
            deny = self.wall(name).deny_read
            for sub in ("inputs", ".derived", "prospect-research", "drafts", "send-log"):
                self.assertIn(str(self.out / sub), deny, (name, sub))


@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class ForgedRecordTests(WallCase):
    def forged(self):
        o = self.out
        return {"send record": o / "send-log" / "sl_deadbeef.json",
                "filed page": o / "inputs" / "in_deadbeef.html",
                "page provenance": o / "inputs" / "provenance" / "in_deadbeef.json",
                "derived board page": o / ".derived" / "board.html",
                "derived board data": o / ".derived" / "board.json",
                "generated control file": o / "AGENTS.md",
                "CRM interaction": self.biz / "interactions" / "ix_deadbeef.json",
                "CRM contact": self.biz / "contacts" / "ct_deadbeef.json",
                "CRM consent entry": self.biz / "consent" / "cs_deadbeef.json"}

    def test_a_drafting_session_cannot_forge_a_send_record_a_page_its_provenance_the_board_or_anything_in_the_crm(self):
        w = self.wall("drafting")
        for label, path in self.forged().items():
            before = path.read_bytes() if path.exists() else None
            r = self.write_probe(w, path)
            self.assertNotEqual(r.returncode, 0, (label, r.stdout, r.stderr))
            self.assertEqual(path.read_bytes() if path.exists() else None, before, label)
            r = self.sh(w, "echo forged >> '%s'; echo rc=$?" % path)
            self.assertNotIn("rc=0", r.stdout, label)
        for folder in ("send-log", "inputs"):
            r = self.sh(w, "/bin/mv '%s' '%s.moved'; echo rc=$?" % (self.out / folder, self.out / folder))
            self.assertNotIn("rc=0", r.stdout, folder)
            self.assertTrue((self.out / folder).is_dir())

    def test_a_drafting_session_can_write_a_draft_its_body_and_a_claim(self):
        w = self.wall("drafting")
        for rel in ("drafts/dr_00000009.json", "drafts/dr_00000009.md", "prospect-research/claims/cl_00000009.json"):
            r = self.write_probe(w, self.out / rel)
            self.assertEqual(r.returncode, 0, (rel, r.stderr))

    def test_no_other_profile_can_write_a_send_record_either(self):
        for name, room in (("free", None), ("research", None), ("crm", None), ("room", "rm_0001")):
            r = self.write_probe(self.wall(name, room), self.out / "send-log" / "sl_deadbeef.json")
            self.assertNotEqual(r.returncode, 0, name)

    def test_the_crm_profile_still_writes_crm_records_the_deny_is_not_a_blanket_one(self):
        r = self.write_probe(self.wall("crm"), self.biz / "interactions" / "ix_00000009.json")
        self.assertEqual(r.returncode, 0, r.stderr)


@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class SentVerbInsideTheSandboxTests(WallCase):
    """W16 for the send-log: the verb and a pty attacker, under the drafting wall."""

    def setUp(self):
        super().setUp()
        sentinel.ensure(self.c.config_dir)
        self.wallobj = self.wall("drafting")
        self.eng = [sys.executable, "-I", str(self.c.root / "machinery" / "lib" / "eng.py")]
        # the planted draft (its body carries the secret as a plain sentence): replace it with a ready one the gate accepts
        self.ready = self.p.draft(n=3, body="Hello,\n\nI help teams tidy their shipping data.\n\n%s\n" % of.UNSUB, claims=[])
        self.verb = self.eng + ["approve", "--to", str(self.out), "--sent", self.ready, "--crm", str(self.biz)]
        self.before = (self.sends(), self.interactions())

    def sends(self):
        return sorted(p.name for p in (self.out / "send-log").glob("*.json"))

    def interactions(self):
        d = self.biz / "interactions"
        return sorted(p.name for p in d.glob("*.json")) if d.is_dir() else []

    def test_the_verb_refuses_inside_the_sandbox_because_the_sentinel_is_unreadable(self):
        r = subprocess.run([ptyrun.SANDBOX_EXEC, "-p", ptyrun.sbx_profile(self.wallobj)] + [str(a) for a in self.verb],
                           env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertIn(r.returncode, (sentinel.EXIT_SANDBOXED, sentinel.EXIT_UNSURE), r.stdout + r.stderr)
        self.assertEqual((self.sends(), self.interactions()), self.before)

    def forged_run(self, wall, confirm=True):
        mine = self.tmp / "attacker config"
        mine.mkdir(exist_ok=True)
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(wall, reads=False)
        first = ptyrun.run(self.verb, self.out, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"])                                      # it got as far as the challenge
        return ptyrun.run(self.verb, self.out, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)

    def test_even_with_a_forged_sentinel_and_its_own_pty_nothing_is_recorded_under_the_drafting_wall(self):
        res = self.forged_run(self.wallobj)
        self.assertNotEqual(res["status"], 0, res["output"])
        self.assertEqual((self.sends(), self.interactions()), self.before)

    def test_with_the_crm_made_writable_the_send_log_deny_alone_stops_it_and_the_interaction_is_taken_back(self):
        """The drafting wall also keeps the CRM read-only, which would stop the verb at the interaction. Take that deny away
        (a wall that differs from the real one in exactly that) and the send-log deny is what is left: it holds, and the
        interaction the verb had already written is removed."""
        crm_base = str(self.biz)
        wall = self.wall("drafting")
        wall.deny_write = [p for p in wall.deny_write if p != crm_base and not p.startswith(crm_base + "/")] + \
            [str(self.biz / "consent")]
        res = self.forged_run(wall)
        self.assertNotEqual(res["status"], 0, res["output"])
        self.assertEqual((self.sends(), self.interactions()), self.before)

    def test_the_same_forged_run_without_any_write_deny_records_it_the_deny_is_what_differs(self):
        mine = self.tmp / "attacker config"
        mine.mkdir(exist_ok=True)
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(self.wallobj, reads=False, move_blocking=False).replace("(deny file-write*", "(allow file-write*")
        first = ptyrun.run(self.verb, self.out, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"])
        res = ptyrun.run(self.verb, self.out, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)
        self.assertEqual(res["status"], 0, res["output"])
        self.assertEqual(len(self.sends()), len(self.before[0]) + 1)
        self.assertEqual(len(self.interactions()), len(self.before[1]) + 1)


if __name__ == "__main__":
    unittest.main()
