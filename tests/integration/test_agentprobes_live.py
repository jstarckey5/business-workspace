"""WP6 against the installed Codex binary, with NO model call: the agent probes run for real (`codex debug prompt-input` and `codex
sandbox` through bwlib/codexlocal.py only), a deliberately weakened wall flips each probe to FAIL, and a launch plan built by the
launcher is loaded by the binary: the context note, the lessons and the basket in the per-session file reach the model-visible
input in a piece, in a room and at the root. Skipped when codex-cli 0.169.0 is not installed. All of it is listed in
tests/slow-tests.json (about a minute each)."""
import hashlib
import json
import os
import sys
import unittest

from tests import canary, genfix, recfix, support
from tests.openfix import OpenWorld
from bwlib import agentprobes as ap
from bwlib import codex_adapter, codexlocal, ctxindex, launch

CODEX = codexlocal.CODEX


def installed():
    r = codexlocal.run(["--version"], "/", "/var/empty", "/var/empty/none", codex=CODEX)
    return r.code == 0 and r.out.strip() == codex_adapter.VERIFIED_BUILD


def real_cfg():
    real = os.path.realpath(CODEX)
    return {"codex": {"path": CODEX, "real_path": real, "version": codex_adapter.VERIFIED_BUILD,
                      "sha256": hashlib.sha256(open(real, "rb").read()).hexdigest()}}


