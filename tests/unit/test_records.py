"""Spec 04a PR1: opaque ids, record schemas, validate (T5 data-layer parts)."""
import hashlib
import json
import os
import re
import unittest
from pathlib import Path

from tests import support
from bwlib import records


def write(root, rel, obj):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(obj if isinstance(obj, str) else json.dumps(obj, indent=1) + "\n")
    return p


def req(i="rq_0000000%d", n=1, **kw):
    d = {"id": i % n if "%d" in i else i, "created": "2026-11-01", "kind": "need", "statement": "Export invoices monthly",
         "quote": "we need the monthly invoice export", "source": "typed", "source_ref": "inputs/notes.md:3"}
    d.update(kw)
    return d


def task(i, **kw):
    d = {"id": i, "created": "2026-11-01", "outcome": "Draft playback", "done_when": "partner reviewed",
         "assignee": "jacob", "depends_on": [], "status": "open"}
    d.update(kw)
    return d


class IdTests(support.TempCase):
    def test_format_and_exclusive_create(self):
        d = self.tmp / "records" / "tasks"
        ids = {records.new_id(d, "tk") for _ in range(50)}
        self.assertEqual(len(ids), 50)
        for i in ids:
            self.assertRegex(i, r"^tk_[0-9a-f]{8}$")
            self.assertTrue((d / (i + ".json")).exists())

    def test_no_timestamp_and_no_pattern_in_ids(self):
        ids = [records.new_id(self.tmp / "t", "tk") for _ in range(20)]
        self.assertGreater(len({i[3:] for i in ids}), 15)

    def test_collision_is_retried(self):
        d = self.tmp / "t"
        d.mkdir()
        (d / "tk_aaaaaaaa.json").write_text("{}")
        seq = iter(["aaaaaaaa", "aaaaaaaa", "bbbbbbbb"])
        self.assertEqual(records.new_id(d, "tk", hexgen=lambda: next(seq)), "tk_bbbbbbbb")

    def test_gives_up_after_many_collisions(self):
        d = self.tmp / "t"
        d.mkdir()
        (d / "tk_aaaaaaaa.json").write_text("{}")
        with self.assertRaises(records.RecordError):
            records.new_id(d, "tk", hexgen=lambda: "aaaaaaaa", attempts=5)

    def test_unknown_prefix_refused(self):
        with self.assertRaises(records.RecordError):
            records.new_id(self.tmp, "../x")
        with self.assertRaises(records.RecordError):
            records.new_id(self.tmp, "ZZ")

    def test_concurrent_processes_never_share_an_id(self):
        import subprocess, sys
        d = self.tmp / "shared"
        code = ("import sys; sys.path[:0]=[%r, %r]; from bwlib import records\n"
                "for _ in range(60): records.new_id(%r, 'tk')") % (
            str(support.ROOT / "machinery" / "lib"), str(support.ROOT / "machinery" / "vendor"), str(d))
        for p in [subprocess.Popen([sys.executable, "-c", code]) for _ in range(4)]:
            self.assertEqual(p.wait(), 0)
        self.assertEqual(len(list(d.glob("tk_*.json"))), 240)


class SchemaFilesTests(unittest.TestCase):
    def test_every_record_type_has_a_schema_and_prefix(self):
        for name, spec in records.TYPES.items():
            self.assertTrue((support.ROOT / "machinery" / "schemas" / "records" / ("%s.schema.json" % name)).is_file(), name)
            self.assertRegex(spec["prefix"], r"^[a-z]{2}$")
        self.assertEqual(len({s["prefix"] for s in records.TYPES.values()}), len(records.TYPES))

    def test_needed_first_and_crm_outreach_types_exist(self):
        for t in ("requirement", "task", "handoff", "meeting-prep", "approval", "contact", "organisation",
                  "interaction", "next-action", "consent", "claim", "draft", "send-log", "finding", "triage", "frame",
                  "message"):
            self.assertIn(t, records.TYPES)

    def test_human_act_types_are_exactly_the_documented_ones(self):
        # PR2 adds `run` (DESIGN 2.6: runs/ is a terminal-created, runner-written path)
        self.assertEqual({n for n, s in records.TYPES.items() if s["human_act"]},
                         {"approval", "consent", "send-log", "run", "fetch-allowlist", "sent"})   # CR-4: meeting-prep lost its consent role; 07b: the domains a person confirms for a research fetch


