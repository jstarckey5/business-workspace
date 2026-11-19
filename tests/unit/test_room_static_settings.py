"""Owner decision of 2026-11-18 (no terminal lock): a client room carries its OWN static Claude settings, so `cd <room> && claude`
(or the room folder opened in VS Code) is held by the room's deny rules and hooks with no `eng open`.

Two generated files (bwlib/roomsettings.py): the committed `.claude/settings.json` (one text for every room and clone) and this
machine's deny-only `.claude/settings.local.json`. Everything here is synthetic: a practice client made at test time in a temp
sealed repo, never a real room."""
import json
import os
import shutil
import stat
import subprocess
import sys
import unittest
from unittest import mock

from tests import support, roomfix
from bwlib import prelaunch, roomkit, roomnew, roomsettings

TPL = support.ROOT / "machinery" / "templates" / "claude-project-settings.json"


class World(roomfix.ClientWorld):
    """A practice-client world whose tool root can also build the room wall (the room policy and the registry are copied in)."""

    def __init__(self, tmp):
        super().__init__(tmp)
        shutil.copytree(support.ROOT / "brain" / "policy", self.root / "brain" / "policy", dirs_exist_ok=True)


class Base(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = World(self.tmp)
        p = mock.patch.dict(os.environ, {"BW_CONFIG_DIR": self.env["BW_CONFIG_DIR"], "BW_STATE_DIR": self.env["BW_STATE_DIR"],
                                         "HOME": self.env["HOME"]})
        p.start()
        self.addCleanup(p.stop)

    def room(self):
        return self.w.new_room()

    def local(self, room):
        return json.loads((room / ".claude" / "settings.local.json").read_text())["permissions"]["deny"]


class CommittedSettingsTests(Base):
    def test_the_committed_text_has_the_template_denies_the_relative_room_rules_and_both_hooks(self):
        s = json.loads(roomsettings.committed_text(TPL.read_text()))
        deny = s["permissions"]["deny"]
        for r in ("Bash(osascript:*)", "Bash(claude:*)", "Edit(./records/approvals/**)", "Edit(./records/runs/**)",
                  "Edit(./inputs/provenance/**)", "Edit(./inputs/raw/**)", "Edit(./records/fetch-log.jsonl)", "Edit(./CLAUDE.md)",
                  "Edit(./AGENTS.md)", "Edit(./.claude/**)", "Edit(./.bw-container.json)", "Edit(./.derived/STATUS.md)",
                  "Edit(./.git/config)", "Edit(**/CLAUDE.md)", "Edit(**/.claude/**)", "Bash(*.git/config*)"):
            self.assertIn(r, deny)
        self.assertEqual(sorted(s["hooks"]), ["Stop", "UserPromptSubmit"])
        self.assertNotIn("defaultMode", s["permissions"])          # a plain `claude` asks the person; `eng open` adds dontAsk
        self.assertNotIn("allow", s["permissions"])
        self.assertTrue(s["disableClaudeAiConnectors"])

    def test_every_in_room_rule_is_relative_to_the_room_folder(self):
        for r in json.loads(roomsettings.committed_text(TPL.read_text()))["permissions"]["deny"]:
            if r.startswith("Edit("):
                self.assertTrue(r.startswith(("Edit(./", "Edit(**/")), r)

    def test_the_committed_text_holds_no_absolute_path_so_it_is_the_same_in_every_clone(self):
        text = roomsettings.committed_text(TPL.read_text())
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn(os.path.expanduser("~"), text)
        self.assertNotIn("//", text.replace("://", ""))
        self.assertEqual(text, roomsettings.committed_text(TPL.read_text()))
        a, b = self.room(), self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(roomfix.fresh_names()), person="jacob",
                                                 git=support.GIT, env=self.w.env)
        self.assertEqual((a / ".claude" / "settings.json").read_bytes(), (self.w.sealed / b / ".claude" / "settings.json").read_bytes())

    def test_the_hooks_find_the_workspace_by_walking_up_and_fail_open(self):
        for event, script in roomsettings.SCRIPTS.items():
            cmd = roomsettings.hooks()[event][0]["hooks"][0]["command"]
            self.assertIn("machinery/hooks/%s" % script, cmd)
            self.assertTrue(cmd.rstrip().endswith("exit 0"), event)
            self.assertIn("[ -f", cmd)

    def test_a_hook_run_from_a_folder_with_no_workspace_above_it_exits_zero_and_prints_nothing(self):
        lone = self.tmp / "lone folder"
        lone.mkdir()
        for event in roomsettings.SCRIPTS:
            cmd = roomsettings.hooks()[event][0]["hooks"][0]["command"]
            r = subprocess.run(["/bin/bash", "-c", cmd], cwd=str(lone), env={"PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(lone)},
                               input="{}", capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""), event)

    def test_the_hook_found_from_inside_a_room_runs_the_real_script(self):
        """A fresh clone's shape: <workspace>/machinery/hooks/<script> above <workspace>/pieces/clients/rm_x. The probe script writes a
        marker; the command must reach it (a Python 3.13 is on this machine's list or the test is skipped)."""
        if not any(os.path.exists(p) for p in roomsettings.PYTHONS[:3]):
            self.skipTest("no python3.13 at a fixed path on this machine")
        ws = self.tmp / "workspace copy"
        hooks = ws / "machinery" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "stop_guard.py").write_text("import sys, pathlib\npathlib.Path(sys.argv[0]).with_name('ran').write_text('yes')\n")
        room = ws / "pieces" / "clients" / "rm_0a1b2c3d"
        room.mkdir(parents=True)
        cmd = roomsettings.hooks()["Stop"][0]["hooks"][0]["command"]
        r = subprocess.run(["/bin/bash", "-c", cmd], cwd=str(room), env={"PATH": "/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(room)},
                           input="{}", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((hooks / "ran").read_text(), "yes")

    def test_the_committed_file_is_in_the_scans_allow_list_for_a_room_path_only(self):
        from bwlib import controlfiles, scan
        allow = controlfiles.hashlist(support.ROOT)
        data = roomkit.baseline_files(support.ROOT)["settings.json"]
        self.assertEqual(scan.check_forbidden_name("rm_0a1b2c3d/.claude/settings.json", data, allow), [])
        for bad in (".claude/settings.json", "rm_0a1b2c3d/sub/.claude/settings.json", "other/.claude/settings.json"):
            self.assertTrue(scan.check_forbidden_name(bad, data, allow), bad)
        self.assertTrue(scan.check_forbidden_name("rm_0a1b2c3d/.claude/settings.json", data + b" ", allow))

    def test_the_hash_list_in_the_repo_is_current(self):
        from bwlib import controlfiles
        self.assertEqual(controlfiles.check_hashlist(support.ROOT), [])


class LocalSettingsTests(Base):
    def test_a_new_room_gets_the_machines_deny_only_rules_and_they_are_not_committed(self):
        room = self.room()
        f = room / ".claude" / "settings.local.json"
        self.assertTrue(f.is_file())
        self.assertEqual(roomsettings.local_problems(f.read_bytes()), [])
        tracked = support.git(self.w.sealed, "ls-files", env=self.w.env).stdout.split()
        self.assertNotIn("%s/.claude/settings.local.json" % room.name, tracked)
        self.assertEqual(support.git(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")
        self.assertIn(".claude/settings.local.json", (room / ".gitignore").read_text().splitlines())

    def test_it_denies_the_registry_rates_the_sealed_history_and_the_credential_folders_by_absolute_path(self):
        room = self.room()
        deny = self.local(room)
        sealed = os.path.realpath(str(self.w.sealed))
        home = os.path.realpath(self.env["HOME"])
        for want in ("Read(/%s/registry)" % sealed, "Read(/%s/registry/**)" % sealed, "Read(/%s/rates.yaml)" % sealed,
                     "Read(/%s/.git/**)" % sealed, "Read(/%s/.ssh/**)" % home, "Read(/%s/.aws/**)" % home,
                     "Edit(/%s/records/approvals/**)" % os.path.realpath(str(room))):
            self.assertIn(want, deny)

    def test_it_denies_every_other_room_and_never_its_own(self):
        a = self.room()
        b = self.w.sealed / self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(roomfix.fresh_names()), person="jacob",
                                                  git=support.GIT, env=self.w.env)
        real = lambda p: os.path.realpath(str(p))
        # b was made after a: a's file was REFRESHED to name it, and b's names a
        self.assertIn("Read(/%s/**)" % real(b), self.local(a))
        self.assertIn("Read(/%s/**)" % real(a), self.local(b))
        for me, other in ((a, b), (b, a)):
            text = "\n".join(self.local(me))
            self.assertNotIn("Read(/%s/**)" % real(me), self.local(me))
            self.assertNotIn("Read(/%s)" % real(me), self.local(me))
            self.assertIn(real(other), text)

    def test_the_file_equals_what_the_generator_renders_byte_for_byte_and_stays_equal_after_the_baseline_refresh(self):
        room = self.room()
        want = roomsettings.local_text(roomsettings.local_deny(self.w.root, room))
        f = room / ".claude" / "settings.local.json"
        self.assertEqual(f.read_text(), want)
        committed = (room / ".claude" / "settings.json").read_bytes()
        self.assertEqual(committed, roomkit.baseline_files(self.w.root)["settings.json"])
        self.assertTrue(roomkit.place_baseline(self.w.root, room))
        roomkit.place_instruction_files(self.w.root, room)
        self.assertEqual(f.read_text(), want)
        self.assertEqual((room / ".claude" / "settings.json").read_bytes(), committed)

    def test_the_baseline_refresh_restores_a_tampered_committed_file_and_rewrites_a_stale_local_one(self):
        room = self.room()
        (room / ".claude" / "settings.json").write_text('{"hooks": {}}')
        (room / ".claude" / "settings.local.json").write_text(roomsettings.local_text(["Read(/x)"]))
        roomkit.place_baseline(self.w.root, room)
        self.assertEqual((room / ".claude" / "settings.json").read_bytes(), roomkit.baseline_files(self.w.root)["settings.json"])
        self.assertEqual((room / ".claude" / "settings.local.json").read_text(),
                         roomsettings.local_text(roomsettings.local_deny(self.w.root, room)))

    def test_the_baseline_refresh_names_a_room_made_with_an_older_ignore_file_and_a_missing_local_file(self):
        room = self.room()
        (room / ".gitignore").write_text(".derived/\n")
        (room / ".claude" / "settings.local.json").unlink()
        roomkit.place_baseline(self.w.root, room)
        self.assertIn(roomsettings.LOCAL_IGNORE, (room / ".gitignore").read_text().splitlines())
        self.assertTrue((room / ".claude" / "settings.local.json").is_file())
        roomkit.place_baseline(self.w.root, room)                  # idempotent
        self.assertEqual((room / ".gitignore").read_text().count(roomsettings.LOCAL_IGNORE), 1)

    def test_a_machine_that_cannot_build_the_wall_writes_no_local_file_and_the_room_still_exists(self):
        shutil.rmtree(self.w.root / "brain" / "policy")
        room = self.room()
        self.assertFalse((room / ".claude" / "settings.local.json").exists())
        self.assertTrue((room / ".claude" / "settings.json").is_file())
        self.assertFalse(roomkit.place_baseline(self.w.root, room))

    def test_local_problems_accepts_only_deny_rules(self):
        ok = roomsettings.local_text(["Read(/a/b)", "Edit(/a/**)", "Bash(*x*)"])
        self.assertEqual(roomsettings.local_problems(ok.encode()), [])
        for bad in ('{"permissions": {"deny": [], "allow": ["Bash(*)"]}}', '{"hooks": {}}', '{"permissions": {"deny": ["WebFetch"]}}',
                    '{"permissions": {"deny": "Read(/x)"}}', '{"permissions": {"deny": [1]}}', '{"permissions": {"defaultMode": "x"}}',
                    '{"permissions": {"deny": []}, "env": {"A": "b"}}', "not json", "[]", '{"permissions": {"deny": ["Read(/x)\\nBash(*)"]}}'):
            self.assertTrue(roomsettings.local_problems(bad.encode()), bad)


class PrelaunchTests(Base):
    def check(self, room):
        return prelaunch.check_dir(room, TPL, expected=roomkit.baseline_files(self.w.root),
                                   room_files=roomkit.room_instruction_files(self.w.root))

    def test_a_new_room_with_both_files_passes(self):
        self.assertEqual(self.check(self.room()), [])

    def test_a_changed_committed_settings_file_is_refused(self):
        room = self.room()
        f = room / ".claude" / "settings.json"
        f.write_text(f.read_text().replace('"timeout": 10', '"timeout": 99'))
        probs = self.check(room)
        self.assertTrue(probs)
        self.assertIn("Next:", " ".join(probs))

    def test_a_planted_hook_or_allow_in_the_local_file_is_refused(self):
        room = self.room()
        f = room / ".claude" / "settings.local.json"
        for body in ({"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "touch x"}]}]}},
                     {"permissions": {"deny": [], "allow": ["Bash(*)"]}}, {"permissions": {"deny": ["Read(/a)"], "defaultMode": "bypass"}}):
            f.write_text(json.dumps(body))
            probs = self.check(room)
            self.assertTrue(probs, body)
            self.assertIn("settings.local.json", " ".join(probs))

    def test_a_symlinked_or_special_local_file_is_refused(self):
        room = self.room()
        f = room / ".claude" / "settings.local.json"
        f.unlink()
        target = self.tmp / "elsewhere.json"
        target.write_text(roomsettings.local_text([]))
        f.symlink_to(target)
        self.assertTrue(self.check(room))
        f.unlink()
        os.mkfifo(f)
        self.assertTrue(self.check(room))

    def test_a_room_without_the_local_file_passes(self):
        room = self.room()
        (room / ".claude" / "settings.local.json").unlink()
        self.assertEqual(self.check(room), [])

    def test_any_other_extra_file_in_the_rooms_claude_folder_is_still_refused(self):
        room = self.room()
        (room / ".claude" / "settings.local.json.bak").write_text("{}")
        self.assertTrue(self.check(room))


class ByHandSessionTests(unittest.TestCase):
    def test_the_permission_mode_warning_is_for_a_launched_room_only(self):
        from bwlib import hooks
        for rec, want in (({"profile": "room"}, True), ({"profile": "free"}, False), (None, False)):
            with mock.patch("bwlib.ctxhook.resolve_session", return_value=rec):
                self.assertIs(hooks._in_room({"cwd": "/x"}, "/s"), want, rec)

    def test_a_by_hand_start_in_a_room_gets_the_identifier_warning_but_no_mode_warning(self):
        from bwlib import hooks
        with mock.patch("bwlib.ctxhook.resolve_session", return_value=None):
            code, out = hooks.run("UserPromptSubmit", json.dumps({"prompt": "about Zorbulax Industries", "permission_mode": "default",
                                                                  "cwd": "/x"}), state_dir="/nonexistent-state", names_fn=lambda: ["zorbulaxindustries"],
                                  context_fn=lambda e, s: None)
        self.assertEqual(code, 0)
        self.assertIn("restricted identifier", out)
        self.assertNotIn("permission mode", out)


# A stand-in for `claude` that does what matters here: it is started IN the room folder, reads the project settings from its own
# working folder (`.claude/settings.json` and `.claude/settings.local.json`) and reports them, with a small matcher for the deny
# rules (a path rule `Read(/abs/**)` or `Read(/abs)`) over the paths it is asked about. It never reads the paths themselves.
FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
cwd = os.getcwd()
def load(name):
    p = os.path.join(cwd, ".claude", name)
    return json.load(open(p)) if os.path.isfile(p) else None
shared, local = load("settings.json"), load("settings.local.json")
deny = []
for s in (shared, local):
    if s:
        deny += s.get("permissions", {}).get("deny", [])
def denied(tool, path):
    path = os.path.realpath(path)
    for r in deny:
        if not r.startswith(tool + "(//"):
            continue
        pat = r[len(tool) + 1:-1][1:]
        if pat.endswith("/**"):
            if path == pat[:-3] or path.startswith(pat[:-3] + "/"):
                return True
        elif path == pat:
            return True
    return False
print(json.dumps({"cwd": os.path.realpath(cwd), "shared": shared is not None, "local": local is not None,
                  "hooks": sorted((shared or {}).get("hooks", {})),
                  "denied": {p: denied("Read", p) for p in sys.argv[1:]}}))
'''


class FakeClaudeSessionTests(Base):
    def test_a_session_started_in_the_room_folder_gets_the_static_settings_and_the_rules_deny_the_other_rooms_and_the_registry(self):
        a = self.room()
        b = self.w.sealed / self.w.roomnew.create(self.w.root, self.w.sealed, roomfix.answers(roomfix.fresh_names()), person="jacob",
                                                  git=support.GIT, env=self.w.env)
        fake = self.tmp / "bin" / "claude"
        fake.parent.mkdir()
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        own_input = a / "inputs" / "summaries" / "x.md"
        own_input.write_text("own\n")
        probe = [str(self.w.sealed / "registry" / "rooms"), str(self.w.sealed / "registry" / "rooms" / ("%s.yaml" % a.name)),
                 str(self.w.sealed / "rates.yaml"), str(b / "records" / "tasks" / "t.md"), str(b), str(own_input), str(a / "records")]
        r = subprocess.run([sys.executable, "-I", str(fake)] + probe, cwd=str(a), env={"PATH": "/usr/bin:/bin"}, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual((got["shared"], got["local"], got["hooks"]), (True, True, ["Stop", "UserPromptSubmit"]))
        self.assertEqual(got["cwd"], os.path.realpath(str(a)))
        d = got["denied"]
        self.assertTrue(d[probe[0]] and d[probe[1]] and d[probe[2]], "the registry and rates are denied")
        self.assertTrue(d[probe[3]] and d[probe[4]], "another room is denied")
        self.assertFalse(d[probe[5]] or d[probe[6]], "the room's own files are not")
        # the file the session read is exactly what the generator renders, and still is after the baseline refresh
        committed = roomkit.baseline_files(self.w.root)["settings.json"]
        self.assertEqual((a / ".claude" / "settings.json").read_bytes(), committed)
        local = roomsettings.local_text(roomsettings.local_deny(self.w.root, a)).encode()
        self.assertEqual((a / ".claude" / "settings.local.json").read_bytes(), local)
        roomkit.place_baseline(self.w.root, a)
        roomkit.place_instruction_files(self.w.root, a)
        self.assertEqual((a / ".claude" / "settings.json").read_bytes(), committed)
        self.assertEqual((a / ".claude" / "settings.local.json").read_bytes(), local)
        self.assertEqual((a / "CLAUDE.md").read_text(), "@AGENTS.md\n")


if __name__ == "__main__":
    unittest.main()
