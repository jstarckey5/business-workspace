"""Spec 07c: the route through the trust step (`eng open`), T33 (Implement is refused without both signatures) and the phase names.
Synthetic data only."""
import unittest

from bwlib import launcher, roomgates


def facts(**states):
    base = {g: "PASS" for g in ("G0", "G2", "G2P", "G3", "G5", "G5P", "G6", "G7", "G8")}
    base.update(states)
    return {"gates": [{"id": g, "state": s, "note": "the note of %s" % g, "severity": "warn"} for g, s in base.items()],
            "late": {"new_inputs": 0, "frame_stale": False, "stale": []}}


def route(**states):
    f = facts(**states)
    return roomgates.default_phase({g["id"]: g["state"] for g in f["gates"]}, f["late"])[0]


class DefaultRouteTests(unittest.TestCase):
    def test_after_the_price_the_package_is_written_then_attacked_then_signed(self):
        self.assertEqual(route(G7="FAIL", G6="FAIL", G8="FAIL"), "package")
        self.assertEqual(route(G6="FAIL", G8="FAIL"), "attack")
        self.assertEqual(route(G8="FAIL"), "package")            # the signing step
        self.assertEqual(route(), "implement")

    def test_the_earlier_steps_still_come_first(self):
        self.assertEqual(route(G2="FAIL", G7="FAIL"), "frame")
        self.assertEqual(route(G3="FAIL", G7="FAIL"), "options")
        self.assertEqual(route(G5="FAIL", G7="FAIL"), "price")

    def test_a_late_input_offers_the_frame_first_even_after_signing(self):
        f = facts()
        phase, _why = roomgates.default_phase({g["id"]: g["state"] for g in f["gates"]},
                                              {"new_inputs": 1, "frame_stale": False, "stale": ["package", "signatures"]})
        self.assertEqual(phase, "frame")

    def test_attack_package_and_implement_are_phases_and_the_attack_is_no_longer_deferred(self):
        for p in ("attack", "package", "implement"):
            self.assertIn(p, launcher.ROOM_PHASES)
        self.assertNotIn("attack", launcher.LATER_PHASES)

    def test_the_gates_each_phase_expects(self):
        self.assertEqual(roomgates.phase_needs("attack"), ["G0", "G2", "G3", "G5", "G7"])
        self.assertEqual(roomgates.phase_needs("package"), ["G0", "G2", "G3", "G5"])
        self.assertEqual(roomgates.phase_needs("implement"), ["G6", "G7", "G8"])


class ImplementRefusalTests(unittest.TestCase):
    """T33, IV-N5: Implement starts only when BOTH signatures are current; the client's email alone changes nothing."""

    def warnings(self, f, explicit="implement"):
        out = []
        launcher._phase_for(explicit, f, out.append)
        return out

    def test_implement_is_refused_without_both_signatures_and_names_the_next_command(self):
        with self.assertRaises(launcher.Refusal) as e:
            launcher._phase_for("implement", facts(G8="FAIL"), lambda line: None)
        self.assertIn("both developers", str(e.exception))
        self.assertIn("eng approve --pack package", str(e.exception))

    def test_implement_is_refused_when_the_gate_has_no_result(self):
        f = facts()
        f["gates"] = [g for g in f["gates"] if g["id"] != "G8"]
        with self.assertRaises(launcher.Refusal):
            launcher._phase_for("implement", f, lambda line: None)

    def test_with_both_signatures_it_says_implement_is_not_built_yet_and_never_launches(self):
        with self.assertRaises(launcher.UsageError) as e:
            launcher._phase_for("implement", facts(), lambda line: None)
        self.assertIn("07f", str(e.exception))

    def test_the_default_route_at_build_ready_stops_with_the_same_note(self):
        with self.assertRaises(launcher.UsageError) as e:
            launcher._phase_for(None, facts(), lambda line: None)
        self.assertIn("build-ready", str(e.exception))

    def test_attack_and_package_open_with_a_warning_when_an_earlier_gate_has_not_passed(self):
        got = []
        self.assertEqual(launcher._phase_for("attack", facts(G7="FAIL"), got.append), "attack")
        self.assertTrue([w for w in got if w.startswith("G7 has not passed before the attack phase")], got)
        got = []
        self.assertEqual(launcher._phase_for("package", facts(), got.append), "package")
        self.assertEqual(got, [])


if __name__ == "__main__":
    unittest.main()
