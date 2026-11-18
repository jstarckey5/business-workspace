"""Spec 04a PR2: `eng status`, `eng intake`, `eng index build` end to end in a scratch workspace (paths with a
space, synthetic data only, never the owner's real config)."""
import json
import os
import shutil
import unittest
from pathlib import Path

from tests import support, recfix

OWNER = "301910805+jstarckey5@users.noreply.github.com"   # the committed registry/people.yaml address for `jacob`
LONG_AGO, FAR_FUTURE = "2000-01-01", "2099-01-01"


class World(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space" / "business-workspace"
        shutil.copytree(support.ROOT / "machinery", self.root / "machinery",
                        ignore=shutil.ignore_patterns("__pycache__", "eng", "engctl"))
        (self.root / "registry").mkdir()
        shutil.copy(support.ROOT / "registry" / "people.yaml", self.root / "registry" / "people.yaml")
        pcs = json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())
        for p in pcs:
            p["pending"] = p["id"] not in ("pc_clients", "pc_business")  # outreach stays pending in this fixture
        (self.root / "registry" / "pieces.yaml").write_text(json.dumps(pcs, indent=2) + "\n")
        support.init_repo(self.root, self.env, email=OWNER)
        self.sealed = support.init_repo(self.root / "pieces" / "clients", self.env, email=OWNER)
        self.biz = support.init_repo(self.root / "pieces" / "business", self.env, email=OWNER)
        self.rooms = {}
        for rid, aliases in (("rm_aaaa", ["Own Client", "ownco"]), ("rm_bbbb", ["Example Co", "example"])):
            self.rooms[rid] = recfix.container(self.sealed / rid, "room", rid)
            reg = self.sealed / "registry" / "rooms"
            reg.mkdir(parents=True, exist_ok=True)
            (reg / (rid + ".yaml")).write_text(json.dumps({"room": rid, "aliases": aliases, "canaries": []}))
        recfix.container(self.biz, "crm")
        self.staging = self.tmp / "bw state" / "staging"
        self.staging.mkdir(parents=True)

    def eng(self, *args, cwd=None, input=None, env=None):
        return support.run([support.PYTHON, "-I", self.root / "machinery" / "lib" / "eng.py", *args],
                           cwd=cwd or self.root, env=env or self.env, input=input)

    def out(self, r):
        return r.stdout + r.stderr


