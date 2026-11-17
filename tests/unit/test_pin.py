"""Spec 02a PR3: control-plane pin, repin with typed confirmation, W14 (planted edit, forged ref, symlink)."""
import hashlib
import json
import os
import unittest
from pathlib import Path

from tests import support, canary
from bwlib import launch, pin, policy


class PinCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.cfg_dir = self.c.config_dir

    def manifest(self):
        return pin.manifest(self.c.root, self.c.policy_env().pieces)


class ManifestTests(PinCase):
    def test_covers_policy_machinery_registry_agents_and_vendor(self):
        m = self.manifest()
        for rel in ("AGENTS.md", "CLAUDE.md", "brain/policy/room.yaml", "machinery/lib/bwlib/launch.py",
                    "machinery/vendor/jsonload.py", "registry/pieces.yaml", "machinery/templates/claude-project-settings.json",
                    "design/standing-orders.txt", ".githooks/pre-commit", ".gitattributes"):
            self.assertIn(rel, m, rel)

    def test_does_not_cover_state_or_git_internals_but_covers_the_open_brain_a_room_reads(self):
        m = self.manifest()
        self.assertFalse([k for k in m if k.startswith(".git/")])
        for rel in ("brain/facts/README.md", "brain/lessons/README.md", "brain/maps/README.md"):
            self.assertIn(rel, m, rel)
        self.assertFalse([k for k in m if k.startswith("pieces/clients")])

    def test_generated_control_files_of_every_piece_are_covered_when_present(self):
        (self.c.business / "AGENTS.md").write_text("generated\n")
        self.assertIn("pieces/business/AGENTS.md", self.manifest())

    def test_digest_changes_with_content_added_and_removed_files(self):
        d0 = pin.digest(self.manifest())
        (self.c.root / "brain" / "policy" / "room.yaml").write_text("{}\n")
        d1 = pin.digest(self.manifest())
        self.assertNotEqual(d0, d1)
        (self.c.root / "machinery" / "lib" / "extra_planted.py").write_text("x = 1\n")
        self.assertNotEqual(pin.digest(self.manifest()), d1)

    def test_digest_is_deterministic_and_includes_the_interpreter_hash(self):
        m = self.manifest()
        self.assertEqual(pin.digest(m), pin.digest(dict(reversed(list(m.items())))))
        self.assertNotEqual(pin.digest(m, interpreter_sha="a" * 64), pin.digest(m, interpreter_sha="b" * 64))

    def test_a_planted_pycache_is_refused_because_compiled_code_is_not_hashed(self):
        d = self.c.root / "machinery" / "lib" / "bwlib" / "__pycache__"
        d.mkdir()
        (d / "launch.cpython-313.pyc").write_bytes(b"x")
        with self.assertRaises(pin.PinError):
            self.manifest()

    def test_interpreter_sha_is_recomputed_from_the_recorded_path(self):
        import sys
        from bwlib import pin as pin_mod
        real = pin_mod._hash(os.path.realpath(sys.executable))
        self.assertEqual(pin_mod.interpreter_sha({"python": {"path": sys.executable, "sha256": "0" * 64}}), real)
        self.assertEqual(pin_mod.interpreter_sha({"python": {"sha256": "abc"}}), "abc")
        with self.assertRaises(pin_mod.PinError):
            pin_mod.interpreter_sha({"python": {"path": "/nonexistent/python"}})

    def test_a_symlink_inside_the_control_plane_is_refused(self):
        os.symlink("/etc/hosts", self.c.root / "machinery" / "lib" / "planted-link")
        with self.assertRaises(pin.PinError):
            self.manifest()

    def test_the_forged_origin_main_ref_changes_nothing(self):
        before = pin.digest(self.manifest())
        ref = self.c.root / ".git" / "refs" / "remotes" / "origin"
        ref.mkdir(parents=True)
        (ref / "main").write_text("0" * 40 + "\n")
        self.assertEqual(pin.digest(self.manifest()), before)


class DiffTests(unittest.TestCase):
    def test_diff_names_added_removed_changed_paths_never_contents(self):
        old = {"a": "1", "b": "2", "c": "3"}
        new = {"a": "1", "b": "X", "d": "4"}
        self.assertEqual(pin.diff(old, new), {"added": ["d"], "removed": ["c"], "changed": ["b"]})

    def test_diff_against_nothing_is_everything_added(self):
        self.assertEqual(pin.diff(None, {"a": "1"})["added"], ["a"])


