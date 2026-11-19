"""Spec 07b: `eng admin verify-claims`, the person-started verifier. The model call is injected; no real Claude call is made."""
import json
import unittest

from tests import support, approvefix as fx, recfix, roomfix, optfix
from bwlib import approve


def good_model(text, schema):
    ids = [l.split(" | ")[0][2:] for l in text.splitlines() if l.startswith("- sc_")]
    return {"verdicts": [{"claim": c, "supports": True} for c in ids]}


class VerifyClaimsTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = fx.World(self.tmp)
        self.snap = optfix.file_snapshot(self.w.room)
        recfix.put(self.w.room, "source-claim", 1, statement="The vendor charges 20", source_type="opened-page",
                   source_url=optfix.URL, quote=optfix.QUOTE, retrieved=optfix.TODAY, snapshot=self.snap)

    def run_it(self, argv, invoke=good_model, **kw):
        deps = self.w.deps(**kw)
        deps.verify_invoke = invoke
        return approve.run_admin(["verify-claims"] + argv, deps)

    def runs(self):
        return [json.loads(p.read_text()) for p in sorted((self.w.room / "records" / "runs").glob("rn_*.json"))]

    def test_it_stores_a_verdict_per_page_and_says_what_it_did(self):
        rc = self.run_it(["--to", str(self.w.room)])
        self.assertEqual(rc, 0, self.w.err.getvalue())
        (run,) = self.runs()
        self.assertEqual((run["gate"], run["subject"], run["result"]), ("G3V", self.snap, "pass"))
        self.assertIn("%s: verified (1 claim(s), model called)" % self.snap, self.w.out.getvalue())

    def test_a_second_run_finds_the_verdict_current_and_calls_nothing(self):
        self.run_it(["--to", str(self.w.room)])
        calls = []

        def spy(text, schema):
            calls.append(text)
            return good_model(text, schema)
        self.run_it(["--to", str(self.w.room)], invoke=spy)
        self.assertEqual(calls, [])
        self.assertEqual(len(self.runs()), 1)
        self.assertIn("current", self.w.out.getvalue())

    def test_a_blocked_page_exits_1_with_a_next_line_and_stores_nothing(self):
        def broken(text, schema):
            from bwlib import verifier
            raise verifier.VerifierError("the verifier exited with an error")
        rc = self.run_it(["--to", str(self.w.room)], invoke=broken)
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("Next:", self.w.err.getvalue())
        self.assertEqual(self.runs(), [])

    def test_no_claim_on_a_page_means_nothing_to_verify(self):
        (self.w.room / "records" / "claims").joinpath(recfix.rid("source-claim", 1) + ".json").unlink()
        self.assertEqual(self.run_it(["--to", str(self.w.room)]), 0)
        self.assertIn("nothing to verify", self.w.out.getvalue())

    def test_only_a_room_and_only_the_documented_arguments(self):
        self.assertEqual(self.run_it(["--to", str(self.w.crm)]), approve.EXIT_USAGE)
        self.assertEqual(self.run_it(["--bogus"]), approve.EXIT_USAGE)
        self.assertEqual(self.run_it(["--to"]), approve.EXIT_USAGE)

    def test_a_session_started_process_is_refused_by_the_guard_before_anything_runs(self):
        rc = self.run_it(["--to", str(self.w.room)], sentinel_result=(False, approve.EXIT_AGENT, "REFUSED: an agent session"))
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertEqual(self.runs(), [])

    def test_relay_pricing_is_deferred_and_says_so(self):
        """specs/later.md: the pricing history is filled by hand until the relay is built with 09b."""
        rc = approve.run_admin(["relay-pricing"], self.w.deps())
        self.assertEqual(rc, approve.EXIT_USAGE)
        self.assertIn("not built yet (spec 09b", self.w.err.getvalue())

    def test_without_an_injected_model_and_without_a_recorded_claude_it_refuses(self):
        deps = self.w.deps()
        deps.config_dir = self.tmp / "no config here"
        rc = approve.run_admin(["verify-claims", "--to", str(self.w.room)], deps)
        self.assertEqual(rc, approve.EXIT_FAIL)
        self.assertIn("Next:", self.w.err.getvalue())


if __name__ == "__main__":
    unittest.main()
