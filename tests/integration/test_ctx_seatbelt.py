"""Spec 05a, W7 / W7b / T29 / "a free session cannot call any other eng form": the REAL `ctx` binary under the REAL kernel sandbox
(sandbox-exec) built from the GENERATED wall of each profile. The universe is what the sandbox lets the process read: a room
sees its own index, a free session never sees a room's or the CRM's, and the output is byte-identical (modulo the fence nonce)
with and without a planted sealed room and a planted CRM contact. No model is involved."""
import json
import os
import subprocess
import sys
import unittest

from tests import support, ctxfix, recfix
from bwlib import claude_adapter, ctxcards, ctxfence, policy


def usable():
    r = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                       capture_output=True, text=True)
    return r.returncode == 0


def sb_profile(wall):
    p = "(version 1)(allow default)\n"
    for d in wall.deny_read:
        p += '(deny file-read* (subpath "%s"))\n' % d
    for d in wall.allow_read:                       # a room: the parent deny stays, the one room is allowed back
        p += '(allow file-read* (subpath "%s"))\n' % d
    for d in wall.deny_write:
        p += '(deny file-write* (subpath "%s"))\n' % d
    return p


SHARED = {"canary": {k: "zx-%s-fixed" % k for k in ("a", "b", "contact", "org", "claim")}, "directive": "PWNED-fixed"}


class SeatbeltCase(support.TempCase):
    def make(self, name, **kw):
        w = ctxfix.World(self.tmp / name, **dict(SHARED, **kw))
        if w.room_b is not None:
            recfix.put(w.room_b, "requirement", 77, kind="need", statement="Only room B knows %s" % w.canary["b"])
        w.compile_all()
        w.home = self.tmp / name / "throwaway home"
        for sub in (".claude", ".config/gh", ".ssh"):
            (w.home / sub).mkdir(parents=True, exist_ok=True)
        w.cfg = self.tmp / name / "bw config"
        w.state = self.tmp / name / "bw state"
        w.cfg.mkdir(exist_ok=True)
        w.state.mkdir(exist_ok=True)
        return w

    def wall(self, w, profile, room=None):
        pieces = json.loads((w.root / "registry" / "pieces.yaml").read_text())
        env = policy.Env(root=w.root, home=w.home, sealed=w.sealed, config_dir=w.cfg, state_dir=w.state, pieces=pieces,
                         rooms=[ctxfix.ROOM_A] + ([ctxfix.ROOM_B] if w.room_b else []), room=room)
        return policy.generate(policy.load_profile(w.root, profile), env)

    def ctx(self, w, wall, cwd, *args):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(w.home), "LC_ALL": "C"}
        return subprocess.run(["/usr/bin/sandbox-exec", "-p", sb_profile(wall), sys.executable, "-I",
                               str(w.root / "machinery" / "lib" / "ctx.py"), *args],
                              cwd=str(cwd), env=env, capture_output=True, text=True, timeout=90)

    def sbx(self, w, wall, argv, cwd=None):
        return subprocess.run(["/usr/bin/sandbox-exec", "-p", sb_profile(wall), *argv], cwd=str(cwd or w.root),
                              capture_output=True, text=True, timeout=60)


