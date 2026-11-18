"""Spec 07b, cold review BLOCKER 1: `eng approve --attest G3|G5` must bind the SAME digest `eng status` expects, whatever was
imported first. A real `eng approve` process imports `approve`, never `optionsgates`; the binding used to be an import side effect,
so every attestation was STALE on arrival."""
import datetime
import json
import subprocess
import sys

from tests import support, recfix, roomfix, optfix
from bwlib import approvals, clock, optionsgates, status

LIB = support.ROOT / "machinery" / "lib"
CODE = ("import sys; sys.dont_write_bytecode = True; sys.path[:0] = [%r, %r]\n"
        "from bwlib import approve, approvals\n"
        "assert 'bwlib.optionsgates' not in sys.modules, 'the test needs a process that has not imported the gates'\n"
        "print(approvals.gate_inputs_digest(sys.argv[1], sys.argv[2]))\n")


class AttestBindingTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()
        self.pack = optfix.good_pack(self.room, self.w.sealed)
        self._clock = clock.set_clock(datetime.date(2026, 11, 20))
        self.addCleanup(clock.set_clock, self._clock)

    def fresh(self, gate):
        r = support.run([support.PYTHON, "-I", "-c", CODE % (str(LIB), str(support.ROOT / "machinery" / "vendor")),
                         str(self.room), gate], env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_a_fresh_approve_process_binds_the_gate_inputs_not_the_requirements_digest(self):
        n = int(self.pack.cost_ids["custom-build"]["licences"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x["income_kind"] = "referral"
        self.pack.write("cost-line", n, x)
        self.assertEqual(self.fresh("G5"), optionsgates._g5_inputs(self.room))
        self.assertNotEqual(self.fresh("G5"), self.fresh("G7"))                  # G7 has no inputs of its own: the requirements digest
        self.edit_option()
        self.assertEqual(self.fresh("G3"), optionsgates._g3_inputs(self.room))

    def edit_option(self):
        o = self.pack.rec("option", 4)
        o["exclusion"] = {"basis": "preference", "reason": "We would rather not."}
        self.pack.write("option", 4, o)

    def test_an_attestation_made_with_that_digest_is_current_under_status_and_clears_the_gate(self):
        n = int(self.pack.cost_ids["custom-build"]["licences"].split("_")[1], 16)
        x = self.pack.rec("cost-line", n)
        x["income_kind"] = "referral"
        self.pack.write("cost-line", n, x)
        f = lambda: {g["id"]: g for g in status.collect(self.room, people={"jacob", "jake"})["gates"]}   # noqa: E731
        self.assertIn("attest G5", f()["G5"]["note"])
        recfix.put(self.room, "approval", 1, kind="attest", subject="G5", inputs_digest=self.fresh("G5"),
                   provenance={"verb": "eng approve --attest", "person": "jacob", "at": "2026-11-18T10:00:00Z"})
        self.assertEqual(f()["G5"]["state"], "PASS", f()["G5"])
        # a new income line makes it STALE again
        n2 = int(self.pack.cost_ids["status-quo"]["licences"].split("_")[1], 16)
        y = self.pack.rec("cost-line", n2)
        y["income_kind"] = "resale"
        self.pack.write("cost-line", n2, y)
        self.assertIn("attest G5", f()["G5"]["note"])

    def test_no_gate_input_is_registered_by_an_import_side_effect_any_more(self):
        """The registry is filled by `approvals` itself, so it never depends on which module a process happened to import."""
        code = ("import sys; sys.dont_write_bytecode = True; sys.path[:0] = [%r, %r]\n"
                "from bwlib import approvals\nassert 'bwlib.optionsgates' not in sys.modules\n"
                "print(sorted(approvals.known_gate_inputs()))\n") % (str(LIB), str(support.ROOT / "machinery" / "vendor"))
        r = support.run([support.PYTHON, "-I", "-c", code], env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.strip().replace("'", '"')), ["G3", "G5"])
