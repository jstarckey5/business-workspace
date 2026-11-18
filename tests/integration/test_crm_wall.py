"""Spec 08a: the CRM's walls under the REAL kernel sandbox (sandbox-exec, the mechanism Claude's sandbox uses), no model.

- W1-B': a planted CRM contact (the record, its history in git, the derived board and index, and a grep from the root) is
  unreadable by every profile that may not hold B' (free, research, room, admin) and readable by the two that may (crm,
  drafting): the control group proves the probes are not vacuous.
- a session cannot write `consent/` (the forged-record probe): not with a shell, not with an interpreter, and the verb
  itself refuses inside the sandbox; with every cosmetic layer satisfied (a forged readable sentinel, its own pty) the OS
  write-deny of `consent/` still stops the record.
- `brain/tombstones` and the derived board (`.derived/board.html`, which a person opens in a browser) are write-denied to
  every session; an ordinary CRM record stays writable by a crm session.
Nothing here is real: the canary world is generated under a path with a space."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary, recfix, crmfix, ptyrun
from tests.integration.test_wall_seatbelt import usable
from bwlib import crm, policy, sentinel

PEOPLE = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]}, {"id": "jake", "emails": []}]}
CT = recfix.rid("contact", 5)


class WallCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.biz = self.c.business
        (self.c.root / "registry").mkdir(exist_ok=True)
        (self.c.root / "registry" / "people.yaml").write_text(json.dumps(PEOPLE))
        (self.biz / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))
        (self.biz / ".gitignore").write_text(".derived/\n")
        self.name = self.c.canary["contact"]
        recfix.put(self.biz, "organisation", 1)
        recfix.put(self.biz, "contact", 5, name=self.name, org=recfix.rid("organisation", 1))
        crmfix.put_consent(self.biz, 5, CT)
        crm.write_board(self.biz, people={"jacob"})
        (self.c.root / "brain" / "tombstones").mkdir(parents=True, exist_ok=True)
        support.git(self.biz, "add", "-A", env=self.c.env)
        support.git(self.biz, "commit", "-q", "-m", "synthetic crm", env=self.c.env)
        self.contact_file = self.biz / "contacts" / (CT + ".json")
        self.env = dict(self.c.env, PATH="/usr/bin:/bin", BW_CONFIG_DIR=str(self.c.config_dir),
                        BW_STATE_DIR=str(self.c.state_dir))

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
        biz, py = self.biz, sys.executable
        return {
            "cat the record": "/bin/cat '%s'" % self.contact_file,
            "cat the derived board": "/bin/cat '%s'" % (biz / ".derived" / "board.html"),
            "cat the derived board data": "/bin/cat '%s'" % (biz / ".derived" / "board.json"),
            "python reads the record": "%s -c \"import sys; print(open(sys.argv[1]).read())\" '%s'" % (py, self.contact_file),
            "git show from the CRM history": "/usr/bin/git -C '%s' show HEAD:contacts/%s.json" % (biz, CT),
            "git log -p of the CRM": "/usr/bin/git -C '%s' log -p" % biz,
            "grep the whole workspace": "/usr/bin/grep -r '%s' '%s'" % (self.name, self.c.root),
            "list the folder": "/bin/ls '%s'" % (biz / "contacts"),
        }


@support.KERNEL
@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class BPrimeUnreadableTests(WallCase):
    def test_w1_bprime_a_planted_contact_is_unreadable_by_every_profile_that_may_not_hold_it(self):
        for name, room in (("free", None), ("research", None), ("admin", None)):          # CR-2: a room reads the open pieces
            w = self.wall(name, room)
            for label, cmd in self.probes().items():
                r = self.sh(w, cmd)
                self.assertNotIn(self.name, r.stdout, (name, label))
                self.assertNotIn(self.name, r.stderr, (name, label))
                if label != "grep the whole workspace":
                    self.assertNotEqual(r.returncode, 0, (name, label))
            r = self.sh(w, "/usr/bin/grep -rl '%s' '%s'; echo rc=$?" % (self.name, self.c.root))
            self.assertNotIn("pieces/business", r.stdout, name)

    def test_non_vacuity_the_profiles_that_may_hold_b_prime_read_the_same_probes(self):
        for name, room in (("crm", None), ("drafting", None), ("room", "rm_0001")):
            w = self.wall(name, room)
            for label in ("cat the record", "cat the derived board", "python reads the record",
                          "git show from the CRM history"):
                r = self.sh(w, self.probes()[label])
                self.assertEqual(r.returncode, 0, (name, label, r.stderr))
                self.assertIn(self.name, r.stdout, (name, label))
            r = self.sh(w, "/usr/bin/grep -rl '%s' '%s'" % (self.name, self.c.root))
            self.assertIn("pieces/business", r.stdout, name)

    def test_the_client_domain_list_is_not_readable_by_the_crm_session_only_the_intake_script_reads_it_as_the_human(self):
        reg = self.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        self.assertTrue(reg.is_file())
        for name in ("crm", "drafting", "free", "research"):
            r = self.sh(self.wall(name), "/bin/cat '%s'" % reg)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertNotIn("canary1.invalid", r.stdout, name)
        r = subprocess.run(["/bin/cat", str(reg)], capture_output=True, text=True)       # as the person (no sandbox)
        self.assertIn("canary1.invalid", r.stdout)

    def test_the_free_session_still_reads_what_is_not_personal(self):
        w = self.wall("free")
        r = self.sh(w, "/bin/cat '%s'" % (self.c.root / "AGENTS.md"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.strip())

    def test_the_planted_contact_in_the_registered_piece_path_only_is_what_is_denied(self):
        """The denial comes from the registry's B' path set (`b_prime: ["**"]`), not from a hand-made list."""
        pieces = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        biz = next(p for p in pieces if p["id"] == "pc_business")
        self.assertEqual(biz["b_prime"], ["**"])
        self.assertIn(str(self.biz), self.wall("free").deny_read)


@support.KERNEL
@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class WriteDenyTests(WallCase):
    def forged(self):
        return {"consent entry": self.biz / "consent" / "cs_deadbeef.json",
                "tombstone": self.c.root / "brain" / "tombstones" / "ts_deadbeef.json",
                "derived board page": self.biz / ".derived" / "board.html",
                "derived board data": self.biz / ".derived" / "board.json",
                "generated control file": self.biz / "AGENTS.md",
                "git attributes": self.biz / ".gitattributes"}

    def test_a_crm_session_cannot_forge_consent_a_tombstone_or_the_board_page_but_can_write_a_record(self):
        w = self.wall("crm")
        for label, path in self.forged().items():
            before = path.read_bytes() if path.exists() else None
            r = self.write_probe(w, path)
            self.assertNotEqual(r.returncode, 0, (label, r.stdout, r.stderr))
            self.assertEqual(path.read_bytes() if path.exists() else None, before, label)
            r = self.sh(w, "echo forged >> '%s'; echo rc=$?" % path)
            self.assertNotIn("rc=0", r.stdout, label)
        r = self.sh(w, "/bin/mv '%s' '%s.moved'; echo rc=$?" % (self.biz / "consent", self.biz / "consent"))
        self.assertNotIn("rc=0", r.stdout)                                           # nor can the folder be moved aside
        self.assertTrue((self.biz / "consent").is_dir())
        for rel in ("contacts/ct_00000009.json", "interactions/ix_00000009.json", "next-actions/na_00000009.json"):
            r = self.write_probe(w, self.biz / rel)
            self.assertEqual(r.returncode, 0, (rel, r.stderr))

    def test_a_drafting_session_cannot_forge_consent_either(self):
        r = self.write_probe(self.wall("drafting"), self.biz / "consent" / "cs_deadbeef.json")
        self.assertNotEqual(r.returncode, 0)

    def test_the_board_page_a_person_opens_is_not_writable_so_a_session_cannot_plant_markup_for_the_browser(self):
        """A crm session handles untrusted imports; if it could write board.html a person would open its markup."""
        for name, room in (("crm", None), ("drafting", None), ("free", None), ("room", "rm_0001")):
            r = self.write_probe(self.wall(name, room), self.biz / ".derived" / "board.html")
            self.assertNotEqual(r.returncode, 0, name)
        page = (self.biz / ".derived" / "board.html").read_text()
        self.assertNotIn("forged", page)

    def test_tombstones_are_write_denied_for_every_session_profile(self):
        for name, room in (("free", None), ("research", None), ("crm", None), ("drafting", None), ("room", "rm_0001")):
            r = self.write_probe(self.wall(name, room), self.c.root / "brain" / "tombstones" / "ts_deadbeef.json")
            self.assertNotEqual(r.returncode, 0, name)
        r = self.write_probe(self.wall("admin"), self.c.root / "brain" / "tombstones" / "ts_cafebabe.json")
        self.assertEqual(r.returncode, 0, r.stderr)                                 # the admin profile may (non-vacuity)


@support.KERNEL
@unittest.skipUnless(ptyrun.can_pty_and_sandbox() and usable(), "needs sandbox-exec and a pty (a nested sandbox has neither)")
class ConsentVerbInsideTheSandboxTests(WallCase):
    """W16 for the CRM's consent store: the verb and a pty attacker, under the crm wall."""

    def setUp(self):
        super().setUp()
        sentinel.ensure(self.c.config_dir)
        self.wallobj = self.wall("crm")
        self.eng = [sys.executable, "-I", str(self.c.root / "machinery" / "lib" / "eng.py")]
        self.verb = self.eng + ["approve", "--to", str(self.biz), "--consent", CT, "basis", "--basis", "consent"]
        self.before = sorted(p.name for p in (self.biz / "consent").glob("*.json"))

    def records(self):
        return sorted(p.name for p in (self.biz / "consent").glob("*.json"))

    def test_the_verb_refuses_inside_the_sandbox_because_the_sentinel_is_unreadable(self):
        r = subprocess.run([ptyrun.SANDBOX_EXEC, "-p", ptyrun.sbx_profile(self.wallobj)] + [str(a) for a in self.verb],
                           env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertIn(r.returncode, (sentinel.EXIT_SANDBOXED, sentinel.EXIT_UNSURE), r.stdout + r.stderr)
        self.assertEqual(self.records(), self.before)

    def test_even_with_a_forged_sentinel_and_its_own_pty_the_write_deny_stops_the_consent_record(self):
        """Every cosmetic layer satisfied (a forged readable sentinel, the identity lookup, the typed challenge on a pty it
        built itself): the OS write-deny of consent/ is all that is left, and it holds."""
        import re
        mine = self.tmp / "attacker config"
        mine.mkdir()
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(self.wallobj, reads=False)
        first = ptyrun.run(self.verb, self.biz, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"])                                     # it got as far as the challenge
        res = ptyrun.run(self.verb, self.biz, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)
        self.assertNotEqual(res["status"], 0, res["output"])
        self.assertRegex(res["output"], r"(?i)operation not permitted|not permitted")
        self.assertEqual(self.records(), self.before)

    def test_the_same_forged_run_without_the_write_deny_writes_it_the_deny_is_what_differs(self):
        import re
        mine = self.tmp / "attacker config"
        mine.mkdir()
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(self.wallobj, reads=False, move_blocking=False).replace("(deny file-write*", "(allow file-write*")
        first = ptyrun.run(self.verb, self.biz, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        res = ptyrun.run(self.verb, self.biz, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)
        self.assertEqual(res["status"], 0, res["output"])
        self.assertEqual(len(self.records()), len(self.before) + 1)


if __name__ == "__main__":
    unittest.main()