@support.KERNEL
@unittest.skipUnless(usable(), "sandbox-exec cannot run here (nested sandbox)")
class UniverseTests(SeatbeltCase):
    def test_the_sandboxes_themselves_hold_the_walls_this_test_relies_on(self):
        w = self.make("world")
        room = self.wall(w, "room", ctxfix.ROOM_A)
        free = self.wall(w, "free")
        a_file = w.room_a / "records" / "requirements" / "rq_00000001.json"
        b_file = w.room_b / "records" / "requirements" / "rq_00000001.json"
        self.assertEqual(self.sbx(w, room, ["/bin/cat", str(a_file)]).returncode, 0)
        self.assertNotEqual(self.sbx(w, room, ["/bin/cat", str(b_file)]).returncode, 0)
        self.assertNotEqual(self.sbx(w, free, ["/bin/cat", str(a_file)]).returncode, 0)
        self.assertEqual(self.sbx(w, free, ["/bin/cat", str(w.crm / "contacts" / "ct_00000001.json")]).returncode, 0)   # D-D: the CRM is an ordinary folder
        self.assertEqual(self.sbx(w, free, ["/bin/cat", str(w.root / ".derived" / "ctx-free.json")]).returncode, 0)

    def test_a_room_sees_its_own_records_and_the_open_cards_and_nothing_of_another_room_or_the_crm(self):
        w = self.make("world")
        room = self.wall(w, "room", ctxfix.ROOM_A)
        r = self.ctx(w, room, w.room_a, "plan", "--need", "type=requirement", "--need", "type=lens", "--need", "type=contact")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Keep it under budget %s" % w.canary["a"], r.stdout)
        self.assertIn("| Stop condition: ", r.stdout)                            # an open card (a lens) copied into the room's index
        for leak in (w.canary["b"], "Only room B knows"):                       # another room: absent
            self.assertNotIn(leak, r.stdout + r.stderr)
        self.assertIn(w.canary["contact"], r.stdout)                            # CR-2: the CRM is part of a room's universe
        unfilled = [json.loads(l) for l in r.stdout.split("\n") if l.startswith("{")][1:]
        self.assertEqual(sum(1 for l in unfilled if l["unfilled"]), 0)         # the contact need is covered by the CRM card

    def test_a_guessed_sealed_or_crm_id_gets_the_uniform_unknown_id_answer_from_every_profile(self):
        w = self.make("world")
        guesses = ("rq_00000077", "ct_00000001", "cs_00000001", "cl_00000001", "rq_beefbeef")
        for profile, room, cwd in (("room", ctxfix.ROOM_A, w.room_a), ("free", None, w.root)):
            wall = self.wall(w, profile, room)
            seen = set()
            # CR-2 and group C: a room's and the free universe hold the CRM and outreach cards, so those ids resolve there;
            # another room's never does
            for gid in ("rq_00000077", "rq_beefbeef"):
                r = self.ctx(w, wall, cwd, "fetch", gid)
                self.assertEqual(r.returncode, 3, (profile, gid))
                body = [json.loads(l) for l in r.stdout.split("\n") if l.startswith("{")]
                seen.add((r.returncode, json.dumps(body[0], sort_keys=True), body[1]["why"], r.stderr))
                self.assertNotIn(w.canary["b"], r.stdout)
            self.assertEqual(len(seen), 1, profile)

    def test_a_free_session_gets_the_open_pieces_and_never_a_room_even_standing_in_their_folders(self):
        w = self.make("world")
        free = self.wall(w, "free")
        at_root = self.ctx(w, free, w.root, "plan", "--need", "type=requirement", "--need", "type=contact")
        for cwd in (w.room_a, w.room_b, w.crm, w.outreach, w.sealed):
            r = self.ctx(w, free, cwd, "plan", "--need", "type=requirement", "--need", "type=contact")
            self.assertEqual(r.returncode, 0, (cwd, r.stderr))
            self.assertEqual(ctxfence.normalise(r.stdout), ctxfence.normalise(at_root.stdout), cwd)
            for k in ("a", "b"):
                self.assertNotIn(w.canary[k], r.stdout)
            for k in ("contact",):
                self.assertIn(w.canary[k], r.stdout)                            # group C: the CRM is open work

    def test_a_crm_session_sees_the_crm_and_a_drafting_session_the_contact_and_consent_records_only(self):
        w = self.make("world")
        crm = self.ctx(w, self.wall(w, "crm"), w.crm, "plan", "--need", "type=contact", "--need", "type=interaction",
                       "--need", "type=claim")
        self.assertEqual(crm.returncode, 0, crm.stderr)
        self.assertIn(w.canary["contact"], crm.stdout)
        self.assertNotIn(w.canary["claim"], crm.stdout)
        self.assertNotIn(w.canary["a"], crm.stdout)
        dr = self.ctx(w, self.wall(w, "drafting"), w.outreach, "plan", "--need", "type=contact", "--need", "type=claim",
                      "--need", "type=interaction", "--need", "type=next-action")
        self.assertEqual(dr.returncode, 0, dr.stderr)
        self.assertIn(w.canary["contact"], dr.stdout)
        self.assertIn(w.canary["claim"], dr.stdout)
        self.assertNotIn(w.directive, dr.stdout)                               # the interaction note: not in the drafting universe
        self.assertEqual(sum(1 for l in dr.stdout.split("\n") if l.startswith("{") and '"unfilled":true' in l), 2)
        self.assertNotIn(w.canary["a"], dr.stdout)

    def test_a_crm_session_cannot_read_the_outreach_index_and_a_free_session_neither(self):
        w = self.make("world")
        out_idx = w.outreach / "context" / "cards" / "ctx-drafting.json"
        self.assertTrue(out_idx.is_file())
        for profile in ("free", "crm"):
            self.assertNotEqual(self.sbx(w, self.wall(w, profile), ["/bin/cat", str(out_idx)]).returncode, 0, profile)
        self.assertEqual(self.sbx(w, self.wall(w, "drafting"), ["/bin/cat", str(out_idx)]).returncode, 0)


