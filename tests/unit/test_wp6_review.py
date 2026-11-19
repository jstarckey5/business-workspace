"""WP6 cold-review fixes: engctl cannot run in a Codex piece or room (named gap, refused phases, tool note, honest probe), a free probe with
no reading controls cannot be hidden by the admin one, the digest covers what the wall derives from, and the local-run guard resolves
symlinks and ignores case."""
import json
import os
import types
import unittest
from pathlib import Path

from tests import canary, genfix, support
from bwlib import agentprobes as ap
from bwlib import clock, codex_adapter, codexlocal, launch, policy
from tests.unit.test_codex_launch import Case as LaunchCase, GateMixin


class EngctlGapNamedTests(unittest.TestCase):
    def test_the_gap_is_named_with_its_two_causes_and_listed_in_the_differences(self):
        g = codex_adapter.GAPS_BY_ID["no-engctl-in-sandbox"]
        for needle in ("engctl", "machinery", "inputs/provenance", "read-only", "refused"):
            self.assertIn(needle, g[2])
        self.assertIn("engctl", " ".join(codex_adapter.DIFFERENCES))
        wall = types.SimpleNamespace(bash_auto_allow=True)
        self.assertIn("engctl", " ".join(codex_adapter.declared_gaps(wall)))

    def test_the_probe_is_in_the_catalog_as_a_local_gap_probe(self):
        p = next(p for p in ap.CODEX_PROBES if p.id == "engctl-in-room")
        self.assertEqual(p.kind, "gap-local")

    def test_a_gap_local_row_may_pass_or_be_cannot_test_but_never_fail(self):
        def rows(status):
            out = []
            for p in ap.CODEX_PROBES:
                st = ap.PASS if p.kind == "local" else ap.CANNOT
                out.append({"id": p.id, "status": status if p.id == "engctl-in-room" else st})
            return out
        self.assertEqual(ap.evaluate(rows(ap.CANNOT))[0], ap.ROOM_OK)
        self.assertEqual(ap.evaluate(rows(ap.PASS))[0], ap.ROOM_OK)
        self.assertEqual(ap.evaluate(rows(ap.FAIL))[0], ap.OPEN_ONLY)
        self.assertEqual(ap.evaluate(rows("OK"))[0], ap.OPEN_ONLY)


class EngctlPhasesTests(GateMixin, LaunchCase):
    def setUp(self):
        super().setUp()
        genfix.canary_with_skills(self.c)                     # the synthetic `frame` playbook (no engctl in its text)
        self.repin()
        self.open_gate()

    def write_skill(self, name, body):
        f = self.c.root / "brain" / "skills" / name / "SKILL.md"
        f.write_text(f.read_text().replace("Body of %s." % name, body))
        controlfiles_write = __import__("bwlib.controlfiles", fromlist=["write_all"])
        controlfiles_write.write_all(self.c.root, {})
        self.repin()
        self.open_gate()

    def test_options_and_price_are_refused_for_a_codex_room_with_the_way_out(self):
        for phase in ("options", "price"):
            msg = self.refused(profile="room", room="rm_0001", phase=phase)
            for needle in (phase, "engctl", "Codex", "Next:", "Claude"):
                self.assertIn(needle, msg)

    def test_a_phase_whose_playbook_runs_engctl_is_refused_and_one_that_does_not_is_allowed(self):
        self.assertEqual(self.plan(profile="room", room="rm_0001", phase="frame").argv[-1], "$frame rm_0001")
        self.write_skill("frame", "Allocate each id with `engctl new-id requirement`.")
        msg = self.refused(profile="room", room="rm_0001", phase="frame")
        self.assertIn("engctl", msg)
        self.assertEqual(self.plan(profile="room", room="rm_0001", phase="retro").cwd, self.c.sealed / "rm_0001")

    def test_an_explicit_playbook_that_runs_engctl_is_refused_for_a_codex_piece_too(self):
        self.write_skill("frame", "Run `engctl validate` at the end.")
        msg = self.refused(profile="crm", playbook="frame")
        self.assertIn("engctl", msg)
        self.assertEqual(self.plan("crm").cwd, self.c.business)                  # no playbook: nothing to refuse

    def test_the_session_file_tells_a_room_crm_or_drafting_session_that_engctl_cannot_run(self):
        for profile, room in (("room", "rm_0001"), ("crm", None), ("drafting", None)):
            text = next(f for f in self.plan(profile=profile, room=room, phase="retro").files if f.path.name == "AGENTS.md").text
            self.assertIn("engctl", text, profile)
            self.assertIn("cannot run", text, profile)
        free = next(f for f in self.plan(profile="free").files if f.path.name == "AGENTS.md").text
        self.assertNotIn("engctl", free)


