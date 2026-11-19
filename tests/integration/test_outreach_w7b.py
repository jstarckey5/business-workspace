"""Spec 09a: W7b (metamorphic) for the outreach piece, as far as the context shop exists. Re-runs the 08a method with a planted
draft, claim, filed page and CRM contact.

Everything a session is HANDED at launch (the generated settings with their deny lists, the argv, the 0600 context file, the
environment) and everything generated for it to load (`CONTEXT.md`, the per-directory load report) must be byte-identical with
and without a planted prospect for every profile that may not hold B' (free, research, crm, admin) and, for the `drafting`
profile, which MAY read it, because it reads through its tools and never through the launch text. `ctx` and the prompt hook are
spec 05a: the comparison on their output is 05a's W7b row; a live session's "no hook output" is tests/agent/test_outreach_wall.py.

Non-vacuity: the `drafting` launch differs from the `crm` launch (it carries the CRM as a read-only add-dir), and a changed B' set
in the registry changes the `free` launch, so the comparison can see what it is looking for."""
import hashlib
import json
import unittest

from tests import support, canary, recfix
from tests import outreachfix as of
from bwlib import budgets, contextmd, launch, pin


class W7bCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.c = canary.build(self.tmp)
        reg = json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())
        (self.c.root / "registry" / "pieces.yaml").write_text(json.dumps(reg, indent=2) + "\n")
        self.claude = self.tmp / "fake bin" / "claude"
        self.claude.parent.mkdir()
        self.claude.write_text("#!/bin/bash\nexit 0\n")
        self.claude.chmod(0o755)
        self.cfg = {"claude": {"path": str(self.claude), "real_path": str(self.claude),
                               "sha256": hashlib.sha256(self.claude.read_bytes()).hexdigest()},
                    "python": {"sha256": "f" * 64}, "model_pin": "claude-sonnet-5-5", "sealed_repo_path": None}
        pin.repin(self.c.root, self.c.policy_env().pieces, self.c.config_dir, interpreter_sha="f" * 64, confirm=lambda d, s: d[:12])
        self.environ = {"PATH": "/usr/bin:/bin", "HOME": str(self.c.home), "TERM": "xterm", "LANG": "en_US.UTF-8"}
        (self.c.business / ".bw-container.json").write_text(json.dumps({"kind": "crm", "piece": "pc_business"}))
        (self.c.outreach / ".bw-container.json").write_text(json.dumps({"kind": "outreach", "piece": "pc_outreach"}))

    def artifacts(self, profile):
        p = launch.build_plan(root=self.c.root, profile=profile, room=None, cfg=self.cfg, config_dir=self.c.config_dir,
                              state_dir=self.c.state_dir, environ=self.environ, proc_table=lambda: {})
        norm = lambda text: text.replace(p.session_id, "SID")                       # noqa: E731
        return {"files": [(norm(str(f.path)), norm(f.text)) for f in p.files], "argv": [norm(a) for a in p.argv],
                "env": {k: norm(v) for k, v in sorted(p.env.items())}, "cwd": norm(str(p.cwd)), "web": p.web, "notes": p.notes}

    def generated(self):
        pcs = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        return {"context": contextmd.generate(pcs), "loads": budgets.render(budgets.report(self.c.root))}

    def plant(self):
        """A prospect everywhere it can live: CRM contact, filed page, claim, draft, board."""
        p = of.Pieces(self.tmp / "unused", out=self.c.outreach, crm_dir=self.c.business)
        name = self.c.canary["contact"]
        recfix.put(self.c.business, "contact", 1, name=name, org=of.OG)
        p.file_page(html=of.PAGE_HTML.replace("About us", "About us %s" % self.c.canary["draft"]))
        p.claim()
        p.draft()
        return name, self.c.canary["draft"]


class LaunchBlindnessTests(W7bCase):
    def test_the_launch_of_every_profile_but_drafting_is_identical_with_and_without_a_planted_prospect(self):
        for profile in ("free", "research", "crm", "admin"):
            before = self.artifacts(profile)
            name, secret = self.plant()
            after = self.artifacts(profile)
            self.assertEqual(before, after, profile)
            blob = json.dumps(after)
            for s in (name, secret, of.DR, of.CT, of.CL):
                self.assertNotIn(s, blob, (profile, s))

    def test_the_drafting_launch_holds_no_prospect_either_it_reads_through_its_tools(self):
        before = self.artifacts("drafting")
        name, secret = self.plant()
        after = self.artifacts("drafting")
        self.assertEqual(before, after)
        blob = json.dumps(after)
        for s in (name, secret, of.DR, of.CT, of.CL):
            self.assertNotIn(s, blob)
        self.assertEqual(after["cwd"], str(self.c.outreach))

    def test_the_generated_orientation_and_the_load_report_do_not_change_with_a_planted_prospect(self):
        before = self.generated()
        name, secret = self.plant()
        after = self.generated()
        self.assertEqual(before, after)
        self.assertNotIn(name, json.dumps(after))
        self.assertNotIn(secret, json.dumps(after))


class NonVacuityTests(W7bCase):
    def test_the_drafting_launch_differs_from_the_crm_launch_it_carries_the_crm_as_a_read_only_directory(self):
        d, c = self.artifacts("drafting"), self.artifacts("crm")
        self.assertIn("--add-dir=%s" % self.c.business, d["argv"])
        self.assertNotIn("--add-dir=%s" % self.c.business, c["argv"])
        self.assertNotEqual(d["files"], c["files"])

    def test_the_comparison_sees_a_changed_registry_for_the_free_profile(self):
        before = self.artifacts("free")
        pcs = json.loads((self.c.root / "registry" / "pieces.yaml").read_text())
        pcs.append({"id": "pc_notes", "kind": "open", "path": "pieces/notes", "repo": "bw-notes", "owner": "jstarckey5",
                    "seal": False, "pending": False})
        (self.c.root / "registry" / "pieces.yaml").write_text(json.dumps(pcs, indent=2) + "\n")
        self.assertNotEqual(before, self.artifacts("free"))

    def test_the_free_launch_no_longer_denies_the_outreach_folders_they_are_ordinary_folders(self):
        a = self.artifacts("free")
        settings = json.loads(next(t for p, t in a["files"] if p.endswith("settings.json")))
        self.assertNotIn("sandbox", settings)                         # CR-20: the default wall is deny rules and hooks
        deny = settings["permissions"]["deny"]
        for sub in ("inputs", ".derived", "prospect-research", "drafts", "send-log"):
            self.assertNotIn("Read(/%s)" % (self.c.outreach / sub), deny, sub)


if __name__ == "__main__":
    unittest.main()
