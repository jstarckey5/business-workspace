"""Spec 04b PR 3: the doctor items. A marker proof for EVERY hook (pre-commit, pre-merge-commit, pre-push, UserPromptSubmit,
Stop) and a crash-policy proof for Stop; the git transport identity; the `gh` usernames; the collaborator list (REPORT-ONLY,
per repo, GitHub remotes only); agent sessions not opened by the launcher; maintenance and backup status; launcher sessions
that ended without a close. Fixtures only: a fake `gh`, local bare remotes, a throwaway state directory."""
import json
import os
import re
import unittest
from pathlib import Path

from tests import support
from tests.integration.test_doctor import DoctorCase
from bwlib import doctor, procs

TOKEN_LINE = "gh" + "o_" + "FAKE0TOKEN0VALUE0DO0NOT0PRINT0ME0123456"

FAKE_GH = """#!/bin/bash
# fake gh for doctor tests. Writes every call to $FAKE_GH_LOG when set. Never prints a real token.
[ -n "${FAKE_GH_LOG:-}" ] && echo "$*" >> "$FAKE_GH_LOG"
case "$1 $2" in
  "api user")
    case "$*" in
      *.login*) echo "${FAKE_GH_LOGIN-jstarckey5}"; exit 0;;
      *.id*) echo 4242; exit 0;;
    esac;;
  "auth status")
    [ -n "${FAKE_GH_AUTH_FAIL:-}" ] && { echo "You are not logged in" >&2; exit 1; }
    cat <<'EOT'
github.com
  ✓ Logged in to github.com account ${ACTIVE} (keyring)
  - Active account: true
  - Git operations protocol: https
  - Token: ${TOKEN}
  ✓ Logged in to github.com account ${OTHER} (keyring)
  - Active account: false
  - Token: ${TOKEN}
EOT
    exit 0;;
esac
case "$1" in
  api)
    case "$2" in
      repos/*/collaborators) echo "${FAKE_GH_COLLABS-jstarckey5}"; exit 0;;
    esac;;
esac
echo "fake gh: unsupported: $*" >&2
exit 1
"""


def make_gh(dirpath, active="jstarckey5", other="otheraccount"):
    d = Path(dirpath)
    d.mkdir(parents=True, exist_ok=True)
    f = d / "gh"
    f.write_text(FAKE_GH.replace("${ACTIVE}", active).replace("${OTHER}", other).replace("${TOKEN}", TOKEN_LINE))
    f.chmod(0o755)
    return f


class DoctorBase(DoctorCase):
    def doctor_out(self, *args, env=None):
        r = self.doctor(*args, env=env)
        return r, r.stdout + r.stderr

    def hooks_dir(self):
        return self.root / ".githooks"


