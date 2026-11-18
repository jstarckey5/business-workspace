"""Spec 08a (W10): the `eng intake --eml | --ics | --mark-client` forms end to end: through the verb's own entry point with
injected seams, and through the real `eng.py` in a subprocess (argument parsing, the sealed registry read as the human
from a fixture sealed repo, the per-machine config and state directories of a temp world). Synthetic mail only."""
import dataclasses
import io
import json
import unittest
from pathlib import Path

from tests import support, recfix, crmfix, approvefix as fx
from tests.crmfix import CrmWorld, Mail, Cal, tok
from bwlib import approve, crmimport, sentinel

ENG = [support.PYTHON, "-I", str(support.ROOT / "machinery" / "lib" / "eng.py")]
CT = recfix.rid("contact", 1)


class RunCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = CrmWorld(self.tmp)
        self.b = self.w.crm("jacob")
        recfix.put(self.b, "organisation", 1)
        recfix.put(self.b, "contact", 1)
        self.staging = self.tmp / "bw staging"
        self.registry = lambda: {}                                                   # noqa: E731

    def deps(self, **kw):
        base = self.w.approve_deps("jacob", [], **{k: v for k, v in kw.items() if k in ("sentinel_result", "table")})
        extra = dict(cfg={}, staging=self.staging, registry=self.registry, tomb_root=self.w.root)
        extra.update({k: v for k, v in kw.items() if k in extra})
        d = crmimport.ImportDeps(**{**{f.name: getattr(base, f.name) for f in dataclasses.fields(approve.Deps)}, **extra})
        d.out, d.err = io.StringIO(), io.StringIO()
        return d

    def run_form(self, argv, **kw):
        d = self.deps(**kw)
        rc = crmimport.run(list(argv), d)
        return rc, d.out.getvalue(), d.err.getvalue()

    def stage(self, data, name="mail.eml"):
        return crmfix.stage(self.tmp, name, data)[1]

    def interactions(self):
        return sorted((self.b / "interactions").glob("ix_*.json"))


class EmlFormTests(RunCase):
    def test_a_staged_mail_is_imported_as_typed_fields_and_the_output_holds_no_value(self):
        m = Mail()
        f = self.stage(m.bytes())
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        (ix,) = self.interactions()
        self.assertIn(ix.stem, out)
        for v in m.canaries() + [m.sender, m.message_id]:
            self.assertNotIn(v, out + err)
        for v in m.canaries():
            self.assertEqual(crmfix.anywhere(self.b, v), [])
        self.assertTrue(f.exists())                                                  # the staged file is the person's
        self.assertIn("staged", out)                                                 # and the output says to delete it

    def test_the_folder_defaults_to_the_current_directory_and_the_person_is_the_repo_local_identity(self):
        import os
        f = self.stage(Mail().bytes())
        old = os.getcwd()
        os.chdir(self.b)
        try:
            rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--direction", "out"])
        finally:
            os.chdir(old)
        self.assertEqual(rc, 0, err)
        self.assertEqual(json.loads(self.interactions()[0].read_text())["sender"], "jacob")

    def test_the_staging_guards_of_eng_intake_apply_to_a_mail_too(self):
        outside = self.tmp / "elsewhere"
        outside.mkdir()
        (outside / "mail.eml").write_bytes(Mail().bytes())
        rc, out, err = self.run_form(["--eml", str(outside / "mail.eml"), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 1)
        self.assertIn("Next:", err)
        link = self.staging / "link.eml"
        self.staging.mkdir(exist_ok=True)
        link.symlink_to(outside / "mail.eml")
        rc, out, err = self.run_form(["--eml", str(link), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 1)
        named = self.staging / ".claude" / "mail.eml"
        named.parent.mkdir()
        named.write_bytes(Mail().bytes())
        rc, out, err = self.run_form(["--eml", str(named), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 1)
        self.assertEqual(self.interactions(), [])

    def test_usage_errors(self):
        f = self.stage(Mail().bytes())
        for argv in ([], ["--eml"], ["--eml", str(f)], ["--eml", str(f), "--contact", "nope", "--to", str(self.b)],
                     ["--eml", str(f), "--ics", str(f), "--contact", CT], ["--eml", str(f), "--contact", CT, "--paste"],
                     ["--ics", str(f), "--contact", CT, "--reply-kind", "positive"],
                     ["--mark-client"], ["--mark-client", "ix_00000001", "--contact", CT]):
            rc, out, err = self.run_form(argv)
            self.assertEqual(rc, 2, argv)
            self.assertIn("usage", err, argv)
        self.assertEqual(self.interactions(), [])

    def test_an_unsubscribe_reply_names_the_consent_verb_in_the_output(self):
        f = self.stage(Mail().bytes())
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--reply-kind", "unsubscribe", "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        self.assertIn("Next: eng approve --consent %s unsubscribe" % CT, out)

    def test_a_client_domain_thread_is_refused_with_the_route_and_exit_1(self):
        dom = "client-%s.invalid" % tok()
        f = self.stage(Mail(domain=dom).bytes())
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)],
                                     registry=lambda: {"rm_beef": [dom]})
        self.assertEqual(rc, 1)
        self.assertIn("clients intake", err)
        self.assertNotIn(dom, out + err)
        self.assertEqual(self.interactions(), [])


