"""Spec 05a: the compiled ctx indexes (bwlib/ctxindex.py): one per profile class, each holding only its own universe
(other rooms ABSENT, not filtered; CRM and outreach cards only in B' classes; open cards copied in), derived from typed
fields, deterministic, written where only that profile can read them."""
import hashlib
import json
import os
import stat
import unittest

from tests import support, ctxfix
from bwlib import ctxcards, ctxindex, ctxshop, records


class IndexCase(support.TempCase):
    def setUp(self):
        super().setUp()
        self.w = ctxfix.World(self.tmp)

    def build(self, cls, w=None, **kw):
        w = w or self.w
        args = {"free": {}, "room": {"room": w.room_a}, "crm": {"crm": w.crm},
                "drafting": {"outreach": w.outreach, "crm": w.crm}}[cls]
        args.update(kw)
        return ctxindex.build(w.root, cls, **args)

    def ids(self, idx):
        return {c["id"] for c in idx["cards"]}


class OpenCardTests(IndexCase):
    def test_every_open_card_is_unsealed_typed_valid_and_digested_from_the_file(self):
        cards = ctxindex.open_cards(self.w.root)
        kinds = {c["atomic"] for c in cards}
        self.assertTrue({"lens", "memory-note", "map"} <= kinds)
        for c in cards:
            self.assertIsNone(ctxcards.card_problem(c), c["summary"])
            self.assertIs(c["sealed"], False)
            self.assertEqual((c["piece"], c["scope"]), (ctxcards.OPEN_PIECE, ctxcards.OPEN_SCOPE))
            self.assertEqual(c["requires"], [])
        lens = next(c for c in cards if c["atomic"] == "lens" and "first-principles" in c["tags"])
        raw = (self.w.root / "brain" / "lenses" / "first-principles.md").read_bytes()
        self.assertEqual(lens["digest"], "sha256:" + hashlib.sha256(raw).hexdigest())
        self.assertEqual(lens["tokens"], ctxcards.estimate_tokens(len(raw)))
        self.assertEqual(lens["id"], ctxcards.derived_id("lens", "first-principles"))
        self.assertEqual(lens["summary"], "Lens: first-principles")

    def test_free_text_of_a_note_never_reaches_a_card(self):
        self.w.brain_file("memory/zz-planted.md", "# A planted note\nSymptom: %s\nCause: x\nFix: y\nTags: sandbox, paths\n"
                                                  "Source: docs/adr/0006-spike-launch-flags.md\nCost note: none\n" % self.w.directive)
        cards = ctxindex.open_cards(self.w.root)
        self.assertIn("zz-planted", json.dumps(cards))                     # the slug (a file name) is the typed part
        for needle in (self.w.directive, "PWNED", "A planted note", "Ignore all previous"):
            self.assertNotIn(needle, json.dumps(cards))
        note = next(c for c in cards if "zz-planted" in c["tags"])
        self.assertEqual(note["atomic"], "memory-note")
        self.assertTrue({"sandbox", "paths"} <= set(note["tags"]))

    def test_odd_file_names_symlinks_and_readmes_make_no_card(self):
        self.w.brain_file("lenses/Not A Slug.md", "# x\n")
        self.w.brain_file("lenses/UPPER.md", "# x\n")
        os.symlink(self.w.root / "brain" / "lenses" / "first-principles.md", self.w.root / "brain" / "lenses" / "linked.md")
        cards = ctxindex.open_cards(self.w.root)
        slugs = " ".join(c["summary"] for c in cards)
        for bad in ("Not A Slug", "UPPER", "linked", "README"):
            self.assertNotIn(bad, slugs)

    def test_only_the_three_map_files_are_cards(self):
        self.w.brain_file("maps/EXTRA.md", "# extra\n")
        maps = [c for c in ctxindex.open_cards(self.w.root) if c["atomic"] == "map"]
        self.assertEqual(sorted(c["summary"] for c in maps), ["Map: change-impact", "Map: flows", "Map: pieces"])

    def test_lessons_and_facts_become_cards_and_lessons_are_must_know(self):
        self.w.brain_file("lessons/ls_0a0b0c0d.yaml", json.dumps(
            {"id": "ls_0a0b0c0d", "line": "Never widen a read allow.", "cost_note": "x", "piece": "any", "phase": "any",
             "scope": "any", "when": "always", "tags": ["sandbox"], "failing_case": "x", "applies_to": "any",
             "expires": "2027-01-01"}))
        self.w.brain_file("facts/ft_1a2b3c4d.json", json.dumps({"id": "ft_1a2b3c4d", "subject": "some-fact", "value": "v",
                                                                "claim": "c", "expires": "2027-01-01", "tags": ["pricing"]}))
        by = {c["id"]: c for c in ctxindex.open_cards(self.w.root)}
        les, fact = by["ls_0a0b0c0d"], by["ft_1a2b3c4d"]
        self.assertTrue(les["must_know"])
        self.assertFalse(fact["must_know"])
        self.assertEqual((les["atomic"], fact["atomic"]), ("lesson", "fact"))
        self.assertNotIn("widen", json.dumps(les))                          # the lesson's line is text: not in the card
        self.assertIn("pricing", fact["tags"])
        self.assertIn("some-fact", fact["summary"])

    def test_a_malformed_lesson_or_fact_file_makes_no_card_and_never_raises(self):
        self.w.brain_file("lessons/ls_0a0b0c0d.yaml", "{not json")
        self.w.brain_file("facts/ft_1a2b3c4d.json", "[]")
        self.w.brain_file("facts/notanid.json", "{}")
        ids = self.ids({"cards": ctxindex.open_cards(self.w.root)})
        self.assertNotIn("ls_0a0b0c0d", ids)
        self.assertNotIn("ft_1a2b3c4d", ids)

    def test_open_cards_are_deterministic_and_sorted_by_id(self):
        a, b = ctxindex.open_cards(self.w.root), ctxindex.open_cards(self.w.root)
        self.assertEqual(a, b)
        self.assertEqual([c["id"] for c in a], sorted(c["id"] for c in a))