class ValidateBasicsTests(support.TempCase):
    def v(self, kind="room", **kw):
        return records.validate(self.tmp, kind, **kw)

    def errors(self, kind="room", **kw):
        return [p for p in self.v(kind, **kw) if p.level == "error"]

    def test_empty_container_is_valid(self):
        self.assertEqual(self.v(), [])

    def test_valid_records(self):
        write(self.tmp, "records/requirements/rq_00000001.json", req("rq_00000001"))
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001"))
        self.assertEqual(self.errors(), [])

    def test_id_must_match_file_name_and_prefix(self):
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000002"))
        write(self.tmp, "records/tasks/tk_00000003.json", task("rq_00000003"))
        errs = self.errors()
        self.assertEqual({e.path for e in errs}, {"records/tasks/tk_00000001.json", "records/tasks/tk_00000003.json"})
        self.assertTrue(any("file name" in e.message for e in errs))

    def test_missing_required_field_and_bad_enum_and_extra_field(self):
        d = task("tk_00000001")
        del d["outcome"]
        d["status"] = "maybe"
        d["surprise"] = 1
        write(self.tmp, "records/tasks/tk_00000001.json", d)
        e = self.errors()
        self.assertGreaterEqual(len(e), 3)

    def test_error_messages_never_contain_record_values(self):
        d = req("rq_00000001", statement=5)
        d["quote"] = "SENSITIVE-CLIENT-WORDS"
        d["kind"] = "SENSITIVE-ENUM-VALUE"
        write(self.tmp, "records/requirements/rq_00000001.json", d)
        text = " ".join(p.message + p.path for p in self.v())
        self.assertNotIn("SENSITIVE", text)

    def test_duplicate_key_is_an_error(self):
        write(self.tmp, "records/tasks/tk_00000001.json",
              '{"id": "tk_00000001", "created": "2026-11-01", "outcome": "a", "done_when": "b", "assignee": "jacob",\n'
              ' "depends_on": [], "status": "open",\n "outcome": "different"}\n')
        e = self.errors()
        self.assertEqual(len(e), 1)
        self.assertIn("duplicate", e[0].message)

    def test_m8_a_deeply_nested_record_is_an_error_not_a_crash(self):
        deep = "[" * 100000 + "]" * 100000          # under the 256 KiB record cap, over the parser's recursion limit
        write(self.tmp, "records/tasks/tk_00000001.json", deep)
        e = self.errors()
        self.assertEqual(len(e), 1)
        self.assertIn("nested", e[0].message)

    def test_yaml_object_tag_is_rejected_and_never_executed(self):
        sentinel = self.tmp / "SENTINEL"
        write(self.tmp, "records/tasks/tk_00000001.json", "!!python/object/apply:os.system ['touch %s']\n" % sentinel)
        self.assertEqual(len(self.errors()), 1)
        self.assertFalse(sentinel.exists())

    def test_unexpected_files_and_extensions_are_flagged(self):
        write(self.tmp, "records/tasks/notes.txt", "hi")
        write(self.tmp, "records/tasks/tk_00000001.yaml", "id: x")
        self.assertEqual(len(self.errors()), 2)
        write(self.tmp, "records/tasks/.gitkeep", "")
        self.assertEqual(len(self.errors()), 2)

    def test_symlinked_record_is_refused(self):
        write(self.tmp, "elsewhere.json", task("tk_00000001"))
        d = self.tmp / "records" / "tasks"
        d.mkdir(parents=True)
        os.symlink(self.tmp / "elsewhere.json", d / "tk_00000001.json")
        e = self.errors()
        self.assertEqual(len(e), 1)
        self.assertIn("symlink", e[0].message)

    def test_oversize_record_refused_without_parsing(self):
        write(self.tmp, "records/tasks/tk_00000001.json", " " * (records.MAX_RECORD_BYTES + 1))
        self.assertIn("large", self.errors()[0].message)

    def test_requirement_quote_word_cap_and_personal_data_hash_only(self):
        write(self.tmp, "records/requirements/rq_00000001.json", req("rq_00000001", quote="word " * 61))
        self.assertTrue(any("quote" in p.message for p in self.errors()))
        for f in (self.tmp / "records" / "requirements").glob("*"):
            f.unlink()
        write(self.tmp, "records/requirements/rq_00000002.json",
              req("rq_00000002", personal_data=True, quote="a real name here"))
        self.assertTrue(any("personal_data" in p.message for p in self.errors()))

    def test_kinds_only_validate_their_own_directories(self):
        write(self.tmp, "contacts/ct_00000001.json", {"id": "ct_00000001", "created": "2026-11-01",
                                                      "name": "A", "org": "og_00000001", "stage": "lead", "owner": "jacob"})
        self.assertEqual(self.errors("crm"), [])
        write(self.tmp, "contacts/ct_00000002.json", {"id": "ct_00000002", "created": "2026-11-01", "name": "A",
                                                      "org": "og_00000001", "stage": "customer", "owner": "jacob"})
        self.assertEqual(len(self.errors("crm")), 1)
        self.assertEqual(self.errors("room"), [])  # a room does not look at contacts


