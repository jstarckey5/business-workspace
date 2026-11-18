"""Spec 05a / DESIGN 6.7: the ledger and the metrics. Written by the hook (unsandboxed), never by a session; one directory per
session under the (denied) state directory, mode 700; ids only; dedupe is per CONTEXT EPOCH and a compaction resets it."""
import json
import os
import stat
import unittest

from tests import support, canary
from bwlib import ctxledger as L, policy


class LedgerCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.state = self.tmp / "bw state"


class DirectoryTests(LedgerCase):
    def test_one_directory_per_session_mode_700_under_the_state_directory_files_mode_600(self):
        L.record(self.state, "sess-1", 1, ["rq_00000001"])
        d = self.state / "ctx-ledger" / "sess-1"
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.state / "ctx-ledger").stat().st_mode), 0o700)
        for f in d.iterdir():
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600, f.name)
        L.bump_epoch(self.state, "sess-1")
        for f in d.iterdir():
            self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600, f.name)

    def test_a_loose_existing_directory_is_tightened(self):
        d = self.state / "ctx-ledger" / "sess-2"
        d.mkdir(parents=True, mode=0o755)
        os.chmod(d, 0o755)
        L.record(self.state, "sess-2", 1, ["rq_00000001"])
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o700)

    def test_a_hostile_session_id_cannot_choose_a_path(self):
        for sid in ("../../etc", "a/b", "x" * 65, "", None, 7, "a b", "..", ".", "a\n"):
            with self.assertRaises(L.LedgerError, msg=repr(sid)):
                L.record(self.state, sid, 1, ["rq_00000001"])
            with self.assertRaises(L.LedgerError, msg=repr(sid)):
                L.epoch(self.state, sid)
        self.assertFalse((self.state / "ctx-ledger").exists() and any((self.state / "ctx-ledger").iterdir()))

    def test_a_symlinked_ledger_directory_or_file_is_never_followed(self):
        (self.state / "ctx-ledger").mkdir(parents=True)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        (self.state / "ctx-ledger" / "sess-3").symlink_to(elsewhere)
        with self.assertRaises(L.LedgerError):
            L.record(self.state, "sess-3", 1, ["rq_00000001"])
        self.assertEqual(list(elsewhere.iterdir()), [])
        d = self.state / "ctx-ledger" / "sess-4"
        d.mkdir(mode=0o700)
        (d / "held-1.jsonl").symlink_to(elsewhere / "target")
        with self.assertRaises(L.LedgerError):
            L.record(self.state, "sess-4", 1, ["rq_00000001"])
        self.assertFalse((elsewhere / "target").exists())

    def test_the_state_directory_is_denied_to_every_model_profile_so_no_session_can_read_a_ledger(self):
        c = canary.build(self.tmp)
        for name in ("free", "research", "crm", "drafting", "room", "admin"):
            room = "rm_0001" if name == "room" else None
            wall = policy.generate(policy.load_profile(c.root, name), c.policy_env(room=room))
            ledger = str(c.state_dir / "ctx-ledger" / "sess-1")
            self.assertTrue(any(ledger == d or ledger.startswith(d + os.sep) for d in wall.deny_read), name)


class EpochTests(LedgerCase):
    def test_the_first_epoch_is_one_and_a_bump_starts_the_next(self):
        self.assertEqual(L.epoch(self.state, "sess-1"), 1)
        self.assertEqual(L.bump_epoch(self.state, "sess-1"), 2)
        self.assertEqual(L.epoch(self.state, "sess-1"), 2)
        self.assertEqual(L.bump_epoch(self.state, "sess-1"), 3)

    def test_held_ids_belong_to_one_epoch_and_a_compaction_resets_what_is_held(self):
        L.record(self.state, "sess-1", 1, ["rq_00000001", "tk_00000002"])
        self.assertEqual(L.held(self.state, "sess-1", 1), {"rq_00000001", "tk_00000002"})
        L.bump_epoch(self.state, "sess-1")
        self.assertEqual(L.held(self.state, "sess-1", 2), set())
        L.record(self.state, "sess-1", 2, ["rq_00000001"])
        self.assertEqual(L.held(self.state, "sess-1", 2), {"rq_00000001"})
        # the old epoch's file is deleted at the bump: "no longer held" is literal, and the ledger stays bounded
        self.assertEqual(L.held(self.state, "sess-1", 1), set())
        self.assertEqual(sorted(p.name for p in (self.state / "ctx-ledger" / "sess-1").glob("held-*.jsonl")),
                         ["held-2.jsonl"])

    def test_sessions_do_not_see_each_others_ledgers(self):
        L.record(self.state, "sess-1", 1, ["rq_00000001"])
        self.assertEqual(L.held(self.state, "sess-2", 1), set())

    def test_an_unreadable_or_garbled_epoch_file_falls_back_to_a_fresh_epoch_never_an_error_that_hides_text(self):
        L.record(self.state, "sess-1", 1, ["rq_00000001"])
        (self.state / "ctx-ledger" / "sess-1" / "epoch").write_text("not a number")
        self.assertEqual(L.epoch(self.state, "sess-1"), 1)
        (self.state / "ctx-ledger" / "sess-1" / "epoch").write_text("-5")
        self.assertEqual(L.epoch(self.state, "sess-1"), 1)


