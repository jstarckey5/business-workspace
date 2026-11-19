"""Spec 02b: each piece carries its own generated, hash-checked AGENTS.md and CLAUDE.md (DESIGN 1.1, 5): the standing
orders block byte-equal to design/standing-orders.txt, the profile-correct router and the shopping rule; a check
regenerates and compares; the template-hash list the pre-commit scan reads is filled from the same generator."""
import hashlib
import json
import os
import unittest
from pathlib import Path

from tests import brainfix, genfix, support
from bwlib import agentsmd, brainfiles, controlfiles, pieces, runner, scan, skillsgen

PIECES = {"pc_clients": "room", "pc_business": "crm", "pc_outreach": "drafting"}


class Case(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = genfix.workspace(self.tmp)
        self.pcs = {p["id"]: p for p in brainfix.pieces(self.root)}
        self.orders = (self.root / "design" / "standing-orders.txt").read_text()

    def md(self, pid):
        return controlfiles.piece_agents_md(self.root, self.pcs[pid])


class ContentTests(Case):
    def test_each_known_piece_maps_to_its_profile(self):
        for pid, prof in PIECES.items():
            self.assertEqual(controlfiles.piece_profile(self.pcs[pid]), prof)

    def test_an_unknown_sealed_piece_is_room_and_an_unknown_open_piece_is_free(self):
        self.assertEqual(controlfiles.piece_profile({"id": "pc_x", "seal": True}), "room")
        self.assertEqual(controlfiles.piece_profile({"id": "pc_x", "seal": False}), "free")

    def test_the_standing_orders_block_is_byte_equal_to_the_canonical_file(self):
        for pid in PIECES:
            self.assertEqual(agentsmd.extract_block(self.md(pid)), self.orders, pid)

    def test_the_shopping_rule_is_the_canonical_text_with_the_double_quoted_ctx_spelling(self):
        canon = (self.root / "machinery" / "templates" / "shopping-rule.txt").read_text()
        for pid in PIECES:
            t = self.md(pid)
            from bwlib import router
            self.assertEqual(router.extract_shopping(t), canon, pid)
            self.assertIn('"<abs path>/ctx"', t)

    def test_the_file_is_machine_independent(self):
        other = genfix.workspace(self.tmp, "other place")
        for pid in PIECES:
            self.assertEqual(self.md(pid), controlfiles.piece_agents_md(other, brainfix.pieces(other)[[p["id"] for p in brainfix.pieces(other)].index(pid)]))
            for needle in ("/Users", "/home/", str(self.tmp)):
                self.assertNotIn(needle, self.md(pid))

    def test_the_router_is_profile_correct(self):
        want = {"pc_clients": ("`room`", "One sealed client room"), "pc_business": ("`crm`", "The in-house CRM"),
                "pc_outreach": ("`drafting`", "Outreach drafting")}
        for pid, (prof, desc) in want.items():
            t = self.md(pid)
            self.assertIn("`%s`" % pid, t)
            self.assertIn(prof, t)
            self.assertIn(desc, t)
            for other, (oprof, odesc) in want.items():
                if other != pid:
                    self.assertNotIn(odesc, t, (pid, other))
                    self.assertNotIn("under the %s profile" % oprof, t)

    def test_the_sealed_piece_says_rooms_and_the_open_ones_say_web_is_allowed(self):
        """CR-1: the generated text follows `brain/policy`, which now allows web in the crm and drafting profiles."""
        self.assertIn("room", self.md("pc_clients"))
        for pid in ("pc_business", "pc_outreach"):
            self.assertIn("web allowed", self.md(pid))
            self.assertNotIn("no web", self.md(pid))

    def test_it_says_why_the_file_exists_and_not_to_edit_it(self):
        t = self.md("pc_business")
        self.assertIn("GENERATED", t)
        self.assertIn("eng brain skills", t)

    def test_it_stays_inside_the_always_loaded_budget(self):
        for pid in PIECES:
            t = self.md(pid)
            self.assertLessEqual(len(t.splitlines()), runner.AGENTS_MAX_LINES, pid)
            self.assertLessEqual(len(t), runner.AGENTS_MAX_CHARS, pid)

    def test_output_rules_and_escalation_are_copied_from_the_root_file(self):
        root_secs = __import__("bwlib.router", fromlist=["sections"]).sections((self.root / "AGENTS.md").read_text())
        t = self.md("pc_outreach")
        for heading in ("Output rules", "Escalation"):
            self.assertIn("## " + heading, t)
            for line in root_secs[heading]:
                if line.startswith("- "):
                    self.assertIn(line, t, heading)

    def test_the_skills_section_lists_this_pieces_skills_with_both_agents_start_forms(self):
        t = self.md("pc_outreach")
        self.assertIn("frame (explicit-only)", t)
        self.assertIn("$frame", t)                                    # the Codex first-prompt form (unverified, 01b item 9)
        self.assertIn("/frame", t)
        self.assertNotIn("router (model-invocable", t)                # the root's model-invocable skills are not this piece's

    def test_with_no_piece_skill_it_says_so(self):
        for name in ("frame", "draft", "options", "price", "package", "attack"):            # every piece-scope skill (the outreach playbook arrived in 09a)
            os.rename(self.root / "brain" / "skills" / name, self.tmp / ("moved " + name))
        self.assertIn("No skill is installed in this piece", self.md("pc_outreach"))

    def test_only_opaque_piece_ids_appear_never_a_room_id_alias_or_domain(self):
        for pid in PIECES:
            t = self.md(pid)
            self.assertNotRegex(t, r"\brm_[0-9a-f]{4,8}\b")
            self.assertNotRegex(t, r"(?i)\b(?:alias|domain)s?\b.*:")        # nothing from a registry entry
            self.assertEqual(set(__import__("re").findall(r"`(pc_[a-z0-9_]+)`", t)) - set(self.pcs), set())

    def test_claude_md_imports_the_sibling_agents_md(self):
        self.assertEqual(controlfiles.CLAUDE_MD, "@AGENTS.md\n")

    def test_substituted_text_is_never_scanned_again_a_placeholder_inside_a_description_stays_literal(self):
        brainfix.edit(self.root / "brain" / "skills" / "frame" / "SKILL.md", "Start the framing playbook: one question at a time, then stop.",
                      "Mentions {{ESCALATION}} and {{ORDERS}} literally.")
        t = self.md("pc_outreach")
        self.assertIn("Mentions {{ESCALATION}} and {{ORDERS}} literally.", t)
        self.assertEqual(agentsmd.extract_block(t), self.orders)                 # still exactly one block, still byte-equal
        self.assertEqual(t.count(agentsmd.BEGIN), 1)

    def test_an_unknown_placeholder_in_the_template_refuses(self):
        tmpl = self.root / "machinery" / "templates" / "piece-agents.tmpl"
        tmpl.write_text(tmpl.read_text() + "{{SURPRISE}}\n")
        with self.assertRaises(controlfiles.ControlFilesError) as cm:
            self.md("pc_business")
        self.assertIn("placeholder", str(cm.exception))

    def test_a_template_that_drops_the_standing_orders_refuses(self):
        tmpl = self.root / "machinery" / "templates" / "piece-agents.tmpl"
        tmpl.write_text(tmpl.read_text().replace("{{ORDERS}}", ""))
        with self.assertRaises(controlfiles.ControlFilesError):
            self.md("pc_business")

    def test_a_template_that_drops_the_shopping_rule_refuses(self):
        tmpl = self.root / "machinery" / "templates" / "piece-agents.tmpl"
        tmpl.write_text(tmpl.read_text().replace("{{SHOPPING}}", ""))
        with self.assertRaises(controlfiles.ControlFilesError):
            self.md("pc_business")

    def test_a_standing_orders_file_without_a_trailing_newline_refuses(self):
        (self.root / "design" / "standing-orders.txt").write_text(self.orders.rstrip("\n"))
        with self.assertRaises(controlfiles.ControlFilesError):
            self.md("pc_business")


class TreeTests(Case):
    def test_a_piece_tree_has_both_instruction_files_and_the_piece_skills(self):
        t = controlfiles.expected_tree(self.root, "piece", self.pcs["pc_business"])
        self.assertEqual(t["AGENTS.md"].decode(), self.md("pc_business"))
        self.assertEqual(t["CLAUDE.md"], b"@AGENTS.md\n")
        self.assertIn(".claude/skills/frame/SKILL.md", t)
        self.assertIn(".agents/skills/frame/agents/openai.yaml", t)

    def test_the_root_tree_has_skills_only_the_root_files_are_hand_written(self):
        t = controlfiles.expected_tree(self.root, "root")
        self.assertNotIn("AGENTS.md", t)
        self.assertNotIn("CLAUDE.md", t)
        self.assertIn(".agents/skills/router/SKILL.md", t)

    def test_a_piece_tree_needs_the_piece(self):
        with self.assertRaises(controlfiles.ControlFilesError):
            controlfiles.expected_tree(self.root, "piece")


class HashListTests(Case):
    def entries(self):
        return controlfiles.hashlist(self.root)

    def test_entries_have_exactly_the_keys_the_scanner_reads_and_a_valid_digest(self):
        es = self.entries()
        self.assertTrue(es)
        for e in es:
            self.assertEqual(sorted(e), ["in", "path", "sha256"] if "in" in e else ["path", "sha256"])
            if "in" in e:
                self.assertEqual(e["in"], "room")                 # the only scope marker the scanner knows
            self.assertRegex(e["sha256"], r"^[0-9a-f]{64}$")
            self.assertFalse(e["path"].startswith("/"))

    def test_it_covers_every_generated_file_of_every_kind_and_piece(self):
        paths = {(e["path"], e["sha256"]) for e in self.entries()}
        for kind, piece in (("root", None),) + tuple(("piece", p) for p in self.pcs.values()):
            for rel, data in controlfiles.expected_tree(self.root, kind, piece).items():
                self.assertIn((rel, hashlib.sha256(data).hexdigest()), paths, (kind, rel))

    def test_it_is_sorted_and_free_of_duplicates(self):
        es = [e for e in self.entries() if "in" not in e]
        keys = [(e["path"], e["sha256"]) for e in es]
        self.assertEqual(keys, sorted(set(keys)))
        rooms = [(e["path"], e["sha256"]) for e in self.entries() if e.get("in") == "room"]
        self.assertEqual(rooms, sorted(set(rooms)))

    def test_the_rooms_committed_claude_baseline_is_listed_for_a_room_folder_only(self):
        """Since the scan flags an instruction-named file in every directory (cold review M5), the `.claude/` baseline that each
        client room commits (spec 07a) needs an entry: scoped to `rm_<id>/`, byte for byte."""
        from bwlib import roomkit
        want = roomkit.baseline_files(self.root)
        self.assertIn("settings.json", want)
        rooms = {e["path"]: e["sha256"] for e in self.entries() if e.get("in") == "room"}
        self.assertEqual(sorted(p for p in rooms if p.startswith(".claude/")), sorted(".claude/" + k for k in want))
        self.assertEqual(sorted(p for p in rooms if not p.startswith(".claude/")), ["AGENTS.md", "CLAUDE.md"])   # CR-25
        for rel, data in want.items():
            path = ".claude/" + rel
            allow = self.entries()
            self.assertEqual(scan.check_forbidden_name("rm_0001/" + path, data, allow), [], rel)
            self.assertEqual(len(scan.check_forbidden_name("rm_0001/" + path, data + b" ", allow)), 1, rel)
            self.assertEqual(len(scan.check_forbidden_name("rm_0001/notes/" + path, data, allow)), 1, rel)
            if rel == "settings.json":                    # no plain entry exists for it: not allowed at a repo root
                self.assertEqual(len(scan.check_forbidden_name(path, data, allow)), 1, rel)

    def test_a_root_without_the_settings_template_lists_no_room_baseline_and_the_scan_then_refuses_it(self):
        (self.root / "machinery" / "templates" / "claude-project-settings.json").unlink()
        self.assertEqual([e for e in self.entries() if e.get("in") == "room"], [])
        self.assertEqual(len(scan.check_forbidden_name("rm_0001/.claude/settings.json", b"{}\n", self.entries())), 1)

    def test_the_three_pieces_agents_md_variants_are_all_listed_under_the_one_path(self):
        shas = {e["sha256"] for e in self.entries() if e["path"] == "AGENTS.md" and "in" not in e}
        self.assertEqual(len(shas), 3)

    def test_the_rooms_own_agents_md_is_listed_for_a_room_folder_only_byte_for_byte(self):
        """CR-25: each room commits its own AGENTS.md and CLAUDE.md (the client rules), allowed at `rm_<id>/` and nowhere else."""
        from bwlib import roomkit
        allow = self.entries()
        for name, data in roomkit.room_instruction_files(self.root).items():
            self.assertEqual(scan.check_forbidden_name("rm_0001/" + name, data, allow), [], name)
            self.assertEqual(len(scan.check_forbidden_name("rm_0001/" + name, data + b" ", allow)), 1, name)
            self.assertEqual(len(scan.check_forbidden_name("rm_0001/notes/" + name, data, allow)), 1, name)
            self.assertEqual(len(scan.check_forbidden_name("pieces/clients/" + name, data, allow)), 1, name)

    def test_the_clients_piece_file_carries_the_client_rules_and_the_other_pieces_do_not(self):
        shas = {p["id"]: hashlib.sha256(controlfiles.expected_tree(self.root, "piece", p)["AGENTS.md"]).hexdigest()
                for p in self.pcs.values()}
        self.assertEqual(len(set(shas.values())), 3)
        self.assertIn("IV-A1", controlfiles.piece_agents_md(self.root, self.pcs["pc_clients"]))
        for pid in ("pc_business", "pc_outreach"):
            self.assertNotIn("IV-", controlfiles.piece_agents_md(self.root, self.pcs[pid]))

    def test_the_precommit_scan_accepts_each_generated_file_even_in_a_guarded_skill_folder(self):
        brainfix.write(self.root / "brain" / "skills" / "research" / "SKILL.md", genfix.RESEARCH)
        allow = controlfiles.hashlist(self.root)
        for kind, piece in (("root", None), ("piece", self.pcs["pc_outreach"])):
            for rel, data in controlfiles.expected_tree(self.root, kind, piece).items():
                self.assertEqual(scan.check_forbidden_name(rel, data, allow), [], rel)

    def test_a_guarded_skill_folder_is_refused_without_the_list_which_proves_the_list_is_needed(self):
        brainfix.write(self.root / "brain" / "skills" / "research" / "SKILL.md", genfix.RESEARCH)
        rel = ".agents/skills/research/SKILL.md"
        data = controlfiles.expected_tree(self.root, "piece", self.pcs["pc_outreach"])[rel]
        self.assertEqual([f.rule for f in scan.check_forbidden_name(rel, data, [])], ["forbidden-filename"])

    def test_a_one_byte_edit_fails_and_the_same_bytes_at_another_path_fail(self):
        brainfix.write(self.root / "brain" / "skills" / "research" / "SKILL.md", genfix.RESEARCH)
        allow = controlfiles.hashlist(self.root)
        rel = ".claude/skills/research/SKILL.md"
        data = controlfiles.expected_tree(self.root, "piece", self.pcs["pc_outreach"])[rel]
        self.assertEqual(len(scan.check_forbidden_name(rel, data + b" ", allow)), 1)
        self.assertEqual(len(scan.check_forbidden_name("inputs/" + rel, data, allow)), 1)

    def test_write_then_check_is_clean_and_the_file_is_exactly_the_scanner_schema(self):
        controlfiles.write_hashlist(self.root)
        f = self.root / "machinery" / "templates" / "forbidden-allow.json"
        self.assertEqual(json.loads(f.read_text()), {"allow": self.entries()})
        self.assertEqual(controlfiles.check_hashlist(self.root), [])

    def test_check_finds_a_stale_missing_or_extra_entry(self):
        controlfiles.write_hashlist(self.root)
        f = self.root / "machinery" / "templates" / "forbidden-allow.json"
        data = json.loads(f.read_text())
        for label, mutate in (("stale", lambda d: d["allow"][0].update(sha256="0" * 64)),
                              ("missing", lambda d: d["allow"].pop()),
                              ("extra", lambda d: d["allow"].append({"path": "AGENTS.md", "sha256": "1" * 64}))):
            d = json.loads(json.dumps(data))
            mutate(d)
            f.write_text(json.dumps(d))
            got = controlfiles.check_hashlist(self.root)
            self.assertTrue(got, label)
            self.assertEqual({i.code for i in got}, {"generated-files"}, label)
            self.assertIn("forbidden-allow.json", got[0].where)
        f.write_text(json.dumps(data))
        self.assertEqual(controlfiles.check_hashlist(self.root), [])

    def test_check_reports_a_missing_or_unreadable_list(self):
        f = self.root / "machinery" / "templates" / "forbidden-allow.json"
        if f.exists():
            f.unlink()
        self.assertTrue(controlfiles.check_hashlist(self.root))
        f.write_text("not json")
        self.assertTrue(controlfiles.check_hashlist(self.root))

    def test_changing_the_standing_orders_changes_every_piece_hash(self):
        before = {e["sha256"] for e in self.entries() if e["path"] == "AGENTS.md" and "in" not in e}
        (self.root / "design" / "standing-orders.txt").write_text(self.orders + "Extra.\n")
        after = {e["sha256"] for e in self.entries() if e["path"] == "AGENTS.md" and "in" not in e}
        self.assertTrue(before.isdisjoint(after))

    def test_the_committed_list_equals_what_the_generator_produces_now(self):
        """The drift gate on the real tree: after any change to AGENTS.md, brain/policy, brain/skills, the registry, the
        shopping rule or the standing orders, run `./machinery/bin/eng brain skills --write` and commit."""
        self.assertEqual(controlfiles.check_hashlist(support.ROOT), [])


class CheckAndWriteTests(Case):
    def setUp(self):
        super().setUp()
        self.clones = genfix.clone_pieces(self.root, self.env)

    def issues(self):
        return controlfiles.check(self.root, {})

    def by(self, level):
        return [i for i in self.issues() if i.level == level]

    def test_cloned_pieces_without_generated_files_are_a_warning_naming_the_next_command(self):
        got = self.by("warn")
        self.assertEqual(len(got), 3, got)
        self.assertTrue(all(i.code == "generated-files" and "eng brain skills --write" in i.next for i in got))
        self.assertEqual(self.by("fail"), [])

    def test_write_all_then_check_is_clean(self):
        res = controlfiles.write_all(self.root, {})
        self.assertEqual(self.issues(), [])
        for pid, d in self.clones.items():
            self.assertEqual((d / "AGENTS.md").read_text(), self.md(pid))
            self.assertEqual((d / "CLAUDE.md").read_text(), "@AGENTS.md\n")
            self.assertTrue((d / ".agents" / "skills" / "frame" / "agents" / "openai.yaml").is_file())
        self.assertTrue((self.root / ".agents" / "skills" / "router" / "SKILL.md").is_file())
        self.assertIn("pc_business", " ".join(res["written"]))

    def test_write_all_is_idempotent(self):
        controlfiles.write_all(self.root, {})
        snap = {pid: genfix.tree(d) for pid, d in self.clones.items()}
        controlfiles.write_all(self.root, {})
        self.assertEqual(snap, {pid: genfix.tree(d) for pid, d in self.clones.items()})

    def test_a_piece_that_is_not_cloned_is_skipped_not_created(self):
        import shutil
        shutil.rmtree(self.clones["pc_outreach"])
        res = controlfiles.write_all(self.root, {})
        self.assertFalse(self.clones["pc_outreach"].exists())
        self.assertIn("pc_outreach", " ".join(res["skipped"]))

    def test_a_one_byte_edit_of_a_piece_agents_md_fails_and_names_only_the_path(self):
        controlfiles.write_all(self.root, {})
        f = self.clones["pc_business"] / "AGENTS.md"
        f.write_bytes(f.read_bytes() + b"\n")
        got = self.by("fail")
        self.assertEqual(len(got), 1, got)
        self.assertIn("pieces/business/AGENTS.md", got[0].where + got[0].message)
        self.assertNotIn("standing orders", got[0].message.lower().replace("differs", ""))

    def test_a_hand_copied_minimal_file_is_drift(self):
        controlfiles.write_all(self.root, {})
        (self.clones["pc_outreach"] / "AGENTS.md").write_text("Minimal hand-copied file.\n")
        self.assertEqual(len(self.by("fail")), 1)

    def test_an_edited_claude_md_fails(self):
        controlfiles.write_all(self.root, {})
        (self.clones["pc_clients"] / "CLAUDE.md").write_text("@AGENTS.md\nExtra instruction.\n")
        self.assertEqual(len(self.by("fail")), 1)

    def test_a_deleted_generated_file_is_a_warning_but_an_extra_skill_is_a_failure(self):
        controlfiles.write_all(self.root, {})
        (self.clones["pc_business"] / "AGENTS.md").unlink()
        self.assertEqual((len(self.by("fail")), len(self.by("warn"))), (0, 1))
        brainfix.write(self.clones["pc_outreach"] / ".agents" / "skills" / "evil" / "SKILL.md", "---\nname: evil\n---\n")
        self.assertEqual(len(self.by("fail")), 1)

    def test_root_skills_are_checked_only_when_generated(self):
        self.assertEqual([i for i in self.issues() if "root" in i.where], [])
        controlfiles.write_all(self.root, {})
        f = self.root / ".claude" / "skills" / "router" / "SKILL.md"
        f.write_bytes(f.read_bytes() + b"x")
        self.assertEqual(len([i for i in self.by("fail") if ".claude/skills/router" in i.where + i.message]), 1)

    def test_a_piece_that_is_not_cloned_is_not_checked_pending_or_not(self):
        import shutil
        for d in self.clones.values():
            shutil.rmtree(d)
        self.assertEqual(self.issues(), [])
        pcs = brainfix.pieces(self.root)
        for p in pcs:
            p["pending"] = True
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)
        self.assertEqual(self.issues(), [])

    def test_a_plain_folder_without_a_git_repo_is_not_a_clone(self):
        import shutil
        shutil.rmtree(self.clones["pc_business"] / ".git")
        self.assertEqual(len(self.by("warn")), 2)                 # only the two real clones are reported

    def test_a_sealed_repo_path_outside_the_tree_is_honoured(self):
        outside = self.tmp / "sealed outside"
        support.init_repo(outside, self.env)
        controlfiles.write_all(self.root, {"sealed_repo_path": str(outside)})
        self.assertEqual((outside / "AGENTS.md").read_text(), self.md("pc_clients"))
        self.assertEqual(controlfiles.check(self.root, {"sealed_repo_path": str(outside)}), [])

    def test_write_all_refuses_a_symlinked_piece_directory(self):
        import shutil
        d = self.clones["pc_business"]
        shutil.rmtree(d)
        real = self.tmp / "real business"
        support.init_repo(real, self.env)
        os.symlink(real, d)
        res = controlfiles.write_all(self.root, {})
        self.assertFalse((real / "AGENTS.md").exists())
        self.assertIn("pc_business", " ".join(res["skipped"]))

    def test_a_symlinked_piece_folder_fails_the_check_it_is_never_silently_skipped(self):
        import shutil
        d = self.clones["pc_business"]
        shutil.rmtree(d)
        real = self.tmp / "real business"
        support.init_repo(real, self.env)
        os.symlink(real, d)
        got = [i for i in self.issues() if "business" in i.where]
        self.assertEqual(len(got), 1, got)
        self.assertEqual(got[0].level, "fail")
        self.assertIn("symlink", got[0].message)

    def test_a_crashing_check_is_not_a_pass(self):
        (self.root / "registry" / "pieces.yaml").write_text("{ not valid")
        self.assertTrue(controlfiles.check(self.root, {}))


if __name__ == "__main__":
    unittest.main()
