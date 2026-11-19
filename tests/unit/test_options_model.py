"""Spec 07b, T34: the rate band, hours as low, likely and bad-day, the derived money, the payee table and the anonymous pricing
history as a reference class. Pure functions; synthetic numbers."""
import json
import unittest

from tests import support, recfix
from bwlib import optionsmodel as M, pricing, rates


def cost(n, option, line, payee, unit, low, likely, bad, **kw):
    x = {"id": "cx_%08x" % n, "created": "2026-11-01", "option": option, "line": line, "payee": payee, "unit": unit,
         "low": low, "likely": likely, "bad_day": bad}
    x.update(kw)
    return x


class RatesTests(support.TempCase):
    def write(self, doc):
        d = self.tmp / "sealed"
        d.mkdir(exist_ok=True)
        (d / "rates.yaml").write_text(json.dumps(doc) if not isinstance(doc, str) else doc)
        return d

    def test_the_band_of_about_forty_to_sixty_loads(self):
        band = rates.load(self.write({"rate_band": {"low": 40, "high": 60, "unit": "per-hour"}, "currency": "EUR"}))
        self.assertEqual((band["low"], band["high"], band["currency"]), (40, 60, "EUR"))

    def test_the_edges_are_inside_the_band_and_a_hair_over_is_not(self):
        band = {"low": 40, "high": 60}
        self.assertTrue(rates.within(band, 40) and rates.within(band, 60) and rates.within(band, 52.5))
        self.assertFalse(rates.within(band, 39.99) or rates.within(band, 60.01) or rates.within(band, True))
        self.assertFalse(rates.within(band, "50"))

    def test_a_malformed_file_is_a_named_error_never_a_default(self):
        for doc in ({"rate_band": {"low": 60, "high": 40, "unit": "per-hour"}},
                    {"rate_band": {"low": 40, "high": 60, "unit": "per-day"}},
                    {"rate_band": {"low": 0, "high": 60, "unit": "per-hour"}},
                    {"rate_band": {"low": True, "high": 60, "unit": "per-hour"}},
                    {"rate_band": {"low": 40, "high": 60, "unit": "per-hour", "secret": 1}},
                    {"rate_band": {"low": 40, "high": 60, "unit": "per-hour"}, "extra": 1},
                    {"rate_band": {"low": 40, "high": 60, "unit": "per-hour"}, "currency": "dollars"},
                    {"nothing": 1}, "!!python/object/apply:os.system ['true']",
                    '{"rate_band": {"low": 40, "low": 41, "high": 60, "unit": "per-hour"}}'):
            with self.assertRaises(rates.RatesError, msg=str(doc)):
                rates.load(self.write(doc))

    def test_a_missing_or_linked_file_is_refused(self):
        d = self.tmp / "none"
        d.mkdir()
        with self.assertRaises(rates.RatesError):
            rates.load(d)
        real = self.tmp / "real.json"
        real.write_text(json.dumps({"rate_band": {"low": 40, "high": 60, "unit": "per-hour"}}))
        (d / "rates.yaml").symlink_to(real)
        with self.assertRaises(rates.RatesError):
            rates.load(d)