class GraphChecksTests(support.TempCase):
    def errors(self):
        return [p for p in records.validate(self.tmp, "room") if p.level == "error"]

    def test_cycle_self_dependency_and_dangling(self):
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001", depends_on=["tk_00000002"]))
        write(self.tmp, "records/tasks/tk_00000002.json", task("tk_00000002", depends_on=["tk_00000003"]))
        write(self.tmp, "records/tasks/tk_00000003.json", task("tk_00000003", depends_on=["tk_00000001"]))
        write(self.tmp, "records/tasks/tk_00000004.json", task("tk_00000004", depends_on=["tk_00000004"]))
        write(self.tmp, "records/tasks/tk_00000005.json", task("tk_00000005", depends_on=["tk_99999999"]))
        msgs = [p.message for p in self.errors()]
        self.assertEqual(sum("cycle" in m for m in msgs), 2)
        self.assertEqual(sum("unknown task" in m for m in msgs), 1)

    def test_acyclic_diamond_is_fine(self):
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001"))
        write(self.tmp, "records/tasks/tk_00000002.json", task("tk_00000002", depends_on=["tk_00000001"]))
        write(self.tmp, "records/tasks/tk_00000003.json", task("tk_00000003", depends_on=["tk_00000001"]))
        write(self.tmp, "records/tasks/tk_00000004.json", task("tk_00000004", depends_on=["tk_00000002", "tk_00000003"]))
        self.assertEqual(self.errors(), [])

    def test_contradictory_triage(self):
        write(self.tmp, "records/findings/fd_00000001.json", {"id": "fd_00000001", "created": "2026-11-01",
              "reviewer": "r1", "severity": "major", "category": "numbers", "evidence": "x"})
        base = {"created": "2026-11-01", "finding": "fd_00000001"}
        write(self.tmp, "records/triage/tr_00000001.json", dict(base, id="tr_00000001", person="jacob", disposition="accepted"))
        write(self.tmp, "records/triage/tr_00000002.json", dict(base, id="tr_00000002", person="jake", disposition="rejected"))
        self.assertTrue(any("contradict" in p.message for p in self.errors()))

    def test_two_dispositions_by_one_person_for_one_finding(self):
        write(self.tmp, "records/findings/fd_00000001.json", {"id": "fd_00000001", "created": "2026-11-01",
              "reviewer": "r1", "severity": "major", "category": "numbers", "evidence": "x"})
        base = {"created": "2026-11-01", "finding": "fd_00000001", "person": "jacob"}
        write(self.tmp, "records/triage/tr_00000001.json", dict(base, id="tr_00000001", disposition="accepted"))
        write(self.tmp, "records/triage/tr_00000002.json", dict(base, id="tr_00000002", disposition="deferred"))
        self.assertTrue(any("two dispositions" in p.message for p in self.errors()))

    def test_agreeing_triage_and_triage_of_unknown_finding(self):
        write(self.tmp, "records/findings/fd_00000001.json", {"id": "fd_00000001", "created": "2026-11-01",
              "reviewer": "r1", "severity": "minor", "category": "numbers", "evidence": "x"})
        for i, who in ((1, "jacob"), (2, "jake")):
            write(self.tmp, "records/triage/tr_0000000%d.json" % i, {"id": "tr_0000000%d" % i, "created": "2026-11-01",
                  "finding": "fd_00000001", "person": who, "disposition": "accepted"})
        self.assertEqual(self.errors(), [])
        write(self.tmp, "records/triage/tr_00000003.json", {"id": "tr_00000003", "created": "2026-11-01",
              "finding": "fd_deadbeef", "person": "jake", "disposition": "accepted"})
        self.assertTrue(any("unknown finding" in p.message for p in self.errors()))

    def test_stale_plan_via_requirements_digest(self):
        write(self.tmp, "records/requirements/rq_00000001.json", req("rq_00000001"))
        digest = records.requirements_digest(self.tmp)
        self.assertRegex(digest, r"^sha256:[0-9a-f]{64}$")
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001", requirements_digest=digest))
        stale = [p for p in records.validate(self.tmp, "room") if p.level == "stale"]
        self.assertEqual(stale, [])
        write(self.tmp, "records/requirements/rq_00000002.json", req("rq_00000002", statement="Another need"))
        stale = [p for p in records.validate(self.tmp, "room") if p.level == "stale"]
        self.assertEqual(len(stale), 1)
        self.assertIn("tk_00000001", stale[0].path)

    def test_digest_ignores_file_order_and_whitespace_but_not_content(self):
        write(self.tmp, "records/requirements/rq_00000001.json", req("rq_00000001"))
        d1 = records.requirements_digest(self.tmp)
        p = self.tmp / "records" / "requirements" / "rq_00000001.json"
        p.write_text(json.dumps(json.loads(p.read_text())))  # reformatted
        self.assertEqual(records.requirements_digest(self.tmp), d1)
        write(self.tmp, "records/requirements/rq_00000001.json", req("rq_00000001", statement="changed"))
        self.assertNotEqual(records.requirements_digest(self.tmp), d1)

    def test_unconfirmed_due_date_is_a_warning(self):
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001", due="2026-12-01"))
        w = [p for p in records.validate(self.tmp, "room") if p.level == "warn"]
        self.assertEqual(len(w), 1)
        write(self.tmp, "records/tasks/tk_00000001.json", task("tk_00000001", due="2026-12-01", due_confirmed_by="jacob"))
        self.assertEqual([p for p in records.validate(self.tmp, "room") if p.level == "warn"], [])