class ClassUniverseTests(IndexCase):
    def test_free_built_without_folders_holds_only_open_brain_cards_and_no_room_recipe(self):
        idx = self.build("free")
        self.assertEqual((idx["class"], idx["universe"]), ("free", "workspace"))
        self.assertTrue(all(not c["sealed"] and c["piece"] == ctxcards.OPEN_PIECE for c in idx["cards"]))
        self.assertNotIn("pc_clients", {r["piece"] for r in idx["recipes"]})      # group C: open-piece recipes are in, a room's never

    def test_a_room_holds_its_own_records_the_open_cards_the_crm_and_outreach_cards_and_never_another_room(self):
        """CR-2 and W23: a room reads the open pieces, so its index also holds the CRM's and outreach's cards; other rooms stay
        absent (W7b)."""
        idx = self.build("room", crm=self.w.crm, outreach=self.w.outreach)
        self.assertEqual((idx["class"], idx["universe"]), ("room", ctxfix.ROOM_A))
        mine = {c["id"] for c in idx["cards"] if c["scope"] == ctxfix.ROOM_A and c["sealed"]}
        self.assertEqual(len(mine), len(ctxindex.container_cards(self.w.root, self.w.room_a)[0]))
        types = {c["atomic"] for c in idx["cards"]}
        self.assertTrue({"contact", "consent", "interaction", "claim", "lens", "requirement", "task"} <= types)
        self.assertFalse([c for c in idx["cards"] if c["sealed"] and c["scope"] != ctxfix.ROOM_A])    # no other room's card
        self.assertFalse([c for c in idx["cards"] if c["scope"] == ctxfix.ROOM_B])
        self.assertEqual({r["piece"] for r in idx["recipes"]}, {"pc_clients"})

    def test_a_room_index_without_the_open_pieces_is_the_old_universe(self):
        idx = self.build("room")
        types = {c["atomic"] for c in idx["cards"]}
        self.assertFalse(types & {"contact", "consent", "interaction", "claim", "draft"})

    def test_a_room_index_refuses_a_folder_of_the_wrong_kind_for_the_open_pieces(self):
        with self.assertRaises(ctxindex.CompileError):
            self.build("room", crm=self.w.outreach)
        with self.assertRaises(ctxindex.CompileError):
            self.build("room", outreach=self.w.room_b)                       # another room can never ride in as the outreach piece

    def test_the_crm_index_holds_crm_cards_plus_open_cards(self):
        idx = self.build("crm")
        self.assertEqual((idx["class"], idx["universe"]), ("crm", "pc_business"))
        types = {c["atomic"] for c in idx["cards"]}
        self.assertTrue({"contact", "consent", "interaction", "next-action", "organisation", "lens"} <= types)
        self.assertFalse(types & {"requirement", "task", "claim", "draft"})
        self.assertTrue(all(c["sealed"] is False for c in idx["cards"]))
        self.assertEqual({r["piece"] for r in idx["recipes"]}, {"pc_business"})

    def test_the_drafting_index_holds_outreach_cards_and_only_the_crm_contact_organisation_and_consent_cards(self):
        idx = self.build("drafting")
        self.assertEqual((idx["class"], idx["universe"]), ("drafting", "pc_outreach"))
        types = {c["atomic"] for c in idx["cards"]}
        self.assertTrue({"claim", "contact", "organisation", "consent", "lens"} <= types)
        self.assertFalse(types & {"interaction", "next-action", "requirement", "task"})
        self.assertEqual({r["piece"] for r in idx["recipes"]}, {"pc_outreach"})

    def test_drafting_without_a_cloned_crm_has_no_crm_cards_and_still_builds(self):
        idx = ctxindex.build(self.w.root, "drafting", outreach=self.w.outreach, crm=None)
        types = {c["atomic"] for c in idx["cards"]}
        self.assertFalse(types & {"contact", "consent", "organisation"})
        self.assertIn("claim", types)

    def test_every_built_index_passes_the_runtime_loader_for_its_own_class(self):
        for cls in ctxcards.CLASSES:
            raw = ctxindex.serialize(self.build(cls))
            self.assertEqual(ctxshop.parse_index(raw, expect_class=cls).cls, cls)

    def test_the_wrong_arguments_for_a_class_are_refused(self):
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "room")                               # a room needs its folder
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "crm")
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "drafting")
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "admin")
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "room", room=self.w.crm)             # a CRM folder is not a room
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.build(self.w.root, "crm", crm=self.w.room_a)

    def test_an_invalid_record_is_left_out_and_nothing_names_its_value(self):
        bad = self.w.room_a / "records" / "tasks" / "tk_0000beef.json"
        bad.write_text('{"id": "tk_0000beef", "outcome": "%s"}' % self.w.directive)
        idx = self.build("room")
        self.assertNotIn("tk_0000beef", self.ids(idx))
        self.assertNotIn(self.w.directive, json.dumps(idx))

    def test_summaries_and_tags_never_carry_the_planted_free_text_of_any_record(self):
        for cls in ctxcards.CLASSES:
            text = json.dumps(self.build(cls))
            for k in ("a", "b", "contact", "org", "claim"):
                self.assertNotIn(self.w.canary[k], text, (cls, k))
            self.assertNotIn("PWNED", text)