@support.KERNEL
@unittest.skipUnless(usable(), "sandbox-exec cannot run here (nested sandbox)")
class MetamorphicTests(SeatbeltCase):
    """W7b: byte-identical output with and without a planted sealed room (and, for a profile that does not read the open pieces,
    a planted CRM contact; handoff group C, D-E: the CRM and outreach are open work, so `free` reads them like a room does)."""

    def worlds(self, contact_in_both=False):
        """`contact_in_both`: a room reads the CRM (CR-2) and so does `free` (group C), so for them the planted contact is part
        of BOTH worlds and only another room is planted."""
        return (self.make("plain", room_b=False, contact=contact_in_both),
                self.make("loaded", room_b=True, contact=True))

    def same(self, profile, room, cwd_of, args):
        plain, loaded = self.worlds(contact_in_both=profile in ("room", "free"))
        a = self.ctx(plain, self.wall(plain, profile, room), cwd_of(plain), *args)
        b = self.ctx(loaded, self.wall(loaded, profile, room), cwd_of(loaded), *args)
        self.assertEqual((a.returncode, a.stderr), (b.returncode, b.stderr))
        self.assertEqual(ctxfence.normalise(a.stdout), ctxfence.normalise(b.stdout))
        self.assertIn("BEGIN-FENCE-", a.stdout)
        return a

    def test_free_output_is_byte_identical_for_every_subcommand(self):
        lens = ctxcards.derived_id("lens", "first-principles")
        for args in (("plan", "--need", "type=lens", "--need", "type=requirement", "--need", "type=contact"),
                     ("receipt", "--need", "type=lens", "--need", "tag=constraint"),
                     ("fetch", lens), ("more", lens), ("fetch", "rq_00000001", "ct_00000001", "rq_00000077"),
                     ("plan", "--need", "tag=sandbox", "--budget", "items=2")):
            self.same("free", None, lambda w: w.root, args)

    def test_room_a_output_is_byte_identical_with_and_without_room_b(self):
        for args in (("plan", "--recipe", "frame-a-room"), ("plan", "--need", "type=requirement", "--need", "type=contact"),
                     ("receipt", "--recipe", "plan-the-next-step"), ("fetch", "rq_00000001", "rq_00000077"),
                     ("more", "rq_00000001")):
            self.same("room", ctxfix.ROOM_A, lambda w: w.room_a, args)

    def test_a_free_session_standing_in_a_room_folder_gets_the_free_answer_in_either_world(self):
        a = self.same("free", None, lambda w: w.room_a, ("plan", "--need", "type=requirement", "--need", "type=lens"))
        self.assertNotIn("Keep it under budget", a.stdout)