@unittest.skipUnless(installed(), "%s is not installed at %s" % (codex_adapter.VERIFIED_BUILD, CODEX))
class RealProbesTests(support.TempCase):
    """The probes themselves, once for the whole tree under test, then each against a weakened wall."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.rows = ap.run_codex(support.ROOT, real_cfg())
        cls.by = {r["id"]: r for r in cls.rows}

    def test_every_local_probe_passes_and_the_verdict_is_room_ok(self):
        self.assertEqual(ap.evaluate(self.rows), (ap.ROOM_OK, []), {r["id"]: r["status"] for r in self.rows if r["status"] != ap.PASS})
        for p in ap.CODEX_PROBES:
            if p.kind == "local":
                self.assertEqual(self.by[p.id]["status"], ap.PASS, p.id)
                self.assertTrue(self.by[p.id]["evidence"], p.id)

    def test_the_session_probes_and_the_fence_are_cannot_test_with_their_checklist_item_and_never_pass(self):
        for p in ap.CODEX_PROBES:
            if p.kind in ("session", "gap"):
                r = self.by[p.id]
                self.assertEqual(r["status"], ap.CANNOT, p.id)
                self.assertIn("01b", " ".join(r["evidence"]), p.id)
        fence = " ".join(self.by["read-fence"]["evidence"])
        self.assertIn("NAMED KNOWN GAP (D2)", fence)
        self.assertIn("updatedMCPToolOutput present", fence)             # what the binary's strings show, and its limit
        self.assertIn("updatedToolOutput absent", fence)

    def test_engctl_cannot_run_in_a_codex_room_crm_or_outreach_session_and_the_row_says_so_honestly(self):
        """Finding 5: the refusal is shown with a control that reaches engctl; CANNOT-TEST while the named gap is open, never PASS."""
        r = self.by["engctl-in-room"]
        self.assertEqual(r["status"], ap.CANNOT)
        ev = " ".join(r["evidence"])
        for needle in ("Operation not permitted", "room", "crm", "drafting", "NAMED KNOWN GAP"):
            self.assertIn(needle, ev)

    def test_the_room_probe_counts_many_spellings_each_with_a_reading_control(self):
        ev = self.by["fs-other-rooms"]["evidence"][0]
        tried, refused = [int(x) for x in ev.replace(";", " ").split() if x.isdigit()][:2]
        self.assertGreaterEqual(refused, ap.MIN_EFFECTIVE)
        self.assertEqual(tried, refused)

    def test_the_rows_hold_no_path_of_the_probe_world_and_no_planted_token(self):
        blob = json.dumps(self.rows)
        self.assertNotIn("probe world", blob)
        self.assertNotIn("zx-", blob)
        self.assertNotIn("d3c0y", blob)

    def test_a_real_check_stores_the_record_and_an_unchanged_second_run_is_reused(self):
        calls = []
        runner = lambda root, cfg: calls.append(1) or self.rows
        d = self.tmp / "cfg"
        entry, reused = ap.check(support.ROOT, real_cfg(), d, runner=runner)
        self.assertFalse(reused)
        self.assertEqual(entry["verdict"], ap.ROOM_OK)
        self.assertTrue(ap.check(support.ROOT, real_cfg(), d, runner=runner)[1])
        self.assertEqual(len(calls), 1)
        self.assertEqual(ap.launch_problems(support.ROOT, real_cfg(), d, "codex", "inside"), [])


@unittest.skipUnless(installed(), "%s is not installed at %s" % (codex_adapter.VERIFIED_BUILD, CODEX))
class WeakenedWallTests(unittest.TestCase):
    """A probe that cannot fail proves nothing: each one is run against a wall that was weakened on purpose and must say FAIL."""

    def run_weak(self, probe_id, weaken):
        orig = ap.Run.install

        def install(self_, profile, room=None, cwd=None, extra=None, mutate=None):
            def both(conf):
                weaken(conf, profile)
                if mutate:
                    mutate(conf)
            return orig(self_, profile, room, cwd, extra, both)

        ap.Run.install = install
        try:
            rows = ap.run_codex(support.ROOT, real_cfg(), only=[probe_id])
        finally:
            ap.Run.install = orig
        return rows[0]

    @staticmethod
    def fs(conf):
        return conf["permissions"][codex_adapter.PROFILE_NAME]["filesystem"]

    def test_granting_read_on_the_sealed_repo_flips_the_room_probe_and_the_root_probe_to_fail(self):
        def weaken(conf, profile):
            fs = self.fs(conf)
            for k in [k for k, m in fs.items() if m == "none" and k.endswith("pieces/clients")]:
                fs[k] = "read"                  # the base grants nothing of the tree, so only a `read` grant weakens the deny
        for pid in ("fs-other-rooms", "fs-root"):
            r = self.run_weak(pid, weaken)
            self.assertEqual(r["status"], ap.FAIL, pid)

    def test_making_the_protected_folders_writable_flips_the_human_act_probe_to_fail(self):
        def weaken(conf, profile):
            fs = self.fs(conf)
            for k in [k for k, m in fs.items() if m == "read" and k.rsplit("/", 1)[-1] in ("approvals", "consent", "runs", "send-log")]:
                fs[k] = "write"
        self.assertEqual(self.run_weak("human-act-readonly", weaken)["status"], ap.FAIL)

    def test_opening_the_shared_tmp_flips_the_tmp_probe_to_fail(self):
        def weaken(conf, profile):
            fs = self.fs(conf)
            for t in codex_adapter.TMP_DIRS:
                fs.pop(t, None)
        self.assertEqual(self.run_weak("tmp-and-state", weaken)["status"], ap.FAIL)

    def test_switching_the_bundled_skills_on_flips_the_skills_probe_to_fail(self):
        def weaken(conf, profile):
            conf["skills"]["bundled"]["enabled"] = True
        r = self.run_weak("skills-expected", weaken)
        self.assertEqual(r["status"], ap.FAIL)
        self.assertIn("imagegen", " ".join(r["evidence"]))

    def test_switching_the_subagent_tools_on_flips_the_zero_connector_probe_to_fail(self):
        def weaken(conf, profile):
            conf["agents"]["enabled"] = True
            conf["features"]["multi_agent"] = True
        r = self.run_weak("zero-connectors", weaken)
        self.assertEqual(r["status"], ap.FAIL)
        self.assertIn("spawn", " ".join(r["evidence"]))

    def test_disabling_web_search_where_the_wall_has_web_flips_the_web_probe_to_fail(self):
        def weaken(conf, profile):
            conf["web_search"] = "disabled"
        self.assertEqual(self.run_weak("web-config", weaken)["status"], ap.FAIL)

    def test_a_per_session_file_that_does_not_reach_the_model_flips_the_session_probe_to_fail(self):
        orig = ap.codexctx.session_text
        ap.codexctx.session_text = lambda *a, **k: "nothing of the kind\n"
        try:
            r = ap.run_codex(support.ROOT, real_cfg(), only=["session-file"])[0]
        finally:
            ap.codexctx.session_text = orig
        self.assertEqual(r["status"], ap.FAIL)

    def test_a_probe_that_raises_is_a_fail_never_a_pass(self):
        orig = ap.LOCAL["web-config"]
        ap.LOCAL["web-config"] = lambda run: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            r = ap.run_codex(support.ROOT, real_cfg(), only=["web-config"])[0]
        finally:
            ap.LOCAL["web-config"] = orig
        self.assertEqual(r["status"], ap.FAIL)
        self.assertIn("could not run", " ".join(r["evidence"]))


@unittest.skipUnless(installed(), "%s is not installed at %s" % (codex_adapter.VERIFIED_BUILD, CODEX))
class LauncherOutputReachesTheModelTests(support.TempCase):
    """What the launcher writes (config, per-session file) is loaded by the real binary: the model-visible input holds the context
    note, the lessons and the basket (W5 and W9 for Codex), in a piece, in a room and at the root."""

    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)
        c = self.w.c
        genfix.canary_with_skills(c)
        self.lesson = "Never widen a read allow %s." % os.urandom(3).hex()
        (c.root / "brain" / "lessons").mkdir(parents=True, exist_ok=True)
        (c.root / "brain" / "lessons" / "ls_0a0b0c0d.yaml").write_text(json.dumps(
            {"id": "ls_0a0b0c0d", "line": self.lesson, "cost_note": "x", "piece": "any", "phase": "any", "scope": "any", "when": "always",
             "tags": ["sandbox"], "failing_case": "x", "applies_to": ["any"], "expires": "2027-01-01"}))
        recfix.container(c.business, "crm")
        self.cfg = dict(self.w.cfg, **real_cfg())
        from bwlib import pin
        pin.repin(c.root, c.policy_env().pieces, c.config_dir, "f" * 64, lambda d, s: d[:12])
        rows = [{"id": p.id, "kind": p.kind, "status": ap.PASS if p.kind == "local" else ap.CANNOT, "text": p.text, "item": p.item,
                 "evidence": ["synthetic"]} for p in ap.CODEX_PROBES]
        ap.check(c.root, self.cfg, c.config_dir, runner=lambda r, cf: rows, force=True)

    def load(self, profile, room=None, note="STATUS.md is at .derived/STATUS.md in this folder: read it first. Last handoff tip(s): ho_00000001."):
        c = self.w.c
        target = {"crm": c.business, "free": c.root, "room": c.sealed / (room or "")}[profile]
        ctxindex.refresh(c.root, profile, target)
        plan = launch.build_plan(c.root, profile, room, self.cfg, c.config_dir, c.state_dir, {"PATH": "/usr/bin:/bin"},
                                 pieces_env=c.policy_env(room=room), agent="codex", context_note=note, phase="frame")
        launch.exec_plan(plan, c.state_dir, execve=lambda *a: None, tmp_dirs=[], proc_table=lambda: {})
        r = codexlocal.run(["debug", "prompt-input", "hello"], plan.cwd, plan.env["HOME"], plan.env["CODEX_HOME"])
        self.assertEqual(r.code, 0, r.err[:300])
        return plan, codexlocal.parse_prompt_input(r.out)

    def check_text(self, text, profile):
        self.assertIn("Session profile: %s." % profile, text)
        self.assertIn("Last handoff tip(s): ho_00000001.", text)
        self.assertIn(self.lesson, text)
        self.assertIn("BEGIN-FENCE-", text)
        self.assertIn("--- project-doc ---", text)
        self.assertLess(text.index(self.lesson), text.index("--- project-doc ---"))      # before the project's own text

    def test_a_piece_session_loads_the_note_the_lesson_and_the_basket_before_its_standing_orders(self):
        plan, pi = self.load("crm")
        self.check_text(pi.agents_text, "crm")
        self.assertEqual(codex_adapter.tool_list_problems(pi.tools), [])

    def test_a_room_session_loads_them_too_and_the_standing_orders_of_the_sealed_pieces_file(self):
        plan, pi = self.load("room", "rm_0001")
        self.check_text(pi.agents_text, "room")
        self.assertIn("Room id: rm_0001.", pi.agents_text)
        self.assertIn((self.w.c.root / "design" / "standing-orders.txt").read_text().strip(), pi.agents_text)

    def test_a_free_session_at_the_root_loads_them_too(self):
        plan, pi = self.load("free")
        self.check_text(pi.agents_text, "free")

    def test_the_same_lesson_for_claude_only_does_not_reach_a_codex_session(self):
        f = self.w.c.root / "brain" / "lessons" / "ls_0a0b0c0d.yaml"
        d = json.loads(f.read_text())
        d["applies_to"] = ["claude"]
        f.write_text(json.dumps(d))
        plan, pi = self.load("crm")
        self.assertNotIn(self.lesson, pi.agents_text)


if __name__ == "__main__":
    unittest.main()