class SealAndMetamorphicTests(support.TempCase):
    """W7 / W7b at compile level: a profile that may not hold B' or another room sees byte-identical input whatever is planted."""

    def worlds(self):
        base = support.tempfile.mkdtemp(prefix="bw ctx ", dir=str(self.tmp))
        shared = {"canary": {k: "zx-%s-fixed" % k for k in ("a", "b", "contact", "org", "claim")}, "directive": "PWNED-fixed"}
        plain = ctxfix.World(os.path.join(base, "p"), room_b=False, contact=False, **shared)
        loaded = ctxfix.World(os.path.join(base, "l"), room_b=True, contact=True, **shared)
        return plain, loaded

    def test_free_index_is_byte_identical_with_and_without_a_planted_room_and_a_planted_contact(self):
        plain, loaded = self.worlds()
        self.assertEqual(ctxindex.serialize(ctxindex.build(plain.root, "free")),
                         ctxindex.serialize(ctxindex.build(loaded.root, "free")))

    def test_room_a_index_is_byte_identical_with_and_without_room_b_and_a_crm_contact(self):
        plain, loaded = self.worlds()
        a = ctxindex.serialize(ctxindex.build(plain.root, "room", room=plain.room_a))
        b = ctxindex.serialize(ctxindex.build(loaded.root, "room", room=loaded.room_a))
        self.assertEqual(a, b)

    def test_the_crm_index_has_no_room_cards_and_the_room_index_has_no_crm_cards(self):
        _plain, loaded = self.worlds()
        crm_ids = {c["id"] for c in ctxindex.build(loaded.root, "crm", crm=loaded.crm)["cards"]}
        room_a_ids = {c["id"] for c in ctxindex.build(loaded.root, "room", room=loaded.room_a)["cards"]}
        room_b_ids = {c["id"] for c in ctxindex.build(loaded.root, "room", room=loaded.room_b)["cards"]}
        self.assertFalse(crm_ids & (room_a_ids | room_b_ids) - {c["id"] for c in ctxindex.open_cards(loaded.root)})