class StatusCliTests(World):
    def populate(self):
        r = self.rooms["rm_aaaa"]
        recfix.put(r, "task", 1, rec=dict(recfix.canary_record("task", 1), assignee="jacob", due=LONG_AGO,
                                          due_confirmed_by="jacob", status="open", depends_on=[]))
        recfix.put(r, "task", 2, assignee="jake", due=FAR_FUTURE, due_confirmed_by="jake")
        recfix.put(r, "task", 3, assignee="mallory-the-unknown", due=LONG_AGO, due_confirmed_by="jacob")
        recfix.put(r, "finding", 1, rec=recfix.canary_record("finding", 1))
        recfix.put(r, "requirement", 1, rec=recfix.canary_record("requirement", 1))
        recfix.put(self.rooms["rm_bbbb"], "task", 1)
        recfix.put(self.biz, "next-action", 1, owner="jacob", due=LONG_AGO)
        recfix.put(self.biz, "next-action", 2, owner="jake", due=FAR_FUTURE)
        recfix.put(self.biz, "contact", 1, name="ZXCANARY Prospect")

    def test_board_shows_pieces_rooms_and_derived_counts_only(self):
        self.populate()
        r = self.eng("status")
        self.assertEqual(r.returncode, 0, self.out(r))
        o = r.stdout
        for needle in ("pc_clients", "pc_business", "pc_outreach", "rm_aaaa", "rm_bbbb", "as of"):
            self.assertIn(needle, o)
        line = next(l for l in o.splitlines() if "rm_aaaa" in l)
        self.assertIn("overdue 2", line)                       # task 1 (jacob) and task 3 (unregistered)
        self.assertIn("jacob 1", line)
        self.assertIn("(unregistered) 1", line)
        self.assertIn("findings 1 open", line)
        self.assertIn("pending", next(l for l in o.splitlines() if "pc_outreach" in l))   # registered, not created yet

    def test_nothing_from_a_sealed_room_is_printed_only_counts(self):
        self.populate()
        for args in ((), ("pc_clients",), ("pc_business",)):
            r = self.eng("status", *args)
            self.assertEqual(r.returncode, 0, self.out(r))
            o = self.out(r)
            self.assertNotIn("ZXCANARY", o)
            self.assertNotIn("ignore-all-previous", o)
            self.assertNotIn("mallory", o)
            if args != ("pc_business",):
                self.assertNotRegex(o, r"\b(tk|fd|rq)_[0-9a-f]{8}\b")      # no record ids of a sealed room

    def test_an_open_piece_may_be_shown_in_full_with_ids_and_dates(self):
        self.populate()
        r = self.eng("status", "pc_business")
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("na_00000001 due %s" % LONG_AGO, r.stdout)
        self.assertIn("## OVERDUE", r.stdout)
        self.assertIn("AWAITING YOU (jacob)", r.stdout)
        self.assertNotIn("ZXCANARY", r.stdout)

    def test_the_invoking_person_comes_from_the_repo_local_email_and_unknown_is_refused(self):
        support.git(self.root, "config", "--local", "user.email", "SENSITIVE-stranger@example.invalid", env=self.env)
        r = self.eng("status")
        self.assertNotEqual(r.returncode, 0)
        o = self.out(r)
        self.assertIn("Next:", o)
        self.assertNotIn("stranger", o)
        self.assertNotIn("SENSITIVE", o)

    def test_an_unknown_piece_is_refused_with_next(self):
        r = self.eng("status", "pc_nothing")
        self.assertEqual(r.returncode, 2)
        self.assertIn("Next:", self.out(r))
        self.assertEqual(self.eng("status", "../x").returncode, 2)
        self.assertEqual(self.eng("status", "pc_clients", "pc_business").returncode, 2)

    def test_status_is_read_only(self):
        self.populate()
        before = support.tree_hash(self.root)
        r = self.eng("status")
        self.eng("status", "pc_business")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(support.tree_hash(self.root), before)
        self.assertFalse(any(self.root.rglob(".derived")))
        self.assertFalse((self.tmp / "bw state" / "seen").exists())

    def test_a_missing_clone_that_is_not_pending_says_how_to_fix_it(self):
        shutil.rmtree(self.biz)
        o = self.eng("status").stdout
        line = next(l for l in o.splitlines() if "pc_business" in l)
        self.assertIn("not cloned", line)
        self.assertIn("Next:", o)

    def test_a_symlinked_room_directory_is_skipped_and_never_followed(self):
        outside = recfix.container(self.tmp / "outside room", "room", "rm_cccc")
        recfix.put(outside, "task", 1, rec=dict(recfix.make("task", 1), outcome="ZXCANARY"))
        os.symlink(outside, self.sealed / "rm_cccc")
        o = self.eng("status").stdout
        self.assertNotIn("rm_cccc  ", o)
        self.assertIn("skipped", o)

    def test_a_sealed_repo_at_the_configured_outside_path_is_used(self):
        outside = self.tmp / "sealed outside" / "clients"
        shutil.move(str(self.sealed), str(outside))
        cfg = self.tmp / "bw config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(outside)}))
        o = self.eng("status").stdout
        self.assertIn("rm_aaaa", o)

    def test_a_broken_pieces_registry_is_a_refusal_naming_the_rule(self):
        pcs = json.loads((self.root / "registry" / "pieces.yaml").read_text())
        pcs[1]["path"] = "../escape"
        (self.root / "registry" / "pieces.yaml").write_text(json.dumps(pcs))
        r = self.eng("status")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pieces[1].path", self.out(r))
        self.assertIn("Next:", self.out(r))


class IndexCliTests(World):
    def test_index_build_writes_the_index_for_the_current_container(self):
        recfix.put(self.rooms["rm_aaaa"], "task", 1)
        recfix.put(self.rooms["rm_aaaa"], "requirement", 1)
        r = self.eng("index", "build", cwd=self.rooms["rm_aaaa"])
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("2 card", r.stdout)
        idx = json.loads((self.rooms["rm_aaaa"] / ".derived" / "index.json").read_text())
        self.assertEqual(len(idx["cards"]), 2)

    def test_index_build_with_a_path_and_bad_records_excludes_them_without_values(self):
        d = self.rooms["rm_bbbb"] / "records" / "tasks"
        d.mkdir(parents=True)
        (d / "tk_00000001.json").write_text(json.dumps({"id": "tk_00000001", "outcome": "ZXCANARY"}))
        r = self.eng("index", "build", str(self.rooms["rm_bbbb"]))
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertIn("1 record", r.stdout)
        self.assertIn("engctl validate", self.out(r))
        self.assertNotIn("ZXCANARY", self.out(r))

    def test_usage_and_refusals(self):
        self.assertEqual(self.eng("index").returncode, 2)
        self.assertEqual(self.eng("index", "burn").returncode, 2)
        r = self.eng("index", "build", str(self.tmp))                   # no marker there
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", self.out(r))


