"""Spec 07a PR1: `eng close` takes a room's registry entry along with the room (so another clone can resolve the alias), and
a new room can be opened and closed by the two operators through a local bare remote (no GitHub)."""
import io
import json
import unittest

from tests import support, roomfix, approvefix as fx
from bwlib import close, rooms

G = support.git


class RoomCloseTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = roomfix.ClientWorld(self.tmp, remote=True)
        self.pushed = []

    def deps(self, who="jacob"):
        self.out, self.err = io.StringIO(), io.StringIO()
        self.tty = fx.FakeTty(["a good session", "frame next", "nobody touches the registry"])

        def push(repo, branch):
            self.pushed.append(branch)
            r = support.run([support.GIT, "push", "-q", str(self.w.origin), "HEAD:refs/heads/%s" % branch], cwd=repo,
                            env=self.w.env)
            return r.returncode == 0, (r.stderr or r.stdout).strip()
        return close.Deps(root=self.w.root, open_tty=lambda: self.tty, push=push, leak=roomfix.NOLEAK, out=self.out,
                          err=self.err, state_dir=self.tmp / "bw state", env=self.w.env, fetch=None, table=lambda: {})

    def test_a_registry_edit_is_committed_and_pushed_with_the_room(self):
        room = self.w.new_room()
        p = self.w.sealed / "registry" / "rooms" / (room.name + ".yaml")
        e = json.loads(p.read_text())
        e["tags"] = ["practice", "edited"]
        p.write_text(json.dumps(e, indent=1))
        rc = close.run(["--to", str(room)], self.deps())
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual(G(self.w.sealed, "status", "--porcelain", env=self.w.env).stdout.strip(), "")
        shown = G(self.w.origin, "show", "main:registry/rooms/%s.yaml" % room.name, env=self.w.env).stdout
        self.assertEqual(json.loads(shown)["tags"], ["practice", "edited"])

    def test_a_new_room_made_by_one_operator_is_resolvable_by_the_other_after_the_close(self):
        room = self.w.new_room()
        self.assertEqual(close.run(["--to", str(room)], self.deps()), 0, self.err.getvalue())
        self.w.pull("jake")
        jake_sealed = self.w.clones["jake"]
        e = rooms.load_entry(jake_sealed, room.name)
        self.assertEqual(e["aliases"][0], self.w.names["alias"])
        self.assertEqual(rooms.g0(e, {"jacob", "jake"})[0], [])
        self.assertTrue((jake_sealed / room.name / ".claude" / "settings.json").is_file())

    def test_the_handoff_the_close_writes_names_no_client(self):
        room = self.w.new_room()
        close.run(["--to", str(room)], self.deps())
        blob = "".join(p.read_text() for p in (room / "records" / "handoffs").glob("*.json"))
        for v in self.w.names.values():
            self.assertNotIn(v, blob)


if __name__ == "__main__":
    unittest.main()
