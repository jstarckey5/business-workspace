"""Spec 11, T22 and T14b: the deletion DRILL (docs/runbooks/delete-room.md) on a throwaway pair of clones with a synthetic room.

There is no `eng admin delete-room` verb and no epoch or tombstone code (owner decision 2026-11-18); the runbook is the procedure.
This test follows its steps with real git commands on synthetic repositories and proves what the runbook claims: after the purge
there are zero hits for the search strings in every ref of the rewritten repository, of both operators' fresh clones and of a new
bundle; every other room is byte for byte the same; a clone made before the purge is recognised from the recorded epoch (the
purged SHAs) and still holds the data, which is why the runbook says a fresh clone and never a merge. `git filter-branch` stands in
for `git filter-repo` (which the runbook names but this machine does not have); the proof commands are the runbook's own.
The name below is made up. The real drill on the owner's clones is owner-run (docs/checklists/11.md)."""
import os
import unittest

from tests import support

NAME = "Zephyr Synthetic Holdings"          # a made-up client name: it exists only in this throwaway world
DOMAIN = "zephyr-synthetic.invalid"
ROOM, OTHER = "rm_0001", "rm_0002"
FILTER_ENV = {"FILTER_BRANCH_SQUELCH_WARNING": "1"}


class DrillWorld(support.TempCase):
    def G(self, cwd, *args, **kw):
        kw.setdefault("env", self.env)
        return support.git(cwd, *args, **kw)

    def setUp(self):
        super().setUp()
        self.env.update(FILTER_ENV)
        self.origin = self.tmp / "origin.git"
        self.G(self.tmp, "init", "-q", "--bare", "-b", "main", str(self.origin), env=self.env)
        self.a = self.clone("operator a")
        self.write(self.a, "registry/rooms/%s.yaml" % ROOM, '{"id": "%s", "name": "%s", "domains": ["%s"]}\n' % (ROOM, NAME, DOMAIN))
        self.write(self.a, "registry/rooms/%s.yaml" % OTHER, '{"id": "%s", "name": "Other Synthetic Co", "domains": []}\n' % OTHER)
        self.write(self.a, "%s/notes.md" % ROOM, "We heard that %s wants a portal.\n" % NAME)
        self.write(self.a, "%s/records/r1.json" % ROOM, '{"quote": "mail to ops@%s"}\n' % DOMAIN)
        self.write(self.a, "%s/notes.md" % OTHER, "A different engagement.\n")
        self.write(self.a, "registry/index.md", "rooms: %s, %s\nThe %s room is the practice one.\n" % (ROOM, OTHER, NAME))
        self.commit(self.a, "first rooms")
        self.G(self.a, "push", "-q", "origin", "main")
        self.write(self.a, "%s/notes.md" % ROOM, "More about %s.\n" % NAME, append=True)
        self.commit(self.a, "more on the first room")
        self.write(self.a, "%s/notes.md" % OTHER, "More of the other one.\n", append=True)
        self.commit(self.a, "more on the other room")
        self.G(self.a, "push", "-q", "origin", "main")
        self.G(self.a, "checkout", "-q", "-b", "wip/jacob/delete-%s" % ROOM)
        self.write(self.a, "%s/draft.md" % ROOM, "a wip file about %s\n" % NAME)
        self.commit(self.a, "wip")
        self.G(self.a, "push", "-q", "origin", "wip/jacob/delete-%s" % ROOM)
        self.G(self.a, "checkout", "-q", "main")
        self.b = self.clone("operator b (made before the purge)")

    def clone(self, name):
        path = self.tmp / name
        self.G(self.tmp, "clone", "-q", "--no-local", str(self.origin), str(path), env=self.env)   # --no-local: like GitHub, only reachable objects arrive
        self.G(path, "config", "--local", "user.name", "operator")
        self.G(path, "config", "--local", "user.email", "operator@example.invalid")
        return path

    def write(self, repo, rel, text, append=False):
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a" if append else "w") as fh:
            fh.write(text)

    def commit(self, repo, msg):
        self.G(repo, "add", "-A")
        self.G(repo, "commit", "-q", "-m", msg)

    # the runbook's own proof commands (step 4.4 and step 7)
    def hits_in_history(self, repo, string):
        return self.G(repo, "log", "--all", "--oneline", "-S" + string).stdout.strip()

    def hits_in_trees(self, repo, string):
        revs = self.G(repo, "rev-list", "--all").stdout.split()
        r = self.G(repo, "grep", "-I", "-l", "-e", string, *revs, check=False)
        return r.stdout.strip()

    def all_hits(self, repo):
        out = []
        for s in (NAME, DOMAIN):
            out += [x for x in (self.hits_in_history(repo, s), self.hits_in_trees(repo, s)) if x]
        gone = self.path_in_history(repo, ROOM)
        return out + ([gone] if gone else [])

    def path_in_history(self, repo, room):
        return self.G(repo, "log", "--all", "--oneline", "--", room, "registry/rooms/%s.yaml" % room).stdout.strip()

    def old_tips(self, repo):
        return sorted(self.G(repo, "for-each-ref", "--format=%(objectname)", "refs/heads", "refs/remotes").stdout.split())

    def purge(self):
        """Runbook step 4 on a fresh mirror clone: rewrite, record the epoch, prove, force-push."""
        mirror = self.tmp / "mirror.git"
        self.G(self.tmp, "clone", "-q", "--mirror", str(self.origin), str(mirror), env=self.env)
        before_tips = sorted(self.G(mirror, "for-each-ref", "--format=%(objectname)").stdout.split())
        other_before = self.G(mirror, "rev-parse", "main:%s" % OTHER).stdout.strip()
        # remove the room path and its registry file everywhere, then replace the string left inside another file
        self.G(mirror, "filter-branch", "-f", "--prune-empty", "--index-filter",
          "git rm -r -q --cached --ignore-unmatch %s registry/rooms/%s.yaml" % (ROOM, ROOM), "--", "--all", env=self.env)
        self.G(mirror, "filter-branch", "-f", "--tree-filter",
          "if [ -f registry/index.md ]; then /usr/bin/sed -i.bak -e 's/%s/[removed]/g' registry/index.md && rm -f registry/index.md.bak; fi" % NAME,
          "--", "--all", env=self.env)
        # the room's wip branch is removed by name; filter-branch's own backups (refs/original) are removed too
        self.G(mirror, "update-ref", "-d", "refs/heads/wip/jacob/delete-%s" % ROOM)
        for ref in self.G(mirror, "for-each-ref", "--format=%(refname)", "refs/original").stdout.split():
            self.G(mirror, "update-ref", "-d", ref)
        self.G(mirror, "reflog", "expire", "--expire=now", "--all")
        self.G(mirror, "gc", "-q", "--prune=now")
        return mirror, before_tips, other_before