class IdsOnlyTests(LedgerCase):
    def test_only_ids_are_recorded_never_text_or_summaries(self):
        for bad in (["not an id"], [{"id": "rq_00000001", "summary": "x"}], ["rq_00000001\nsecret text"], [5], "rq_00000001",
                    ["../../x"], ["rq_0000000g"]):
            with self.assertRaises(L.LedgerError, msg=repr(bad)):
                L.record(self.state, "sess-1", 1, bad)
        L.record(self.state, "sess-1", 1, ["rq_00000001"])
        text = (self.state / "ctx-ledger" / "sess-1" / "held-1.jsonl").read_text()
        for line in text.splitlines():
            self.assertEqual(set(json.loads(line)), {"epoch", "id"})

    def test_a_hostile_line_in_the_file_is_ignored_when_reading(self):
        L.record(self.state, "sess-1", 1, ["rq_00000001"])
        f = self.state / "ctx-ledger" / "sess-1" / "held-1.jsonl"
        with open(f, "a") as fh:
            fh.write("not json\n" + json.dumps({"epoch": 1, "id": "../../x"}) + "\n" + json.dumps({"epoch": "1", "id": "rq_00000009"})
                     + "\n" + json.dumps([1]) + "\n")
        self.assertEqual(L.held(self.state, "sess-1", 1), {"rq_00000001"})

    def test_the_ledger_is_bounded(self):
        for start in range(0, L.MAX_HELD + 50, 100):
            ids = ["rq_%08x" % i for i in range(start, min(start + 100, L.MAX_HELD + 50))]
            L.record(self.state, "sess-1", 1, ids)
        self.assertLessEqual(len(L.held(self.state, "sess-1", 1)), L.MAX_HELD)


class MetricTests(LedgerCase):
    def test_a_metric_line_holds_typed_fields_only_and_drops_everything_else(self):
        L.metric(self.state, {"event": "UserPromptSubmit", "class": "room", "recipe": "frame-a-room", "needs": 5, "items": 3,
                              "held": 0, "unfilled": 1, "pointers": 2, "tokens": 120, "cap_items": 6, "cap_tokens": 1500,
                              "ms": 12, "epoch": 2, "prompt": "Zebra Holdings secret", "summary": "text", "path": "/x"})
        f = self.state / "ctx" / "metrics.jsonl"
        self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o600)
        rec = json.loads(f.read_text())
        self.assertEqual(rec["recipe"], "frame-a-room")
        for dropped in ("prompt", "summary", "path"):
            self.assertNotIn(dropped, rec)
        self.assertNotIn("Zebra", f.read_text())

    def test_values_that_are_not_the_expected_type_or_shape_are_dropped(self):
        L.metric(self.state, {"event": "x" * 80, "class": "admin", "recipe": "Not A Slug", "needs": "5", "items": True,
                              "ms": -1, "tokens": 2.5, "cap_items": 6})
        rec = json.loads((self.state / "ctx" / "metrics.jsonl").read_text())
        self.assertEqual(rec, {"cap_items": 6})

    def test_a_metric_never_raises(self):
        (self.state).mkdir()
        (self.state / "ctx").write_text("a file where a directory belongs")
        L.metric(self.state, {"needs": 1})


if __name__ == "__main__":
    unittest.main()
