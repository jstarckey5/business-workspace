"""Spec 03: brain/maps (piece map, flows, CHANGE-IMPACT.md over facts with opaque ids) and the drift check (W4 part)."""
import json
import unittest

from tests import brainfix, support
from bwlib import maps, policy

PIECES = [
    {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "jstarckey5",
     "seal": True, "pending": False},
    {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "owner": "jstarckey5",
     "seal": False, "b_prime": ["**"], "pending": False},
]
ALL_PRESENT = maps.Clones(present={"pc_clients", "pc_business"}, unregistered=[])


class ParseTests(unittest.TestCase):
    def test_piece_line_round_trip(self):
        line = maps.render_piece_line(PIECES[0])
        self.assertEqual(line, "- pc_clients: kind=sealed-repo repo=bw-clients path=pieces/clients seal=yes")
        self.assertEqual(maps.parse_pieces(line + "\n"),
                         [{"id": "pc_clients", "kind": "sealed-repo", "repo": "bw-clients", "path": "pieces/clients",
                           "seal": True}])

    def test_prose_and_blank_lines_are_ignored_and_a_trailing_description_allowed(self):
        text = "# Piece map\n\nIntro prose.\n- pc_business: kind=open repo=bw-business path=pieces/business seal=no; holds: the CRM\n"
        (p,) = maps.parse_pieces(text)
        self.assertEqual((p["id"], p["seal"]), ("pc_business", False))

    def test_malformed_piece_line_raises(self):
        for bad in ("- pc_x: kind=open repo=r", "- pc_x: kind=open repo=r path=p seal=maybe", "- notapiece: kind=open repo=r path=p seal=no",
                    "- pc_x: kind=open repo=r path=p seal=no kind=open"):
            with self.subTest(bad=bad), self.assertRaises(maps.MapError):
                maps.parse_pieces(bad + "\n")

    def test_impact_line(self):
        (e,) = maps.parse_impact("- fact: price (pc_clients/*) -> re-check: pc_outreach drafts that cite it, pc_business interactions; owner: both\n")
        self.assertEqual(e["fact"], "price")
        self.assertEqual(e["piece"], "pc_clients")
        self.assertEqual(e["glob"], "*")
        self.assertEqual([r[0] for r in e["recheck"]], ["pc_outreach", "pc_business"])
        self.assertEqual(e["owner"], "both")

    def test_impact_malformed_raises(self):
        for bad in ("- fact: price pc_clients -> re-check: pc_x y; owner: both", "- fact: price (pc_clients/*) -> re-check: ; owner: both",
                    "- fact: price (pc_clients/*) -> re-check: pc_x y", "- fact: price (pc_clients/*) -> check: pc_x y; owner: both"):
            with self.subTest(bad=bad), self.assertRaises(maps.MapError):
                maps.parse_impact(bad + "\n")

    def test_flows_lines(self):
        flows = maps.parse_flows("- free: started=root web=yes\n- room: started=room web=none\n")
        self.assertEqual(flows, {"free": {"started": "root", "web": "yes"}, "room": {"started": "room", "web": "none"}})