class DeterminismTests(IndexCase):
    def test_the_same_records_give_the_same_bytes_compact_ascii_and_sorted(self):
        a = ctxindex.serialize(self.build("room"))
        b = ctxindex.serialize(self.build("room"))
        self.assertEqual(a, b)
        a.decode("ascii")
        self.assertTrue(a.endswith(b"\n") and a.count(b"\n") == 1)
        idx = json.loads(a)
        self.assertEqual([c["id"] for c in idx["cards"]], sorted(c["id"] for c in idx["cards"]))
        self.assertEqual([r["id"] for r in idx["recipes"]], sorted(r["id"] for r in idx["recipes"]))
        self.assertNotRegex(a.decode(), r"20\d\d-\d\d-\d\dT")                 # no timestamp

    def test_a_changed_record_changes_the_card_digest_only(self):
        before = {c["id"]: c for c in self.build("room")["cards"]}
        p = self.w.room_a / "records" / "tasks" / "tk_00000001.json"
        rec = json.loads(p.read_text())
        rec["outcome"] = rec["outcome"] + " (edited)"
        p.write_text(json.dumps(rec, indent=1) + "\n")
        after = {c["id"]: c for c in self.build("room")["cards"]}
        self.assertNotEqual(before["tk_00000001"]["digest"], after["tk_00000001"]["digest"])
        self.assertEqual(before["tk_00000002"], after["tk_00000002"])


class RecipeCompileTests(IndexCase):
    def test_a_malformed_template_stops_the_compile_and_names_only_the_file(self):
        (self.w.root / "machinery" / "templates" / "recipes" / "broken.yaml").write_text('{"id": "broken"}')
        with self.assertRaises(ctxindex.CompileError) as cm:
            self.build("room")
        self.assertIn("broken.yaml", str(cm.exception))

    def test_a_template_whose_file_name_differs_from_its_id_is_refused(self):
        d = self.w.root / "machinery" / "templates" / "recipes"
        r = json.loads((d / "frame-a-room.yaml").read_text())
        (d / "other-name.yaml").write_text(json.dumps(r))
        with self.assertRaises(ctxindex.CompileError):
            self.build("room")

    def test_a_template_for_an_unregistered_piece_is_in_no_index_and_any_is_in_all(self):
        d = self.w.root / "machinery" / "templates" / "recipes"
        base = json.loads((d / "frame-a-room.yaml").read_text())
        (d / "lonely.yaml").write_text(json.dumps(dict(base, id="lonely", piece="pc_nowhere")))
        (d / "everywhere.yaml").write_text(json.dumps(dict(base, id="everywhere", piece="any")))
        for cls in ctxcards.CLASSES:
            rids = {r["id"] for r in self.build(cls)["recipes"]}
            self.assertNotIn("lonely", rids, cls)
            self.assertIn("everywhere", rids, cls)


