"""Spec 04b with the REAL exec: `eng open` as a process on its own pty (the alias is typed at the prompt), a fake `claude`
that stays alive, and a second process that reads the agent (W20), kills ONLY the pid the launcher recorded (T10a;
never `pkill claude`), and re-opens (the dead session's handoff is written by script). Plus the two-operator
close-and-open cycle (the spec's "done when") over a local bare origin."""
import json
import os
import signal
import sys
import time
import unittest

from tests import support, recfix, approvefix as fx, ptyrun, closefix
from tests.openfix import OpenWorld
from bwlib import close, sessions, status

G = support.git
HOOKS = support.ROOT / "spikes" / "claude" / "hooks"
if str(HOOKS) not in sys.path:
    sys.path.insert(0, str(HOOKS))
import procargs  # noqa: E402


def session_pids(state_dir):
    d = state_dir / "sessions"
    return [json.loads(f.read_text())["pid"] for f in sorted(d.glob("ss_*.json"))] if d.is_dir() else []


def wait_for(pred, timeout=25.0):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(0.2)
    return pred()


@unittest.skipUnless(ptyrun.can_pty_and_sandbox(), "needs a pty")
class RealExecTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp, sleeper=True)
        self.eng = [sys.executable, "-I", str(self.w.c.root / "machinery" / "lib" / "eng.py")]
        self.pids = []
        self.addCleanup(self.reap)

    def reap(self):
        for pid in self.pids + session_pids(self.w.c.state_dir):
            try:
                os.kill(pid, signal.SIGKILL)  # only pids THIS test's launcher recorded
            except OSError:
                pass

    def launch(self, alias="Canary Co 1"):
        res = ptyrun.start(self.eng + ["open"], self.w.c.root, self.w.env, [("Which room", alias)])
        pids = wait_for(lambda: [p for p in session_pids(self.w.c.state_dir) if p not in self.pids])
        self.assertTrue(pids, "the launcher never registered a session")
        self.pids += pids
        return res, pids[-1]

    def test_w20_the_running_agent_holds_only_the_opaque_id_and_nothing_the_person_typed(self):
        res, pid = self.launch()
        info = procargs.read_procargs(pid)
        blob = "\n".join(info["argv"] + info["env"])
        for needle in ("Canary Co", "canary1.invalid", self.w.c.canary["room_a"], self.w.c.canary["room_b"],
                       self.w.c.canary["rates"], "GH_TOKEN"):
            self.assertNotIn(needle, blob)
        self.assertTrue(any("rm_0001" in a for a in info["argv"]))
        self.assertIn("--setting-sources", info["argv"])
        os.kill(pid, signal.SIGKILL)
        out = ptyrun.wait(res)["output"]
        self.assertIn("Opening rm_0001", out)
        self.assertLess(out.index("# STATUS"), out.index("Opening rm_0001"))  # STATUS is printed first

    def test_t10a_kill_only_the_recorded_pid_then_the_next_open_writes_the_handoff_by_script(self):
        res, pid = self.launch()
        recorded = json.loads(next((self.w.c.state_dir / "sessions").glob("ss_*.json")).read_text())
        self.assertEqual(recorded["pid"], pid)
        self.assertEqual(recorded["start"], sessions.start_of(pid))      # the recorded start time identifies this process
        os.kill(pid, signal.SIGKILL)                                      # not pkill: the one pid the launcher recorded
        ptyrun.wait(res)
        self.assertEqual(list((self.w.room(1) / "records" / "handoffs").glob("ho_*.json")), [])
        res2, pid2 = self.launch()
        self.assertNotEqual(pid2, pid)
        hs = sorted((self.w.room(1) / "records" / "handoffs").glob("ho_*.json"))
        self.assertEqual(len(hs), 1)
        h = json.loads(hs[0].read_text())
        self.assertEqual((h["person"], h["human_lines"]), ("jacob", []))
        self.assertEqual(h["facts"]["recovered_unclosed_sessions"], 1)
        os.kill(pid2, signal.SIGKILL)
        out = ptyrun.wait(res2)["output"]
        self.assertIn("did not close", out)
        self.assertIn(hs[0].stem, out)
        self.assertEqual(sessions.unclosed(self.w.c.state_dir), [])

    def test_w22_a_live_web_capable_session_does_not_refuse_a_sealed_open(self):
        """CR-1: the earlier W20 clause is inverted. The launcher still starts the room with opaque ids only."""
        import subprocess
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(lambda: (sleeper.kill(), sleeper.wait()))
        sessions.register(self.w.c.state_dir, "free", web=True, pid=sleeper.pid, start=sessions.start_of(sleeper.pid),
                          cwd=str(self.w.c.root))
        res, pid = self.launch()                               # the launcher registers the started session: it was not refused
        self.assertTrue(pid)
        os.kill(pid, signal.SIGKILL)
        out = ptyrun.wait(res)["output"]
        self.assertIn("Opening rm_0001", out)
        self.assertNotIn("web-capable", out)