class DeletionDrill(DrillWorld):
    def test_t22_the_drill_ends_with_zero_hits_in_every_ref_both_fresh_clones_and_a_bundle(self):
        # the world really holds the data before the purge (a drill that cannot fail proves nothing)
        for s in (NAME, DOMAIN):
            self.assertTrue(self.hits_in_history(self.a, s), s)
            self.assertTrue(self.hits_in_trees(self.a, s), s)
        before = self.G(self.a, "bundle", "create", str(self.tmp / "before.bundle"), "--all")
        self.assertEqual(before.returncode, 0)

        mirror, _tips, other_before = self.purge()
        self.assertEqual(self.all_hits(mirror), [], "the rewritten mirror still holds the room")
        self.assertEqual(self.G(mirror, "rev-parse", "main:%s" % OTHER).stdout.strip(), other_before)   # what must survive, byte for byte
        self.assertEqual(self.G(mirror, "show", "main:registry/rooms/%s.yaml" % OTHER).returncode, 0)

        self.G(mirror, "push", "-q", "--force", "--mirror", str(self.origin), env=self.env)           # step 4.5 (a person does this by hand)

        a2, b2 = self.clone("operator a fresh"), self.clone("operator b fresh")                   # step 5: a fresh clone, never a merge
        for fresh in (a2, b2):
            self.assertEqual(self.all_hits(fresh), [])
            self.assertEqual(self.G(fresh, "branch", "-r", "--list", "origin/wip/*").stdout.strip(), "")
            self.assertEqual(self.G(fresh, "rev-parse", "HEAD:%s" % OTHER).stdout.strip(), other_before)
            self.assertEqual((fresh / "registry" / "index.md").read_text().count("[removed]"), 1)
            self.G(fresh, "reflog", "expire", "--expire=now", "--all")
            self.G(fresh, "gc", "-q", "--prune=now")
            self.assertEqual(self.all_hits(fresh), [])

        bundle = self.tmp / "after.bundle"                                                          # step 5: a new bundle from the purged repo
        self.G(a2, "bundle", "create", str(bundle), "--all")
        self.assertEqual(self.G(a2, "bundle", "verify", str(bundle)).returncode, 0)
        restored = self.tmp / "from bundle"
        self.G(self.tmp, "clone", "-q", str(bundle), str(restored), env=self.env)
        self.assertEqual(self.all_hits(restored), [])
        old = self.tmp / "from old bundle"                                                           # the control: the old bundle still has it
        self.G(self.tmp, "clone", "-q", str(self.tmp / "before.bundle"), str(old), env=self.env)
        self.assertTrue(self.hits_in_history(old, NAME))

    def test_t14b_a_clone_made_before_the_purge_is_recognised_by_the_recorded_epoch_and_is_discarded_not_merged(self):
        stale_tips = self.old_tips(self.b)
        self.assertGreaterEqual(len(stale_tips), 2)
        mirror, before_tips, _o = self.purge()
        self.G(mirror, "push", "-q", "--force", "--mirror", str(self.origin), env=self.env)
        fresh = self.clone("operator b fresh")
        # the epoch is the list of purged SHAs the operator writes in docs/decisions.md (runbook steps 4.3 and 8): the old tips
        epoch = [s for s in before_tips if self.G(fresh, "cat-file", "-e", s + "^{commit}", check=False).returncode != 0]
        self.assertTrue(epoch, "the purge changed no commit")
        # `git cat-file -e <sha>^{commit}` is the whole recognition: true in the stale clone, false in a fresh one
        for sha in epoch:
            self.assertNotEqual(self.G(fresh, "cat-file", "-e", sha + "^{commit}", check=False).returncode, 0, sha)
        stale_main = self.G(self.b, "rev-parse", "main").stdout.strip()
        self.assertIn(stale_main, epoch)
        self.assertEqual(self.G(self.b, "cat-file", "-e", stale_main + "^{commit}", check=False).returncode, 0)
        self.assertTrue(self.hits_in_history(self.b, NAME), "the stale clone still holds the data: that is the danger")
        # T14a's check: the remote main is no longer a descendant of what the stale clone saw, so `eng open` refuses
        self.G(self.b, "fetch", "-q", "origin")
        self.assertNotEqual(self.G(self.b, "merge-base", "--is-ancestor", stale_main, "origin/main", check=False).returncode, 0)
        # recovery: delete the stale clone and clone again; the fresh one holds none of it
        import shutil
        shutil.rmtree(self.b)
        self.assertFalse(os.path.exists(self.b))
        self.assertEqual(self.all_hits(fresh), [])

    def test_a_purge_that_touches_another_room_would_be_caught_by_the_what_must_survive_check(self):
        # the negative control: a rewrite that also removes the other room changes its tree id, which is the runbook's check
        mirror = self.tmp / "bad mirror.git"
        self.G(self.tmp, "clone", "-q", "--mirror", str(self.origin), str(mirror), env=self.env)
        other_before = self.G(mirror, "rev-parse", "main:%s" % OTHER).stdout.strip()
        self.G(mirror, "filter-branch", "-f", "--index-filter",
          "git rm -r -q --cached --ignore-unmatch %s" % OTHER, "--", "--all", env=self.env)
        self.assertNotEqual(self.G(mirror, "rev-parse", "main:%s" % OTHER, check=False).stdout.strip(), other_before)

    def test_the_proof_commands_are_the_ones_the_runbook_names(self):
        text = (support.ROOT / "docs" / "runbooks" / "delete-room.md").read_text(encoding="utf-8")
        for cmd in ('git log --all --oneline -S"<string>"', "git grep -I -e", "git reflog expire --expire=now --all",
                    "git gc --prune=now", "git rev-parse HEAD:<other room id>", "git cat-file -e <purged sha>^{commit}"):
            self.assertTrue(cmd in text, "the runbook does not name: " + cmd)


if __name__ == "__main__":
    unittest.main()
