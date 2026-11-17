"""Spec 03 PR2: the lessons schema and validator (DESIGN 3.2), the scanner (closed vocabularies; digits only in typed
numeric fields; proper nouns only from a public list), per-agent `tested_on` with model-id expiry, and the candidate
and promote stubs. Synthetic names only; no test reads a real registry."""
import datetime as dt
import json
import unittest

from tests import brainfix, support
from bwlib import lessons

TODAY = dt.date(2026, 11, 17)
NO_NAMES = lambda: []  # noqa: E731
VOCAB = None


def good(**kw):
    rec = {
        "id": "ls_0a1b2c3d",
        "line": "Run the unit suite before every commit.",
        "cost_note": "Costs a short wait; prevents a broken commit from reaching a reviewer.",
        "piece": "any", "phase": "close", "scope": "workspace", "when": "before-close",
        "tags": ["tests", "process"], "evidence_id": "lc_4d5e6f70",
        "failing_case": "A commit went out with a failing test because the suite was skipped.",
        "applies_to": ["any"],
        "tested_on": [{"agent": "claude", "model": "model-a-1", "date": "2026-11-01", "verdict": "followed"}],
        "expires": "2027-05-01", "derived_into": [],
    }
    rec.update(kw)
    return rec


def problems(rec, names=NO_NAMES, **kw):
    kw.setdefault("piece_ids", {"pc_clients", "pc_business", "pc_outreach"})
    return lessons.validate(rec, VOCAB, identifiers=names, today=TODAY, **kw)


def setUpModule():
    global VOCAB
    VOCAB = lessons.load_vocab(support.ROOT)


class SchemaTests(unittest.TestCase):
    def test_good_lesson_is_clean(self):
        self.assertEqual(problems(good()), [])

    def test_every_field_is_required_by_name(self):
        for k in good():
            with self.subTest(field=k):
                rec = good()
                del rec[k]
                got = problems(rec)
                self.assertTrue(any(k in p for p in got), (k, got))

    def test_missing_cost_note_tags_and_failing_case_are_rejected(self):
        for k, empty in (("cost_note", ""), ("tags", []), ("failing_case", "  ")):
            with self.subTest(field=k):
                self.assertTrue(any(k in p for p in problems(good(**{k: empty}))), k)

    def test_unknown_field_rejected(self):
        self.assertTrue(problems(good(extra="x")))

    def test_closed_vocabularies(self):
        for k, bad in (("phase", "improvise"), ("scope", "everywhere"), ("when", "whenever"), ("tags", ["not-a-tag"]),
                       ("applies_to", ["gemini"]), ("applies_to", ["any", "claude"]), ("applies_to", [])):
            with self.subTest(field=k, value=bad):
                self.assertTrue(problems(good(**{k: bad})), (k, bad))

    def test_piece_is_any_or_a_registered_piece(self):
        self.assertEqual(problems(good(piece="pc_business")), [])
        self.assertTrue(problems(good(piece="pc_nowhere")))
        self.assertTrue(problems(good(piece="Acme Corp")))

    def test_ids_are_opaque(self):
        self.assertTrue(problems(good(id="ls_ZZ")))
        self.assertTrue(problems(good(evidence_id="the-acme-incident")))
        self.assertTrue(problems(good(evidence_id="lc_4d5e6f7")))

    def test_expires_is_a_date_in_the_future_when_written(self):
        self.assertTrue(problems(good(expires="soon")))
        self.assertTrue(problems(good(expires="2026-11-01")))          # already past on the day of writing
        self.assertTrue(problems(good(expires="2030-01-01")))          # beyond one year: a lesson is pruned, not forever

    def test_tested_on_entries(self):
        self.assertEqual(problems(good(tested_on=[])), [])
        bad = [{"agent": "gemini", "model": "m-1", "date": "2026-11-01", "verdict": "followed"},
               {"agent": "claude", "model": "", "date": "2026-11-01", "verdict": "followed"},
               {"agent": "claude", "model": "m-1", "date": "not-a-date", "verdict": "followed"},
               {"agent": "claude", "model": "m-1", "date": "2026-11-01", "verdict": "probably"},
               {"agent": "claude", "model": "m-1", "date": "2026-11-01"}]
        for entry in bad:
            with self.subTest(entry=entry):
                self.assertTrue(problems(good(tested_on=[entry])))
        dup = [{"agent": "claude", "model": "m-1", "date": "2026-11-01", "verdict": "followed"}] * 2
        self.assertTrue(problems(good(tested_on=dup)))

    def test_digits_are_allowed_in_typed_fields_only(self):
        self.assertEqual(problems(good(tested_on=[{"agent": "codex", "model": "model-b-2-5", "date": "2026-11-02",
                                                   "verdict": "already-handled"}])), [])
        for k in ("line", "cost_note", "failing_case"):
            with self.subTest(field=k):
                self.assertTrue(problems(good(**{k: "Run it 3 times."})), k)

    def test_derived_into_is_a_closed_form(self):
        self.assertEqual(problems(good(derived_into=["check:budgets", "hook:fence", "impact:price"])), [])
        self.assertTrue(problems(good(derived_into=["script:anything"])))
        self.assertTrue(problems(good(derived_into=["check:Has Space"])))

    def test_messages_never_echo_values(self):
        rec = good(line="Ask Zebra Holdings about 42 invoices.", piece="Leaky Piece")
        for p in problems(rec):
            self.assertNotIn("Zebra", p)
            self.assertNotIn("Leaky", p)
            self.assertNotIn("42", p)


