"""Spec 04b: the pieces `eng close` and `eng open` stand on: handoff tips, the plain record writer, the retired
(unclosed) launcher sessions, the remote-seen anchor and the session git identity."""
import json
import os
import unittest

from tests import support, recfix
from bwlib import checks, handoff, launch, records, sessions, status


class TipsTests(unittest.TestCase):
    def test_a_tip_is_a_handoff_no_other_handoff_supersedes(self):
        h = {"ho_00000001": {"based_on_handoffs": []}, "ho_00000002": {"based_on_handoffs": ["ho_00000001"]},
             "ho_00000003": {"based_on_handoffs": []}}
        self.assertEqual(handoff.tips(h), ["ho_00000002", "ho_00000003"])
        self.assertEqual(handoff.tips({}), [])

    def test_lines_must_be_plain_single_non_empty_and_short(self):
        self.assertEqual(handoff.clean_line("  a line ", "first"), "a line")
        for bad in ("", "  ", "x" * 301, "a\nb", "a\tb", None, 5):
            with self.assertRaises(handoff.HandoffError, msg=repr(bad)):
                handoff.clean_line(bad, "first")


class PlainWriterTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.room = recfix.container(self.tmp / "room dir" / "rm_0001", "room")

    def fields(self):
        return {"person": "jacob", "based_on_head": "abc1234", "based_on_handoffs": [], "facts": {"k": 1},
                "human_lines": ["a", "b", "c"]}

    def test_writes_a_valid_handoff_with_a_stamped_id_and_date(self):
        p = records.create_record(self.room, "handoff", self.fields())
        rec = json.loads(p.read_text())
        self.assertRegex(rec["id"], r"^ho_[0-9a-f]{8}$")
        self.assertRegex(rec["created"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual([x for x in records.validate(self.room, "room") if x.level == "error"], [])

    def test_a_handoff_may_live_in_the_crm_and_outreach_containers_too(self):
        for kind in ("crm", "outreach"):
            c = recfix.container(self.tmp / kind, kind)
            records.create_record(c, "handoff", self.fields())

    def test_human_act_and_internal_types_are_not_for_this_writer(self):
        for typ in ("approval", "consent", "send-log", "run", "intake"):
            with self.assertRaises(records.RecordError, msg=typ):
                records.create_record(self.room, typ, {})

    def test_stamped_fields_cannot_be_given_and_a_bad_record_creates_nothing(self):
        with self.assertRaises(records.RecordError):
            records.create_record(self.room, "handoff", dict(self.fields(), id="ho_00000001"))
        with self.assertRaises(records.RecordError):
            records.create_record(self.room, "handoff", dict(self.fields(), human_lines="not a list"))
        d = self.room / "records" / "handoffs"
        self.assertEqual(list(d.iterdir()) if d.exists() else [], [])


class RetiredSessionTests(support.TempCase):
    def test_a_dead_session_moves_to_unclosed_and_a_live_one_stays(self):
        pid = os.getpid()
        dead = sessions.register(self.tmp, "room", web=False, pid=999994, start="1.000000", cwd="/w")
        live = sessions.register(self.tmp, "free", web=True, pid=pid, start=sessions.start_of(pid), cwd="/w")
        self.assertEqual([s["id"] for s in sessions.live(self.tmp, sessions.ps_table)], [live])
        self.assertFalse((self.tmp / "sessions" / (dead + ".json")).exists())
        self.assertEqual([s["id"] for s in sessions.unclosed(self.tmp)], [dead])
        self.assertEqual(os.stat(self.tmp / "unclosed").st_mode & 0o777, 0o700)
        sessions.clear_unclosed(self.tmp, dead)
        self.assertEqual(sessions.unclosed(self.tmp), [])
        sessions.clear_unclosed(self.tmp, dead)  # clearing twice is harmless

    def test_unclosed_never_raises_on_junk(self):
        d = self.tmp / "unclosed"
        d.mkdir()
        (d / "ss_00000001.json").write_text("{not json")
        (d / "ss_00000002.json").write_text('{"id": 5}')
        self.assertEqual(sessions.unclosed(self.tmp), [])
        self.assertEqual(sessions.unclosed(self.tmp / "nowhere"), [])


class RemoteSeenTests(support.TempCase):
    def test_the_remote_anchor_is_kept_apart_from_the_last_commit_the_person_saw(self):
        c = self.tmp / "container"
        c.mkdir()
        sha_a, sha_b = "a" * 40, "b" * 40
        status.seen_set(self.tmp / "state", c, sha_a)
        status.remote_seen_set(self.tmp / "state", c, sha_b)
        self.assertEqual(status.seen_get(self.tmp / "state", c), sha_a)
        self.assertEqual(status.remote_seen_get(self.tmp / "state", c), sha_b)
        self.assertIsNone(status.remote_seen_get(self.tmp / "state", self.tmp))


class SessionIdentityTests(unittest.TestCase):
    def test_the_launcher_helper_and_the_checker_agree_on_the_session_email(self):
        self.assertEqual(checks.session_email("jacob"), "jacob+session@session.bw.invalid")
        import inspect
        self.assertIn("+session@session.bw.invalid", inspect.getsource(launch._session_identity))   # one helper, both agents (02b)


if __name__ == "__main__":
    unittest.main()