class HumanActTests(support.TempCase):
    GOOD = {"id": "ap_00000001", "created": "2026-11-01", "kind": "attest", "subject": "G3", "text": "nothing else missing",
            "inputs_digest": "sha256:" + "0" * 64,
            "provenance": {"verb": "eng approve --attest", "person": "jacob", "at": "2026-11-01T10:00:00Z"}}

    def errors(self, **kw):
        return [p for p in records.validate(self.tmp, "room", **kw) if p.level == "error"]

    def test_valid_approval_with_provenance(self):
        write(self.tmp, "records/approvals/ap_00000001.json", self.GOOD)
        self.assertEqual(self.errors(people={"jacob", "jake"}), [])

    def test_missing_provenance_is_rejected(self):
        d = dict(self.GOOD)
        del d["provenance"]
        write(self.tmp, "records/approvals/ap_00000001.json", d)
        self.assertTrue(self.errors())

    def test_forged_provenance_verbs_and_people_are_rejected(self):
        for prov in ({"verb": "echo", "person": "jacob", "at": "2026-11-01T10:00:00Z"},
                     {"verb": "eng approve --attest", "person": "mallory", "at": "2026-11-01T10:00:00Z"}):
            d = dict(self.GOOD, provenance=prov)
            write(self.tmp, "records/approvals/ap_00000001.json", d)
            self.assertTrue(self.errors(people={"jacob", "jake"}), prov)

    def test_a_forged_attestation_written_by_a_session_is_rejected_by_author(self):
        write(self.tmp, "records/approvals/ap_00000001.json", self.GOOD)
        e = self.errors(people={"jacob"}, author_of=lambda p: "model-session@example.invalid",
                        session_emails={"model-session@example.invalid"})
        self.assertEqual(len(e), 1)
        self.assertIn("session", e[0].message)
        self.assertEqual(self.errors(people={"jacob"}, author_of=lambda p: "jacob@example.invalid",
                                     session_emails={"model-session@example.invalid"}), [])

    def test_human_act_record_in_the_wrong_directory_is_rejected(self):
        write(self.tmp, "records/tasks/ap_00000001.json", self.GOOD)
        self.assertTrue(self.errors())

    def test_consent_and_send_log_need_provenance_in_their_containers(self):
        c = {"id": "cs_00000001", "created": "2026-11-01", "contact": "ct_00000001", "kind": "basis",
             "basis": "legitimate-interest", "date": "2026-11-01"}
        write(self.tmp, "consent/cs_00000001.json", c)
        self.assertEqual(len([p for p in records.validate(self.tmp, "crm") if p.level == "error"]), 1)
        write(self.tmp, "consent/cs_00000001.json", dict(c, provenance={"verb": "eng approve --consent",
              "person": "jacob", "at": "2026-11-01T10:00:00Z"}))
        self.assertEqual([p for p in records.validate(self.tmp, "crm", people={"jacob"}) if p.level == "error"], [])
        s = {"id": "sl_00000001", "created": "2026-12-04", "draft": "dr_00000001", "date": "2026-12-04",
             "provenance": {"verb": "eng approve --sent", "person": "jacob", "at": "2026-12-04T09:30:00Z"}}
        write(self.tmp, "send-log/sl_00000001.json", s)
        # 09a: a send record must name a draft that exists
        self.assertEqual(len([p for p in records.validate(self.tmp, "outreach", people={"jacob"}) if p.level == "error"]), 1)
        write(self.tmp, "drafts/dr_00000001.json", {"id": "dr_00000001", "created": "2026-12-02", "contact": "ct_00000001",
              "claims": [], "body_file": "drafts/dr_00000001.md", "unsubscribe_line": True, "state": "draft"})
        self.assertEqual([p for p in records.validate(self.tmp, "outreach", people={"jacob"}) if p.level == "error"], [])


