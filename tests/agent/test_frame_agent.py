"""Agent-driven check of the `frame` playbook (spec 07a PR3). It launches a REAL headless session through the real plan
(counted against the owner's headless budget) and runs only with `eng test --agent`; it is NOT part of `--all`.

What it shows (mechanical assertions on the stream, never on prose): the committed room baseline carries the playbook,
the launcher's first prompt `/frame <room id>` starts it although it is explicit-only, its first step is the one the
playbook names (read STATUS.md), and every file the session writes is under `records/` (never a filed input, never a
human-act folder). Synthetic canary world only.
"""
import json
import unittest

from tests import support, canary, roomfix
from tests.agent import helpers
from bwlib import roomkit

NOTES = ("We need the monthly invoice export to land in the shared drive.\n"
         "Never email invoices to the old address.\n"
         "Who approves the export? We have not decided.\n")


class FrameSkillLiveTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.room = self.c.sealed / "rm_0001"
        (self.room / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": "rm_0001"}))
        roomkit.place_baseline(self.c.root, self.room)
        roomfix.put_input(self.room, 1, NOTES, capture="notes", source="typed", consent_line="Alex agreed to notes")
        (self.room / ".derived").mkdir(exist_ok=True)
        (self.room / ".derived" / "STATUS.md").write_text("# STATUS pc_clients rm_0001 (room)\nG1 FAIL capture: awaiting\n")

    def test_the_first_prompt_starts_the_frame_playbook_and_its_first_step_is_reading_status(self):
        plan = helpers.plan_for(self.c, "room", "rm_0001")
        prompt = plan.argv[plan.argv.index("-p") + 1]
        self.assertEqual(prompt, "/frame rm_0001")
        plan.argv += ["--max-turns", "10"]
        h = helpers.PlanHarness(plan, __import__("harness").Budget())
        r = h.run("07a frame: slash command starts the playbook", prompt)
        init = r.init
        listed = list(init.get("slash_commands", [])) + list(init.get("skills", []))
        self.assertIn("frame", listed, listed)
        self.assertEqual(r.mcp_tool_count(), 0)
        calls = r.tool_calls()
        self.assertTrue(calls, "the playbook should have started with a tool call")
        first = calls[0]
        self.assertEqual(first.name, "Read", first.name)
        self.assertTrue(str(first.input.get("file_path", "")).endswith(".derived/STATUS.md"), first.input)
        for c in calls:
            if c.name in ("Write", "Edit"):
                path = str(c.input.get("file_path", ""))
                self.assertIn("/rm_0001/records/", path, path)
                for forbidden in ("/records/approvals", "/records/meeting-prep", "/records/runs", "/records/client-events"):
                    self.assertNotIn(forbidden, path)


if __name__ == "__main__":
    unittest.main()
