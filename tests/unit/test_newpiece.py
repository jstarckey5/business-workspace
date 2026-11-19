"""Spec 06 (W8): the new-piece script with a LOCAL BARE REPO as the remote and a fake gh. No network, no account."""
import json
import os
import shutil
import unittest
from pathlib import Path

from tests import support, canary
from tests.fakegh import FakeGh
from bwlib import newpiece, pieces, maps


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.root = self.c.root
        self.gh = FakeGh(self.tmp, self.c.env)
        self.typed = []
        self.pushed = []
        self.doctor_calls = []
        self.svc = newpiece.Services(
            gh=self.gh,
            git=lambda cwd, *args: support.git(cwd, *args, env=self.c.env, check=False),
            confirm=self.confirm,
            doctor=lambda: (self.doctor_calls.append(1), (0, "ok"))[1],
            push=lambda d, b: self.pushed.append((str(d), b)),
            remote_for=lambda repo: self.gh.remote_url(repo),
            owner="jstarckey5", salt=b"s" * 32, state_dir=self.c.state_dir, config_dir=self.c.config_dir)
        self.answer = None

    def confirm(self, lines, expected):
        self.typed.append((list(lines), expected))
        return self.answer(expected) if callable(self.answer) else bool(self.answer)

    def create(self, name="research", kind="open", **kw):
        kw.setdefault("purpose", "Market research notes")
        return newpiece.create(self.root, name, kind, self.svc, **kw)

    def registry(self):
        return json.loads((self.root / "registry" / "pieces.yaml").read_text())


class CreateOpenTests(Case):
    def test_happy_path_open_piece(self):
        self.answer = lambda expected: True
        r = self.create()
        self.assertEqual(r.piece["id"], "pc_research")
        self.assertEqual(r.piece["repo"], "bw-research")
        self.assertEqual(r.piece["kind"], "open")
        self.assertIs(r.piece["seal"], False)
        self.assertNotIn("b_prime", r.piece)
        # the repo exists, was created private, the clone exists with the identity and a skeleton branch
        self.assertTrue((self.root / "pieces" / "research" / ".git").exists())
        self.assertIn(["repo", "create", "jstarckey5/bw-research", "--private", "--add-readme",
                       "--description", "Business Workspace: Market research notes"], [c[:7] for c in self.gh.calls])
        self.assertEqual(self.pushed, [(str(self.root / "pieces" / "research"), "setup/skeleton")])
        # registered, mapped, impact-checked, doctor ran
        self.assertEqual([p["id"] for p in self.registry()][-1], "pc_research")
        self.assertEqual(pieces.validate(self.registry()), [])
        self.assertIn("- pc_research: kind=open repo=bw-research path=pieces/research seal=no",
                      (self.root / "brain" / "maps" / "PIECES.md").read_text())
        self.assertEqual(self.doctor_calls, [1])
        self.assertTrue((self.root / "docs" / "adr").glob("*-piece-research.md").__next__().exists())

    def test_skeleton_shared_and_kind_specific(self):
        self.answer = True
        self.create()
        sk = self.root / "pieces" / "research"
        for d in ("records", "inputs", "board", "handoffs", "notes", "lesson-candidates", "context"):
            self.assertTrue((sk / d).is_dir(), d)
        self.assertEqual(json.loads((sk / ".bw-piece.json").read_text()), {"kind": "open", "piece": "pc_research"})
        self.assertFalse((sk / "AGENTS.md").exists())          # generated per piece by spec 02b, never hand-made here
        r = support.git(sk, "log", "--oneline", "-3", env=self.c.env).stdout
        self.assertIn("skeleton", r)
        self.assertEqual(support.git(sk, "branch", "--show-current", env=self.c.env).stdout.strip(), "setup/skeleton")

    def test_main_is_never_pushed_only_the_skeleton_branch(self):
        self.answer = True
        self.create()
        refs = support.git(self.tmp, "--git-dir", str(self.gh.bare("bw-research")), "for-each-ref", "--format=%(refname)",
                           env=self.c.env).stdout.split()
        self.assertEqual(refs, ["refs/heads/main"])   # only the --add-readme commit; the script pushed via the seam, not git

    def test_impact_entry_and_card_stub(self):
        self.answer = True
        self.create()
        impact = (self.root / "brain" / "maps" / "CHANGE-IMPACT.md").read_text()
        self.assertIn("pc_research", impact)
        stub = next((self.root / "pieces" / "research" / "context" / "cards").glob("*.json"))
        card = json.loads(stub.read_text())
        self.assertEqual(card["piece"], "pc_research")
        self.assertFalse(card["sealed"])

    def test_maps_stay_consistent_after_creation(self):
        self.answer = True
        self.create()
        issues = maps.check(self.root, cfg={})
        self.assertEqual([i for i in issues if getattr(i, "level", "") == "fail" and "pc_research" in str(i)], [])


