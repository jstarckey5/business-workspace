"""WP6: `eng open --agent codex` (the launcher's twin front end for Codex). The launcher builds a Codex launch plan for open pieces, the
workspace root and a sealed room: the same status, sync and context note as for Claude, the generated per-session instruction file in
place of the append-prompt file, and the probe gate (bwlib/agentprobes.py) in front of every start where the sealed repo is under,
around or at the working directory. A fake `codex` file stands in for the binary: no model, no network."""
import hashlib
import json
import sys
import unittest

from tests import genfix, recfix, support
from tests.openfix import OpenWorld
from bwlib import agentprobes, clock, codex_adapter, launcher, pin

FAKE_CODEX = "#!%s\nimport sys\nsys.exit(0)\n"


def passing_rows():
    return [{"id": p.id, "kind": p.kind, "status": agentprobes.PASS if p.kind == "local" else agentprobes.CANNOT, "text": p.text,
             "item": p.item, "evidence": ["synthetic"]} for p in agentprobes.CODEX_PROBES]


class CodexOpenCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)
        genfix.canary_with_skills(self.w.c)                     # generated AGENTS.md and skills in every piece and the sealed root
        codex = self.w.bindir / "codex"
        codex.write_text(FAKE_CODEX % sys.executable)
        codex.chmod(0o755)
        self.w.cfg["codex"] = {"path": str(codex), "real_path": str(codex), "version": codex_adapter.VERIFIED_BUILD,
                               "sha256": hashlib.sha256(codex.read_bytes()).hexdigest()}
        c = self.w.c
        recfix.container(c.business, "crm")
        pin.repin(c.root, c.policy_env().pieces, c.config_dir, "f" * 64, lambda d, s: d[:12])

    def open_gate(self, **override):
        rows = passing_rows()
        for r in rows:
            if r["id"] in override:
                r["status"] = override[r["id"]]
        agentprobes.check(self.w.c.root, self.w.cfg, self.w.c.config_dir, runner=lambda r, c: rows, force=True)

    def open(self, argv, **kw):
        return self.w.open(argv, fetch=lambda r: None, **kw)

    def plan(self):
        self.assertEqual(len(self.w.executed), 1, self.w.err.getvalue())
        return self.w.executed[0]


class ParseTests(unittest.TestCase):
    def test_the_agent_defaults_to_claude_and_both_spellings_work(self):
        self.assertEqual(launcher.parse([]).agent, "claude")
        self.assertEqual(launcher.parse(["--agent", "codex"]).agent, "codex")
        self.assertEqual(launcher.parse(["--agent=codex", "--free"]).agent, "codex")
        o = launcher.parse(["Canary Co 1", "--agent", "codex", "frame"])
        self.assertEqual((o.agent, o.words), ("codex", ["Canary Co 1", "frame"]))

    def test_a_missing_unknown_or_repeated_agent_is_a_usage_error_with_a_next_step(self):
        for argv in (["--agent"], ["--agent", "gemini"], ["--agent="], ["--agent=gemini"], ["--agent", "codex", "--agent", "claude"],
                     ["--agent", "--free"]):
            with self.assertRaises(launcher.UsageError, msg=argv):
                launcher.parse(argv)

    def test_the_usage_line_names_the_option(self):
        self.assertIn("--agent codex", launcher.USAGE)


class PieceTests(CodexOpenCase):
    def test_a_piece_opens_with_codex_and_the_context_note_goes_into_the_per_session_file(self):
        self.assertEqual(self.open(["business", "--agent", "codex"]), 0, self.w.err.getvalue())
        p = self.plan()
        self.assertEqual((p.agent, p.profile, p.cwd), ("codex", "crm", self.w.c.business))
        self.assertEqual(p.argv[0], self.w.cfg["codex"]["path"])
        session = next(f for f in p.files if f.path.name == "AGENTS.md")
        self.assertIn("STATUS.md is at .derived/STATUS.md", session.text)
        self.assertIn("agent codex", self.w.out.getvalue())

    def test_the_default_still_launches_claude(self):
        self.assertEqual(self.open(["business"]), 0, self.w.err.getvalue())
        self.assertEqual(self.plan().agent, "claude")

    def test_a_codex_launch_without_a_recorded_binary_is_a_launch_refusal_with_a_next_step(self):
        self.w.cfg["codex"] = None
        self.assertEqual(self.open(["business", "--agent", "codex"], cfg=dict(self.w.cfg, codex=None)), launcher.EXIT_LAUNCH)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(self.w.executed, [])


class RoomAndRootTests(CodexOpenCase):
    def test_a_room_is_refused_for_codex_until_the_probes_pass_and_the_message_says_what_to_run(self):
        rc = self.open(["Canary Co 1", "--agent", "codex"])
        self.assertEqual(rc, launcher.EXIT_LAUNCH)
        err = self.w.err.getvalue()
        for needle in ("open-pieces-only", "eng agents check codex", "Next:"):
            self.assertIn(needle, err)
        self.assertEqual(self.w.executed, [])

    def test_a_room_opens_with_codex_once_the_probes_pass_with_the_playbook_first_prompt_and_the_note(self):
        self.open_gate()
        self.assertEqual(self.open(["Canary Co 1", "--agent", "codex"]), 0, self.w.err.getvalue())
        p = self.plan()
        self.assertEqual((p.agent, p.profile, p.room, p.cwd), ("codex", "room", "rm_0001", self.w.room(1)))
        self.assertEqual(p.argv[-1], "$frame rm_0001")
        session = next(f for f in p.files if f.path.name == "AGENTS.md").text
        self.assertIn("Room id: rm_0001.", session)
        self.assertIn("STATUS.md is at .derived/STATUS.md", session)
        blob = "\n".join(p.argv) + "\n".join("%s=%s" % kv for kv in p.env.items() if kv[0] not in ("HOME", "CODEX_HOME", "TMPDIR"))
        self.assertNotIn("Canary Co", blob)                                  # the alias never reaches argv or the environment
        self.assertNotIn(self.w.c.canary["room_a"], blob)

    def test_a_failed_probe_closes_the_room_again(self):
        self.open_gate(**{"fs-other-rooms": agentprobes.FAIL})
        self.assertEqual(self.open(["Canary Co 1", "--agent", "codex"]), launcher.EXIT_LAUNCH)
        self.assertEqual(self.w.executed, [])

    def test_the_free_session_at_the_root_needs_the_probes_for_codex_and_nothing_for_claude(self):
        self.assertEqual(self.open(["--free", "--agent", "codex"]), launcher.EXIT_LAUNCH)
        self.assertIn("open-pieces-only", self.w.err.getvalue())
        self.open_gate()
        self.w.err.truncate(0)
        self.assertEqual(self.open(["--free", "--agent", "codex"]), 0, self.w.err.getvalue())
        self.assertEqual((self.plan().agent, self.plan().cwd), ("codex", self.w.c.root))

    def test_the_room_phase_argument_follows_the_same_gates_for_codex_as_for_claude(self):
        """Whatever the gates say about a phase, Codex gets the same answer as Claude, and an opened phase is in its first prompt."""
        self.open_gate()
        rc_claude = self.open(["Canary Co 1", "retro"])
        self.w.executed.clear()
        rc_codex = self.open(["Canary Co 1", "--agent", "codex", "retro"])
        self.assertEqual(rc_codex, rc_claude)
        if rc_codex == 0:
            self.assertIn("retro", self.plan().argv[-1])
        else:
            self.assertEqual(self.w.executed, [])


if __name__ == "__main__":
    unittest.main()
