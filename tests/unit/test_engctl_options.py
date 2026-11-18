"""Spec 07b: the `engctl` verbs of the options and price step: `digest option|options|costs`, `rates`, `reference`, `snapshot`."""
import contextlib
import io
import json
import unittest

from tests import support, recfix, roomfix, optfix
from bwlib import engctl, intake, optionsmodel as M, records

PUBLIC = "93.184.216.34"


def call(verb, argv, root):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            rc = engctl.VERBS[verb](list(argv), str(root))
        except (ValueError, OSError) as e:
            print("engctl: %s" % e, file=err)
            rc = 2
    return rc, out.getvalue(), err.getvalue()


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp)
        self.room = self.w.new_room()
        self.pack = optfix.good_pack(self.room, self.w.sealed)


class DigestTests(Case):
    def test_the_option_digest_is_the_one_a_cost_line_carries(self):
        rc, out, _ = call("digest", ["option", self.pack.option_ids["custom-build"]], self.room)
        self.assertEqual(rc, 0)
        x = self.pack.rec("cost-line", int(self.pack.cost_ids["custom-build"]["exit"].split("_")[1], 16))
        self.assertEqual(out.strip(), x["priced_against"]["option_digest"])

    def test_it_changes_when_the_option_changes(self):
        before = call("digest", ["option", self.pack.option_ids["status-quo"]], self.room)[1]
        o = self.pack.rec("option", 1)
        o["summary"] = "changed"
        self.pack.write("option", 1, o)
        self.assertNotEqual(before, call("digest", ["option", self.pack.option_ids["status-quo"]], self.room)[1])

    def test_an_unknown_or_malformed_option_id_is_refused(self):
        for arg in ("op_deadbeef", "op_zz", "rq_00000001", "../x", ""):
            self.assertEqual(call("digest", ["option", arg], self.room)[0], 2, arg)
        self.assertEqual(call("digest", ["option"], self.room)[0], 2)

    def test_options_and_costs_digests_are_stable_and_follow_the_records(self):
        a = call("digest", ["options"], self.room)[1].strip()
        b = call("digest", ["costs"], self.room)[1].strip()
        self.assertEqual((a, b), (call("digest", ["options"], self.room)[1].strip(), call("digest", ["costs"], self.room)[1].strip()))
        recs, _ = records.load_all(self.room, "room")
        self.assertEqual(a, M.options_digest(recs["option"]))
        self.assertEqual(b, M.cost_digest(recs["cost-line"]))
        x = self.pack.rec("cost-line", 101)
        x["likely"] = 999
        self.pack.write("cost-line", 101, x)
        self.assertNotEqual(b, call("digest", ["costs"], self.room)[1].strip())

    def test_the_inputs_digest_leaves_out_snapshots(self):
        rc, out, _ = call("digest", ["inputs"], self.room)
        self.assertEqual(json.loads(out), [recfix.rid("intake", 1)])       # the client note, not the page snapshot


class RatesTests(Case):
    def test_the_band_is_printed_with_how_to_cite_it(self):
        rc, out, _ = call("rates", [], self.room)
        self.assertEqual(rc, 0)
        self.assertIn("40 to 60 per-hour", out)
        self.assertIn("rates:rate_band", out)

    def test_a_currency_is_shown_when_the_file_has_one(self):
        optfix.write_rates(self.w.sealed, extra={"currency": "EUR"})
        self.assertIn("in EUR", call("rates", [], self.room)[1])

    def test_a_missing_file_is_a_named_refusal_with_a_next_line(self):
        (self.w.sealed / "rates.yaml").unlink()
        rc, _, err = call("rates", [], self.room)
        self.assertEqual(rc, 2)
        self.assertIn("Next:", err)

    def test_arguments_are_refused(self):
        self.assertEqual(call("rates", ["x"], self.room)[0], 2)