class CheckTests(support.TempCase):
    """Drift checks run on a minimal workspace, then plants break one thing each."""

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        brainfix.put_json(self.root / "registry" / "pieces.yaml", PIECES)
        brainfix.put_json(self.root / "registry" / "people.yaml", {"people": [{"id": "jacob", "emails": ["j@example.invalid"]},
                                                                              {"id": "jake", "emails": ["k@example.invalid"]}]})
        brainfix.write(self.root / "brain" / "maps" / "PIECES.md",
                       "# Pieces\n" + "".join(maps.render_piece_line(p) + "\n" for p in PIECES))
        brainfix.write(self.root / "brain" / "maps" / "FLOWS.md", "# Flows\n" + "".join(
            "- %s: started=x web=%s\n" % (n, w) for n, w in self.profile_webs().items()))
        brainfix.write(self.root / "brain" / "maps" / "CHANGE-IMPACT.md",
                       "# Impact\n- fact: price (pc_clients/*) -> re-check: pc_business interactions; owner: both\n")
        for n in policy.PROFILES:       # policy files with the web value the flows file states
            brainfix.put_json(self.root / "brain" / "policy" / (n + ".yaml"), {"profile": n, "web": self.profile_webs()[n]})

    @staticmethod
    def profile_webs():
        # CR-1: web in every profile; `research` keeps its allowlist; `admin` is `none` by default
        return {"free": "yes", "research": "allowlist", "crm": "yes", "drafting": "yes", "room": "yes", "admin": "none"}

    def check(self, **kw):
        kw.setdefault("clones", ALL_PRESENT)
        return maps.check(self.root, **kw)

    def codes(self, **kw):
        return [(i.code, i.level) for i in self.check(**kw)]

    def test_clean(self):
        self.assertEqual(self.check(), [])

    def test_map_lists_a_piece_the_registry_does_not_have(self):
        with (self.root / "brain" / "maps" / "PIECES.md").open("a") as f:
            f.write("- pc_ghost: kind=open repo=bw-ghost path=pieces/ghost seal=no\n")
        got = self.check()
        self.assertEqual([i.code for i in got], ["map-drift"])
        self.assertIn("pc_ghost", got[0].message)

    def test_registry_has_a_piece_the_map_lacks(self):
        brainfix.write(self.root / "brain" / "maps" / "PIECES.md", "# Pieces\n" + maps.render_piece_line(PIECES[0]) + "\n")
        got = self.check()
        self.assertEqual([i.code for i in got], ["map-drift"])
        self.assertIn("pc_business", got[0].message)

    def test_field_mismatch_names_the_field_not_the_value(self):
        brainfix.edit(self.root / "brain" / "maps" / "PIECES.md", "repo=bw-business", "repo=bw-other")
        got = self.check()
        self.assertEqual([i.code for i in got], ["map-drift"])
        self.assertIn("repo", got[0].message)
        self.assertNotIn("bw-other", got[0].message)

    def test_cloned_folder_with_no_registry_entry_is_drift(self):
        got = self.check(clones=maps.Clones(present={"pc_clients", "pc_business"}, unregistered=["pieces/stray"]))
        self.assertEqual([(i.code, i.level) for i in got], [("map-drift", "fail")])
        self.assertIn("pieces/stray", got[0].message)

    def test_registered_non_pending_piece_not_cloned_is_a_warning_not_a_failure(self):
        got = self.check(clones=maps.Clones(present={"pc_clients"}, unregistered=[]))
        self.assertEqual([(i.code, i.level) for i in got], [("map-drift", "warn")])
        self.assertIn("pc_business", got[0].message)
        self.assertIn("setup.sh", got[0].next)

    def test_pending_piece_not_cloned_is_fine(self):
        p = [dict(PIECES[0]), dict(PIECES[1], pending=True)]
        brainfix.put_json(self.root / "registry" / "pieces.yaml", p)
        self.assertEqual(self.check(clones=maps.Clones(present={"pc_clients"}, unregistered=[])), [])

    def test_flows_must_cover_exactly_the_policy_profiles(self):
        brainfix.edit(self.root / "brain" / "maps" / "FLOWS.md", "- admin: started=x web=none\n", "")
        self.assertIn("map-drift", [i.code for i in self.check()])
        with (self.root / "brain" / "maps" / "FLOWS.md").open("a") as f:
            f.write("- admin: started=x web=none\n- bogus: started=x web=none\n")
        self.assertIn("map-drift", [i.code for i in self.check()])

    def test_flows_web_value_must_match_the_policy_file(self):
        brainfix.edit(self.root / "brain" / "maps" / "FLOWS.md", "- crm: started=x web=yes", "- crm: started=x web=none")
        got = self.check()
        self.assertEqual([i.code for i in got], ["map-drift"])
        self.assertIn("crm", got[0].message)

    def test_the_committed_flows_and_policy_files_agree_that_web_is_in_every_profile_but_admin(self):
        """The real tree (not a fixture): CR-1 in the map and in the six policy files, and `eng audit`'s drift check passes."""
        from tests import support
        flows = maps.parse_flows((support.ROOT / "brain" / "maps" / "FLOWS.md").read_text())
        self.assertEqual({n: flows[n]["web"] for n in policy.PROFILES}, self.profile_webs())
        self.assertEqual([i for i in maps.check(support.ROOT, clones=ALL_PRESENT) if i.code == "map-drift"
                          and "FLOWS" in i.where], [])

    def test_impact_unknown_piece_is_dangling(self):
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "pc_business interactions", "pc_nowhere interactions")
        got = self.check()
        self.assertEqual([i.code for i in got], ["dangling-reference"])
        self.assertIn("pc_nowhere", got[0].message)

    def test_impact_fact_kind_is_a_closed_vocabulary(self):
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "fact: price", "fact: mood")
        self.assertEqual([i.code for i in self.check()], ["impact"])

    def test_impact_owner_must_be_a_person_or_both(self):
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "owner: both", "owner: nobody")
        self.assertEqual([i.code for i in self.check()], ["impact"])
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "owner: nobody", "owner: jake")
        self.assertEqual(self.check(), [])

    def test_impact_may_cite_an_opaque_room_id_but_not_a_name(self):
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "(pc_clients/*)", "(pc_clients/rm_7f3a)")
        self.assertEqual(self.check(), [])
        brainfix.edit(self.root / "brain" / "maps" / "CHANGE-IMPACT.md", "(pc_clients/rm_7f3a)", "(pc_clients/Example Co)")
        self.assertEqual([i.code for i in self.check()], ["impact"])

    def test_malformed_lines_are_issues_not_crashes(self):
        with (self.root / "brain" / "maps" / "CHANGE-IMPACT.md").open("a") as f:
            f.write("- fact: ??\n")
        with (self.root / "brain" / "maps" / "PIECES.md").open("a") as f:
            f.write("- pc_bad: kind=open\n")
        got = self.check()
        self.assertEqual(sorted({i.code for i in got}), ["impact", "map-drift"])

    def test_missing_map_files_are_reported(self):
        (self.root / "brain" / "maps" / "PIECES.md").unlink()
        self.assertTrue(any(i.code == "map-drift" for i in self.check()))

    def test_impact_entry_for_every_fact_kind_is_not_required(self):
        self.assertEqual(self.check(), [])


