"""Spec 07b, cold review minor 9: the room's fetch log (`records/fetch-log.jsonl`, appended by `engctl snapshot`) is a record a person reads
to see what the session fetched, so a room session must not be able to edit or delete it. The deny covers the Edit tool and the writer
commands (the same rules as the other machine-written paths); `engctl` itself is not a model tool, so it still appends."""
import unittest

from tests.unit.test_rules_wall import World, stopped, NON_ADMIN
from bwlib import policy


class FetchLogDenyTests(World):
    def path(self):
        return self.c.sealed / "rm_0001" / "records" / "fetch-log.jsonl"

    def test_the_log_is_an_edit_deny_and_a_writer_command_deny_for_the_room_profile(self):
        rules = self.rules("room")
        p = self.path()
        self.assertIn("Edit(/%s)" % p, rules)
        for cmd in ('echo x > "%s"' % p, 'rm "%s"' % p, "tee -a '%s'" % p, 'cp /tmp/x "%s"' % p, 'mv "%s" /tmp/y' % p,
                    "sed -i '' s/a/b/ '%s'" % p, ': > "%s"' % p):
            self.assertTrue(stopped(rules, cmd), cmd)

    def test_the_constant_names_the_log_and_the_wall_derives_from_it(self):
        self.assertIn("records/fetch-log.jsonl", policy.ROOM_MACHINE_WRITTEN_FILES)
        self.assertIn(str(self.path()), self.wall("room").deny_write)

    def test_a_record_the_session_may_write_is_still_writable(self):
        rules = self.rules("room")
        task = self.c.sealed / "rm_0001" / "records" / "tasks" / "tk_00000001.json"
        self.assertNotIn("Edit(/%s)" % task, rules)
        self.assertFalse(stopped(rules, 'echo x > "%s"' % task))
        self.assertNotIn(str(self.c.sealed / "rm_0001" / "records"), self.wall("room").deny_write)

    def test_other_profiles_never_reach_a_room_so_nothing_changes_for_them(self):
        for name in ("crm", "drafting"):
            self.assertNotIn("fetch-log", " ".join(self.rules(name)))


if __name__ == "__main__":
    unittest.main()
