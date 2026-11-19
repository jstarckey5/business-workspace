"""Spec 07a (T25 routing, reworked by CR-10 and CR-7): `eng open` picks the default phase from the room's gates and from what
arrived after the frame. A failing gate WARNS (the reason and the next command) and never refuses; information filed after the
frame, or a changed requirement, offers the frame step first. Names never appear in a message. Rooms come from the canary
world (synthetic); gate inputs are written through the fixtures."""
import unittest

from tests import support, recfix, roomfix
from tests.openfix import OpenWorld
from bwlib import records, status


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

    def pass_the_frame_gate(self):
        roomfix.put_input(self.room, 1, "We need the monthly invoice export.\nNever email the old address.\nWho approves?\n",
                          source="typed")
        i = recfix.rid("intake", 1)
        recfix.put(self.room, "requirement", 1, kind="need", statement="Export", quote="monthly invoice export",
                   source="typed", source_ref=i)
        recfix.put(self.room, "requirement", 2, kind="constraint", statement="Old address", quote="Never email the old address",
                   source="typed", source_ref=i)
        recfix.put(self.room, "requirement", 3, kind="open-question", statement="Approver", quote="Who approves?",
                   source="typed", source_ref=i)
        recfix.put(self.room, "frame", 1, assumptions=[{"question": recfix.rid("requirement", 3), "default": "the owner"}])
        roomfix.stamp_frame(self.room)
        recfix.put(self.room, "task", 1, assignee="jacob", due="2026-12-01", due_confirmed_by="jacob",
                   requirements_digest=records.requirements_digest(self.room))
        states = {g["id"]: g["state"] for g in status.collect(self.room, people={"jacob", "jake"})["gates"]}
        self.assertEqual({k: states[k] for k in ("G0", "G2", "G2P")}, {"G0": "PASS", "G2": "PASS", "G2P": "PASS"}, states)


class DefaultPhaseTests(RoutingBase):
    def test_a_new_room_with_g0_passed_defaults_to_the_frame_phase(self):
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])

    def test_g0_failing_warns_with_the_field_and_the_next_command_and_still_opens_the_frame_step(self):
        import json
        p = self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        e = json.loads(p.read_text())
        del e["raw_policy"]
        p.write_text(json.dumps(e))
        rc = self.open(["Canary Co 1"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])
        err = self.w.err.getvalue()
        self.assertIn("G0", err)
        self.assertIn("raw_policy", err)
        self.assertIn("Next:", err)
        self.assertNotIn("Canary Co", err)

    def test_g0_failing_does_not_refuse_an_explicit_frame_phase_either(self):
        import json
        p = self.w.c.sealed / "registry" / "rooms" / "rm_0001.yaml"
        e = json.loads(p.read_text())
        e["reuse_ceiling"] = "L2"
        p.write_text(json.dumps(e))
        self.assertEqual(self.open(["Canary Co 1", "frame"]), 0, self.w.err.getvalue())
        self.assertIn("G0", self.w.err.getvalue())

    def test_the_frame_passed_means_the_options_step_which_is_research_and_options_in_one_phase(self):
        """07b (CR-9): the next phase after the frame is `options`; `research` is only a name for its first half."""
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertEqual(len(self.w.executed), 1)
        self.assertIn("options", self.plan().argv[1])

    def test_research_is_a_name_for_the_options_step(self):
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1", "research"]), 0, self.w.err.getvalue())
        self.assertEqual(self.plan().argv[1], "/options rm_0001")

    def test_frame_can_be_reopened_after_the_gates_passed(self):
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1", "frame"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])

    def test_a_phase_beyond_an_unpassed_gate_opens_with_a_warning_that_names_the_gate_and_the_next_command(self):
        rc = self.open(["Canary Co 1", "options"])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertIn("options", self.plan().argv[1])
        err = self.w.err.getvalue()
        self.assertIn("warning", err)
        self.assertIn("G2", err)
        self.assertIn("Next:", err)
        self.assertIn("eng open", err)

    def test_the_phase_beyond_opens_without_a_warning_once_the_gates_have_passed(self):
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1", "options"]), 0, self.w.err.getvalue())
        self.assertIn("options", self.plan().argv[1])
        self.assertNotIn("warning", self.w.err.getvalue())

    def test_a_new_input_after_the_frame_offers_the_frame_step_first_with_the_count(self):
        self.pass_the_frame_gate()
        roomfix.put_input(self.room, 2, "Another note.\n", source="typed")
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])
        self.assertIn("1 new input", self.w.err.getvalue() + self.w.out.getvalue())

    def test_a_changed_requirement_after_the_frame_offers_the_frame_step_first(self):
        self.pass_the_frame_gate()
        recfix.put(self.room, "requirement", 1, kind="need", statement="Export, changed", quote="monthly invoice export",
                   source="typed", source_ref=recfix.rid("intake", 1))
        self.assertEqual(self.open(["Canary Co 1"]), 0, self.w.err.getvalue())
        self.assertIn("frame", self.plan().argv[1])
        self.assertIn("requirements changed", self.w.err.getvalue() + self.w.out.getvalue())

    def test_the_status_the_session_reads_counts_the_new_inputs(self):
        self.pass_the_frame_gate()
        roomfix.put_input(self.room, 2, "Another note.\n", source="typed")
        self.open(["Canary Co 1"])
        self.assertIn("1 new input since the frame", (self.room / ".derived" / "STATUS.md").read_text())

    def test_an_explicit_later_phase_with_a_new_input_warns_but_opens(self):
        self.pass_the_frame_gate()
        roomfix.put_input(self.room, 2, "Another note.\n", source="typed")
        self.assertEqual(self.open(["Canary Co 1", "options"]), 0, self.w.err.getvalue())
        self.assertIn("warning", self.w.err.getvalue())
        self.assertIn("new input", self.w.err.getvalue())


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
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1", "retro"]), 0, self.w.err.getvalue())       # 07c: package and attack have playbooks now
        prompt = self.plan().argv[1]
        self.assertFalse(prompt.startswith("/"))
        self.assertIn("retro", prompt)

    def _starts_playbook(self, phase):
        self.pass_the_frame_gate()
        self.assertEqual(self.open(["Canary Co 1", phase]), 0, self.w.err.getvalue())
        prompt = self.plan().argv[1]
        self.assertRegex(prompt, r"^/%s rm_[0-9a-f]{4,8}$" % phase)
        self.assertNotIn("Canary", prompt)

    def test_the_package_phase_starts_its_playbook_with_the_room_id_only(self):
        """07c: `/package <room id>`; a gate that has not passed only warns."""
        self._starts_playbook("package")

    def test_the_attack_phase_starts_its_playbook_with_the_room_id_only_and_warns_about_the_gates_before_it(self):
        self._starts_playbook("attack")
        self.assertIn("G7 has not passed before the attack phase", self.w.err.getvalue())

    def test_implement_is_refused_without_both_signatures_and_starts_nothing(self):
        self.pass_the_frame_gate()
        before = len(self.w.executed)
        self.assertEqual(self.open(["Canary Co 1", "implement"]), 1)
        self.assertIn("both developers", self.w.err.getvalue())
        self.assertEqual(len(self.w.executed), before)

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