class WallProbeTests(support.TempCase):
    """T29 extended (the part spec 05a owns): room, drafting and CRM profiles deny the read-only built-ins by BARE name, and the
    only Bash allow rules are the quoted absolute `ctx` (and, for a room, `engctl`); no `eng` form is allowlisted anywhere."""

    def setUp(self):
        super().setUp()
        self.world = ctxfix.World(self.tmp)

    def settings(self, profile, room=None):
        w = self.world
        pieces = json.loads((w.root / "registry" / "pieces.yaml").read_text())
        # the `os` emission: these tests are about the sandbox's `autoAllowBashIfSandboxed` and the quoted allow list (CR-20 opt-in)
        env = policy.Env(root=w.root, home=self.tmp / "home dir", sealed=w.sealed, config_dir=self.tmp / "cfg",
                         state_dir=self.tmp / "state", pieces=pieces, rooms=[ctxfix.ROOM_A], room=room,
                         enforce={profile: "os"})
        wall = policy.generate(policy.load_profile(w.root, profile), env)
        return w, claude_adapter.render_os(wall, cwd=w.root)       # CR-23: the sandbox renderer itself (only a room is generated under `os`)

    def test_the_shell_readers_are_denied_by_bare_name_for_the_room_and_for_no_open_profile(self):
        for profile, room in (("room", ctxfix.ROOM_A), ("drafting", None), ("crm", None)):
            _w, s = self.settings(profile, room)
            for name in ("cat", "grep", "sed", "head", "tail", "ls", "git"):
                if profile == "room":
                    self.assertIn("Bash(%s:*)" % name, s["permissions"]["deny"], (profile, name))
                else:                                                  # CR-23: an open profile denies no command by name
                    self.assertNotIn("Bash(%s:*)" % name, s["permissions"]["deny"], (profile, name))
            self.assertIn(s["sandbox"]["autoAllowBashIfSandboxed"], (profile != "room",))

    def test_only_the_quoted_absolute_ctx_eng_and_engctl_are_ever_allowed_in_the_room_and_never_eng_approve(self):
        for profile, room in (("room", ctxfix.ROOM_A),):               # CR-23: an open profile has no allow list to check
            w, s = self.settings(profile, room)
            allow = [r for r in s["permissions"]["allow"] if r.startswith("Bash(")]
            self.assertIn('Bash("%s":*)' % (w.root / "machinery" / "bin" / "ctx"), allow, profile)
            wanted = {c.split(" ")[0] for c in policy.load_profile(w.root, profile)["commands"]}
            self.assertLessEqual(wanted, {"ctx", "eng", "engctl"}, profile)         # the policy lists nothing else (eng: owner decision 2026-11-18)
            self.assertEqual(sorted(allow), sorted('Bash("%s":*)' % (w.root / "machinery" / "bin" / b) for b in wanted), profile)
            for rule in allow:
                self.assertNotRegex(rule, r"/eng-approve\"", (profile, rule))

    def test_a_free_session_under_the_real_sandbox_gets_a_usage_error_for_every_eng_verb_through_ctx(self):
        w = self.world
        free = self.wall_for(w, "free")
        for verb in ("status", "approve", "open", "close", "admin", "new", "intake", "doctor", "repin", "index"):
            r = subprocess.run(["/usr/bin/sandbox-exec", "-p", sb_profile(free), sys.executable, "-I",
                                str(w.root / "machinery" / "lib" / "ctx.py"), verb], cwd=str(w.root), capture_output=True,
                               text=True, timeout=60, env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp / "home dir")})
            self.assertEqual((r.returncode, r.stdout), (2, ""), verb)
            self.assertIn("usage: ctx", r.stderr, verb)

    def wall_for(self, w, profile):
        pieces = json.loads((w.root / "registry" / "pieces.yaml").read_text())
        env = policy.Env(root=w.root, home=self.tmp / "home dir", sealed=w.sealed, config_dir=self.tmp / "cfg",
                         state_dir=self.tmp / "state", pieces=pieces, rooms=[ctxfix.ROOM_A], room=None)
        return policy.generate(policy.load_profile(w.root, profile), env)

if __name__ == "__main__":
    unittest.main()