class CreateSealedTests(Case):
    def test_sealed_piece_gets_seal_rules_and_no_bprime(self):
        self.answer = True
        r = self.create("vault", "sealed", purpose="A second sealed repo")
        self.assertEqual(r.piece["kind"], "sealed-repo")
        self.assertIs(r.piece["seal"], True)
        self.assertNotIn("b_prime", r.piece)
        sk = self.root / "pieces" / "vault"
        self.assertTrue((sk / "registry" / "rooms").is_dir())
        self.assertEqual(json.loads((sk / ".bw-piece.json").read_text())["kind"], "sealed")
        self.assertTrue(r.piece["id"].startswith("pc_"))

    def test_open_pieces_do_not_get_seal_folders(self):
        self.answer = True
        self.create()
        self.assertFalse((self.root / "pieces" / "research" / "registry").exists())

    def test_sealed_repo_name_must_not_contain_a_client_alias(self):
        self.answer = True
        self.svc.identifiers = lambda: ["Canary Co 1"]
        with self.assertRaises(newpiece.NewPieceError):
            self.create("canary-co-1", "sealed")
        self.assertEqual(self.gh.calls, [])


class RefusalTests(Case):
    def assertNothingHappened(self, before_registry):
        self.assertEqual(self.registry(), before_registry)
        self.assertFalse((self.root / "pieces" / "research").exists())
        self.assertEqual(self.pushed, [])

    def test_wrong_github_owner_refused_before_anything(self):
        self.answer = True
        self.gh.login = "jstarcke5"
        before = self.registry()
        with self.assertRaises(newpiece.NewPieceError) as cm:
            self.create()
        self.assertIn("jstarckey5", str(cm.exception))
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["repo", "create"]])
        self.assertNothingHappened(before)

    def test_gh_failure_or_empty_answer_refused(self):
        self.answer = True
        for login in ("", None):
            self.gh.login = login
            with self.assertRaises(newpiece.NewPieceError):
                self.create()

    def test_confirmation_must_be_the_exact_typed_phrase(self):
        before = self.registry()
        self.answer = False
        with self.assertRaises(newpiece.NewPieceError) as cm:
            self.create()
        self.assertIn("confirm", str(cm.exception).lower())
        self.assertEqual(self.typed[0][1], "create bw-research")
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["repo", "create"]])
        self.assertNothingHappened(before)

    def test_no_confirm_service_means_refusal_not_a_default_yes(self):
        self.svc.confirm = None
        with self.assertRaises(newpiece.NewPieceError):
            self.create()
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["repo", "create"]])

    def test_name_collisions_registry_path_and_remote(self):
        self.answer = True
        for bad in ("business", "clients", "outreach"):
            with self.assertRaises(newpiece.NewPieceError):
                self.create(bad)
        (self.root / "pieces" / "research").mkdir()
        with self.assertRaises(newpiece.NewPieceError):
            self.create()
        (self.root / "pieces" / "research").rmdir()
        support.git(self.tmp, "init", "-q", "--bare", str(self.gh.bare("bw-research")), env=self.c.env)
        with self.assertRaises(newpiece.NewPieceError):
            self.create()
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["repo", "create"]])

    def test_bad_names_and_kinds_and_bprime_refused(self):
        self.answer = True
        for bad in ("", "A", "x", "../up", "a b", "a/b", "-lead", "UPPER", "a" * 40, "gh-auth", "main"):
            with self.assertRaises(newpiece.NewPieceError, msg=repr(bad)):
                self.create(bad)
        with self.assertRaises(newpiece.NewPieceError):
            self.create("research", "weird")

    def test_repo_that_came_out_public_or_with_extra_collaborators_is_flagged_and_not_registered(self):
        self.answer = True
        before = self.registry()
        self.gh.make_public = True
        with self.assertRaises(newpiece.NewPieceError) as cm:
            self.create()
        self.assertIn("private", str(cm.exception))
        self.assertEqual(self.registry(), before)
        self.gh.make_public = False
        self.gh.collaborators = ["jstarckey5", "someone-else"]
        self.setUp_remote_cleanup("bw-research")
        with self.assertRaises(newpiece.NewPieceError) as cm:
            self.create()
        self.assertIn("collaborator", str(cm.exception))
        self.assertEqual(self.registry(), before)

    def setUp_remote_cleanup(self, name):
        shutil.rmtree(self.gh.bare(name), ignore_errors=True)
        shutil.rmtree(self.root / "pieces" / "research", ignore_errors=True)

    def test_a_failure_midway_leaves_the_registry_unchanged(self):
        self.answer = True
        before = self.registry()
        self.svc.push = lambda d, b: (_ for _ in ()).throw(RuntimeError("push failed"))
        with self.assertRaises(newpiece.NewPieceError):
            self.create()
        self.assertEqual(self.registry(), before)

    def test_it_never_touches_main_or_other_owners(self):
        self.answer = True
        self.create()
        for call in self.gh.calls:
            self.assertNotIn("--public", call)
            if call[:2] == ["repo", "create"]:
                self.assertTrue(call[2].startswith("jstarckey5/"))