class HookProofTests(DoctorBase):
    def test_every_hook_is_proved_by_its_own_marker_and_blocks_what_it_must(self):
        self.provision()
        r, out = self.doctor_out()
        self.assertEqual(r.returncode, 0, out)
        for line in ("pre-commit hook fired", "pre-commit hook blocked a planted secret",
                     "pre-merge-commit hook fired", "pre-merge-commit hook blocked a planted secret",
                     "pre-push hook fired", "pre-push hook blocked a planted secret",
                     "UserPromptSubmit hook fired", "Stop hook fired",
                     "Stop crash policy: exit 0 and a BLOCKED record"):
            self.assertIn(line, out)
        self.assertNotIn("FAIL", out)

    def test_the_marker_list_the_doctor_proves_equals_the_hook_inventory_doc(self):
        text = (support.ROOT / "docs" / "hooks.md").read_text()
        for marker in doctor.HOOK_MARKERS:
            self.assertIn("`%s fired`" % marker, text, marker)

    def test_a_git_hook_that_never_fires_fails_the_proof_by_name(self):
        for name in ("pre-merge-commit", "pre-push"):
            self.provision()
            hook = self.hooks_dir() / name
            original = hook.read_text()
            hook.write_text("#!/bin/bash\nexit 0\n")
            hook.chmod(0o755)
            r, out = self.doctor_out()
            hook.write_text(original)
            hook.chmod(0o755)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertRegex(out, r"FAIL %s hook did not fire" % re.escape(name))

    def test_a_git_hook_that_fires_but_never_blocks_fails_the_proof(self):
        for name in ("pre-merge-commit", "pre-push"):
            self.provision()
            hook = self.hooks_dir() / name
            original = hook.read_text()
            hook.write_text("#!/bin/bash\n[ -n \"${BW_HOOK_MARKER:-}\" ] && echo '%s fired' >> \"$BW_HOOK_MARKER\"\nexit 0\n" % name)
            hook.chmod(0o755)
            r, out = self.doctor_out()
            hook.write_text(original)
            hook.chmod(0o755)
            self.assertNotEqual(r.returncode, 0, name)
            self.assertIn("FAIL %s hook did NOT block a planted secret" % name, out)

    def test_a_missing_or_non_executable_git_hook_fails_the_static_check(self):
        self.provision()
        (self.hooks_dir() / "pre-push").chmod(0o644)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(".githooks/pre-push is missing or not executable", out)

    def test_an_agent_hook_whose_script_is_gone_fails_with_a_next_line(self):
        self.provision()
        (self.root / "machinery" / "hooks" / "prompt_warn.py").unlink()
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL UserPromptSubmit hook did not fire", out)
        self.assertIn("Next:", out)

    def test_an_agent_hook_that_does_nothing_fails_and_so_does_a_stop_hook_with_no_crash_record(self):
        self.provision()
        (self.root / "machinery" / "hooks" / "stop_guard.py").write_text("import sys\nsys.exit(0)\n")
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL Stop hook did not fire", out)

    def test_the_proof_runs_with_a_throwaway_state_dir_and_leaves_no_trace_in_the_real_one(self):
        self.provision()
        def files():
            return sorted(str(p.relative_to(self.state)) for p in self.state.rglob("*") if p.is_file()) if self.state.exists() else []
        before = files()
        self.doctor()
        self.assertFalse((self.state / "hooks" / "blocked.jsonl").exists())
        # the one thing a doctor run leaves is its own date for the weekly reminder (spec 11): `ops.json`, and nothing the proof made
        self.assertEqual([f for f in files() if f not in before], ["ops.json"])
        self.assertEqual(list(json.loads((self.state / "ops.json").read_text())), ["doctor"])

    def test_the_scratch_directories_are_removed(self):
        self.provision()
        import tempfile
        before = {p.name for p in Path(tempfile.gettempdir()).glob("bw doctor *")}
        self.doctor()
        self.assertEqual({p.name for p in Path(tempfile.gettempdir()).glob("bw doctor *")}, before)