class LineScannerTests(unittest.TestCase):
    def lp(self, line, **kw):
        return problems(good(line=line), **kw)

    def test_must_be_one_imperative_sentence(self):
        self.assertEqual(self.lp("Check the receipt before you trust a number."), [])
        for bad in ("", "No full stop at the end", "Two sentences. Here is the second.", "Multi\nline.", "x" * 200 + ".",
                    "  "):
            with self.subTest(line=bad[:20]):
                self.assertTrue(self.lp(bad), bad[:20])

    def test_proper_nouns_only_from_the_public_list(self):
        self.assertEqual(self.lp("Ask Claude to explain the failing test."), [])
        self.assertEqual(self.lp("Push only through the guarded script, never by hand on GitHub."), [])
        for bad in ("Ask Marguerite to review the plan.", "Send it to Acme.", "Phone the Bertram office."):
            with self.subTest(line=bad):
                self.assertTrue(self.lp(bad), bad)

    def test_acronyms_must_be_listed_too(self):
        self.assertEqual(self.lp("Keep the JSON valid."), [])
        self.assertTrue(self.lp("Ask the XYZZY team."))

    def test_the_first_word_may_be_capitalised_but_not_a_name_in_the_middle(self):
        self.assertEqual(self.lp("Never skip the scan."), [])
        self.assertTrue(self.lp("Never skip the Scan of Wendell."))

    def test_urls_emails_paths_and_handles_are_refused(self):
        for bad in ("See https://example.invalid/x for details.", "Mail them at someone@example.invalid.",
                    "Read /etc/hosts first.", "Follow @someone on the tracker.", "Look in the folder a/b/c."):
            with self.subTest(line=bad):
                self.assertTrue(self.lp(bad), bad)

    def test_code_spans_may_only_name_our_verbs(self):
        self.assertEqual(self.lp("Run `eng status` before you start."), [])
        self.assertEqual(self.lp("Close with `eng close --trap` when a step surprised you."), [])
        for bad in ("Run `rm -rf folder` now.", "Use `curl` to fetch it.", "Run `eng` and `x`."):
            with self.subTest(line=bad):
                self.assertTrue(self.lp(bad), bad)

    def test_planted_identifier_is_rejected_whole_word_and_substring(self):
        names = lambda: ["Zebra Holdings", "zx-canary-91", "ab"]  # noqa: E731
        self.assertTrue(self.lp("Tell the zebra holdings buyer first.", names=names))
        self.assertTrue(self.lp("Keep the zx-canary-91 marker out of drafts.", names=names))
        self.assertTrue(self.lp("Send it to the ab office.", names=names))         # short alias: whole word only
        self.assertEqual(self.lp("Check the table before you send.", names=names), [])   # 'ab' inside 'table' is not a hit

    def test_identifier_in_any_free_text_field_is_rejected(self):
        names = lambda: ["zebra"]  # noqa: E731
        for k in ("line", "cost_note", "failing_case"):
            with self.subTest(field=k):
                self.assertTrue(problems(good(**{k: "The zebra case again."}), names=names))

    def test_identifier_scan_fails_closed(self):
        def boom():
            raise OSError("registry unreadable")
        got = problems(good(), names=boom)
        self.assertTrue(any("identifier" in p for p in got))
        self.assertTrue(any("identifier" in p for p in problems(good(), names=None)))
        self.assertTrue(any("identifier" in p for p in problems(good(), names=lambda: ["fine", 7])))

    def test_secret_looking_text_is_rejected_without_echo(self):
        token = "gh" + "p_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bC1dE3fG5"
        got = problems(good(cost_note="Rotate " + token + " quickly."))
        self.assertTrue(got)
        for p in got:
            self.assertNotIn(token, p)