class ClonesTests(support.TempCase):
    def test_default_clone_detection_reads_the_tree(self):
        root = self.tmp / "work space"
        brainfix.put_json(root / "registry" / "pieces.yaml", PIECES)
        (root / "pieces" / "business" / ".git").mkdir(parents=True)
        (root / "pieces" / "stray" / ".git").mkdir(parents=True)
        (root / "pieces" / "plain").mkdir(parents=True)
        c = maps.find_clones(root, {})
        self.assertEqual(c.present, {"pc_business"})
        self.assertEqual(c.unregistered, ["pieces/stray"])

    def test_sealed_repo_outside_the_tree_is_found_through_the_config(self):
        root = self.tmp / "work space"
        brainfix.put_json(root / "registry" / "pieces.yaml", PIECES)
        outside = self.tmp / "sealed elsewhere"
        (outside / ".git").mkdir(parents=True)
        c = maps.find_clones(root, {"sealed_repo_path": str(outside)})
        self.assertEqual(c.present, {"pc_clients"})

    def test_no_pieces_dir_is_fine(self):
        root = self.tmp / "work space"
        brainfix.put_json(root / "registry" / "pieces.yaml", PIECES)
        self.assertEqual(maps.find_clones(root, {}).present, set())


class RealMapsTests(unittest.TestCase):
    def real_pieces(self):
        return json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())

    def test_real_maps_are_clean_when_every_registered_piece_is_present(self):
        present = {p["id"] for p in self.real_pieces()}
        got = maps.check(support.ROOT, clones=maps.Clones(present=present, unregistered=[]))
        self.assertEqual(got, [])

    def test_real_piece_map_covers_exactly_the_registry(self):
        text = (support.ROOT / "brain" / "maps" / "PIECES.md").read_text()
        self.assertEqual({p["id"] for p in maps.parse_pieces(text)}, {p["id"] for p in self.real_pieces()})

    def test_real_flows_cover_the_six_profiles(self):
        flows = maps.parse_flows((support.ROOT / "brain" / "maps" / "FLOWS.md").read_text())
        self.assertEqual(sorted(flows), sorted(policy.PROFILES))

    def test_real_impact_has_the_design_fact_kinds(self):
        kinds = {e["fact"] for e in maps.parse_impact((support.ROOT / "brain" / "maps" / "CHANGE-IMPACT.md").read_text())}
        self.assertTrue({"price", "claim", "recommendation", "consent", "retention-date", "contact-status"} <= kinds)


if __name__ == "__main__":
    unittest.main()