class ReferenceTests(Case):
    def setUp(self):
        super().setUp()
        self.crm = recfix.container(self.w.sealed.parent / "business", "crm", scope="pc_business")
        from bwlib import pricing
        self._bd = pricing.business_dir
        pricing.business_dir = lambda *a, **k: self.crm
        self.addCleanup(setattr, pricing, "business_dir", self._bd)

    def test_the_reference_class_is_printed_as_medians_once_there_are_five_entries(self):
        for n, hrs in enumerate(((4, 8, 12), (6, 10, 20), (8, 14, 26), (5, 9, 15), (7, 12, 22)), 1):
            recfix.put(self.crm, "pricing", n, hours=dict(zip(("low", "likely", "bad_day"), hrs)), actual_hours=11 + n)
        rc, out, _ = call("reference", ["integration"], self.room)
        self.assertEqual(rc, 0)
        self.assertIn("5 entries; hours low 6, likely 10, bad-day 20", out)
        self.assertIn("actual median 14 over 5", out)

    def test_a_thin_history_prints_a_size_band_and_no_figure_of_any_engagement(self):
        for n, hrs in enumerate(((4, 8, 12), (6, 10, 20), (8, 14, 26)), 1):
            recfix.put(self.crm, "pricing", n, hours=dict(zip(("low", "likely", "bad_day"), hrs)), actual_hours=11 + n)
        rc, out, _ = call("reference", ["integration"], self.room)
        self.assertEqual(rc, 0)
        self.assertIn("3 entries (thin", out)
        self.assertIn("8 to 24 hours", out)
        for figure in ("likely 10", "low 6", "bad-day 20", "actual median", " 14", " 26"):
            self.assertNotIn(figure, out)

    def test_no_history_for_a_class_says_to_label_the_estimate_none(self):
        self.assertIn("reference_class none", call("reference", ["training"], self.room)[1])

    def test_an_unknown_class_or_a_missing_crm_is_refused(self):
        self.assertEqual(call("reference", ["Example Co"], self.room)[0], 2)
        self.assertEqual(call("reference", [], self.room)[0], 2)
        import shutil
        shutil.rmtree(self.crm)
        rc, _, err = call("reference", ["integration"], self.room)
        self.assertEqual(rc, 2)
        self.assertIn("none", err)


class SnapshotVerbTests(Case):
    def setUp(self):
        super().setUp()
        recfix.put(self.room, "fetch-allowlist", 1, domains=["vendor.invalid"])
        self.calls = []
        names = [self.w.names[k] for k in ("alias", "short", "domain", "canary")]

        def fake_run(argv):
            self.calls.append(argv)
            with open(argv[argv.index("--output") + 1], "w") as fh:
                fh.write("<html><body>" + "<p>Plans start at 20 a month per team.</p>" * 10 + "</body></html>")
            return 0, "200 "
        self._real = engctl._snapshot_deps
        engctl._snapshot_deps = lambda: {"person": lambda room: "jacob", "names": lambda room: names,
                                         "resolver": lambda h, p: [PUBLIC], "run": fake_run}
        self.addCleanup(setattr, engctl, "_snapshot_deps", self._real)

    def test_a_good_url_is_fetched_filed_and_its_id_is_printed(self):
        rc, out, err = call("snapshot", ["https://vendor.invalid/pricing"], self.room)
        self.assertEqual((rc, err), (0, ""))
        self.assertRegex(out, r"^in_[0-9a-f]{8} filed \(\d+ bytes, \d+ characters of visible text\)\n$")
        self.assertEqual(len(self.calls), 1)

    def test_a_refused_url_exits_2_with_a_next_line_and_never_runs_curl(self):
        for url in ("https://other.invalid/x", "http://vendor.invalid/x", "https://vendor.invalid/x?a=1"):
            rc, out, err = call("snapshot", [url], self.room)
            self.assertEqual(rc, 2, url)
            self.assertIn("Next:", err)
            self.assertEqual(out, "")
        self.assertEqual(self.calls, [])

    def test_exactly_one_argument(self):
        self.assertEqual(call("snapshot", [], self.room)[0], 2)
        self.assertEqual(call("snapshot", ["https://vendor.invalid/a", "https://vendor.invalid/b"], self.room)[0], 2)

    def test_only_a_room_takes_it(self):
        crm = recfix.container(self.tmp / "crm", "crm", scope="pc_business")
        self.assertEqual(call("snapshot", ["https://vendor.invalid/x"], crm)[0], 2)

    def test_a_registry_that_cannot_be_read_fails_closed(self):
        def boom(room):
            raise intake.IntakeError("the sealed room registry could not be read. Next: eng doctor")
        engctl._snapshot_deps = lambda: {"person": lambda room: "jacob", "names": boom, "resolver": None, "run": None}
        rc, _, err = call("snapshot", ["https://vendor.invalid/x"], self.room)
        self.assertEqual(rc, 2)

    def test_the_verb_is_registered_and_listed_in_the_room_policy(self):
        for v in ("snapshot", "rates", "reference"):
            self.assertIn(v, engctl.VERBS)
        from bwlib import policy
        prof = policy.load_profile(support.ROOT, "room")
        for v in ("engctl snapshot", "engctl rates", "engctl reference"):
            self.assertIn(v, prof["commands"])


if __name__ == "__main__":
    unittest.main()