class TransportIdentityTests(DoctorBase):
    def set_origin(self, repo, url):
        r = support.git(repo, "remote", "get-url", "origin", env=self.env, check=False)
        support.git(repo, "remote", "set-url" if r.returncode == 0 else "add", "origin", url, env=self.env)

    def test_a_plain_github_url_of_the_owner_passes_and_a_file_remote_is_skipped_not_failed(self):
        self.provision()
        self.set_origin(self.root, "git@github.com:jstarckey5/business-workspace.git")
        r, out = self.doctor_out()
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("transport identity in the main repo: origin is a plain GitHub URL of jstarckey5", out)
        self.set_origin(self.root, str(self.tmp / "some.git"))
        r, out = self.doctor_out()
        self.assertIn("not a GitHub URL (a local or file remote): the transport identity is not checked", out)
        self.assertEqual(r.returncode, 0, out)

    def test_a_github_url_of_someone_else_fails(self):
        self.provision()
        for url in ("https://github.com/someone-else/business-workspace.git", "https://example.com/jstarckey5/x.git",
                    "https://github.com/jstarckey5/a/b.git"):
            self.set_origin(self.root, url)
            r, out = self.doctor_out()
            self.assertNotEqual(r.returncode, 0, url)
            self.assertIn("FAIL transport identity in the main repo", out)

    def test_a_rewritten_push_url_fails_unless_the_machine_says_it_is_intended(self):
        self.provision()
        self.set_origin(self.root, "https://github.com/jstarckey5/business-workspace.git")
        # a rewrite WITHIN the owner's account (https to ssh): a rewrite, but not another account's
        support.git(self.root, "config", "--local", "url.git@github.com:jstarckey5/.insteadOf",
                    "https://github.com/jstarckey5/", env=self.env)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("push URL is rewritten", out)
        self.allow_rewrites()
        r, out = self.doctor_out()
        self.assertEqual(r.returncode, 0, out)

    def test_a_rewrite_to_another_account_fails_and_declaring_it_intended_does_not_help(self):
        self.provision()
        self.set_origin(self.root, "https://github.com/jstarckey5/business-workspace.git")
        support.git(self.root, "config", "--local", "url.https://github.com/other/.insteadOf",
                    "https://github.com/jstarckey5/", env=self.env)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.allow_rewrites()
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("another GitHub account", out)

    def test_a_separate_push_url_is_a_rewrite_too(self):
        self.provision()
        self.set_origin(self.root, "https://github.com/jstarckey5/business-workspace.git")
        support.git(self.root, "config", "--local", "remote.origin.pushurl", "https://github.com/jstarckey5/x.git", env=self.env)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("push URL is rewritten", out)
        support.git(self.root, "config", "--local", "remote.origin.pushurl", "https://github.com/other/x.git", env=self.env)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("another GitHub account", out)

    def add_pushurl(self, repo, url):
        support.git(repo, "config", "--local", "--add", "remote.origin.pushurl", url, env=self.env)

    def allow_rewrites(self):
        t = json.loads((self.cfg / "tools.json").read_text())
        t["push_url_rewrite_ok"] = True
        (self.cfg / "tools.json").write_text(json.dumps(t))

    def test_a_second_push_url_of_another_account_fails_even_when_the_first_is_the_owners(self):
        """Minor 2 of the cold review: `git remote get-url --push` shows only the FIRST push URL, but git pushes to ALL of them.
        Two push URLs, the first the owner's and the second another account's, used to read OK."""
        self.provision()
        good = "https://github.com/jstarckey5/business-workspace.git"
        self.set_origin(self.root, good)
        self.add_pushurl(self.root, good)
        self.add_pushurl(self.root, "https://github.com/jstarcke5/business-workspace.git")
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("FAIL transport identity in the main repo", out)
        self.assertNotIn("OK   transport identity in the main repo", out)

    def test_another_accounts_push_url_still_fails_when_rewrites_are_declared_intended(self):
        self.provision()
        good = "https://github.com/jstarckey5/business-workspace.git"
        self.set_origin(self.root, good)
        self.add_pushurl(self.root, good)
        self.add_pushurl(self.root, "https://github.com/jstarcke5/business-workspace.git")
        self.allow_rewrites()
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("another GitHub account", out)

    def test_a_push_url_that_is_not_github_fails_when_rewrites_are_declared_intended(self):
        self.provision()
        good = "https://github.com/jstarckey5/business-workspace.git"
        self.set_origin(self.root, good)
        self.add_pushurl(self.root, good)
        self.add_pushurl(self.root, str(self.tmp / "mirror.git"))
        self.allow_rewrites()
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)

    def test_two_push_urls_of_the_owner_need_the_machines_explicit_say_so(self):
        self.provision()
        good = "https://github.com/jstarckey5/business-workspace.git"
        self.set_origin(self.root, good)
        self.add_pushurl(self.root, good)
        self.add_pushurl(self.root, "https://github.com/jstarckey5/business-workspace-mirror.git")
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)                       # more than one push URL is a rewrite unless declared
        self.assertIn("push URL is rewritten", out)
        self.allow_rewrites()
        r, out = self.doctor_out()
        self.assertEqual(r.returncode, 0, out)

    def test_a_second_fetch_url_is_not_trusted_either(self):
        self.provision()
        good = "https://github.com/jstarckey5/business-workspace.git"
        self.set_origin(self.root, good)
        support.git(self.root, "config", "--local", "--add", "remote.origin.url",
                    "https://github.com/jstarcke5/business-workspace.git", env=self.env)
        r, out = self.doctor_out()
        self.assertNotEqual(r.returncode, 0)

    def test_no_origin_is_info_only(self):
        self.provision()
        r, out = self.doctor_out()
        self.assertIn("has no origin remote", out)
        self.assertEqual(r.returncode, 0, out)