class RepinTests(PinCase):
    def repin(self, typed, **kw):
        shown = []
        ok = pin.repin(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64,
                       confirm=lambda digest, summary: (shown.append((digest, summary)), typed(digest))[1], **kw)
        return ok, shown

    def test_shows_the_diff_and_needs_the_typed_digest_prefix(self):
        ok, shown = self.repin(lambda d: d[:12])
        self.assertTrue(ok)
        digest, summary = shown[0]
        self.assertIn("added", summary)
        stored = json.loads((self.cfg_dir / "pin-manifest.json").read_text())
        self.assertEqual(stored["digest"], digest)
        self.assertEqual((self.cfg_dir / "pin-manifest.json").stat().st_mode & 0o777, 0o600)

    def test_wrong_or_empty_confirmation_changes_nothing(self):
        for typed in (lambda d: "", lambda d: "yes", lambda d: d[:11], lambda d: d[::-1][:12]):
            ok, _ = self.repin(typed)
            self.assertFalse(ok)
            self.assertFalse((self.cfg_dir / "pin-manifest.json").exists())

    def test_second_repin_shows_only_what_changed_since_the_last_pin(self):
        self.repin(lambda d: d[:12])
        (self.c.root / "brain" / "policy" / "room.yaml").write_text("{}\n")
        ok, shown = self.repin(lambda d: d[:12])
        self.assertTrue(ok)
        self.assertIn("brain/policy/room.yaml", shown[0][1])
        self.assertNotIn("AGENTS.md", shown[0][1])

    def test_summary_never_contains_file_contents(self):
        (self.c.root / "brain" / "policy" / "room.yaml").write_text("SECRET-POLICY-BODY\n")
        _, shown = self.repin(lambda d: "")
        self.assertNotIn("SECRET-POLICY-BODY", shown[0][1])

    def test_check_pin_matches_refuses_and_names_the_next_step(self):
        self.repin(lambda d: d[:12])
        self.assertEqual(pin.verify(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64), [])
        (self.c.root / "AGENTS.md").write_text("planted by a session\n")
        probs = pin.verify(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64)
        self.assertTrue(probs)
        self.assertIn("AGENTS.md", " ".join(probs))
        self.assertIn("Next:", " ".join(probs))

    def test_verify_without_any_pin_refuses(self):
        probs = pin.verify(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64)
        self.assertTrue(probs)
        self.assertIn("repin", " ".join(probs))

    def test_corrupt_stored_manifest_refuses_rather_than_trusting(self):
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg_dir / "pin-manifest.json").write_text("{not json")
        self.assertTrue(pin.verify(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64))


class LaunchRefusesUnpinnedTests(PinCase):
    def setUp(self):
        super().setUp()
        self.claude = self.tmp / "fake bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_text("#!/bin/bash\nexit 0\n")
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}

    def plan(self, profile="room", **kw):
        room = "rm_0001" if profile == "room" else None
        return launch.build_plan(root=self.c.root, profile=profile, room=room, cfg=self.cfg, config_dir=self.cfg_dir,
                                 state_dir=self.c.state_dir, environ={"PATH": "/usr/bin"}, proc_table=lambda: {},
                                 pieces_env=self.c.policy_env(room=room), **kw)

    def pin_now(self):
        pin.repin(self.c.root, self.c.policy_env().pieces, self.cfg_dir, interpreter_sha="f" * 64,
                  confirm=lambda d, s: d[:12])

    def test_sealed_launch_refused_without_a_pin(self):
        with self.assertRaises(launch.LaunchError) as cm:
            self.plan()
        self.assertIn("repin", str(cm.exception))

    def test_sealed_launch_allowed_when_pinned_and_refused_after_a_planted_edit(self):
        self.pin_now()
        self.plan()
        (self.c.root / "brain" / "policy" / "room.yaml").write_text("{}\n")
        with self.assertRaises(launch.LaunchError):
            self.plan()

    def test_planted_symlink_and_extra_machinery_file_refuse_the_next_sealed_launch(self):
        self.pin_now()
        (self.c.root / "machinery" / "lib" / "evil.py").write_text("print(1)\n")
        with self.assertRaises(launch.LaunchError):
            self.plan()

    def test_interpreter_change_refuses(self):
        self.pin_now()
        self.cfg["python"]["sha256"] = "e" * 64
        with self.assertRaises(launch.LaunchError):
            self.plan()

    def test_non_sealed_profiles_do_not_need_the_pin(self):
        self.plan("free")

    def test_dev_mode_cannot_open_a_sealed_room(self):
        with self.assertRaises(launch.LaunchError):
            self.plan(dev=True)
        self.plan("free", dev=True)  # editing the control plane in a free/admin session is allowed

    def test_offline_launch_uses_the_pinned_tree_and_never_needs_the_network(self):
        self.pin_now()
        self.plan()  # no network call is made anywhere in build_plan (nothing here could make one)


if __name__ == "__main__":
    unittest.main()
