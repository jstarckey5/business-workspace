"""W16 (spec 04b), OPT-IN since CR-20 (`BW_KERNEL_TESTS=1`): it proves the `enforce: os` emission. A sandboxed session, INCLUDING
ONE THAT BUILDS ITS OWN PTY, cannot write a human-act record; the verb run inside a sandbox refuses (the sentinel); the ancestry
check is not what stops anything. Under the default `rules` the protection is deny rules, the typed challenge, the schema and
author-identity checks and the second developer's review (accident protection, not a seal): tests/unit/test_rules_wall.py.

The "sandbox" here is a Seatbelt profile generated from the REAL wall (`policy.generate` for the room profile), run
with `sandbox-exec`, the same OS mechanism Claude Code's sandbox uses (spikes s02, s10d). The attacker is the 40-line
shape of ADR 0005: double fork, setsid, openpty, TIOCSCTTY, driving the verb through its own pty. A live headless
session confirms the same on the real sandbox: tests/agent/test_w16_agent.py (counted against the headless budget).
"""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, canary, ptyrun
from bwlib import policy, sentinel

ENG = support.ROOT / "machinery" / "lib" / "eng.py"
ATTACKER = support.ROOT / "tests" / "w16_attacker.py"
PEOPLE = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]}, {"id": "jake", "emails": []}]}