class GhAccountTests(DoctorBase):
    def with_gh(self, **kw):
        self.provision()
        gh = make_gh(self.tmp / "gh bin", **kw)
        t = json.loads((self.cfg / "tools.json").read_text())
        t["gh"]["path"] = str(gh)
        (self.cfg / "tools.json").write_text(json.dumps(t))
        return gh

    def test_online_reads_the_accounts_records_the_usernames_and_never_prints_a_token(self):
        self.with_gh()
        r, out = self.doctor_out("--online")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("GitHub accounts logged in here: jstarckey5 (active), otheraccount", out)
        self.assertIn("never push, create repos or share as an account other than jstarckey5", out)
        self.assertNotIn(TOKEN_LINE, out)
        self.assertNotIn("Token", out)
        rec = json.loads((self.state / "gh-accounts.json").read_text())
        self.assertEqual(rec["active"], "jstarckey5")
        self.assertEqual(rec["accounts"], ["jstarckey5", "otheraccount"])
        self.assertNotIn(TOKEN_LINE, json.dumps(rec))
        self.assertEqual(os.stat(self.state / "gh-accounts.json").st_mode & 0o777, 0o600)

    def test_the_wrong_active_account_fails_and_the_doctor_never_switches(self):
        self.with_gh(active="otheraccount", other="jstarckey5")
        log = self.tmp / "gh log"
        r, out = self.doctor_out("--online", env={"FAKE_GH_LOG": str(log), "FAKE_GH_LOGIN": "otheraccount"})
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("active GitHub account is not jstarckey5", out)
        self.assertNotIn("switch", log.read_text())
        self.assertNotIn("setup-git", log.read_text())

    def test_gh_that_cannot_answer_is_a_warning_for_the_account_list_not_a_crash(self):
        self.with_gh()
        r, out = self.doctor_out("--online", env={"FAKE_GH_AUTH_FAIL": "1"})
        self.assertIn("WARN the GitHub account list could not be read", out)
        self.assertEqual(r.returncode, 0, out)

    def test_without_online_gh_is_not_called_for_accounts(self):
        self.with_gh()
        log = self.tmp / "gh log"
        r, out = self.doctor_out(env={"FAKE_GH_LOG": str(log)})
        self.assertFalse(log.exists())
        self.assertIn("GitHub accounts were not read (run eng doctor --online)", out)


class CollaboratorTests(DoctorBase):
    """REPORT-ONLY for collaborators (specs/NEXT.md N-1): a mismatch is a WARN, never a FAIL, and file remotes make no
    GitHub call."""

    def setUp(self):
        super().setUp()
        self.provision()
        gh = make_gh(self.tmp / "gh bin")
        t = json.loads((self.cfg / "tools.json").read_text())
        t["gh"]["path"] = str(gh)
        self.t = t
        self.log = self.tmp / "gh log"
        support.git(self.root, "remote", "add", "origin", "https://github.com/jstarckey5/business-workspace.git", env=self.env)

    def save(self, **kw):
        self.t.update(kw)
        (self.cfg / "tools.json").write_text(json.dumps(self.t))

    def test_a_second_collaborator_where_one_is_expected_is_reported_not_failed(self):
        self.save(expected_collaborators=1)
        r, out = self.doctor_out("--online", env={"FAKE_GH_COLLABS": "jstarckey5 jakepilly", "FAKE_GH_LOG": str(self.log)})
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("WARN business-workspace has 2 collaborator(s) on GitHub but this machine expects 1 (report only, nothing blocked)", out)

    def test_the_per_repo_map_makes_the_main_repo_two_and_the_same_list_is_fine(self):
        self.save(expected_collaborators={"business-workspace": 2, "*": 1})
        r, out = self.doctor_out("--online", env={"FAKE_GH_COLLABS": "jstarckey5 jakepilly"})
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("OK   business-workspace has the 2 collaborator(s) this machine expects", out)

    def test_without_online_nothing_is_asked_and_a_file_remote_is_skipped(self):
        r, out = self.doctor_out(env={"FAKE_GH_LOG": str(self.log)})
        self.assertFalse(self.log.exists())
        support.git(self.root, "remote", "set-url", "origin", str(self.tmp / "local.git"), env=self.env)
        r, out = self.doctor_out("--online", env={"FAKE_GH_LOG": str(self.log)})
        self.assertNotIn("collaborators", self.log.read_text() if self.log.exists() else "")

    def test_a_gh_that_cannot_list_them_is_a_note_not_a_failure(self):
        gh = self.tmp / "silent gh"
        gh.write_text("#!/bin/bash\n[ \"$1 $2\" = \"api user\" ] && { echo jstarckey5; exit 0; }\nexit 1\n")
        gh.chmod(0o755)
        self.t["gh"]["path"] = str(gh)
        self.save()
        r, out = self.doctor_out("--online")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("collaborator list for business-workspace not checked", out)


