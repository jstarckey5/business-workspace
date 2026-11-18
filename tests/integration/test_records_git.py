"""T5 with real git: two clones writing concurrently, a clean merge that leaves a duplicate key, a forged
attestation committed under a model-session identity."""
import json
import unittest
from pathlib import Path

from tests import support
from bwlib import records


def task(i, **kw):
    d = {"id": i, "created": "2026-11-01", "outcome": "o", "done_when": "d", "assignee": "jacob", "depends_on": [],
         "status": "open"}
    d.update(kw)
    return d


class TwoClones(support.TempCase):
    def setUp(self):
        super().setUp()
        self.bare = self.tmp / "remote dir" / "room.git"
        support.git(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.bare), env=self.env)
        self.a = self.clone("clone a", "jacob@example.invalid")
        (self.a / ".bw-container.json").write_text('{"kind": "room"}\n')
        self.commit(self.a, "init")
        support.git(self.a, "push", "-q", "origin", "HEAD:main", env=self.env)
        self.b = self.clone("clone b", "jake@example.invalid")

    def clone(self, name, email):
        d = self.tmp / name
        support.git(self.tmp, "clone", "-q", str(self.bare), str(d), env=self.env)
        support.git(d, "config", "--local", "user.name", name, env=self.env)
        support.git(d, "config", "--local", "user.email", email, env=self.env)
        return d

    def commit(self, repo, msg):
        support.git(repo, "add", "-A", env=self.env)
        support.git(repo, "commit", "-q", "-m", msg, env=self.env)

    def sync(self, repo):
        support.git(repo, "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=self.env)
        support.git(repo, "push", "-q", "origin", "HEAD:main", env=self.env)


class ConcurrentTests(TwoClones):
    def test_two_clones_create_records_concurrently_without_conflict(self):
        support.git(self.b, "pull", "-q", "origin", "main", env=self.env)
        ids = []
        for repo in (self.a, self.b):
            for _ in range(5):
                ids.append(records.new_id(repo / "records" / "tasks", "tk"))
            for f in (repo / "records" / "tasks").glob("tk_*.json"):
                if not f.read_text().strip():
                    f.write_text(json.dumps(task(f.stem)))
            self.commit(repo, "tasks")
        self.sync(self.a)
        self.sync(self.b)
        support.git(self.a, "pull", "-q", "--no-rebase", "origin", "main", env=self.env)
        self.assertEqual(len(set(ids)), 10)
        self.assertEqual(len(list((self.a / "records" / "tasks").glob("tk_*.json"))), 10)
        self.assertEqual([p for p in records.validate(self.a, "room") if p.level == "error"], [])
        self.assertEqual(support.git(self.a, "status", "--porcelain", env=self.env).stdout.strip(), "")

    def test_clean_merge_that_leaves_a_duplicate_key_is_caught_by_validate(self):
        base = ('{\n "id": "tk_00000001",\n "created": "2026-11-01",\n "outcome": "o",\n "done_when": "d",\n'
                ' "assignee": "jacob",\n "depends_on": [],\n "status": "open"\n}\n')
        p = Path("records/tasks/tk_00000001.json")
        (self.a / p).parent.mkdir(parents=True)
        (self.a / p).write_text(base)
        self.commit(self.a, "base")
        self.sync(self.a)
        support.git(self.b, "pull", "-q", "origin", "main", env=self.env)
        line = ' "due": "2026-12-01",\n'
        (self.a / p).write_text(base.replace(' "created"', line + ' "created"'))
        self.commit(self.a, "a due early")
        self.sync(self.a)
        (self.b / p).write_text(base.replace(' "status"', line + ' "status"'))
        self.commit(self.b, "b due late")
        r = support.git(self.b, "pull", "--no-rebase", "--no-edit", "origin", "main", env=self.env, check=False)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)  # a CLEAN merge, no conflict markers
        self.assertNotIn("<<<<<<<", (self.b / p).read_text())
        errs = [x for x in records.validate(self.b, "room") if x.level == "error"]
        self.assertEqual(len(errs), 1)
        self.assertIn("duplicate", errs[0].message)


class SessionAuthorTests(TwoClones):
    def test_forged_attestation_committed_by_a_session_identity_is_rejected(self):
        rec = {"id": "ap_00000001", "created": "2026-11-01", "kind": "attest", "subject": "G1", "text": "t",
               "inputs_digest": "sha256:" + "0" * 64,
               "provenance": {"verb": "eng approve --attest", "person": "jacob", "at": "2026-11-01T10:00:00Z"}}
        d = self.a / "records" / "approvals"
        d.mkdir(parents=True)
        (d / "ap_00000001.json").write_text(json.dumps(rec))
        support.git(self.a, "config", "--local", "user.email", "model-session@example.invalid", env=self.env)
        self.commit(self.a, "forged")
        author_of = records.git_author_of(self.a, env=self.env)
        self.assertEqual(author_of(d / "ap_00000001.json"), "model-session@example.invalid")
        errs = [p for p in records.validate(self.a, "room", people={"jacob"}, author_of=author_of,
                                            session_emails={"model-session@example.invalid"}) if p.level == "error"]
        self.assertEqual(len(errs), 1)
        self.assertEqual([p for p in records.validate(self.a, "room", people={"jacob"}, author_of=author_of,
                                                      session_emails={"other@example.invalid"}) if p.level == "error"], [])

    def test_a_forged_record_that_resembles_a_persons_cannot_borrow_their_authorship(self):
        """Found by spec 08a: `git log --follow` attributed a NEW file to the author of a SIMILAR earlier one (rename and
        copy detection), so a session could copy a person's approval, change a line, and be taken for that person."""
        d = self.a / "records" / "approvals"
        d.mkdir(parents=True)
        body = {"kind": "attest", "subject": "G1", "text": "t", "inputs_digest": "sha256:" + "0" * 64,
                "provenance": {"verb": "eng approve --attest", "person": "jacob", "at": "2026-11-01T10:00:00Z"}}
        for n in (1, 2):
            rec = dict(body, id="ap_0000000%d" % n, created="2026-11-01")
            (d / ("ap_0000000%d.json" % n)).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n")
            if n == 1:
                self.commit(self.a, "a person's approval")
                support.git(self.a, "config", "--local", "user.email", "model-session@example.invalid", env=self.env)
        self.commit(self.a, "a near copy by a session")
        author_of = records.git_author_of(self.a, env=self.env)
        self.assertEqual(author_of(d / "ap_00000001.json"), "jacob@example.invalid")
        self.assertEqual(author_of(d / "ap_00000002.json"), "model-session@example.invalid")

    def test_untracked_record_has_no_author_and_is_not_trusted_blindly(self):
        d = self.a / "records" / "approvals"
        d.mkdir(parents=True)
        (d / "ap_00000001.json").write_text("{}")
        self.assertIsNone(records.git_author_of(self.a, env=self.env)(d / "ap_00000001.json"))


if __name__ == "__main__":
    unittest.main()