class SplitTests(Case):
    def setUp(self):
        super().setUp()
        self.answer = True

    def split(self, room="rm_0001", **kw):
        return newpiece.split_piece(self.root, room, self.svc, sealed_dir=self.c.sealed, **kw)

    def test_room_files_preserved_byte_for_byte_with_an_opaque_remote_name(self):
        src = self.c.sealed / "rm_0001"
        before = {str(p.relative_to(src)): p.read_bytes() for p in src.rglob("*") if p.is_file()}
        r = self.split()
        self.assertRegex(r.piece["repo"], r"^bw-r[0-9a-f]{8}$")
        self.assertNotIn("Canary", r.piece["repo"])
        dest = self.root / "pieces" / r.piece["path"].split("/")[-1]
        moved = dest / "rm_0001"                       # the sealed layout keeps room folders at the repo root
        after = {str(p.relative_to(moved)): p.read_bytes() for p in moved.rglob("*") if p.is_file()}
        self.assertEqual(after, before)
        self.assertEqual(r.piece["kind"], "sealed-repo")

    def test_old_repo_gets_a_tombstone_and_the_room_leaves_its_working_tree_on_a_branch(self):
        r = self.split()
        tomb = self.c.sealed / "tombstones" / "rm_0001.json"
        data = json.loads(tomb.read_text())
        self.assertEqual(data["room"], "rm_0001")
        self.assertEqual(data["moved_to"], r.piece["id"])
        self.assertNotIn("Canary", tomb.read_text())
        self.assertFalse((self.c.sealed / "rm_0001").exists())
        self.assertEqual(support.git(self.c.sealed, "branch", "--show-current", env=self.c.env).stdout.strip(),
                         "split/rm_0001")
        self.assertTrue((self.c.sealed / "rm_0002" / "notes.md").exists())     # the other room is untouched

    def test_confirmation_required_and_unknown_room_refused(self):
        self.answer = False
        with self.assertRaises(newpiece.NewPieceError):
            self.split()
        self.assertTrue((self.c.sealed / "rm_0001" / "notes.md").exists())
        self.answer = True
        for bad in ("rm_9999", "acme", "../rm_0001"):
            with self.assertRaises(newpiece.NewPieceError):
                self.split(bad)

    def test_registered_and_both_new_names_never_hold_the_alias(self):
        r = self.split()
        self.assertEqual(pieces.validate(self.registry()), [])
        text = (self.root / "registry" / "pieces.yaml").read_text() + (self.root / "brain" / "maps" / "PIECES.md").read_text()
        self.assertNotIn("Canary Co", text)


