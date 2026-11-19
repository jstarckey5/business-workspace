"""Spec 08a: W7b (metamorphic) for the CRM, as far as the context shop exists.

Everything a session is HANDED at launch (the generated settings with its deny lists, the argv, the 0600 context file,
the environment) and everything generated for it to load (`CONTEXT.md`, the per-directory load report) must be
byte-identical with and without a planted CRM contact for a profile that may not hold B' (`free`), and for the `crm`
profile with and without a planted sealed room. `ctx` and the prompt hook are spec 05a and do not exist yet: the same
comparison on their output is 05a's W7b row; until then this is the part that can be checked, and a live session
confirmation of "no hook output" is tests/agent/test_crm_wall.py.

Non-vacuity: the same comparison for the `room` profile DOES change when another room is planted, so the comparison can
see a planted thing when the profile depends on it."""
import hashlib
import json
import unittest

from tests import support, canary, recfix, crmfix
from bwlib import budgets, contextmd, crm, launch, pin

PEOPLE = {"jacob"}


class W7bCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        self.claude = self.tmp / "fake bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_text("#!/bin/bash\nexit 0\n")
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, interpreter_sha="f" * 64,
                  confirm=lambda d, s: d[:12])
        self.environ = {"PATH": "/usr/bin:/bin", "HOME": str(self.c.home), "TERM": "xterm", "LANG": "en_US.UTF-8"}
        (self.c.business / ".bw-container.json").write_text(json.dumps({"kind": "crm"}))

    def artifacts(self, profile, room=None):
        # no pieces_env: the launcher reads the rooms that really exist in the sealed folder, so a planted room is seen
        p = launch.build_plan(root=self.c.root, profile=profile, room=room, cfg=self.cfg, config_dir=self.c.config_dir,
                              state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {})
        norm = lambda text: text.replace(p.session_id, "SID")                       # noqa: E731
        return {"files": [(norm(str(f.path)), norm(f.text)) for f in p.files], "argv": [norm(a) for a in p.argv],
                "env": {k: norm(v) for k, v in sorted(p.env.items())}, "cwd": norm(str(p.cwd)), "web": p.web,
                "notes": p.notes}

    def generated(self):
        pcs = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        return {"context": contextmd.generate(pcs), "loads": budgets.render(budgets.report(self.c.root))}

    def plant_contact(self):
        name = self.c.canary["contact"]
        recfix.put(self.c.business, "organisation", 1)
        recfix.put(self.c.business, "contact", 5, name=name, org=recfix.rid("organisation", 1))
        recfix.put(self.c.business, "next-action", 5, contact=recfix.rid("contact", 5), due="2020-01-01")
        crm.write_board(self.c.business, people=PEOPLE)
        return name

    def plant_room(self, n="rm_0003"):
        room = self.c.sealed / n
        (room / "records").mkdir(parents=True)
        (room / "notes.md").write_text("client note %s\n" % self.c.canary["room_a"])
        (room / ".bw-container.json").write_text(json.dumps({"kind": "room", "scope": n}))
        crmfix.write_room_registry(self.c.sealed, n, ["planted-%s.invalid" % n], aliases=["Planted Co"],
                                   canaries=[self.c.canary["room_b"]])


class FreeProfileTests(W7bCase):
    def test_the_free_launch_artifacts_are_byte_identical_with_and_without_a_planted_contact(self):
        before = self.artifacts("free")
        name = self.plant_contact()
        after = self.artifacts("free")
        self.assertEqual(before, after)
        self.assertNotIn(name, json.dumps(after))
        self.assertNotIn(recfix.rid("contact", 5), json.dumps(after))

    def test_the_generated_orientation_and_the_load_report_do_not_change_with_a_planted_contact(self):
        before = self.generated()
        name = self.plant_contact()
        after = self.generated()
        self.assertEqual(before, after)
        self.assertNotIn(name, json.dumps(after))

    def test_the_research_and_admin_launches_are_equally_blind_to_it(self):
        for profile in ("research", "admin"):
            before = self.artifacts(profile)
            self.plant_contact()
            self.assertEqual(before, self.artifacts(profile), profile)


class CrmProfileTests(W7bCase):
    def test_the_crm_launch_artifacts_are_byte_identical_with_and_without_a_planted_sealed_room(self):
        before = self.artifacts("crm")
        self.plant_room()
        after = self.artifacts("crm")
        self.assertEqual(before, after)
        self.assertNotIn(self.c.canary["room_a"], json.dumps(after))
        self.assertNotIn("planted-rm_0003", json.dumps(after))

    def test_the_crm_launch_artifacts_are_byte_identical_with_and_without_a_planted_contact_too(self):
        """The spec's literal row: the crm profile MAY read the contact, but through its tools, never through the launch."""
        before = self.artifacts("crm")
        self.plant_contact()
        self.assertEqual(before, self.artifacts("crm"))

    def test_the_crm_launch_holds_no_contact_either_it_reads_records_through_tools_not_the_launch_text(self):
        name = self.plant_contact()
        a = self.artifacts("crm")
        self.assertNotIn(name, json.dumps(a))
        self.assertNotIn(recfix.rid("contact", 5), json.dumps(a))
        self.assertEqual(a["cwd"], str(self.c.business))
        self.assertTrue(a["web"])                                     # CR-1: the crm profile has web


class NonVacuityTests(W7bCase):
    def test_the_comparison_sees_a_planted_room_where_the_profile_depends_on_it(self):
        before = self.artifacts("room", "rm_0001")
        self.plant_room()
        self.assertNotEqual(before, self.artifacts("room", "rm_0001"))

    def test_the_comparison_sees_a_changed_registry_for_the_free_profile(self):
        before = self.artifacts("free")
        pcs = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        pcs.append({"id": "pc_notes", "kind": "open", "path": "pieces/notes", "repo": "bw-notes", "owner": "jstarckey5",
                    "seal": False, "pending": False})
        (self.c.root / "registry" / "pieces.yaml").write_text(json.dumps(pcs, indent=2) + "\n")
        self.assertNotEqual(before, self.artifacts("free"))


if __name__ == "__main__":
    unittest.main()
