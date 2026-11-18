"""Spec 04a PR2 / T13a: cheap gates are recomputed every time and never stored; expensive runs are stored with a
digest and show STALE. One tiny example gate of each kind (the real G-gates belong to later specs)."""
import datetime as dt
import inspect
import unittest

from tests import support, recfix
from bwlib import clock, gates, records, status

UTC = dt.timezone.utc


class GateCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.r = recfix.container(self.tmp / "a room", "room", "rm_7f3a")
        self.addCleanup(clock.set_clock, None)

    def states(self):
        return {g["id"]: g["state"] for g in status.collect(self.r, today=dt.date(2026, 11, 17),
                                                                 gate_set=gates.example_gates())["gates"]}

    def plan_with_requirement(self):
        recfix.put(self.r, "requirement", 1)
        recfix.put(self.r, "task", 1, requirements_digest=records.requirements_digest(self.r))


class RegistryTests(unittest.TestCase):
    def test_two_example_gates_one_cheap_one_expensive_with_unique_ids(self):
        gs = gates.example_gates()
        self.assertEqual(sorted(g.kind for g in gs), ["cheap", "expensive"])
        self.assertEqual(len({g.id for g in gs}), len(gs))
        for g in gs:
            self.assertRegex(g.id, r"^X\d$")  # example ids, never a real G-gate id

    def test_there_is_no_module_level_store_of_results(self):
        src = inspect.getsource(gates)
        self.assertNotIn("global ", src)
        self.assertNotIn("lru_cache", src)
        self.assertNotIn("_cache", src)


class CheapGateTests(GateCase):
    def test_empty_room_passes_and_is_recomputed_after_every_change(self):
        self.assertEqual(self.states()["X1"], "PASS")
        self.plan_with_requirement()
        self.assertEqual(self.states()["X1"], "PASS")
        recfix.put(self.r, "requirement", 2, statement="a new need arrived")
        self.assertEqual(self.states()["X1"], "FAIL")           # the plan went stale: status changed
        recfix.put(self.r, "task", 1, requirements_digest=records.requirements_digest(self.r))
        self.assertEqual(self.states()["X1"], "PASS")           # replanned: changed back

    def test_a_dependency_cycle_fails_the_cheap_gate(self):
        recfix.put(self.r, "task", 1, depends_on=[recfix.rid("task", 2)])
        recfix.put(self.r, "task", 2, depends_on=[recfix.rid("task", 1)])
        self.assertEqual(self.states()["X1"], "FAIL")

    def test_collecting_and_rendering_store_nothing(self):
        self.plan_with_requirement()
        before = support.tree_hash(self.r)
        facts = status.collect(self.r, today=dt.date(2026, 11, 17))
        status.render(facts)
        status.counts(facts)
        self.assertEqual(support.tree_hash(self.r), before)
        self.assertFalse((self.r / ".derived").exists())

    def test_gate_state_is_not_in_the_index_and_the_status_file_is_only_a_derived_view(self):
        from bwlib import index
        self.plan_with_requirement()
        recfix.put(self.r, "requirement", 2, statement="changed")
        before = support.tree_hash(self.r)
        index.write(self.r)
        facts = status.collect(self.r, today=dt.date(2026, 11, 17))
        out = status.write(self.r, status.render(facts))
        self.assertEqual(out, self.r / ".derived" / "STATUS.md")
        self.assertNotIn(b"X1", index.serialize(index.build(self.r)))
        # everything outside .derived is untouched, so no gate state lives in any record
        import shutil
        shutil.rmtree(self.r / ".derived")
        self.assertEqual(support.tree_hash(self.r), before)


