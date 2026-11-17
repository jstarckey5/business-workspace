"""Spec 03: lenses (question, output field, stop condition each; DESIGN 3.5, blueprint 7 'Lens passes')."""
import unittest

from tests import brainfix, support
from bwlib import lenses

GOOD = ("# Flip it around\n"
        "Question: What would have to be true for the opposite to hold?\n"
        "Output field: lens_answers.flip-it-around\n"
        "Stop condition: The answer names one concrete case where the opposite holds, or says none was found.\n"
        "Cost note: Costs one short paragraph per pass; catches one-sided plans.\n")
REAL = ("first-principles", "delete-the-step", "flip-it-around", "why-is-the-fence-there",
        "best-case-for-the-other-side", "who-looks-after-it", "can-we-undo-it")


class LensCheckTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        (self.root / "brain" / "lenses").mkdir(parents=True)

    def put(self, slug, text):
        return brainfix.write(self.root / "brain" / "lenses" / (slug + ".md"), text)

    def codes(self):
        return [(i.code, i.where.rsplit("/", 1)[-1], i.message) for i in lenses.check(self.root)]

    def test_good_lens_is_clean_and_loaded(self):
        self.put("flip-it-around", GOOD)
        self.assertEqual(lenses.check(self.root), [])
        (l,) = lenses.load(self.root)
        self.assertEqual((l["slug"], l["output_field"]), ("flip-it-around", "lens_answers.flip-it-around"))

    def test_each_required_field_is_checked(self):
        for field in ("Question", "Output field", "Stop condition", "Cost note"):
            with self.subTest(field=field):
                text = "\n".join(l for l in GOOD.splitlines() if not l.startswith(field + ":")) + "\n"
                self.put("flip-it-around", text)
                got = self.codes()
                self.assertTrue(any(c == "lens" and "missing" in m and field in m for c, _, m in got), got)

    def test_empty_value_is_missing(self):
        self.put("flip-it-around", GOOD.replace("Stop condition: The answer names one concrete case where the "
                                                "opposite holds, or says none was found.", "Stop condition:"))
        self.assertTrue(any("Stop condition" in m for _, _, m in self.codes()))

    def test_unknown_field_refused(self):
        self.put("flip-it-around", GOOD + "Extra: free prose\n")
        self.assertTrue(any("unknown" in m for _, _, m in self.codes()))

    def test_output_field_must_name_the_lens(self):
        self.put("flip-it-around", GOOD.replace("lens_answers.flip-it-around", "lens_answers.something-else"))
        self.assertTrue(any("output field" in m.lower() for _, _, m in self.codes()))

    def test_question_must_be_a_question(self):
        self.put("flip-it-around", GOOD.replace("hold?", "hold."))
        self.assertTrue(any("question" in m.lower() for _, _, m in self.codes()))

    def test_duplicate_output_field_across_lenses(self):
        self.put("flip-it-around", GOOD)
        self.put("flip-it-too", GOOD.replace("# Flip it around", "# Flip it too"))
        got = self.codes()
        self.assertTrue(any("duplicate" in m for _, _, m in got), got)

    def test_malformed_file_is_one_issue_not_a_crash(self):
        self.put("flip-it-around", "no title\nprose\n")
        got = self.codes()
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0][0], "lens")

    def test_a_lens_over_twelve_lines_is_too_long(self):
        self.put("flip-it-around", GOOD + "\n" * 20 + "# x\n")
        self.assertTrue(self.codes())

    def test_a_lens_file_over_twelve_non_blank_lines_is_too_long(self):
        many = GOOD + "".join("Extra%s: x\n" % c for c in "abcdefghij")
        self.put("flip-it-around", many)
        self.assertTrue(any("long" in m for _, _, m in self.codes()))

    def test_no_lenses_at_all_is_an_issue(self):
        self.assertTrue(any("no lenses" in m for _, _, m in self.codes()))


class RealLensTests(unittest.TestCase):
    def test_the_seven_lenses_exist_and_are_clean(self):
        self.assertEqual(lenses.check(support.ROOT), [])
        self.assertEqual(sorted(l["slug"] for l in lenses.load(support.ROOT)), sorted(REAL))

    def test_every_lens_names_question_output_field_and_stop_condition(self):
        for l in lenses.load(support.ROOT):
            for k in ("question", "output_field", "stop_condition", "cost_note"):
                self.assertTrue(l[k].strip(), (l["slug"], k))


if __name__ == "__main__":
    unittest.main()