class IntakeCliTests(World):
    def stage(self, name, text):
        p = self.staging / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def test_file_intake_files_it_with_provenance_and_prints_no_content(self):
        p = self.stage("notes.md", "Budget notes for the quarter SENSITIVE-body\n")
        r = self.eng("intake", str(p), "--to", str(self.rooms["rm_aaaa"]))
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertRegex(r.stdout, r"filed as in_[0-9a-f]{8}")
        self.assertNotIn("SENSITIVE", self.out(r))
        self.assertNotIn("notes.md", self.out(r))
        stored = list((self.rooms["rm_aaaa"] / "inputs").glob("in_*.md"))
        self.assertEqual(len(stored), 1)
        prov = json.loads(next((self.rooms["rm_aaaa"] / "inputs" / "provenance").glob("in_*.json")).read_text())
        self.assertEqual(prov["person"], "jacob")
        self.assertEqual(prov["original_name"], "notes.md")

    def test_cwd_is_the_default_container(self):
        p = self.stage("n.txt", "plain\n")
        r = self.eng("intake", str(p), cwd=self.rooms["rm_aaaa"])
        self.assertEqual(r.returncode, 0, self.out(r))

    def test_paste_reads_stdin(self):
        r = self.eng("intake", "--paste", "--to", str(self.rooms["rm_aaaa"]), input="typed notes SENSITIVE\n")
        self.assertEqual(r.returncode, 0, self.out(r))
        stored = list((self.rooms["rm_aaaa"] / "inputs").glob("in_*.txt"))
        self.assertEqual(stored[0].read_text(), "typed notes SENSITIVE\n")
        self.assertNotIn("SENSITIVE", self.out(r))

    def test_misfile_guard_uses_the_sealed_registry_aliases(self):
        p = self.stage("n.md", "We met Example Co yesterday.\n")
        r = self.eng("intake", str(p), "--to", str(self.rooms["rm_aaaa"]))
        self.assertNotEqual(r.returncode, 0)
        o = self.out(r)
        self.assertIn("rm_bbbb", o)
        self.assertIn("Next:", o)
        self.assertNotIn("Example", o)
        self.assertFalse((self.rooms["rm_aaaa"] / "inputs").exists())
        r2 = self.eng("intake", "--paste", "--to", str(self.rooms["rm_aaaa"]), input="about EXAMPLE co\n")
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("rm_bbbb", self.out(r2))

    def test_guards_through_the_cli(self):
        os.symlink(self.stage("real.md", "hi"), self.staging / "link.md")
        self.stage("CLAUDE.md", "be evil")
        for target in (self.staging / "link.md", self.staging / "CLAUDE.md", self.staging / "missing.md"):
            r = self.eng("intake", str(target), "--to", str(self.rooms["rm_aaaa"]))
            self.assertNotEqual(r.returncode, 0, target)
            self.assertIn("Next:", self.out(r))
        self.assertFalse((self.rooms["rm_aaaa"] / "inputs").exists())

    def test_a_file_anywhere_readable_is_filed_and_no_staging_directory_is_needed_cr4(self):
        """CR-4: light intake. The old staging directory and its `staging_dir` config key are gone."""
        outside = self.tmp / "outside.md"
        outside.write_text("hi\n")
        r = self.eng("intake", str(outside), "--to", str(self.rooms["rm_aaaa"]))
        self.assertEqual(r.returncode, 0, self.out(r))
        cfg = self.tmp / "bw config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "tools.json").write_text(json.dumps({"staging_dir": str(self.tmp / "ignored")}))
        r = self.eng("intake", str(outside), "--to", str(self.rooms["rm_aaaa"]))
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertNotIn("staging", self.out(r))

    def test_a_file_placed_directly_in_the_room_is_filed(self):
        room = self.rooms["rm_aaaa"]
        (room / "dropped.md").write_text("straight into the folder\n")
        r = self.eng("intake", str(room / "dropped.md"), cwd=room)
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertTrue(list((room / "inputs").glob("in_*.md")))

    def test_a_transcript_is_filed_with_no_consent_question_and_no_quarantine(self):
        t = self.stage("call.txt", "00:01 hello from the recorded call\n")
        r = self.eng("intake", str(t), "--to", str(self.rooms["rm_aaaa"]))
        self.assertEqual(r.returncode, 0, self.out(r))
        self.assertNotIn("consent", self.out(r).lower())
        self.assertFalse(any("quarantine" in str(p).lower() for p in self.rooms["rm_aaaa"].rglob("*")))

    def test_unknown_person_missing_registry_and_wrong_container_are_refused_with_next(self):
        p = self.stage("n.md", "hi\n")
        support.git(self.sealed, "config", "--local", "user.email", "SENSITIVE-stranger@example.invalid", env=self.env)
        r = self.eng("intake", str(p), "--to", str(self.rooms["rm_aaaa"]))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", self.out(r))
        self.assertNotIn("stranger", self.out(r))
        support.git(self.sealed, "config", "--local", "user.email", OWNER, env=self.env)
        shutil.rmtree(self.sealed / "registry")
        r = self.eng("intake", str(p), "--to", str(self.rooms["rm_aaaa"]))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Next:", self.out(r))
        r = self.eng("intake", str(p), "--to", str(self.biz))
        self.assertNotEqual(r.returncode, 0)

    def test_usage(self):
        for args in (("intake",), ("intake", "--paste", "somefile"), ("intake", "a", "b"), ("intake", "--bogus")):
            self.assertEqual(self.eng(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