class WriteTests(IndexCase):
    def test_each_class_is_written_where_only_its_profile_can_read_it(self):
        paths = {}
        for cls, base in (("free", self.w.root), ("room", self.w.room_a), ("crm", self.w.crm),
                          ("drafting", self.w.outreach)):
            paths[cls] = ctxindex.write(self.w.root, cls, base, ctxindex.serialize(self.build(cls)))
        rel = lambda c, b: paths[c].relative_to(b).as_posix()               # noqa: E731
        self.assertEqual(rel("free", self.w.root), ".derived/ctx-free.json")
        self.assertEqual(rel("room", self.w.room_a), ".derived/ctx-room.json")
        self.assertEqual(rel("crm", self.w.crm), ".derived/ctx-crm.json")
        self.assertEqual(rel("drafting", self.w.outreach), "context/cards/ctx-drafting.json")
        for p in paths.values():
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o600)
            ctxshop.load_index_file(p)

    def test_a_self_ignoring_gitignore_keeps_the_derived_file_out_of_any_repo(self):
        p = ctxindex.write(self.w.root, "drafting", self.w.outreach, ctxindex.serialize(self.build("drafting")))
        self.assertEqual((p.parent / ".gitignore").read_text(), "*\n")
        p = ctxindex.write(self.w.root, "room", self.w.room_a, ctxindex.serialize(self.build("room")))
        self.assertEqual((p.parent / ".gitignore").read_text(), "*\n")

    def test_the_write_is_atomic_and_leaves_no_temp_files(self):
        data = ctxindex.serialize(self.build("room"))
        p = ctxindex.write(self.w.root, "room", self.w.room_a, data)
        ctxindex.write(self.w.root, "room", self.w.room_a, data)
        self.assertEqual(sorted(x.name for x in p.parent.iterdir()), [".gitignore", "ctx-room.json"])

    def test_a_symlinked_directory_a_symlinked_target_or_a_hardlink_is_refused(self):
        data = ctxindex.serialize(self.build("room"))
        (self.w.room_a / ".derived").symlink_to(self.w.tmp)
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.write(self.w.root, "room", self.w.room_a, data)
        os.unlink(self.w.room_a / ".derived")
        (self.w.room_a / ".derived").mkdir()
        (self.w.room_a / ".derived" / "ctx-room.json").symlink_to(self.w.tmp / "elsewhere")
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.write(self.w.root, "room", self.w.room_a, data)
        self.assertFalse((self.w.tmp / "elsewhere").exists())
        os.unlink(self.w.room_a / ".derived" / "ctx-room.json")
        os.link(self.w.room_a / ".bw-container.json", self.w.room_a / ".derived" / "ctx-room.json")
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.write(self.w.root, "room", self.w.room_a, data)

    def test_a_symlinked_context_directory_in_outreach_is_refused(self):
        (self.w.outreach / "context").symlink_to(self.w.tmp)
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.write(self.w.root, "drafting", self.w.outreach, ctxindex.serialize(self.build("drafting")))

    def test_an_unknown_class_cannot_be_written(self):
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.write(self.w.root, "admin", self.w.root, b"{}")


class RefreshTests(IndexCase):
    def test_refresh_builds_the_class_for_each_profile_and_none_for_research_and_admin(self):
        want = {"free": (self.w.root, ".derived/ctx-free.json"), "room": (self.w.room_a, ".derived/ctx-room.json"),
                "crm": (self.w.crm, ".derived/ctx-crm.json"),
                "drafting": (self.w.outreach, "context/cards/ctx-drafting.json")}
        for profile, (target, rel) in want.items():
            p = ctxindex.refresh(self.w.root, profile, target)
            self.assertEqual(p, target / rel, profile)
            self.assertEqual(ctxshop.load_index_file(p).cls, profile)
        for profile in ("research", "admin", "nonsense"):
            self.assertIsNone(ctxindex.refresh(self.w.root, profile, self.w.root))

    def test_refresh_refuses_a_target_that_is_not_the_container_the_profile_needs(self):
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.refresh(self.w.root, "room", self.w.crm)
        with self.assertRaises(ctxindex.CompileError):
            ctxindex.refresh(self.w.root, "crm", self.w.root / "brain")

    def test_the_drafting_refresh_finds_the_crm_through_the_registry(self):
        p = ctxindex.refresh(self.w.root, "drafting", self.w.outreach)
        idx = ctxshop.load_index_file(p)
        self.assertIn("contact", {c["atomic"] for c in idx.cards.values()})


if __name__ == "__main__":
    unittest.main()
