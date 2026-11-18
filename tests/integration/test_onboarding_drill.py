"""Spec 11 (trimmed): the onboarding drill by a NEW clone, automated on synthetic data. A fresh tree and an empty per-machine
configuration, local bare remotes for the three pieces (the sealed repo holds one practice room), a fake `gh` and a fake
agent. The drill: `./setup.sh` clones the pieces and records the tools, `eng doctor` has no FAIL, `eng status` lists the
practice room by its opaque id only, `eng open` on the practice room (alias typed at the prompt, on a pty) starts the
recorded agent with the opaque id and no name, and the version pin shows in the doctor. The real second operator's run is
owner-run (docs/checklists/11.md) and is never faked here. Nothing reaches GitHub."""
import json
import sys
import unittest
from pathlib import Path

from tests import support, ptyrun
from tests.integration.test_setup_sh import SetupCase

G = support.git
ALIAS = "Practice Client One"
ROOM = "rm_0001"
FAKE_AGENT = """#!%s
import json, os, sys
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "capture.json"), "w") as fh:
    json.dump({"argv": sys.argv, "cwd": os.getcwd()}, fh)
"""


class OnboardingBase(SetupCase):
    def setUp(self):
        super().setUp()
        self.fake_agent = self.fakebin / "claude"
        self.fake_agent.write_text(FAKE_AGENT % sys.executable)
        self.fake_agent.chmod(0o755)
        self.seed_pieces()

    def seed(self, name, files):
        bare = self.remote_base / (name + ".git")
        work = self.tmp / ("seed " + name)
        G(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare), env=self.env)
        support.init_repo(work, self.env, name="seed", email="seed@example.invalid")
        for rel, text in files.items():
            p = work / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        G(work, "add", "-A", env=self.env)
        G(work, "commit", "-q", "-m", "seed", env=self.env)
        G(work, "push", "-q", str(bare), "HEAD:refs/heads/main", env=self.env)

    def seed_pieces(self):
        room = {"room": ROOM, "aliases": [ALIAS], "domains": ["practice-one.invalid"], "canaries": ["zx-practice-1"],
                "owner": "jacob", "partner": "jake", "sensitivity": "normal", "reuse_ceiling": "none",
                "raw_policy": "summaries-only", "storage": "in-repo", "tags": ["practice"], "referenceable": False,
                "synthetic": True}
        files = {"registry/rooms/%s.yaml" % ROOM: json.dumps(room), "README.md": "synthetic practice world\n",
                 "%s/notes.md" % ROOM: "synthetic note\n", "%s/.bw-container.json" % ROOM: json.dumps({"kind": "room", "scope": ROOM})}
        for d in ("approvals", "client-events", "runs", "records/requirements", "inputs", "deliverables"):
            files["%s/%s/.gitkeep" % (ROOM, d)] = ""
        self.seed("bw-clients", files)
        self.seed("bw-business", {"README.md": "synthetic crm\n", "consent/.gitkeep": ""})
        self.seed("bw-outreach", {"README.md": "synthetic outreach\n"})

    def onboard(self):
        """What a new person types first: `./setup.sh` against the shared remotes, with the address registered for them."""
        mail = json.loads((self.root / "registry" / "people.yaml").read_text())["people"][0]["emails"][0]
        return self.setup("--yes", "--email", mail, "--remote-base", str(self.remote_base))

    def eng(self, *argv):
        return support.run([self.root / "machinery" / "bin" / "eng", *argv], cwd=self.root, env=dict(self.env))


class OnboardingDrill(OnboardingBase):
    def test_setup_clones_the_pieces_and_doctor_has_no_failure(self):
        r = self.onboard()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for repo in ("bw-clients", "bw-business", "bw-outreach"):
            self.assertIn("cloned %s" % repo, r.stdout)
        self.assertIn("Next: ./machinery/bin/eng doctor", r.stdout)
        d = self.eng("doctor", "--skip-tests")
        self.assertEqual(d.returncode, 0, d.stdout + d.stderr)
        self.assertNotIn("FAIL", d.stdout)
        self.assertIn("tools file present", d.stdout)

    def test_the_new_clone_sees_the_practice_room_by_its_opaque_id_only(self):
        self.onboard()
        s = self.eng("status")
        self.assertEqual(s.returncode, 0, s.stdout + s.stderr)
        self.assertIn("STATUS BOARD", s.stdout)
        self.assertIn(ROOM, s.stdout)
        self.assertNotIn(ALIAS, s.stdout + s.stderr)
        self.assertNotIn("practice-one.invalid", s.stdout + s.stderr)

    def test_status_of_a_new_machine_shows_the_three_reminders_and_each_has_a_next_command(self):
        self.onboard()
        out = self.eng("status").stdout
        for prefix in ("doctor: never run", "backup: none verified yet", "drills: due quarterly: restore, deletion, review"):
            line = [x for x in out.splitlines() if x.startswith(prefix)]
            self.assertEqual(len(line), 1, prefix)
            self.assertIn("Next: ", line[0])
        self.assertTrue(self.eng("doctor", "--skip-tests").returncode == 0)
        out = self.eng("status").stdout
        self.assertRegex(out, r"(?m)^doctor: weekly check ok \(last run \d{4}-\d{2}-\d{2}")

    def test_the_drills_verb_runs_as_a_process_and_changes_nothing(self):
        self.onboard()
        r = self.eng("drills")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for name in ("restore", "deletion", "review"):
            self.assertIn("%s: never DUE" % name, r.stdout)
        self.assertIn("docs/runbooks/quarterly-drills.md", r.stdout)
        self.assertFalse((Path(self.env["BW_STATE_DIR"]) / "ops.json").exists())
        bad = self.eng("drills", "forget", "everything")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("usage:", bad.stderr)


@unittest.skipUnless(ptyrun.can_pty_and_sandbox(), "needs a pty")
class OnboardingOpen(OnboardingBase):
    def test_a_first_open_of_the_practice_room_starts_the_recorded_agent_with_the_opaque_id_only(self):
        self.onboard()
        self.assertEqual(self.eng("doctor", "--skip-tests").returncode, 0)
        self.pin()
        (self.fakebin / "capture.json").unlink(missing_ok=True)       # setup.sh asked the agent for its version: forget that call
        out = ptyrun.run([self.root / "machinery" / "bin" / "eng", "open"], self.root, self.env,
                         [("Which room", ALIAS)], timeout=60)
        cap = self.fakebin / "capture.json"
        self.assertTrue(cap.is_file(), out.get("output"))
        got = json.loads(cap.read_text())
        blob = " ".join(got["argv"])
        self.assertIn(ROOM, blob)
        self.assertNotIn(ALIAS, blob)
        self.assertIn(ROOM, got["cwd"])

    def pin(self):
        """The first pin of a new machine is the owner's typed `eng repin` (a person at a terminal; owner-run, docs/checklists/11.md).
        The drill takes the same step in process, with the digest's first 12 characters as the typed answer."""
        from bwlib import pin, pieces
        cfg_dir = Path(self.env["BW_CONFIG_DIR"])
        cfg = json.loads((cfg_dir / "tools.json").read_text())
        ok = pin.repin(self.root, pieces.load(self.root), cfg_dir, pin.interpreter_sha(cfg), lambda d, _s: d[:12])
        self.assertTrue(ok)


if __name__ == "__main__":
    unittest.main()
