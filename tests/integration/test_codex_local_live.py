"""Spec 01b, part A against the installed Codex binary. No model call is made (the guard refuses every verb that
could); everything runs in a throwaway lab whose HOME and CODEX_HOME are temp directories containing a space and a
FAKE auth decoy. Skipped when Codex 0.169.0 is not installed at /opt/homebrew/bin/codex.

The verdicts asserted here are the outcomes the spikes declared BEFORE running (their `expected` text), so a change
in the binary shows up as a failing test, not as a silently updated result."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support

CODEX_DIR = support.ROOT / "spikes" / "codex"
for _p in (CODEX_DIR, CODEX_DIR / "lib"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import cxlab  # noqa: E402
import spikes_local  # noqa: E402,F401


def installed():
    try:
        out = subprocess.run([cxlab.CODEX, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "codex-cli " + cxlab.EXPECTED_VERSION


@unittest.skipUnless(installed(), "Codex %s is not installed at %s" % (cxlab.EXPECTED_VERSION, cxlab.CODEX))
class LiveLocalSpikes(support.TempCase):
    def spike(self, sid):
        rec = cxlab.run_spike(sid, results_dir=self.tmp)
        self.assertNotEqual(rec["verdict"], "ERROR", rec.get("reason"))
        self.assertEqual(rec["model_calls"], 0)
        return rec

    def test_binary_facts(self):
        rec = self.spike("cx01-binary-facts")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertEqual(len(rec["observed"]["native_sha256"]), 64)

    def test_features_match_design_section_5(self):
        rec = self.spike("cx02-features")
        self.assertEqual(rec["verdict"], "PASS", rec)

    def test_nested_repo_agents_md_only_the_repos_own_loads(self):
        rec = self.spike("cx03-nested-agents-md")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertEqual(rec["observed"]["marks_by_cwd"]["room"], ["room"])
        self.assertEqual(rec["observed"]["marks_by_cwd"]["plain"], ["root", "plain"])

    def test_nested_repo_skills_only_the_repos_own_plus_bundled(self):
        self.assertEqual(self.spike("cx04-nested-skills")["verdict"], "PASS")

    def test_skill_invocation_policy(self):
        rec = self.spike("cx05-skill-invocation-policy")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertNotIn("room-explicit", rec["observed"]["skills_default"])
        self.assertIn("room-claude-flag", rec["observed"]["skills_default"])

    def test_seatbelt_filesystem_deny_refuses_every_probe_and_the_controls_read(self):
        rec = self.spike("cx06-seatbelt-filesystem-deny")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertTrue(all(v == "denied" for v in rec["observed"]["denied_probes"].values()), rec["observed"])
        self.assertTrue(all(v == "read" for v in rec["observed"]["control_probes"].values()), rec["observed"])

    def test_credential_home_decoy_is_readable_by_default_and_denied_by_the_profile(self):
        rec = self.spike("cx07-credential-home")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertTrue(rec["observed"]["default_sandbox_reads_decoy"])
        self.assertTrue(rec["observed"]["profile_denies_decoy"])

    def test_user_level_state(self):
        self.assertEqual(self.spike("cx08-user-level-state")["verdict"], "PASS")

    def test_project_config_is_read_only_when_trusted(self):
        rec = self.spike("cx09-project-config-trust")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertEqual(rec["observed"]["project_config_honoured"],
                         {"untrusted-default": False, "trusted": True, "explicitly-untrusted": False,
                          "parent-only-trusted": False})

    def test_subagent_tools_stay_for_four_variants_and_go_with_agents_enabled_false(self):
        rec = self.spike("cx10-subagent-tools")
        self.assertEqual(rec["verdict"], "PASS", rec)
        self.assertEqual(rec["design_check"]["status"], "contradicts")

    def test_process_exposure_is_real_from_a_sandboxed_codex_command(self):
        rec = self.spike("cx11-process-exposure")
        self.assertEqual(rec["verdict"], "PASS", rec)

    def test_hook_event_names_are_in_the_binary(self):
        self.assertEqual(self.spike("cx12-hook-events-in-binary")["verdict"], "PASS")

    def test_the_session_dependent_items_are_listed_as_cannot_test(self):
        self.assertEqual(self.spike("cx20-needs-a-real-session")["verdict"], "CANNOT-TEST")

    def test_the_real_home_is_never_named_in_any_command_the_spikes_ran(self):
        real = os.path.expanduser("~")
        log = []
        orig = subprocess.run

        def spy(cmd, *a, **k):
            log.append((list(cmd), dict(k.get("env") or {}), k.get("cwd")))
            return orig(cmd, *a, **k)
        subprocess.run = spy
        try:
            self.spike("cx03-nested-agents-md")
            self.spike("cx06-seatbelt-filesystem-deny")
        finally:
            subprocess.run = orig
        self.assertTrue(log)
        for cmd, env, cwd in log:
            blob = " ".join(map(str, cmd)) + " " + " ".join("%s=%s" % kv for kv in env.items()) + " " + str(cwd)
            self.assertNotIn(real + "/.codex", blob)
            self.assertNotIn(real + "/.claude", blob)
            self.assertNotIn(real + "/.ssh", blob)
            if env:
                self.assertNotEqual(env.get("HOME"), real)


if __name__ == "__main__":
    unittest.main()
