"""W12 (spec 04b): two operators on one machine. Two tool roots with two repo-local identities (Jacob and Jake), separate
`BW_CONFIG_DIR` and `BW_STATE_DIR`, a LOCAL bare origin per piece (the sealed repo with a practice room, the CRM, outreach),
concurrent work in different files, a close that cannot reach `main` landing on `wip/` without losing anything, merge-pull
and a second close, and `eng status` run as a real process by each operator on the same board. The real two-person run waits
for spec 11. Nothing reaches GitHub."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests import support, recfix, approvefix as fx
from bwlib import close, pieces

G = support.git


def eng(root, env, *argv):
    return subprocess.run([sys.executable, "-I", str(Path(root) / "machinery" / "lib" / "eng.py"), *argv], cwd=str(root),
                          env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, start_new_session=True)


class TwoOperatorsAcrossPieces(support.TempCase):
    PIECES = (("pc_clients", "pieces/clients", "sealed"), ("pc_business", "pieces/business", "crm"),
              ("pc_outreach", "pieces/outreach", "outreach"))

    def setUp(self):
        super().setUp()
        self.base_env = support.clean_env(self.tmp)
        self.origins = {}
        for pid, rel, kind in self.PIECES:
            bare = self.tmp / ("origin %s.git" % kind)
            G(self.tmp, "init", "-q", "--bare", "-b", "main", str(bare), env=self.base_env)
            seed = support.init_repo(self.tmp / ("seed %s" % kind), self.base_env, name="seed", email="seed@example.invalid")
            self.seed(kind, seed)
            G(seed, "add", "-A", env=self.base_env)
            G(seed, "commit", "-q", "-m", "seed", env=self.base_env)
            G(seed, "remote", "add", "origin", str(bare), env=self.base_env)
            G(seed, "push", "-q", "origin", "main", env=self.base_env)
            self.origins[pid] = bare
        self.ops = {who: self.operator(who, email) for who, email in (("jacob", fx.ME), ("jake", fx.OTHER))}

    def seed(self, kind, seed):
        if kind == "sealed":
            recfix.container(seed / "rm_0001", "room")
            recfix.put(seed / "rm_0001", "requirement", 1)
        elif kind == "crm":
            recfix.container(seed, "crm")
            recfix.put(seed, "contact", 1)
            recfix.put(seed, "next-action", 1, owner="jacob")
        else:
            recfix.container(seed, "outreach")
            recfix.put(seed, "draft", 1)
            (seed / "drafts" / (recfix.rid("draft", 1) + ".md")).write_text("practice draft\n")

    def operator(self, who, email):
        home = self.tmp / ("machine of %s" % who)
        root = home / "work space" / "business-workspace"
        support.copy_tool_tree(root)
        (root / "registry").mkdir(parents=True, exist_ok=True)
        (root / "registry" / "people.yaml").write_text(json.dumps(fx.PEOPLE))
        data = pieces.default_pieces()
        for p in data:
            p["pending"] = False
        (root / "registry" / "pieces.yaml").write_text(json.dumps(data, indent=2) + "\n")
        support.init_repo(root, self.base_env, name=who, email=email)
        (root / ".gitignore").write_text("pieces/*\n")
        G(root, "add", "-A", env=self.base_env)
        G(root, "commit", "-q", "-m", "tool tree", env=self.base_env)
        env = dict(self.base_env, HOME=str(home / "home dir"), BW_CONFIG_DIR=str(home / "bw config"),
                   BW_STATE_DIR=str(home / "bw state"), PATH="/usr/bin:/bin")
        (home / "home dir").mkdir(parents=True, exist_ok=True)
        (home / "bw config").mkdir(parents=True, exist_ok=True)
        (home / "bw state").mkdir(parents=True, exist_ok=True)
        (home / "bw config" / "tools.json").write_text(json.dumps({"python": {"path": sys.executable}}))
        clones = {}
        for pid, rel, kind in self.PIECES:
            d = root / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            G(self.tmp, "clone", "-q", str(self.origins[pid]), str(d), env=self.base_env)
            G(d, "config", "--local", "user.name", who, env=self.base_env)
            G(d, "config", "--local", "user.email", email, env=self.base_env)
            clones[kind] = d
        return {"who": who, "root": root, "env": env, "clones": clones, "state": home / "bw state"}

    def push_main(self, op, kind):
        origin = self.origins[{"sealed": "pc_clients", "crm": "pc_business", "outreach": "pc_outreach"}[kind]]

        def push(repo, branch):
            r = support.run([support.GIT, "push", "-q", str(origin), "HEAD:refs/heads/%s" % branch], cwd=repo, env=op["env"])
            return r.returncode == 0, (r.stderr or r.stdout).strip()
        return push

    def close(self, op, kind, folder, lines=("worked", "next", "none")):
        import io
        tty = fx.FakeTty(list(lines))
        out, err = io.StringIO(), io.StringIO()
        deps = close.Deps(root=op["root"], open_tty=lambda: tty, push=self.push_main(op, kind), out=out, err=err,
                          state_dir=op["state"], env=op["env"], table=lambda: {})
        rc = close.run(["--to", str(folder)], deps)
        self.assertEqual(rc, 0, err.getvalue())
        return out.getvalue()

    def remote_head(self, pid, branch="main"):
        r = G(self.origins[pid], "rev-parse", "--verify", "-q", "refs/heads/%s" % branch, env=self.base_env, check=False)
        return r.stdout.strip() or None

    def board(self, op):
        r = eng(op["root"], op["env"], "status")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = [l for l in r.stdout.splitlines() if l.startswith("  ")]
        return lines, r.stdout

    def test_concurrent_work_no_conflicts_wip_fallback_merge_pull_and_the_same_board(self):
        jacob, jake = self.ops["jacob"], self.ops["jake"]
        room_a, room_b = jacob["clones"]["sealed"] / "rm_0001", jake["clones"]["sealed"] / "rm_0001"
        # concurrent work, different files, in the room and the CRM
        recfix.put(room_a, "task", 1, assignee="jacob")
        recfix.put(room_b, "task", 2, assignee="jake")
        recfix.put(jake["clones"]["crm"], "next-action", 2, owner="jake", due="2099-01-01")
        first_head = self.remote_head("pc_clients")
        self.close(jacob, "sealed", room_a)
        self.assertNotEqual(self.remote_head("pc_clients"), first_head)           # Jacob reached main
        out = self.close(jake, "sealed", room_b)                                  # main moved under Jake
        self.assertIn("main was not pushed", out)
        self.assertIsNotNone(self.remote_head("pc_clients", "wip/jake/rm_0001"))  # nothing lost: it went to wip
        self.close(jake, "crm", jake["clones"]["crm"])                            # a different piece: straight to main
        # Jake merge-pulls (no rebase) and closes again: his work reaches main with Jacob's
        G(jake["clones"]["sealed"], "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=jake["env"])
        self.close(jake, "sealed", room_b)
        self.assertEqual(self.remote_head("pc_clients"), G(jake["clones"]["sealed"], "rev-parse", "HEAD", env=self.base_env).stdout.strip())
        # Jacob syncs the CRM and the room
        for kind in ("sealed", "crm"):
            G(jacob["clones"][kind], "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=jacob["env"])
        # both operators see the same, correct board across the pieces that exist
        a_lines, a_text = self.board(jacob)
        b_lines, b_text = self.board(jake)
        self.assertIn("(you are jacob)", a_text)
        self.assertIn("(you are jake)", b_text)
        self.assertEqual(a_lines, b_lines)
        joined = "\n".join(a_lines)
        self.assertRegex(joined, r"rm_0001\s+tasks 2 open")                        # one task each
        self.assertRegex(joined, r"pc_business\s+next actions 2 open")                # Jacob's seeded one and Jake's
        for who in ("jacob", "jake"):
            self.assertEqual(G(self.ops[who]["clones"]["sealed"], "status", "--porcelain", env=self.base_env).stdout, "")
        # the two operators' state is separate: each has their own seen-commit store
        self.assertTrue(any((jacob["state"] / "seen").glob("*.json")))
        self.assertTrue(any((jake["state"] / "seen").glob("*.json")))
        self.assertNotEqual(jacob["state"], jake["state"])

    def test_handoffs_from_both_operators_are_visible_to_the_other_after_a_pull(self):
        jacob, jake = self.ops["jacob"], self.ops["jake"]
        room_a, room_b = jacob["clones"]["sealed"] / "rm_0001", jake["clones"]["sealed"] / "rm_0001"
        self.close(jacob, "sealed", room_a, lines=("jacob did the plan", "price next", "leave options alone"))
        G(jake["clones"]["sealed"], "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=jake["env"])
        names = sorted(p.name for p in (room_b / "records" / "handoffs").glob("ho_*.json"))
        self.assertEqual(len(names), 1)
        self.close(jake, "sealed", room_b, lines=("jake read it", "options next", "nothing"))
        G(jacob["clones"]["sealed"], "pull", "-q", "--no-rebase", "--no-edit", "origin", "main", env=jacob["env"])
        recs = sorted((room_a / "records" / "handoffs").glob("ho_*.json"))
        self.assertEqual(len(recs), 2)
        later = [json.loads(p.read_text()) for p in recs if p.stem != names[0][:-5]][0]
        self.assertEqual(later["based_on_handoffs"], [names[0][:-5]])
        self.assertEqual(later["person"], "jake")

    def test_eng_status_as_a_process_shows_a_session_authored_human_act_record_as_an_error_and_not_as_an_approval(self):
        """The git-author second layer, end to end through the verb a person runs."""
        from bwlib import checks
        jacob = self.ops["jacob"]
        room = jacob["clones"]["sealed"] / "rm_0001"
        recfix.put(room, "approval", 1)
        session = checks.session_email("jacob")
        env = dict(self.base_env, GIT_AUTHOR_EMAIL=session, GIT_COMMITTER_EMAIL=session)
        G(jacob["clones"]["sealed"], "add", "-A", env=env)
        G(jacob["clones"]["sealed"], "commit", "-q", "-m", "a session wrote an approval", env=env)
        lines, text = self.board(jacob)
        self.assertRegex("\n".join(lines), r"rm_0001[^\n]*validation 1 error\(s\)")
        # the same record committed under the person's own identity is a valid approval and no error
        G(jacob["clones"]["sealed"], "reset", "-q", "--hard", "HEAD~1", env=self.base_env)
        recfix.put(room, "approval", 1)
        G(jacob["clones"]["sealed"], "add", "-A", env=self.base_env)
        G(jacob["clones"]["sealed"], "commit", "-q", "-m", "a person's approval", env=self.base_env)
        lines, text = self.board(jacob)
        self.assertRegex("\n".join(lines), r"rm_0001[^\n]*validation 0 error\(s\)")

    def test_the_two_operators_never_share_a_state_or_config_directory_or_an_identity(self):
        a, b = self.ops["jacob"], self.ops["jake"]
        self.assertNotEqual(a["env"]["BW_STATE_DIR"], b["env"]["BW_STATE_DIR"])
        self.assertNotEqual(a["env"]["BW_CONFIG_DIR"], b["env"]["BW_CONFIG_DIR"])
        emails = {G(op["root"], "config", "--local", "--get", "user.email", env=self.base_env).stdout.strip() for op in (a, b)}
        self.assertEqual(len(emails), 2)


if __name__ == "__main__":
    unittest.main()
