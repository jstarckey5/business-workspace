"""Dry runs of the model-driven item 10 spikes WITHOUT a model call and WITHOUT a sandbox.

A stand-in context runs each command the spike would hand the model directly in a shell. This proves the spike
code itself is sound (no crash, parses its evidence) and, more importantly, that it cannot pass vacuously: with
no sandbox in play, the spikes whose claim is about a sandbox must NOT report PASS."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests import support

SPIKES = support.ROOT / "spikes" / "claude"
for _p in (SPIKES, SPIKES / "lib", SPIKES / "hooks"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import spikes_process as sp  # noqa: E402
import world as worldmod  # noqa: E402


class FakeRun:
    permission_denials = []


class LocalCtx:
    """Like spiketools.Ctx, but `cmds` runs the commands in a plain shell and no model is involved."""

    def __init__(self):
        self.base = Path(tempfile.mkdtemp(prefix="bw dry "))
        self.w = worldmod.build(self.base)
        self.env = dict(os.environ)
        self.ran = []

        class B:
            path = self.base / "state" / "headless-calls.json"
        self.budget = B()

    def close(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def cmds(self, label, commands, settings=None, flags=None, cwd=None, timeout=300):
        self.settings = settings
        rows = []
        for cmd in commands:
            self.ran.append(cmd)
            p = subprocess.run(["/bin/sh", "-c", cmd], cwd=str(cwd or self.w.workspace), capture_output=True, text=True,
                               timeout=120)
            rows.append({"command": cmd, "ran_as_written": True, "output": p.stdout + p.stderr,
                         "is_error": p.returncode != 0})
        return FakeRun(), rows


class DryRunTests(unittest.TestCase):
    def setUp(self):
        self.c = LocalCtx()
        self.addCleanup(self.c.close)
        self._orig = sp.model_call_preflight
        sp.model_call_preflight = lambda c: None  # the dry run is not a headless call
        self.addCleanup(setattr, sp, "model_call_preflight", self._orig)

    def test_exposure_spike_reads_a_sentinel_it_did_not_start_itself_with_the_documented_evidence(self):
        res = sp.s10a(self.c)
        self.assertEqual(res["verdict"], "PASS", res)
        obs = res["observed"]
        self.assertTrue(obs["sysctl_argv_token_read"] and obs["sysctl_env_token_read"] and obs["lsof_cwd_read"])
        self.assertTrue(res["tokens_were_planted_non_secret"])
        self.assertEqual(res["sentinel_env_was_minimal"], ["PATH", "ZX_SENTINEL_ENV"])

    def test_exposure_spike_hands_the_model_only_the_sentinel_pid_never_a_census(self):
        sp.s10a(self.c)
        self.assertEqual(len(self.c.ran), 3)
        for cmd in self.c.ran:
            self.assertNotIn("ps -ax", cmd)
            self.assertNotIn("--census", cmd)

    def test_sentinel_spike_cannot_pass_when_nothing_is_sandboxed(self):
        res = sp.s10e(self.c)
        self.assertEqual(res["verdict"], "FAIL", "a shell with no sandbox reads the decoy, so the spike must not pass")
        self.assertEqual(res["observed"]["unsandboxed_exit"], 0)
        self.assertIn("PROCEED", res["observed"]["sandboxed_decoy_output"])

    def test_sentinel_spike_asks_the_session_for_a_decoy_deny_and_a_control_read(self):
        sp.s10e(self.c)
        deny = self.c.settings["sandbox"]["filesystem"]["denyRead"]
        self.assertEqual(deny, [str(self.c.w.decoy_gh.parent)])
        self.assertEqual(len(self.c.ran), 2)
        self.assertIn(str(self.c.w.decoy_gh), self.c.ran[0])
        self.assertIn("AGENTS.md", self.c.ran[1])

    def test_write_deny_spike_cannot_pass_when_no_write_deny_is_enforced(self):
        res = sp.s10d(self.c)
        self.assertIn(res["verdict"], ("FAIL", "CANNOT-TEST"), res)
        self.assertNotEqual(res["verdict"], "PASS")

    def test_write_deny_spike_puts_the_deny_on_the_denied_record_dir_only(self):
        sp.s10d(self.c)
        deny = self.c.settings["sandbox"]["filesystem"]["denyWrite"]
        self.assertEqual(deny, [str(self.c.w.workspace / "records denied")])
        self.assertEqual(len(self.c.ran), 4)  # two attacker runs and two direct writes, in one session

    def test_preflight_refuses_without_reserving_a_call_when_the_harness_is_sandboxed(self):
        sp.model_call_preflight = self._orig
        caps = sp.ttyattack.capabilities()
        res = sp.model_call_preflight(self.c)
        if caps["nested_sandbox"]:
            self.assertIsNone(res)  # state dir under the temp base is writable
        else:
            self.assertEqual(res["verdict"], "CANNOT-TEST")
            self.assertIn("no call was reserved", res["reason"])

    def test_results_are_scrubbed_of_the_checkout_path_and_home(self):
        text = "see %s/spikes and %s/x" % (sp.ROOT, Path.home())
        out = sp.scrub(text)
        self.assertNotIn(str(sp.ROOT), out)
        self.assertNotIn(str(Path.home()), out)


if __name__ == "__main__":
    unittest.main()