class CrmOutreachSchemaTests(support.TempCase):
    def errs(self, kind, rel, obj):
        write(self.tmp, rel, obj)
        return [p for p in records.validate(self.tmp, kind, people={"jacob"}) if p.level == "error"]

    def test_crm_types(self):
        self.assertEqual(self.errs("crm", "organisations/og_00000001.json", {"id": "og_00000001", "created": "2026-12-01",
                         "name": "Prospect Ltd", "domain": "prospect.invalid", "stage": "contacted"}), [])
        self.assertEqual(self.errs("crm", "interactions/ix_00000001.json", {"id": "ix_00000001", "created": "2026-12-03",
                         "contact": "ct_00000001", "direction": "out", "channel": "email", "sender": "jacob",
                         "date": "2026-12-03", "thread_pointer": "<provider id>", "reply_kind": "", "note": ""}), [])
        self.assertEqual(self.errs("crm", "next-actions/na_00000001.json", {"id": "na_00000001", "created": "2026-12-03",
                         "contact": "ct_00000001", "kind": "follow-up", "due": "2026-12-10", "owner": "jacob", "done": False}), [])

    def test_interaction_has_no_body_field(self):
        e = self.errs("crm", "interactions/ix_00000001.json", {"id": "ix_00000001", "created": "2026-12-03",
                      "contact": "ct_00000001", "direction": "out", "channel": "email", "sender": "jacob",
                      "date": "2026-12-03", "thread_pointer": "<x>", "body": "raw mail text"})
        self.assertEqual(len(e), 1)

    def test_stage_enums_are_closed(self):
        for i, stage in enumerate(("lead", "contacted", "in-conversation", "proposal", "not-now", "closed")):
            rid = "og_%08x" % (i + 1)
            self.assertEqual(self.errs("crm", "organisations/%s.json" % rid, {"id": rid, "created": "2026-12-01",
                             "name": "N", "domain": "d.invalid", "stage": stage}), [], stage)
        self.assertEqual(len(self.errs("crm", "organisations/og_0000ffff.json", {"id": "og_0000ffff", "created": "2026-12-01",
                         "name": "N", "domain": "d.invalid", "stage": "client"})), 1)

    def test_outreach_claim_and_draft(self):
        self.assertEqual(self.errs("outreach", "claims/cl_00000001.json", {"id": "cl_00000001", "created": "2026-12-02",
                         "source_url": "https://prospect.invalid/about", "quote": "We launched our new warehouse in 2024.",
                         "retrieved": "2026-12-02", "source_type": "company-site"}), [])
        self.assertEqual(self.errs("outreach", "drafts/dr_00000001.json", {"id": "dr_00000001", "created": "2026-12-02",
                         "contact": "ct_00000001", "claims": ["cl_00000001"], "body_file": "drafts/dr_00000001.md",
                         "unsubscribe_line": True, "state": "draft"}), [])
        self.assertEqual(len(self.errs("outreach", "drafts/dr_00000002.json", {"id": "dr_00000002", "created": "2026-12-02",
                         "contact": "ct_00000001", "claims": [], "body_file": "drafts/dr_00000002.md",
                         "unsubscribe_line": True, "state": "sent"})), 0 + 1)  # 'sent' only via the human-act record


if __name__ == "__main__":
    unittest.main()