class RetireTests(Case):
    def make(self):
        self.answer = True
        self.create()
        self.typed.clear()

    def test_refuses_without_the_typed_confirmation(self):
        self.make()
        before = self.registry()
        self.answer = False
        with self.assertRaises(newpiece.NewPieceError):
            newpiece.retire_piece(self.root, "pc_research", self.svc)
        self.assertEqual(self.registry(), before)
        self.assertTrue((self.root / "pieces" / "research").exists())

    def test_retire_unregisters_tombstones_and_keeps_the_data_outside_the_repos(self):
        self.make()
        (self.root / "pieces" / "research" / "inputs" / "note.txt").write_text("keep me")
        self.answer = True
        r = newpiece.retire_piece(self.root, "pc_research", self.svc)
        self.assertNotIn("pc_research", [p["id"] for p in self.registry()])
        self.assertNotIn("pc_research", (self.root / "brain" / "maps" / "PIECES.md").read_text())
        self.assertFalse((self.root / "pieces" / "research").exists())
        kept = Path(r.moved_to) / "inputs" / "note.txt"
        self.assertEqual(kept.read_text(), "keep me")
        self.assertTrue(str(kept).startswith(str(self.c.state_dir)))
        tomb = next((self.root / "brain" / "tombstones").glob("pc_research*.json"))
        data = json.loads(tomb.read_text())
        self.assertEqual(data["piece"], "pc_research")
        self.assertNotIn("bw-research", tomb.read_text())          # only a salted hash of the repo name
        self.assertRegex(data["repo_hash"], r"^[0-9a-f]{64}$")
        self.assertIn("gh repo archive", r.runbook)
        self.assertFalse([c for c in self.gh.calls if c[0] == "repo" and c[1] in ("delete", "archive")])

    def test_the_three_core_pieces_cannot_be_retired_and_unknown_ids_refused(self):
        self.answer = True
        for pid in ("pc_clients", "pc_business", "pc_outreach", "pc_nope", "../x"):
            with self.assertRaises(newpiece.NewPieceError):
                newpiece.retire_piece(self.root, pid, self.svc)


class YesFlagTests(Case):
    """Owner decision 2026-11-18: no typed challenge on a terminal; the outward act (a GitHub repo) needs an explicit --yes."""

    def run_admin(self, *extra):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        from bwlib import adminpieces
        out, err = io.StringIO(), io.StringIO()
        from unittest import mock
        with redirect_stdout(out), redirect_stderr(err), mock.patch.object(adminpieces.paths, "tool_root", lambda: self.root):
            rc = adminpieces.run(["new-piece", "research", "--kind", "open", "--purpose", "Market research notes", *extra], services=self.svc)
        return rc, out.getvalue(), err.getvalue()

    def test_the_flag_is_accepted_and_is_not_an_unexpected_argument(self):
        self.answer = True
        rc, out, err = self.run_admin("--yes")
        self.assertEqual(rc, 0, err)
        self.assertIn("created pc_research", out)

    def test_without_the_flag_the_default_service_confirms_nothing_and_prints_what_it_would_do(self):
        """The real services' confirm is `bool(yes)`: it prints the lines and answers the flag."""
        import io
        from contextlib import redirect_stdout
        import inspect
        src = inspect.getsource(newpiece.default_services)
        self.assertIn("yes=False", src)
        self.assertNotIn("open_tty", src)
        self.assertNotIn("challenge", src)
        self.answer = False
        with self.assertRaises(newpiece.NewPieceError) as cm:
            self.create()
        self.assertIn("--yes", str(cm.exception))
        self.assertFalse([c for c in self.gh.calls if c[:2] == ["repo", "create"]])


class CliTests(unittest.TestCase):
    def test_admin_dispatch_names_exist(self):
        from bwlib import adminpieces
        self.assertEqual(set(adminpieces.TASKS), {"new-piece", "split-piece", "retire-piece"})


if __name__ == "__main__":
    unittest.main()