class IcsFormTests(RunCase):
    def test_a_staged_calendar_file_is_imported_with_the_machine_salt(self):
        cal = Cal()
        f = self.stage(cal.bytes(), "meeting.ics")
        rc, out, err = self.run_form(["--ics", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        r = json.loads(self.interactions()[0].read_text())
        self.assertEqual((r["channel"], r["attendees_count"], r["thread_pointer"]), ("meeting", 2, crmimport.pointer_of(cal.uid, "uid")))
        self.assertTrue((self.tmp / "bw config" / "tombstone-salt").is_file())
        for v in cal.canaries():
            self.assertEqual(crmfix.anywhere(self.b, v), [])
            self.assertNotIn(v, out + err)


class MarkClientFormTests(RunCase):
    def test_marking_removes_the_interaction_and_a_reimport_is_then_refused(self):
        m = Mail()
        f = self.stage(m.bytes())
        self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        (ix,) = self.interactions()
        rc, out, err = self.run_form(["--mark-client", ix.stem, "--to", str(self.b)])
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.interactions(), [])
        self.assertIn("clients intake", out)
        self.assertIn("history", out)                                                # working tree only: said plainly
        rc, out, err = self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        self.assertEqual(rc, 1)
        self.assertIn("marked as a client", err)

    def test_it_refuses_inside_a_sandbox_and_under_an_agent_and_changes_nothing(self):
        f = self.stage(Mail().bytes())
        self.run_form(["--eml", str(f), "--contact", CT, "--to", str(self.b)])
        (ix,) = self.interactions()
        before = support.tree_hash(self.b)
        rc, out, err = self.run_form(["--mark-client", ix.stem, "--to", str(self.b)],
                                     sentinel_result=(False, sentinel.EXIT_SANDBOXED, "REFUSED: sandboxed"))
        self.assertEqual(rc, sentinel.EXIT_SANDBOXED)
        rc, out, err = self.run_form(["--mark-client", ix.stem, "--to", str(self.b)],
                                     table={4242: (4000, "Python"), 4000: (3000, "claude"), 3000: (1, "Terminal")})
        self.assertEqual(rc, approve.EXIT_AGENT)
        self.assertEqual(support.tree_hash(self.b), before)


class RealEngTests(support.TempCase):
    """The real `eng.py` in a subprocess: the sealed repo is a fixture, the registry is read as the human."""

    def setUp(self):
        super().setUp()
        self.env = support.clean_env(self.tmp)
        self.crm = support.init_repo(self.tmp / "work space" / "crm", self.env, email="301910805+jstarckey5@users.noreply.github.com")
        recfix.container(self.crm, "crm")
        recfix.put(self.crm, "organisation", 1)
        recfix.put(self.crm, "contact", 1)
        self.sealed = support.init_repo(self.tmp / "work space" / "sealed", self.env)
        cfg = Path(self.env["BW_CONFIG_DIR"])
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "tools.json").write_text(json.dumps({"sealed_repo_path": str(self.sealed)}))
        (cfg / "tools.json").chmod(0o600)
        self.staging = Path(self.env["BW_STATE_DIR"]) / "staging"
        self.staging.mkdir(parents=True)
        self.staging.chmod(0o700)

    def eng(self, *args):
        return support.run(ENG + [str(a) for a in args], env=self.env, cwd=self.crm)

    def stage(self, data, name="mail.eml"):
        (self.staging / name).write_bytes(data)
        return self.staging / name

    def test_an_import_through_the_real_verb_with_no_client_registered_yet(self):
        m = Mail()
        r = self.eng("intake", "--eml", self.stage(m.bytes()), "--contact", CT)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(list((self.crm / "interactions").glob("ix_*.json"))), 1)
        for v in m.canaries():
            self.assertEqual(crmfix.anywhere(self.crm, v), [])
            self.assertNotIn(v, r.stdout + r.stderr)

    def test_a_client_domain_in_the_fixture_sealed_registry_routes_the_thread_away(self):
        dom = "client-%s.invalid" % tok()
        crmfix.write_room_registry(self.sealed, "rm_0a0a", [dom])
        r = self.eng("intake", "--eml", self.stage(Mail(domain=dom).bytes()), "--contact", CT)
        self.assertEqual(r.returncode, 1)
        self.assertIn("clients intake", r.stderr)
        self.assertIn("rm_0a0a", r.stderr)
        self.assertNotIn(dom, r.stdout + r.stderr)
        self.assertEqual(list((self.crm / "interactions").glob("ix_*.json")), [])

    def test_an_unreadable_or_malformed_registry_refuses_every_import_fail_closed(self):
        reg = crmfix.write_room_registry(self.sealed, "rm_0a0a", ["x.invalid"])
        reg.write_text("{not json")
        r = self.eng("intake", "--eml", self.stage(Mail().bytes()), "--contact", CT)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Next:", r.stderr)
        self.assertEqual(list((self.crm / "interactions").glob("ix_*.json")), [])

    def test_a_sealed_repo_that_is_expected_but_not_cloned_refuses_fail_closed(self):
        (self.crm / "x").write_text("")
        import shutil
        shutil.rmtree(self.sealed)
        r = self.eng("intake", "--eml", self.stage(Mail().bytes()), "--contact", CT)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not cloned", r.stderr)

    def test_the_old_file_intake_still_refuses_a_crm_and_still_points_at_the_import(self):
        f = self.stage(b"plain text", "note.txt")
        r = self.eng("intake", f)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Next:", r.stderr)


if __name__ == "__main__":
    unittest.main()