class ExpensiveGateTests(GateCase):
    def test_not_run_until_a_run_is_stored(self):
        self.assertEqual(self.states()["X2"], "NOT RUN")

    def test_a_stored_run_with_current_inputs_passes(self):
        self.plan_with_requirement()
        gates.store_run(self.r, "X2", records.requirements_digest(self.r), "pass", "jacob")
        self.assertEqual(self.states()["X2"], "PASS")

    def test_changing_the_inputs_makes_the_stored_run_stale_not_passing(self):
        self.plan_with_requirement()
        gates.store_run(self.r, "X2", records.requirements_digest(self.r), "pass", "jacob")
        recfix.put(self.r, "requirement", 2, statement="changed need")
        self.assertEqual(self.states()["X2"], "STALE")
        gates.store_run(self.r, "X2", records.requirements_digest(self.r), "pass", "jacob")
        self.assertEqual(self.states()["X2"], "PASS")

    def test_a_failed_run_fails_and_a_stale_failed_run_is_stale(self):
        self.plan_with_requirement()
        gates.store_run(self.r, "X2", records.requirements_digest(self.r), "fail", "jacob")
        self.assertEqual(self.states()["X2"], "FAIL")
        recfix.put(self.r, "requirement", 2, statement="changed need")
        self.assertEqual(self.states()["X2"], "STALE")

    def test_only_the_latest_run_counts(self):
        self.plan_with_requirement()
        good = records.requirements_digest(self.r)
        with clock.frozen(dt.datetime(2026, 11, 1, tzinfo=UTC)):
            gates.store_run(self.r, "X2", good, "pass", "jacob")
        with clock.frozen(dt.datetime(2026, 11, 2, tzinfo=UTC)):
            gates.store_run(self.r, "X2", "sha256:" + "f" * 64, "pass", "jacob")
        self.assertEqual(self.states()["X2"], "STALE")           # newer run saw other inputs
        with clock.frozen(dt.datetime(2026, 11, 3, tzinfo=UTC)):
            gates.store_run(self.r, "X2", good, "fail", "jacob")
        self.assertEqual(self.states()["X2"], "FAIL")

    def test_runs_for_other_gates_are_ignored(self):
        self.plan_with_requirement()
        gates.store_run(self.r, "X9", records.requirements_digest(self.r), "pass", "jacob")
        self.assertEqual(self.states()["X2"], "NOT RUN")

    def test_stored_runs_are_valid_human_act_style_records(self):
        self.plan_with_requirement()
        p = gates.store_run(self.r, "X2", records.requirements_digest(self.r), "pass", "jacob")
        self.assertRegex(p.name, r"^rn_[0-9a-f]{8}\.json$")
        self.assertEqual(p.parent, self.r / "records" / "runs")
        errs = [x for x in records.validate(self.r, "room", people={"jacob"}) if x.level == "error"]
        self.assertEqual(errs, [])
        rec = records.load_all(self.r, "room")[0]["run"][p.stem]
        self.assertEqual(rec["provenance"]["verb"], "runner")
        self.assertEqual(rec["provenance"]["person"], "jacob")
        self.assertEqual(rec["created"], clock.today_iso())

    def test_store_run_refuses_bad_arguments_without_writing(self):
        for args in (("X2", "nope", "pass", "jacob"), ("X2", "sha256:" + "0" * 64, "maybe", "jacob"),
                     ("x2", "sha256:" + "0" * 64, "pass", "jacob"), ("X2", "sha256:" + "0" * 64, "pass", "Not A Person")):
            with self.assertRaises(ValueError, msg=args):
                gates.store_run(self.r, *args)
        self.assertFalse((self.r / "records" / "runs").exists() and list((self.r / "records" / "runs").iterdir()))

    def test_the_stale_state_is_computed_from_the_digest_not_from_a_stored_flag(self):
        self.plan_with_requirement()
        p = gates.store_run(self.r, "X2", records.requirements_digest(self.r), "pass", "jacob")
        self.assertNotIn("stale", p.read_text().lower())

    def test_a_run_record_that_fails_validation_is_not_trusted(self):
        self.plan_with_requirement()
        rec = recfix.make("run", 1, gate="X2", inputs_digest=records.requirements_digest(self.r))
        rec["provenance"]["verb"] = "echo"   # forged: no runner stamp
        recfix.put(self.r, "run", rec=rec)
        self.assertEqual(self.states()["X2"], "NOT RUN")


class SeverityTests(unittest.TestCase):
    """CR-10 (W26a): every gate has a severity, warn or block. A failing gate warns at every step; only a gate whose severity
    is block can stop what a client will see."""

    def ok(self, ctx):
        return True, "fine"

    def bad(self, ctx):
        return False, "not fine"

    def test_the_default_severity_is_warn_and_evaluate_reports_it(self):
        g = gates.Gate("A1", "t", gates.CHEAP, check=self.bad)
        self.assertEqual(g.severity, "warn")
        (res,) = gates.evaluate({}, {}, [g])
        self.assertEqual((res["state"], res["severity"]), ("FAIL", "warn"))

    def test_the_example_gates_all_warn(self):
        self.assertEqual({g.severity for g in gates.example_gates()}, {"warn"})

    def test_a_severity_other_than_warn_or_block_is_refused_when_the_gate_is_made(self):
        for bad in ("error", "", None, "BLOCK"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                gates.Gate("A1", "t", gates.CHEAP, check=self.ok, severity=bad)

    def test_blocking_lists_only_failing_block_gates(self):
        gs = [gates.Gate("A1", "t", gates.CHEAP, check=self.bad),
              gates.Gate("A2", "t", gates.CHEAP, check=self.bad, severity="block"),
              gates.Gate("A3", "t", gates.CHEAP, check=self.ok, severity="block")]
        res = gates.evaluate({}, {}, gs)
        self.assertEqual([g["id"] for g in gates.blocking(res)], ["A2"])

    def test_an_expensive_block_gate_that_is_not_run_blocks(self):
        g = gates.Gate("A4", "t", gates.EXPENSIVE, inputs=lambda ctx: "sha256:" + "1" * 64, severity="block")
        (res,) = gates.evaluate({}, {}, [g])
        self.assertEqual(res["state"], "NOT RUN")
        self.assertEqual([r["id"] for r in gates.blocking([res])], ["A4"])

    def test_a_warn_gate_never_blocks_whatever_its_state(self):
        g = gates.Gate("A5", "t", gates.EXPENSIVE, inputs=lambda ctx: "sha256:" + "1" * 64)
        self.assertEqual(gates.blocking(gates.evaluate({}, {}, [g])), [])


if __name__ == "__main__":
    unittest.main()