class TwoOperatorCycleTests(support.TempCase):
    """The spec's 'done when': two simulated operators complete a close-and-open cycle (two clones, two identities, a
    local bare origin, separate state directories)."""

    def setUp(self):
        super().setUp()
        self.w = OpenWorld(self.tmp)
        self.jake_state = self.tmp / "jake state"
        self.jake_state.mkdir()
        self.pushed = []

    def local_push(self, repo, branch):
        self.pushed.append(branch)
        r = support.run([support.GIT, "push", "-q", str(self.w.origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=self.w.env)
        return r.returncode == 0, (r.stderr or r.stdout).strip()

    def jake_closes(self, lines=("worked on the plan", "price check is next", "leave the options folder")):
        import io
        tty = fx.FakeTty(list(lines))
        deps = close.Deps(root=self.w.c.root, open_tty=lambda: tty, push=self.local_push, out=io.StringIO(),
                          err=io.StringIO(), state_dir=self.jake_state, env=self.w.env, table=lambda: {})
        (self.w.jake / "rm_0001" / "plan.md").write_text("jake's plan\n")
        rc = close.run(["--to", str(self.w.jake / "rm_0001")], deps)
        self.assertEqual(rc, 0, deps.err.getvalue())

    def test_jake_closes_jacob_opens_sees_it_and_closes_and_jake_opens_in_turn(self):
        self.jake_closes()
        self.assertEqual(self.pushed, ["main"])
        # Jacob opens: merge-pull brings Jake's work; STATUS shows the handoff by id; the context points at it
        rc = self.w.open(["Canary Co 1"], answers=["y"])  # Jake pushed minutes ago: "continue?"
        self.assertEqual(rc, 0, self.w.err.getvalue())
        self.assertTrue((self.w.room(1) / "plan.md").exists())
        out = self.w.out.getvalue()
        self.assertIn("handoff", out)
        hs = sorted((self.w.room(1) / "records" / "handoffs").glob("ho_*.json"))
        self.assertEqual(len(hs), 1)
        self.assertIn(hs[0].stem, self.w.executed[0].files[2].text)
        self.assertNotIn("worked on the plan", out)                       # the human lines are not in STATUS
        # Jacob works and closes; his handoff supersedes Jake's
        (self.w.room(1) / "design.md").write_text("jacob's design\n")
        import io
        tty = fx.FakeTty(["designed it", "playback next", "nothing"])
        jdeps = close.Deps(root=self.w.c.root, open_tty=lambda: tty, push=self.local_push, out=io.StringIO(),
                           err=io.StringIO(), state_dir=self.w.c.state_dir, env=self.w.env, table=lambda: {})
        self.assertEqual(close.run(["--to", str(self.w.room(1))], jdeps), 0, jdeps.err.getvalue())
        new = [p for p in (self.w.room(1) / "records" / "handoffs").glob("ho_*.json") if p.stem != hs[0].stem]
        self.assertEqual(json.loads(new[0].read_text())["based_on_handoffs"], [hs[0].stem])
        self.assertEqual(self.pushed, ["main", "main"])
        # Jake opens in turn (his own state dir): he gets Jacob's work with no conflict
        G(self.w.jake, "pull", "-q", env=self.w.env)
        self.assertTrue((self.w.jake / "rm_0001" / "design.md").exists())
        self.assertEqual(G(self.w.origin, "rev-parse", "main", env=self.w.env).stdout.strip(),
                         G(self.w.c.sealed, "rev-parse", "HEAD", env=self.w.env).stdout.strip())


if __name__ == "__main__":
    unittest.main()
