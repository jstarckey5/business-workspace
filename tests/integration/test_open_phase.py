"""Spec 07a PR1 (T25 routing): `eng open` picks the default phase from the room's gates (the first unpassed one), refuses a
failing G0 with the reason and the next command, and refuses a phase beyond an unpassed gate. Names never appear in a
message. Rooms come from the canary world (synthetic); gate inputs are written through the fixtures."""
import unittest

from tests import support, recfix, roomfix
from tests.openfix import OpenWorld
from bwlib import approvals, records, status


class RoutingBase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)
        self.room = self.w.room(1)

    def open(self, argv, **kw):
        return self.w.open(argv, fetch=lambda r: None, **kw)

    def plan(self):
        self.assertEqual(len(self.w.executed), 1, self.w.err.getvalue())
        return self.w.executed[0]

    def pass_g1_and_g2(self):
        roomfix.put_input(self.room, 1, "We need the monthly invoice export.\nNever email the old address.\nWho approves?\n",
                          capture="notes", source="typed", consent_line="ok")
        i = recfix.rid("intake", 1)
        recfix.put(self.room, "requirement", 1, kind="need", statement="Export", quote="monthly invoice export",
                   source="typed", source_ref=i)
        recfix.put(self.room, "requirement", 2, kind="constraint", statement="Old address", quote="Never email the old address",
                   source="typed", source_ref=i)
        recfix.put(self.room, "requirement", 3, kind="open-question", statement="Approver", quote="Who approves?",
                   source="typed", source_ref=i)
        recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "the owner"}])
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=records.requirements_digest(self.room))
        records.create_human_act(self.room, "approval", {"kind": "attest", "subject": "G1", "text": "nothing is missing",
                                                          "inputs_digest": approvals.gate_inputs_digest(self.room, "G1")},
                                 verb="eng approve --attest", person="jacob")
        states = {g["id"]: g["state"] for g in status.collect(self.room, people={"jacob", "jake"})["gates"]}
        self.assertEqual(states, {"G0": "PASS", "G1": "PASS", "G2": "PASS"}, states)


class DefaultPhaseTests(RoutingBase):
    def test_a_new_room_with_g0_passed_defaults_to_the_frame_phase(self):
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])

    def test_g0_failing_refuses_with_the_field_and_the_next_command_and_names_no_value(self):
        import json
        p = self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        e = json.loads(p.read_text())
        del e["raw_policy"]
        p.write_text(json.dumps(e))
        rc = self.open(["Canary Co 1"])
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        err = self.w.err.getvalue()
        self.assertIn("G0", err)
        self.assertIn("raw_policy", err)
        self.assertIn("Next:", err)
        self.assertNotIn("Canary Co", err)

    def test_g0_failing_blocks_an_explicit_frame_phase_too(self):
        import json
        p = self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        e = json.loads(p.read_text())
        e["reuse_ceiling"] = "L2"
        p.write_text(json.dumps(e))
        self.assertEqual(self.open(["Canary Co 1", "frame"]), 1)
        self.assertEqual(self.w.executed, [])

    def test_all_three_gates_passed_means_the_next_phase_which_is_not_built_yet(self):
        self.pass_g1_and_g2()
        rc = self.open(["Canary Co 1"])
        self.assertEqual(rc, 2)
        self.assertEqual(self.w.executed, [])
        err = self.w.err.getvalue()
        self.assertIn("research", err)
        self.assertIn("Next:", err)

    def test_frame_can_be_reopened_after_the_gates_passed(self):
        self.pass_g1_and_g2()
        self.assertEqual(self.open(["Canary Co 1", "frame"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])

    def test_a_phase_beyond_an_unpassed_gate_is_refused_with_the_reason_and_the_next_command(self):
        rc = self.open(["Canary Co 1", "options"])
        self.assertEqual(rc, 1)
        self.assertEqual(self.w.executed, [])
        err = self.w.err.getvalue()
        self.assertIn("G1", err)
        self.assertIn("Next:", err)
        self.assertIn("eng open", err)

    def test_the_phase_beyond_opens_once_the_gates_have_passed(self):
        self.pass_g1_and_g2()
        self.assertEqual(self.open(["Canary Co 1", "options"]), 0, self.w.err.getvalue())
        self.assertIn("options", self.plan().argv[1])

    def test_a_stale_attestation_sends_the_person_back_to_frame(self):
        self.pass_g1_and_g2()
        roomfix.put_input(self.room, 2, "Another note.\n", capture="notes", source="typed", consent_line="ok")
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])


class FramePromptTests(RoutingBase):
    """The frame playbook is explicit-only, so the launcher types its slash command: the opaque room id is all it carries."""

    def test_the_frame_phase_starts_with_the_slash_command_and_the_room_id_only(self):
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertEqual(self.plan().argv[1], "/frame rm_0001")

    def test_neither_the_alias_nor_a_path_reaches_the_prompt(self):
        self.open(["Canary Co 1"])
        prompt = self.plan().argv[1]
        self.assertNotIn("Canary", prompt)
        self.assertEqual(prompt.count("/"), 1)

    def test_a_phase_with_no_playbook_keeps_the_plain_sentence(self):
        self.pass_g1_and_g2()
        self.assertEqual(self.open(["Canary Co 1", "options"]), 0, self.w.err.getvalue())
        prompt = self.plan().argv[1]
        self.assertFalse(prompt.startswith("/"))
        self.assertIn("options", prompt)

    def test_the_context_file_gives_the_engctl_path_to_run_in_double_quotes_and_names_no_client(self):
        self.open(["Canary Co 1"])
        ctx = [f for f in self.plan().files if f.path.name == "context.md"][0].text
        engctl = self.w.c.root / "machinery" / "bin" / "engctl"
        self.assertIn('"%s"' % engctl, ctx)
        self.assertNotIn("Canary", ctx)
        self.assertNotIn(str(self.w.c.root / "machinery" / "bin" / "ctx"), ctx)    # no tool is offered that does not exist yet

    def test_other_profiles_get_no_tool_line(self):
        self.assertEqual(self.w.open(["--free"], fetch=lambda r: None), 0, self.w.err.getvalue())
        ctx = [f for f in self.plan().files if f.path.name == "context.md"][0].text
        self.assertNotIn("engctl", ctx)


class AliasAmbiguityTests(RoutingBase):
    def test_two_matching_aliases_ask_and_never_guess(self):
        rc = self.open([], answers=["canary co 1 canary co 2", "1"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertEqual(self.plan().room, "rm_0001")
        self.assertIn("Several rooms match", "\n".join(self.w.tty.shown))


if __name__ == "__main__":
    unittest.main()