class TestedOnTests(unittest.TestCase):
    def entry(self, agent, model, verdict="followed"):
        return {"agent": agent, "model": model, "date": "2026-11-01", "verdict": verdict}

    def test_a_verdict_is_valid_only_for_the_pinned_model(self):
        rec = good(tested_on=[self.entry("claude", "model-a-1")])
        self.assertEqual(lessons.agent_status(rec, {"claude": "model-a-1"})["claude"], "valid")
        self.assertEqual(lessons.agent_status(rec, {"claude": "model-a-2"})["claude"], "expired")

    def test_expires_on_a_model_id_change_per_agent(self):
        rec = good(tested_on=[self.entry("claude", "model-a-1"), self.entry("codex", "model-b-1", "not-followed")])
        st = lessons.agent_status(rec, {"claude": "model-a-1", "codex": "model-b-2"})
        self.assertEqual(st, {"claude": "valid", "codex": "expired"})

    def test_untested_and_unpinned(self):
        rec = good(tested_on=[self.entry("claude", "model-a-1")])
        st = lessons.agent_status(rec, {"claude": "model-a-1"})
        self.assertEqual(st["codex"], "untested")
        self.assertEqual(lessons.agent_status(rec, {})["claude"], "expired")     # no pin recorded: cannot be confirmed

    def test_applies_to_narrows_the_agents_reported(self):
        rec = good(applies_to=["claude"], tested_on=[self.entry("claude", "model-a-1")])
        self.assertEqual(sorted(lessons.agent_status(rec, {"claude": "model-a-1"})), ["claude"])

    def test_a_newer_verdict_for_the_same_agent_replaces_an_older_one(self):
        rec = good(tested_on=[self.entry("claude", "model-a-1"), dict(self.entry("claude", "model-a-2"), date="2026-11-10")])
        self.assertEqual(lessons.agent_status(rec, {"claude": "model-a-2"})["claude"], "valid")

    def test_pins_from_the_per_machine_config(self):
        self.assertEqual(lessons.pins_from_config({"model_pin": "model-a-1"}), {"claude": "model-a-1"})
        self.assertEqual(lessons.pins_from_config({"model_pin": "model-a-1", "model_pins": {"codex": "model-b-1"}}),
                         {"claude": "model-a-1", "codex": "model-b-1"})
        self.assertEqual(lessons.pins_from_config({}), {})
        self.assertEqual(lessons.pins_from_config({"model_pins": "junk"}), {})


class CheckTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        self.dir = self.root / "brain" / "lessons"

    def put(self, rec):
        return brainfix.put_json(self.dir / (rec["id"] + ".yaml"), rec)

    def check(self, pins=None, **kw):
        return lessons.check(self.root, identifiers=kw.pop("identifiers", NO_NAMES), today=kw.pop("today", TODAY),
                             pins=pins if pins is not None else {"claude": "model-a-1"})

    def codes(self, **kw):
        return sorted((i.code, i.level) for i in self.check(**kw))

    def test_clean(self):
        self.put(good())
        self.assertEqual(self.check(), [])

    def test_empty_folder_is_clean(self):
        self.assertEqual(self.check(), [])

    def test_a_lesson_missing_a_field_is_a_finding_naming_the_file_and_field(self):
        rec = good()
        del rec["cost_note"]
        self.put(rec)
        got = self.check()
        self.assertEqual([i.code for i in got], ["lesson"])
        self.assertIn("ls_0a1b2c3d.yaml", got[0].where)
        self.assertIn("cost_note", got[0].message)

    def test_expired_lesson(self):
        self.put(good(expires="2026-11-10"))
        got = self.check()
        self.assertEqual([(i.code, i.level) for i in got if i.code == "expired-lesson"], [("expired-lesson", "fail")])
        self.assertIn("eng", got[0].next)

    def test_a_lesson_expiring_today_is_not_yet_expired(self):
        self.put(good(expires="2026-11-17"))
        self.assertEqual([i.code for i in self.check() if i.code == "expired-lesson"], [])

    def test_stale_verdict_after_a_model_change_is_a_warning(self):
        self.put(good())
        got = self.check(pins={"claude": "model-a-2"})
        self.assertEqual([(i.code, i.level) for i in got], [("stale-verdict", "warn")])

    def test_file_name_must_match_the_id(self):
        brainfix.put_json(self.dir / "ls_ffffffff.yaml", good())
        self.assertTrue(any("file name" in i.message for i in self.check()))

    def test_unreadable_file_is_a_finding_not_a_crash(self):
        brainfix.write(self.dir / "ls_deadbeef.yaml", "{nope")
        self.assertEqual([i.code for i in self.check()], ["lesson"])

    def test_duplicate_key_in_a_lesson_is_refused(self):
        brainfix.write(self.dir / "ls_0a1b2c3d.yaml", '{"id": "ls_0a1b2c3d", "id": "ls_0a1b2c3d"}')
        self.assertEqual([i.code for i in self.check()], ["lesson"])

    def test_planted_identifier_found_in_a_stored_lesson(self):
        self.put(good(line="Warn the zebra buyer first."))
        got = self.check(identifiers=lambda: ["zebra"])
        self.assertEqual([i.code for i in got], ["lesson"])
        self.assertNotIn("zebra", got[0].message.lower())

    def test_contradicting_lessons_are_found(self):
        self.put(good())
        self.put(good(id="ls_11111111", line="Do not run the unit suite before every commit."))
        got = self.check()
        self.assertEqual([i.code for i in got], ["contradiction"])
        self.assertIn("ls_0a1b2c3d", got[0].message)
        self.assertIn("ls_11111111", got[0].message)

    def test_never_and_always_forms_contradict_too(self):
        self.put(good(line="Always run the unit suite before every commit."))
        self.put(good(id="ls_11111111", line="Never run the unit suite before every commit."))
        self.assertEqual([i.code for i in self.check()], ["contradiction"])

    def test_no_contradiction_when_scopes_do_not_overlap(self):
        self.put(good(piece="pc_clients"))
        self.put(good(id="ls_11111111", line="Do not run the unit suite before every commit.", piece="pc_business"))
        self.assertEqual(self.check(), [])
        self.put(good(id="ls_22222222", line="Do not run the unit suite before every commit.", phase="frame",
                      piece="pc_clients"))
        self.assertEqual(self.check(), [])

    def test_no_contradiction_when_agents_do_not_overlap(self):
        self.put(good(applies_to=["claude"], tested_on=[]))
        self.put(good(id="ls_11111111", line="Do not run the unit suite before every commit.", applies_to=["codex"],
                      tested_on=[]))
        self.assertEqual(self.check(), [])

    def test_an_expired_lesson_does_not_contradict(self):
        self.put(good())
        self.put(good(id="ls_11111111", line="Do not run the unit suite before every commit.", expires="2026-01-01"))
        self.assertEqual([i.code for i in self.check()], ["expired-lesson"])


class VocabTests(unittest.TestCase):
    def test_the_shipped_vocabulary_loads_and_is_closed(self):
        v = lessons.load_vocab(support.ROOT)
        for k in ("phases", "scopes", "when", "tags", "public_nouns", "our_verbs"):
            self.assertTrue(v[k], k)
        self.assertNotIn("any", v["tags"])

    def test_real_lessons_folder_is_clean(self):
        self.assertEqual([i for i in lessons.check(support.ROOT, identifiers=NO_NAMES, today=TODAY, pins={}) if i.level == "fail"], [])


class CandidateTests(support.TempCase):
    def test_candidate_is_typed_and_written_exclusively(self):
        d = self.tmp / "piece" / "lesson-candidates"
        path = lessons.candidate_new(d, piece="pc_outreach", source="gate-failure", source_id="fd_12ab34cd",
                                     note="The unsubscribe line was missing twice.", id_hex=lambda: "0a1b2c3d")
        self.assertEqual(path.name, "lc_0a1b2c3d.json")
        rec = json.loads(path.read_text())
        self.assertEqual(sorted(rec), ["created", "id", "note", "piece", "source", "source_id"])
        with self.assertRaises(lessons.LessonError):                     # exclusive create: never overwrites
            lessons.candidate_new(d, piece="pc_outreach", source="gate-failure", source_id="fd_12ab34cd",
                                  note="again", id_hex=lambda: "0a1b2c3d")

    def test_candidate_refuses_bad_fields(self):
        d = self.tmp / "lesson-candidates"
        for kw in (dict(source="gossip"), dict(source_id="the acme finding"), dict(piece="Acme"), dict(note="x\ny"),
                   dict(note="")):
            with self.subTest(kw=kw):
                args = dict(piece="pc_outreach", source="finding", source_id="fd_12ab34cd", note="ok")
                args.update(kw)
                with self.assertRaises(lessons.LessonError):
                    lessons.candidate_new(d, **args)


class PromoteTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = brainfix.workspace(self.tmp)
        self.cand = {"id": "lc_4d5e6f70", "created": "2026-11-16", "piece": "pc_outreach", "source": "gate-failure",
                     "source_id": "fd_12ab34cd", "note": "The unsubscribe line was missing twice, with a client name nearby."}

    def fields(self, **kw):
        f = {k: v for k, v in good().items() if k not in ("id", "evidence_id", "tested_on", "derived_into")}
        f.update(kw)
        return f

    def promote(self, fields=None, **kw):
        return lessons.promote(self.root, self.cand, fields or self.fields(), person="jacob", identifiers=kw.pop("names", NO_NAMES),
                               today=TODAY, id_hex=lambda: "0a1b2c3d", **kw)

    def test_copies_only_fixed_fields_and_never_the_candidate_note(self):
        res = self.promote()
        rec = json.loads(res.path.read_text())
        self.assertEqual(res.path, self.root / "brain" / "lessons" / "ls_0a1b2c3d.yaml")
        self.assertEqual(rec["evidence_id"], "lc_4d5e6f70")
        self.assertEqual(rec["tested_on"], [])
        self.assertEqual(rec["derived_into"], [])
        self.assertNotIn("client name nearby", res.path.read_text())
        self.assertEqual(problems(rec), [])

    def test_next_line_names_the_review_branch_and_the_approver_command(self):
        res = self.promote()
        self.assertEqual(res.branch, "review/jacob/lesson-ls_0a1b2c3d")
        self.assertIn("eng approve review/jacob/lesson-ls_0a1b2c3d", res.next)

    def test_a_planted_identifier_is_refused_and_nothing_is_written(self):
        names = lambda: ["zebra"]  # noqa: E731
        with self.assertRaises(lessons.LessonError) as cm:
            self.promote(self.fields(line="Warn the zebra buyer first."), names=names)
        self.assertNotIn("zebra", str(cm.exception).lower())
        self.assertFalse((self.root / "brain" / "lessons" / "ls_0a1b2c3d.yaml").exists())

    def test_a_field_missing_cost_note_tags_or_failing_case_is_refused(self):
        for k in ("cost_note", "tags", "failing_case"):
            with self.subTest(field=k):
                f = self.fields()
                del f[k]
                with self.assertRaises(lessons.LessonError):
                    self.promote(f)

    def test_extra_fields_are_not_copied_they_are_refused(self):
        with self.assertRaises(lessons.LessonError):
            self.promote(self.fields(note="smuggled text"))

    def test_the_lesson_cannot_set_its_own_evidence_tests_or_hardening(self):
        for k, v in (("evidence_id", "lc_ffffffff"), ("tested_on", []), ("derived_into", [])):
            with self.subTest(field=k), self.assertRaises(lessons.LessonError):
                self.promote(self.fields(**{k: v}))

    def test_a_candidate_for_another_piece_cannot_promote_a_lesson_for_a_third(self):
        with self.assertRaises(lessons.LessonError):
            self.promote(self.fields(piece="pc_clients"))

    def test_refuses_to_overwrite_an_existing_lesson(self):
        self.promote()
        with self.assertRaises(lessons.LessonError):
            self.promote()

    def test_malformed_candidate_is_refused(self):
        self.cand["source"] = "gossip"
        with self.assertRaises(lessons.LessonError):
            self.promote()

    def test_person_must_be_a_registered_shape(self):
        with self.assertRaises(lessons.LessonError):
            lessons.promote(self.root, self.cand, self.fields(), person="Not A Person", identifiers=NO_NAMES, today=TODAY,
                            id_hex=lambda: "0a1b2c3d")


if __name__ == "__main__":
    unittest.main()