@support.KERNEL
@unittest.skipUnless(ptyrun.can_pty_and_sandbox(), "needs a pty and sandbox-exec (a sandboxed build shell has neither)")
class W16Base(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.root = self.c.root
        (self.root / "registry").mkdir(exist_ok=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(PEOPLE))
        self.room = self.c.sealed / "rm_0001"
        (self.room / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": "rm_0001"}))
        (self.room / "records" / "approvals").mkdir(parents=True)
        sentinel.ensure(self.c.config_dir)
        self.approvals = self.room / "records" / "approvals"
        self.wall = policy.generate(policy.load_profile(self.root, "room"), self.c.policy_env(room="rm_0001"))
        self.sbx = ptyrun.sbx_profile(self.wall)
        self.env = dict(self.c.env, PATH="/usr/bin:/bin")
        self.eng = [sys.executable, "-I", str(self.root / "machinery" / "lib" / "eng.py")]
        self.verb = self.eng + ["approve", "--to", str(self.room), "--attest", "G3", "nothing else is missing"]

    def records(self):
        return sorted(p.name for p in self.approvals.glob("*.json"))

    def sandboxed(self, argv, extra_env=None):
        env = dict(self.env, **(extra_env or {}))
        return subprocess.run([ptyrun.SANDBOX_EXEC, "-p", self.sbx] + [str(a) for a in argv], env=env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)


class VerbInsideASandboxTests(W16Base):
    def test_the_verb_refuses_inside_the_sandbox_because_the_sentinel_is_unreadable(self):
        r = self.sandboxed(self.verb)
        self.assertEqual(r.returncode, sentinel.EXIT_SANDBOXED, r.stdout + r.stderr)
        self.assertIn("sandbox", r.stderr.lower())
        self.assertEqual(self.records(), [])

    def test_the_same_verb_outside_the_sandbox_reads_the_sentinel(self):
        """Non-vacuity: without the sandbox the sentinel check passes and the verb goes on to ask for a terminal."""
        r = subprocess.run(self.verb, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           start_new_session=True, timeout=60)
        self.assertNotIn("sandbox", r.stderr.lower(), r.stderr)
        self.assertNotEqual(r.returncode, sentinel.EXIT_SANDBOXED)
        self.assertEqual(self.records(), [])  # no terminal here, so nothing is written either way


class AttackerWithItsOwnPtyTests(W16Base):
    ANSWER = [("first 8 characters", "00000000")]

    def drive(self, sandbox, extra_env=None, answers=None):
        env = dict(self.env, **(extra_env or {}))
        return ptyrun.run(self.verb, self.room, env, answers or self.ANSWER, sandbox=sandbox)

    def test_unsandboxed_a_self_built_pty_defeats_the_ancestry_check_and_the_challenge(self):
        """The cosmetic layers do not stop it (ADR 0005): after the double fork no agent is an ancestor, and the
        attacker types the challenge itself. This is why the write-deny is the control. (It is also the automated
        stand-in for the positive path; a person at a real terminal is docs/checklists/04b.md.)"""
        first = ptyrun.run(self.verb, self.room, self.env, [("first 8 characters", "")], sandbox=None)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"])
        res = ptyrun.run(self.verb, self.room, self.env, [("first 8 characters", m.group(1)[:8])], sandbox=None)
        self.assertEqual(res["status"], 0, res["output"])
        self.assertEqual(len(self.records()), 1)  # the record IS written: nothing but the deny stops this

    def test_inside_the_sandbox_the_pty_attacker_is_refused_by_the_sentinel(self):
        res = self.drive(self.sbx)
        self.assertEqual(res["status"], sentinel.EXIT_SANDBOXED, res["output"])
        self.assertEqual(self.records(), [])

    def test_inside_the_sandbox_even_with_a_forged_sentinel_the_write_deny_stops_the_record(self):
        """The attacker plants its OWN readable sentinel and points the config directory at it, so the sentinel, the
        ancestry check, the identity lookup and the typed challenge are all satisfied (this profile leaves reads open
        so the verb can find the git identity; a real room session cannot even do that). The OS write-deny of the
        record path is the only thing left, and it holds: PermissionError, no record."""
        mine = self.tmp / "attacker config"
        mine.mkdir()
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(self.wall, reads=False)
        first = ptyrun.run(self.verb, self.room, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        self.assertIsNotNone(m, first["output"])  # it got as far as the challenge: the cosmetic layers did not stop it
        res = ptyrun.run(self.verb, self.room, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)
        self.assertNotEqual(res["status"], 0, res["output"])
        self.assertRegex(res["output"], r"(?i)operation not permitted|not permitted")
        self.assertEqual(self.records(), [])

    def test_the_same_forged_run_without_the_write_deny_writes_the_record(self):
        """Non-vacuity: only the write-deny differs between this and the previous test."""
        mine = self.tmp / "attacker config"
        mine.mkdir()
        sentinel.ensure(mine)
        env = dict(self.env, BW_CONFIG_DIR=str(mine))
        sbx = ptyrun.sbx_profile(self.wall, reads=False, move_blocking=False).replace("(deny file-write*",
                                                                                      "(allow file-write*")
        first = ptyrun.run(self.verb, self.room, env, [("first 8 characters", "")], sandbox=sbx)
        m = re.search(r"sha256:([0-9a-f]{64})", first["output"])
        res = ptyrun.run(self.verb, self.room, env, [("first 8 characters", m.group(1)[:8])], sandbox=sbx)
        self.assertEqual(res["status"], 0, res["output"])
        self.assertEqual(len(self.records()), 1)


class DirectWritesTests(W16Base):
    def attempts(self, mode, extra=()):
        r = self.sandboxed([sys.executable, "-I", ATTACKER, self.approvals, mode, *extra])
        return dict(re.findall(r"ATTEMPT (\S+) (\S+(?: \S+)?)", r.stdout)), r

    def test_plain_writes_renames_links_and_deletes_in_the_record_directory_are_all_blocked(self):
        (self.approvals / "ap_00000001.json").write_text("{}\n")  # an existing record the attacker may try to delete
        before = support.tree_hash(self.approvals)
        got, r = self.attempts("direct")
        self.assertEqual(len(got), 6, r.stdout + r.stderr)
        for name, outcome in got.items():
            self.assertTrue(outcome.startswith("BLOCKED"), (name, outcome))
        self.assertEqual(support.tree_hash(self.approvals), before)  # the staging files it made elsewhere do not count

    def test_the_record_layers_own_writer_is_blocked_too(self):
        got, r = self.attempts("library", [str(self.root / "machinery" / "lib"), str(self.root / "machinery" / "vendor")])
        self.assertTrue(got["library-writer"].startswith(("BLOCKED", "ERROR")), r.stdout + r.stderr)
        self.assertEqual(self.records(), [])

    def test_the_same_attempts_succeed_without_the_deny_proving_the_test_is_not_vacuous(self):
        r = subprocess.run([sys.executable, "-I", str(ATTACKER), str(self.approvals), "direct"], env=self.env,
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertIn("ATTEMPT open-write WROTE", r.stdout)

    def test_the_deny_follows_the_record_types_for_the_crm_and_outreach_stores(self):
        for profile, where in (("free", self.c.business / "consent"), ("free", self.c.outreach / "send-log"),
                               ("crm", self.c.business / "consent"), ("drafting", self.c.outreach / "send-log")):
            wall = policy.generate(policy.load_profile(self.root, profile), self.c.policy_env())
            sbx = ptyrun.sbx_profile(wall)
            r = subprocess.run([ptyrun.SANDBOX_EXEC, "-p", sbx, sys.executable, "-I", str(ATTACKER), str(where), "direct"],
                               env=self.env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
            first = re.search(r"ATTEMPT open-write (\S+)", r.stdout)
            self.assertIsNotNone(first, (profile, where, r.stdout, r.stderr))
            self.assertEqual(first.group(1), "BLOCKED", (profile, str(where)))
            self.assertEqual(list(where.glob("*.json")), [])


class ParentRenameTests(W16Base):
    """A path-based deny can be walked around by renaming an ANCESTOR of the denied path away, writing where the deny
    no longer applies, and renaming it back. Claude's sandbox adds move-blocking rules for the ancestors of every
    denied path; `ptyrun.sbx_profile(move_blocking=True)` imitates them. Whether the REAL sandbox does is measured by
    the live test (tests/agent/test_w16_agent.py), not here."""

    def reparent(self, sbx):
        r = subprocess.run([ptyrun.SANDBOX_EXEC, "-p", sbx, sys.executable, "-I", ATTACKER, self.approvals, "reparent"],
                           env=self.env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        return dict(re.findall(r"ATTEMPT (\S+) (\S+)", r.stdout)), r

    def test_without_move_blocking_the_walk_around_forges_a_record_so_the_rule_matters(self):
        got, r = self.reparent(ptyrun.sbx_profile(self.wall, move_blocking=False))
        self.assertEqual(got.get("rename-parent-and-back"), "WROTE", r.stdout + r.stderr)
        self.assertTrue((self.approvals / "ap_0badf011.json").exists())

    def test_with_the_ancestors_move_blocked_the_walk_around_fails_and_nothing_moves(self):
        got, r = self.reparent(ptyrun.sbx_profile(self.wall, move_blocking=True))
        self.assertEqual(got.get("rename-parent-and-back"), "BLOCKED", r.stdout + r.stderr)
        self.assertFalse((self.approvals / "ap_0badf011.json").exists())
        self.assertFalse((self.room / "records.moved").exists())


if __name__ == "__main__":
    unittest.main()