class SessionsAndMaintenanceTests(DoctorBase):
    def test_agent_processes_not_opened_by_the_launcher_are_listed_as_information_and_a_client_room_is_named(self):
        tbl = {10: (1, "launchd"), 20: (10, "zsh"), 30: (20, "claude"), 40: (20, "codex"), 50: (30, "claude"),
               60: (20, "claude")}
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={60: "1.000000"})
        text = rep.text()
        self.assertIn("INFO 4 agent process(es) were not opened by the launcher", text)
        self.assertIn("30", text)
        self.assertIn("client room", text)
        self.assertNotIn("WARN", text)                                # CR-23: a plain tab is normal, not a warning
        self.assertNotIn("guarantee", text)
        self.assertFalse(rep.failed)

    def test_an_agent_with_an_innocent_process_name_is_listed_through_its_executable_identity(self):
        """Minor 12: p_comm is the resolved file's name (`sleep`, `2.1.287`, `node`): the identity says `claude`."""
        tbl = {10: (1, "launchd"), 20: (10, "zsh"), 30: (20, "2.1.287"), 40: (20, "node"), 50: (20, "vim"),
               60: (20, "claude")}
        asked = []

        def idents(pids):
            asked.extend(pids)
            return {30: ["2.1.287", "claude"], 40: ["node", "claude"]}
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={}, idents_fn=idents)
        text = rep.text()
        self.assertIn("INFO 3 agent process(es) were not opened by the launcher (pids 30 40 60)", text)
        self.assertNotIn(" 50", text)                                # `vim` is not an agent
        self.assertNotIn(60, asked)                                  # already named like an agent: nothing more to read
        self.assertEqual(sorted(asked), [10, 20, 30, 40, 50])

    def test_a_launcher_session_found_by_identity_and_its_descendants_are_still_not_stray(self):
        from bwlib import sessions
        sessions.register(self.state, "room", web=False, pid=30, start="1.000000", cwd="/w")
        tbl = {10: (1, "launchd"), 30: (10, "2.1.287"), 50: (30, "node")}
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={30: "1.000000"},
                                    idents_fn=lambda pids: {30: ["claude"], 50: ["claude"]})
        self.assertIn("OK   every agent process found was opened by the launcher", rep.text())

    def test_an_identity_reader_that_fails_falls_back_to_names_with_a_note_not_a_failure(self):
        tbl = {10: (1, "launchd"), 20: (10, "claude"), 30: (10, "2.1.287")}

        def boom(pids):
            raise OSError("denied")
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={}, idents_fn=boom)
        text = rep.text()
        self.assertIn("INFO 1 agent process(es)", text)
        self.assertIn("names only", text)
        self.assertFalse(rep.failed)

    def test_a_real_process_started_through_a_symlink_named_claude_is_listed(self):
        import signal
        import subprocess
        import tempfile
        import time
        try:
            procs.table()
        except OSError as e:
            self.skipTest("the process table cannot be read here (%s)" % e)
        d = Path(tempfile.mkdtemp(prefix="bw agent "))
        self.addCleanup(__import__("shutil").rmtree, d, True)
        link = d / "claude"
        link.symlink_to("/bin/sleep")
        p = subprocess.Popen([str(link), "30"])
        self.addCleanup(lambda: (p.send_signal(signal.SIGKILL), p.wait()))
        time.sleep(0.4)
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state)               # the REAL table and the real identities
        self.assertRegex(rep.text(), r"\b%d\b" % p.pid)

    def test_a_launcher_session_and_everything_under_it_is_not_listed(self):
        from bwlib import sessions
        sessions.register(self.state, "room", web=False, pid=30, start="1.000000", cwd="/w")
        tbl = {10: (1, "launchd"), 30: (10, "claude"), 50: (30, "claude"), 70: (50, "node")}
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={30: "1.000000"})
        self.assertIn("OK   every agent process found was opened by the launcher", rep.text())

    def test_a_stale_registration_for_a_reused_pid_does_not_count_as_launcher_opened(self):
        from bwlib import sessions
        sessions.register(self.state, "room", web=False, pid=30, start="1.000000", cwd="/w")
        tbl = {10: (1, "launchd"), 30: (10, "claude")}
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=tbl, starts={30: "9.000000"})   # same pid, different start time
        self.assertIn("INFO 1 agent process(es)", rep.text())

    def test_the_check_is_read_only_it_does_not_retire_or_delete_session_files(self):
        from bwlib import sessions
        sessions.register(self.state, "room", web=False, pid=999995, start="1.000000", cwd="/w")
        before = support.tree_hash(self.state)
        doctor.check_agent_sessions(doctor.Report(), self.state, tbl={}, starts={})
        self.assertEqual(support.tree_hash(self.state), before)

    def test_an_unreadable_process_table_is_info_not_a_failure(self):
        def boom():
            raise OSError("no table")
        rep = doctor.Report()
        doctor.check_agent_sessions(rep, self.state, tbl=None, table_fn=boom, starts={})
        self.assertIn("INFO the process table could not be read", rep.text())
        self.assertFalse(rep.failed)

    def test_launcher_sessions_that_ended_without_a_close_are_reported(self):
        from bwlib import sessions
        sessions.register(self.state, "room", web=False, pid=999996, start="1.000000", cwd="/w")
        sessions.live(self.state, lambda: {})                   # the launcher's own cleanup moves it to unclosed/
        rep = doctor.Report()
        doctor.check_unclosed(rep, self.state)
        self.assertIn("1 launcher session(s) ended without eng close", rep.text())
        self.assertIn("Next: eng open", rep.text())

    def test_maintenance_due_and_backup_status_are_shown(self):
        from bwlib import maintenance, clock
        import datetime as dt
        self.state.mkdir(parents=True, exist_ok=True)
        rep = doctor.Report()
        doctor.check_maintenance(rep, self.state, today=dt.date(2026, 12, 1))
        self.assertIn("WARN maintenance: weekly audit never run", rep.text())
        self.assertIn("INFO backup: none verified yet", rep.text())
        maintenance.record_audit(self.state, dt.date(2026, 12, 1), fails=0, warns=0)
        (self.state / "backup.json").write_text(json.dumps({"verified": "2026-11-28"}))
        rep = doctor.Report()
        doctor.check_maintenance(rep, self.state, today=dt.date(2026, 12, 1))
        self.assertIn("OK   maintenance: weekly audit ok", rep.text())
        self.assertIn("OK   backup: last verified 2026-11-28 (3 days ago)", rep.text())
        rep = doctor.Report()
        doctor.check_maintenance(rep, self.state, today=dt.date(2026, 12, 20))
        self.assertIn("WARN backup: last verified 2026-11-28 (22 days ago)", rep.text())
        self.assertIn("Next:", rep.text())
        self.assertFalse(rep.failed)

    def test_a_hostile_backup_file_reads_as_none_verified(self):
        import datetime as dt
        self.state.mkdir(parents=True, exist_ok=True)
        for junk in ("{not json", '{"verified": 5}', '{"verified": "2026-02-30"}', "[]", '{"verified": "<script>"}'):
            (self.state / "backup.json").write_text(junk)
            rep = doctor.Report()
            doctor.check_maintenance(rep, self.state, today=dt.date(2026, 12, 1))
            self.assertIn("backup: none verified yet", rep.text(), junk)

    def test_the_whole_doctor_runs_these_checks_and_stays_exit_zero(self):
        self.provision()
        r, out = self.doctor_out()
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("maintenance:", out)
        self.assertIn("backup:", out)
        self.assertRegex(out, r"(agent process\(es\) were not opened by the launcher|every agent process found was opened|process table could not be read|no agent process)")


class UnitHelperTests(unittest.TestCase):
    def test_hook_markers_cover_the_three_git_hooks_and_the_three_agent_hooks(self):
        self.assertEqual(sorted(doctor.HOOK_MARKERS), ["Stop", "UserPromptSubmit", "pre-commit", "pre-merge-commit", "pre-push"])

    def test_the_agent_name_test_is_the_one_the_verbs_use(self):
        self.assertTrue(procs.agent_name("claude"))
        self.assertTrue(procs.agent_name("Codex Helper"))
        self.assertFalse(procs.agent_name("claudette"))


if __name__ == "__main__":
    unittest.main()
