"""Spec 07d: `docs/SUBPROCESSORS.md` (every party that can see client material, including each agent vendor) and the client
disclosure schedule are GENERATED from `registry/subprocessors.yaml` (JSON content, ADR 0001) by `bwlib/subprocessors.py`
(`eng subprocessors [--check|--write|--schedule]`). The schedule is client-facing: plain sentences, no internal terms or ids, a
"How sure we are" line per party (IV-N15), only the parties that touch client material. Nothing here reads the network.
Synthetic parties only in the fixtures; the real registry is checked for shape, not for vendor facts."""
import copy
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from tests import support
from bwlib import render, subprocessors as sp

REPO = Path(__file__).resolve().parents[2]


def party(pid="acme-ai", **over):
    p = {"id": pid, "name": "Acme AI", "service": "an AI assistant our operators use",
         "purpose": "to help us write and check our work", "sees": "the text of the files a working session reads and the answers it writes",
         "where": "on the vendor's servers", "client_material": "yes", "terms": "unconfirmed",
         "terms_note": "the written terms for paid client work are not confirmed yet (question Q-C2)"}
    p.update(over)
    return p


def doc(*parties, reviewed="2026-11-18"):
    return {"reviewed": reviewed, "parties": list(parties) or [party()]}


class Workspace(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "ws"
        (self.root / "registry").mkdir(parents=True)
        (self.root / "docs").mkdir()

    def put(self, data):
        (self.root / "registry" / "subprocessors.yaml").write_text(json.dumps(data, indent=1), encoding="utf-8")

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = sp.main(argv, self.root)
        return rc, out.getvalue(), err.getvalue()


class ValidationTests(unittest.TestCase):
    def test_a_good_document_has_no_problems(self):
        self.assertEqual(sp.validate(doc(party(), party("gitbox", name="GitBox", client_material="yes"))), [])

    def test_every_field_is_required_and_nothing_else_is_allowed(self):
        for field in ("id", "name", "service", "purpose", "sees", "where", "client_material", "terms", "terms_note"):
            d = doc(party())
            del d["parties"][0][field]
            self.assertTrue(sp.validate(d), field)
        d = doc(party())
        d["parties"][0]["extra"] = "x"
        self.assertTrue(sp.validate(d))
        d = doc()
        d["extra"] = 1
        self.assertTrue(sp.validate(d))

    def test_ids_are_unique_and_shaped(self):
        self.assertTrue(sp.validate(doc(party("a-b"), party("a-b"))))
        for bad in ("A", "1x", "a b", "", "x" * 40):
            self.assertTrue(sp.validate(doc(party(bad))), bad)

    def test_the_closed_enums(self):
        self.assertTrue(sp.validate(doc(party(client_material="maybe"))))
        self.assertTrue(sp.validate(doc(party(terms="probably"))))
        for ok in ("yes", "conditional", "not-yet", "no"):
            extra = {"condition": "only when a meeting is recorded and the client agreed"} if ok == "conditional" else {}
            self.assertEqual(sp.validate(doc(party(client_material=ok, **extra))), [], ok)

    def test_a_conditional_party_must_say_its_condition_and_others_must_not(self):
        self.assertTrue(sp.validate(doc(party(client_material="conditional"))))
        self.assertTrue(sp.validate(doc(party(client_material="yes", condition="whenever"))))

    def test_the_reviewed_date_is_a_real_date(self):
        for bad in ("yesterday", "2026-13-01", "2026-11-31", ""):
            self.assertTrue(sp.validate(doc(reviewed=bad)), bad)

    def test_client_facing_fields_are_plain_sentences_without_internal_terms_or_ids(self):
        for field, text in (("purpose", "to check the gate"), ("sees", "records of the room"), ("service", "see rm_0a1b2c3d"),
                            ("where", "sha256:abc"), ("name", "Acme (G1)")):
            problems = sp.validate(doc(party(**{field: text})))
            self.assertTrue(problems, field)
            self.assertNotIn(text, " ".join(problems))      # messages name the field and the rule, never the value

    def test_no_party_may_carry_an_address_or_a_url_with_credentials(self):
        self.assertTrue(sp.validate(doc(party(name="Acme <ops@example.invalid>"))))
        self.assertTrue(sp.validate(doc(party(where="https://user:pw@example.invalid/x"))))

    def test_blank_and_overlong_text_is_refused(self):
        self.assertTrue(sp.validate(doc(party(purpose="   "))))
        self.assertTrue(sp.validate(doc(party(sees="x" * 2000))))

    def test_at_least_one_party(self):
        self.assertTrue(sp.validate({"reviewed": "2026-11-18", "parties": []}))


class RenderTests(unittest.TestCase):
    def data(self):
        return doc(party("one", name="One Corp"),
                   party("two", name="Two Corp", client_material="conditional", condition="only when a meeting is recorded and the client agreed"),
                   party("three", name="Three Corp", client_material="not-yet", terms="confirmed", terms_note="terms read on 2026-11-01"),
                   party("four", name="Four Corp", client_material="no"))

    def test_the_register_lists_every_party_with_its_status_and_is_deterministic(self):
        text = sp.render_register(self.data())
        for n in ("One Corp", "Two Corp", "Three Corp", "Four Corp"):
            self.assertIn(n, text)
        self.assertIn("2026-11-18", text)
        self.assertEqual(text, sp.render_register(copy.deepcopy(self.data())))
        self.assertIn("generated", text.lower())
        self.assertTrue(text.endswith("\n"))

    def test_the_schedule_names_only_the_parties_that_touch_client_material(self):
        text = sp.render_schedule(self.data())
        self.assertIn("One Corp", text)
        self.assertIn("Two Corp", text)
        self.assertIn("only when a meeting is recorded and the client agreed", text)
        self.assertNotIn("Three Corp", text)            # not used for client material yet
        self.assertNotIn("Four Corp", text)

    def test_every_party_in_the_schedule_says_how_sure_we_are(self):
        text = sp.render_schedule(self.data())
        self.assertEqual(text.count("How sure we are:"), 2)
        self.assertIn("not yet confirmed", text.lower())

    def test_a_confirmed_party_says_so_and_an_unconfirmed_one_never_claims_to_be_confirmed(self):
        d = doc(party("one", terms="confirmed", terms_note="we read the written terms on 2026-11-01"),
                party("two", terms="unconfirmed"))
        text = sp.render_schedule(d)
        self.assertIn("we read the written terms on 2026-11-01", text)
        self.assertEqual(sp.render_schedule(d).lower().count("not yet confirmed"), 1)

    def test_the_schedule_is_plain_client_text(self):
        text = sp.render_schedule(self.data())
        self.assertEqual(render.jargon_problems(text, []), [])
        self.assertNotRegex(text, r"\b[a-z]{2}_[0-9a-f]{8}\b")
        self.assertNotIn("registry", text.lower())
        self.assertNotIn("CR-", text)
        self.assertNotIn("Q-C", text)           # internal question ids stay in the register

    def test_the_schedule_with_no_party_for_client_material_says_so_plainly(self):
        text = sp.render_schedule(doc(party(client_material="no")))
        self.assertIn("no outside service", text.lower())

    def test_the_schedule_carries_the_review_date(self):
        self.assertIn("2026-11-18", sp.render_schedule(self.data()))


class RealRegistryTests(unittest.TestCase):
    def test_the_committed_registry_is_valid_and_names_the_agent_vendors_and_the_host(self):
        data = sp.load(REPO)
        names = " ".join(p["name"] for p in data["parties"]).lower()
        for vendor in ("anthropic", "openai", "github"):
            self.assertIn(vendor, names)

    def test_no_party_is_marked_confirmed_without_a_note_that_says_when_and_what_was_read(self):
        for p in sp.load(REPO)["parties"]:
            if p["terms"] == "confirmed":
                self.assertRegex(p["terms_note"], r"\d{4}-\d{2}-\d{2}")

    def test_the_committed_register_is_what_the_generator_writes(self):
        self.assertEqual(sp.check(REPO), [])
        self.assertEqual((REPO / "docs" / "SUBPROCESSORS.md").read_text(encoding="utf-8"), sp.render_register(sp.load(REPO)))

    def test_the_real_schedule_is_plain_client_text_and_names_no_secret_or_address(self):
        text = sp.render_schedule(sp.load(REPO))
        self.assertEqual(render.jargon_problems(text, []), [])
        self.assertNotIn("@", text)


class VerbTests(Workspace):
    def test_check_passes_when_the_register_matches_and_fails_when_it_was_edited_by_hand(self):
        self.put(doc())
        self.assertEqual(self.run_main(["--write"])[0], 0)
        self.assertEqual(self.run_main(["--check"])[0], 0)
        f = self.root / "docs" / "SUBPROCESSORS.md"
        f.write_text(f.read_text() + "\nhand edit\n")
        rc, out, err = self.run_main(["--check"])
        self.assertEqual(rc, 1)
        self.assertIn("Next: eng subprocessors --write", err + out)

    def test_check_fails_with_a_next_line_when_the_register_file_is_missing(self):
        self.put(doc())
        rc, out, err = self.run_main(["--check"])
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err + out)

    def test_schedule_prints_the_client_text_and_writes_nothing(self):
        self.put(doc())
        before = sorted(p.name for p in self.root.rglob("*"))
        rc, out, err = self.run_main(["--schedule"])
        self.assertEqual(rc, 0)
        self.assertIn("How sure we are:", out)
        self.assertEqual(sorted(p.name for p in self.root.rglob("*")), before)

    def test_write_writes_only_the_one_register_file(self):
        self.put(doc())
        before = sorted(p.name for p in self.root.rglob("*"))
        self.assertEqual(self.run_main(["--write"])[0], 0)
        self.assertEqual(sorted(p.name for p in self.root.rglob("*")), sorted(before + ["SUBPROCESSORS.md"]))

    def test_an_invalid_registry_is_refused_by_every_form_with_a_next_line(self):
        bad = doc()
        del bad["parties"][0]["terms"]
        self.put(bad)
        for argv in (["--check"], ["--write"], ["--schedule"]):
            rc, out, err = self.run_main(argv)
            self.assertEqual(rc, 1, argv)
            self.assertIn("Next:", err, argv)
            self.assertFalse((self.root / "docs" / "SUBPROCESSORS.md").exists(), argv)

    def test_a_registry_that_is_a_symlink_or_not_json_is_refused(self):
        (self.root / "registry" / "subprocessors.yaml").write_text("{not json")
        self.assertEqual(self.run_main(["--check"])[0], 1)
        (self.root / "registry" / "subprocessors.yaml").unlink()
        (self.root / "registry" / "real.json").write_text(json.dumps(doc()))
        (self.root / "registry" / "subprocessors.yaml").symlink_to(self.root / "registry" / "real.json")
        self.assertEqual(self.run_main(["--check"])[0], 1)

    def test_usage_errors_exit_two_and_do_nothing(self):
        self.put(doc())
        for argv in ([], ["--nope"], ["--check", "--write"], ["--schedule", "x"], ["--write", "../x"]):
            rc, out, err = self.run_main(argv)
            self.assertEqual(rc, 2, argv)
            self.assertIn("usage:", err, argv)
        self.assertFalse((self.root / "docs" / "SUBPROCESSORS.md").exists())


if __name__ == "__main__":
    unittest.main()