class MoneyTests(unittest.TestCase):
    def test_hours_are_priced_at_the_lines_own_rate_for_build_hours_only(self):
        x = cost(1, "op_00000001", "build-hours", "us", "hours", 8, 14, 26, rate=50)
        self.assertEqual(M.money(x), ("once", (400, 700, 1300)))
        self.assertEqual(M.hours(x), (8, 14, 26))
        c = cost(2, "op_00000001", "client-time", "client", "hours", 2, 4, 8, rate=50)
        self.assertIsNone(M.money(c))
        self.assertEqual(M.hours(c), (2, 4, 8))

    def test_currency_lines_keep_their_cadence_and_a_blank_has_no_money(self):
        self.assertEqual(M.money(cost(3, "op_00000001", "licences", "vendor", "currency-per-month", 20, 20, 30)),
                         ("month", (20, 20, 30)))
        self.assertEqual(M.money(cost(4, "op_00000001", "exit", "client", "currency-once", 0, 100, 400)), ("once", (0, 100, 400)))
        blank = cost(5, "op_00000001", "exit", "client", "currency-once", 0, 100, 400)
        del blank["bad_day"]
        self.assertIsNone(M.money(blank))

    def test_totals_per_payee_never_add_monthly_to_one_off(self):
        costs = {x["id"]: x for x in (
            cost(1, "op_00000001", "build-hours", "us", "hours", 10, 20, 30, rate=50),
            cost(2, "op_00000001", "licences", "vendor", "currency-per-month", 20, 20, 30),
            cost(3, "op_00000001", "upkeep", "us", "currency-per-month", 5, 10, 15),
            cost(4, "op_00000001", "client-time", "client", "hours", 2, 4, 8),
            cost(5, "op_00000002", "exit", "client", "currency-once", 1, 1, 1))}
        t = M.totals(costs, "op_00000001")
        self.assertEqual(t["us"], {"once": (500, 1000, 1500), "month": (5, 10, 15), "hours": (10, 20, 30)})
        self.assertEqual(t["vendor"]["month"], (20, 20, 30))
        self.assertEqual(t["client"]["hours"], (2, 4, 8))
        self.assertNotIn("op_00000002", str(t))
        whole = M.option_totals(costs, "op_00000001")
        self.assertEqual((whole["once"], whole["month"]), ((500, 1000, 1500), (25, 30, 45)))

    def test_break_even_against_the_status_quo(self):
        costs = {x["id"]: x for x in (
            cost(1, "op_00000001", "licences", "vendor", "currency-per-month", 100, 100, 100),     # status quo: 100 a month
            cost(2, "op_00000002", "build-hours", "us", "hours", 20, 20, 20, rate=50),            # option: 1000 up front
            cost(3, "op_00000002", "licences", "vendor", "currency-per-month", 50, 50, 50))}      # and 50 a month
        self.assertEqual(M.break_even(costs, "op_00000002", "op_00000001"), 20)                 # 1000 / 50 months
        costs["cx_00000003"]["likely"] = 100
        self.assertEqual(M.break_even(costs, "op_00000002", "op_00000001"), "never")
        costs["cx_00000002"]["likely"] = 0
        self.assertEqual(M.break_even(costs, "op_00000002", "op_00000001"), "now")

    def test_numbers_print_the_way_a_person_reads_them(self):
        self.assertEqual([M.number(v) for v in (0, 20, 20.0, 1234567, 12.5, 12.345, 0.1)],
                         ["0", "20", "20", "1,234,567", "12.5", "12.35", "0.1"])


class QuoteAndPageTests(unittest.TestCase):
    def test_a_quote_matches_whole_words_only(self):
        from bwlib import roomgates
        c = roomgates.contains_quote
        self.assertTrue(c("Plans start at 20 a month per team", "Plans start at 20 a month"))
        self.assertFalse(c("Plans start at 200 a month", "Plans start at 20"))
        self.assertFalse(c("It costs 120 a month", "20 a month"))
        self.assertFalse(c("Our teamwork is good", "team"))
        self.assertTrue(c("It costs $20/month all in", "$20/month"))                     # a quote that starts with a symbol
        self.assertTrue(c("Say  “Plans   start”  now", "plans start"))                    # case, quotes and spaces still fold
        self.assertFalse(c("anything", ""))

    def test_hidden_text_is_not_visible_text(self):
        from bwlib import pagetext
        html = ("<p>Shown</p><div style='display:none'>H1</div><p hidden>H2</p><span style=\"visibility: hidden\">H3</span>"
                "<div style='font-size:0'>H4</div><input type=hidden value=x>"
                "<div hidden><div>H5 <b>H6</b></div></div><p>Also shown</p><script>H7</script><style>H8</style>")
        text = pagetext.visible_text(html)
        for gone in ("H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8"):
            self.assertNotIn(gone, text)
        self.assertIn("Shown", text)
        self.assertIn("Also shown", text)

    def test_broken_markup_never_hides_the_rest_of_the_page_for_ever(self):
        from bwlib import pagetext
        self.assertIn("after", pagetext.visible_text("<div hidden>gone</span></div><p>after</p>"))
        self.assertIn("kept", pagetext.visible_text("<p>kept <br> <img src=x> text</p>"))


class DigestTests(unittest.TestCase):
    OPT = {"id": "op_00000001", "created": "2026-11-01", "label": "A", "summary": "s", "kind": "status-quo",
           "settings": {"a": "b"}, "built_from": {"requirements_digest": "sha256:" + "0" * 64}, "claims": [], "linchpins": []}

    def test_the_digest_is_stable_and_changes_with_anything_a_price_depends_on(self):
        d = M.option_digest(self.OPT)
        self.assertEqual(d, M.option_digest(dict(self.OPT)))
        self.assertRegex(d, r"^sha256:[0-9a-f]{64}$")
        for field, value in (("label", "B"), ("settings", {"a": "c"}), ("kind", "hybrid"),
                             ("built_from", {"requirements_digest": "sha256:" + "1" * 64}), ("claims", ["sc_00000001"]),
                             ("exclusion", {"basis": "fact", "reason": "x"})):
            self.assertNotEqual(d, M.option_digest(dict(self.OPT, **{field: value})), field)

    def test_the_created_date_is_not_part_of_the_digest(self):
        self.assertEqual(M.option_digest(self.OPT), M.option_digest(dict(self.OPT, created="2030-01-01")))

    def test_key_order_does_not_matter(self):
        a = dict(self.OPT, settings={"a": "1", "b": "2"})
        b = dict(self.OPT, settings={"b": "2", "a": "1"})
        self.assertEqual(M.option_digest(a), M.option_digest(b))


class PricingHistoryTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.crm = recfix.container(self.tmp / "ws" / "pieces" / "business", "crm", scope="pc_business")

    def put(self, n, **kw):
        recfix.put(self.crm, "pricing", n, **kw)

    def test_the_reference_is_the_median_of_the_class_once_there_are_enough_entries(self):
        for n, (lo, li, bd, actual) in enumerate(((4, 8, 12, 9), (6, 10, 20, 11), (8, 14, 26, 17), (5, 9, 15, 10), (7, 12, 22, 13)), 1):
            self.put(n, hours={"low": lo, "likely": li, "bad_day": bd}, actual_hours=actual)
        self.put(9, task_class="website", hours={"low": 1, "likely": 2, "bad_day": 3})
        ref = pricing.reference(pricing.load(self.crm), "integration")
        self.assertEqual((ref["n"], ref["thin"], ref["low"], ref["likely"], ref["bad_day"], ref["actual"]),
                         (5, False, 6, 10, 20, 11))
        self.assertEqual(ref["actuals_n"], 5)

    def test_a_thin_history_quotes_no_figure_of_any_engagement(self):
        """Cold review, minor 14: with one to four entries a median IS one engagement's numbers, shown to another client's room."""
        for n, (lo, li, bd, actual) in enumerate(((4, 8, 12, 9), (6, 10, 20, 11), (8, 14, 26, 17)), 1):
            self.put(n, hours={"low": lo, "likely": li, "bad_day": bd}, actual_hours=actual)
        ref = pricing.reference(pricing.load(self.crm), "integration")
        self.assertEqual((ref["n"], ref["thin"]), (3, True))
        for key in ("low", "likely", "bad_day", "actual"):
            self.assertIsNone(ref[key], key)
        self.assertEqual(ref["bucket"], "8 to 24 hours")
        self.put(4, hours={"low": 1, "likely": 2, "bad_day": 3}, task_class="training")
        self.assertEqual(pricing.reference(pricing.load(self.crm), "training")["bucket"], "under 8 hours")
        self.put(5, hours={"low": 50, "likely": 60, "bad_day": 90}, task_class="support")
        self.assertEqual(pricing.reference(pricing.load(self.crm), "support")["bucket"], "24 to 80 hours")
        self.put(6, hours={"low": 90, "likely": 120, "bad_day": 200}, task_class="reporting")
        self.assertEqual(pricing.reference(pricing.load(self.crm), "reporting")["bucket"], "over 80 hours")

    def test_no_entries_for_a_class_is_none_and_an_unknown_class_is_refused(self):
        self.put(1)
        self.assertIsNone(pricing.reference(pricing.load(self.crm), "training"))
        with self.assertRaises(pricing.PricingError):
            pricing.reference(pricing.load(self.crm), "Example Co migration")

    def test_a_broken_entry_is_left_out_not_averaged_in(self):
        self.put(1)
        self.put(2, hours={"low": 90, "likely": 1, "bad_day": 2})        # unordered: an error, so it never counts
        self.assertEqual(sorted(pricing.load(self.crm)), [recfix.rid("pricing", 1)])

    def test_the_history_is_found_through_the_registry_and_the_tools_file_not_a_guessed_layout(self):
        """Cold review, minor 14: the folder comes from the pieces registry (and `sealed_repo_path` moves only the clients piece)."""
        import json
        root = self.tmp / "tool root"
        (root / "registry").mkdir(parents=True)
        (root / "registry" / "pieces.yaml").write_text(json.dumps([
            {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "x", "seal": True, "pending": False},
            {"id": "pc_business", "kind": "open", "path": "pieces/elsewhere", "repo": "bw-business", "owner": "x", "seal": False,
             "b_prime": ["**"], "pending": False}]))
        self.assertEqual(pricing.business_dir(root, {"sealed_repo_path": str(self.tmp / "sealed here")}), root / "pieces" / "elsewhere")
        with self.assertRaises(pricing.PricingError):
            pricing.business_dir(self.tmp / "no root", {})

    def test_a_folder_that_is_not_a_crm_is_refused(self):
        with self.assertRaises(pricing.PricingError):
            pricing.load(self.tmp / "nowhere")


if __name__ == "__main__":
    unittest.main()