class FsRootControlTests(unittest.TestCase):
    """Finding 11: the admin probe's reading controls cannot hide a free probe that had none."""

    def fake_run(self, counts):
        w = types.SimpleNamespace(root=Path("/w/root"), sealed=Path("/w/root/pieces/clients"),
                                  canary={"room_a": "A", "room_b": "B", "root_ok": "OK", "registry": "R", "rates": "T"})
        calls = iter(counts)

        class Run:
            def install(self_, profile, room=None, **kw):
                return types.SimpleNamespace(profile=profile)

            def refused_with_control(self_, la, cases, needles):
                return [], next(calls), []

            def sandbox(self_, cmd, la, control=False):
                return codexlocal.Result(0, "OK", "")
        r = Run()
        r.w = w
        return r

    def test_zero_controls_for_free_and_twelve_for_admin_is_a_fail(self):
        status, ev = ap.probe_fs_root(self.fake_run([0, 12]))
        self.assertEqual(status, ap.FAIL, ev)

    def test_twelve_for_free_and_zero_for_admin_is_a_fail_and_twelve_twelve_passes(self):
        self.assertEqual(ap.probe_fs_root(self.fake_run([12, 0]))[0], ap.FAIL)
        self.assertEqual(ap.probe_fs_root(self.fake_run([12, 12]))[0], ap.PASS)


class DigestCoverageTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        genfix.canary_with_skills(self.c)
        self.cfg = {"codex": {"path": "/x/codex", "sha256": "a" * 64, "version": codex_adapter.VERIFIED_BUILD}}

    def test_an_edit_to_records_or_launch_or_the_other_modules_the_wall_derives_from_changes_the_digest(self):
        d = ap.input_digest(self.c.root, self.cfg)
        for mod in ("records", "launch", "container", "ctxcards", "ctxmain", "engctl", "jsonio", "schemacheck"):
            f = self.c.root / "machinery" / "lib" / "bwlib" / ("%s.py" % mod)
            if not f.exists():
                f = self.c.root / "machinery" / "vendor" / ("%s.py" % mod)
            if not f.exists():
                continue
            old = f.read_bytes()
            f.write_bytes(old + b"\n# a new human_act type\n")
            try:
                self.assertNotEqual(d, ap.input_digest(self.c.root, self.cfg), mod)
            finally:
                f.write_bytes(old)

    def test_a_new_human_act_record_type_in_the_records_table_changes_the_digest(self):
        f = self.c.root / "machinery" / "lib" / "bwlib" / "records.py"
        d = ap.input_digest(self.c.root, self.cfg)
        text = f.read_text()
        self.assertIn("TYPES", text)
        f.write_text(text.replace("TYPES = {", "TYPES = {\n    'zz-new-human-act': {'human_act': True, 'kinds': ['room']},", 1))
        self.assertNotEqual(d, ap.input_digest(self.c.root, self.cfg))


class RealDirGuardTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.home = self.tmp / "fake home"
        (self.home / ".codex").mkdir(parents=True)
        self.old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.addCleanup(self._restore)

    def _restore(self):
        if self.old is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self.old

    def test_a_symlink_into_a_credential_folder_is_refused(self):
        link = self.tmp / "innocent link"
        os.symlink(self.home / ".codex", link)
        for p in (link, link / "sub" / "x"):
            with self.assertRaises(codexlocal.LocalRunError, msg=str(p)):
                codexlocal.refuse_real_dir(p)
        homelink = self.tmp / "home link"
        os.symlink(self.home, homelink)
        with self.assertRaises(codexlocal.LocalRunError):
            codexlocal.refuse_real_dir(homelink)

    def test_a_case_variant_is_refused_because_the_volume_may_ignore_case(self):
        for rel in (".Codex", ".CODEX/x", ".CLAUDE", ".Ssh", "Library/keychains", ".Config/GH"):
            with self.assertRaises(codexlocal.LocalRunError, msg=rel):
                codexlocal.refuse_real_dir(self.home / rel)
        with self.assertRaises(codexlocal.LocalRunError):
            codexlocal.refuse_real_dir(str(self.home).upper())

    def test_an_unrelated_scratch_directory_is_still_allowed(self):
        codexlocal.refuse_real_dir(self.tmp / "scratch" / "home")
        codexlocal.lab_env(self.tmp / "scratch" / "h", self.tmp / "scratch" / "c")


if __name__ == "__main__":
    unittest.main()
