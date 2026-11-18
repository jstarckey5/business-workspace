"""Spec 07a PR1: the client registry (one file per room, inside the sealed repo, the only place names live) and the
G0 setup gate's field rules. Names in these tests are generated per run (tests/roomfix.fresh_names)."""
import json
import os
import unittest
from pathlib import Path

from tests import support, roomfix
from bwlib import rooms

PEOPLE = {"jacob", "jake"}


def entry(names=None, **over):
    n = names or roomfix.fresh_names()
    e = {"room": "rm_0a1b2c3d", "aliases": [n["alias"], n["short"]], "domains": [n["domain"]],
         "canaries": [n["canary"]], "owner": "jacob", "partner": "jake", "sensitivity": "normal",
         "reuse_ceiling": "L1", "raw_policy": "summaries-only", "storage": "in-repo", "tags": ["practice"],
         "referenceable": False, "synthetic": True}
    e.update(over)
    return e


class EntryValidationTests(unittest.TestCase):
    def test_a_complete_entry_is_valid(self):
        self.assertEqual(rooms.validate_entry(entry()), [])

    def test_every_required_field_is_required_and_named(self):
        for f in ("room", "aliases", "canaries", "owner", "partner", "sensitivity", "reuse_ceiling", "raw_policy",
                  "storage", "tags", "referenceable", "synthetic"):
            e = entry()
            del e[f]
            problems = rooms.validate_entry(e)
            self.assertTrue(any(f in p for p in problems), (f, problems))

    def test_empty_alias_and_canary_lists_are_refused(self):
        self.assertTrue(rooms.validate_entry(entry(aliases=[])))
        self.assertTrue(rooms.validate_entry(entry(canaries=[])))
        self.assertTrue(rooms.validate_entry(entry(aliases=["  "])))

    def test_reuse_levels_two_and_three_are_disabled_until_counsel_sets_k_and_n(self):
        for bad in ("L2", "L3", "T1", "l1"):
            self.assertTrue(rooms.validate_entry(entry(reuse_ceiling=bad)), bad)
        for ok in ("none", "L0", "L1"):
            self.assertEqual(rooms.validate_entry(entry(reuse_ceiling=ok)), [], ok)

    def test_closed_vocabularies(self):
        for field, bad in (("sensitivity", "secret"), ("raw_policy", "everything"), ("storage", "cloud")):
            self.assertTrue(rooms.validate_entry(entry(**{field: bad})), field)

    def test_unknown_fields_are_refused_so_a_typo_cannot_hide_a_missing_setting(self):
        self.assertTrue(rooms.validate_entry(entry(raw_polcy="summaries-only")))

    def test_problems_name_fields_never_values(self):
        names = roomfix.fresh_names()
        probs = rooms.validate_entry(entry(names, aliases=names["alias"], owner=names["canary"], sensitivity=names["short"]))
        blob = "\n".join(probs)
        for v in names.values():
            self.assertNotIn(v, blob)

    def test_the_room_id_is_opaque_and_well_formed(self):
        self.assertTrue(rooms.validate_entry(entry(room="rm_XYZ")))
        self.assertTrue(rooms.validate_entry(entry(room="acme")))

    def test_contract_and_letter_refs_are_optional_strings(self):
        self.assertEqual(rooms.validate_entry(entry(contract_ref="sha256:" + "a" * 64, letter_ref="letter-1")), [])
        self.assertTrue(rooms.validate_entry(entry(contract_ref=5)))


class DomainTests(unittest.TestCase):
    """Cold review minor 5 (exp7): a domain the client check can never match silently turns the check off for that room."""

    def test_benign_spellings_normalise_to_the_bare_domain(self):
        for raw in ("acme.example", "ACME.Example", " acme.example ", "@acme.example", "*.acme.example", "https://acme.example",
                    "http://acme.example/path?q=1", "acme.example/", "acme.example.", "sam@acme.example",
                    "https://acme.example:8443/x", "HTTPS://User@ACME.example/"):
            self.assertEqual(rooms.normalise_domain(raw), "acme.example", raw)

    def test_domains_that_can_never_match_are_refused(self):
        for raw in ("", "   ", "acme", "acme .example", "a..example", "-bad.example", "bad-.example",
                    "http://", "@", "*.", "acme_example.invalid", "a" * 70 + ".example", ".example", "acme.e xample",
                    "acme.example\n", "ac\u200bme.example"):
            with self.assertRaises(rooms.RoomError, msg=repr(raw)):
                rooms.normalise_domain(raw)

    def test_a_non_ascii_domain_is_kept_when_it_has_a_valid_idna_form(self):
        self.assertEqual(rooms.normalise_domain("ACM\u00c9.example"), "acm\u00e9.example")

    def test_the_error_names_the_rule_never_the_value(self):
        with self.assertRaises(rooms.RoomError) as c:
            rooms.normalise_domain("secret-client")
        self.assertNotIn("secret-client", str(c.exception))

    def test_an_entry_must_store_the_canonical_form(self):
        for dead in ("@acme.example", "*.acme.example", "https://acme.example", "acme.example/", "ACME.example", "acme"):
            probs = rooms.validate_entry(entry(domains=[dead]))
            self.assertTrue(any(p.startswith("domains") for p in probs), dead)
            self.assertNotIn(dead, " ".join(probs))
        self.assertEqual(rooms.validate_entry(entry(domains=["acme.example", "mail.acme.example"])), [])

    def test_normalised_domains_are_unique_within_an_entry(self):
        self.assertTrue(rooms.validate_entry(entry(domains=["acme.example", "acme.example"])))

    def test_g0_fails_for_a_dead_domain(self):
        self.assertTrue(rooms.g0(entry(domains=["@acme.example"]), PEOPLE)[0])


class G0Tests(unittest.TestCase):
    def test_complete_entry_passes_with_warnings_for_missing_refs(self):
        fail, warn = rooms.g0(entry(), PEOPLE)
        self.assertEqual(fail, [])
        joined = " ".join(warn)
        self.assertIn("contract_ref", joined)
        self.assertIn("letter_ref", joined)

    def test_a_real_room_without_a_contract_or_a_letter_ref_fails_g0(self):
        """07d: G0 requires `letter_ref` (and `contract_ref`) for a room that is not synthetic: a block, not a warning."""
        for missing in ("letter_ref", "contract_ref"):
            refs = {"contract_ref": "c-1", "letter_ref": "l-1"}
            refs.pop(missing)
            fail, warn = rooms.g0(entry(synthetic=False, **refs), PEOPLE)
            self.assertEqual(len(fail), 1, missing)
            self.assertIn(missing, fail[0])
            self.assertIn("Next:", fail[0])
            self.assertEqual(warn, [], missing)
        fail, _warn = rooms.g0(entry(synthetic=False), PEOPLE)
        self.assertEqual(len(fail), 2)

    def test_a_real_room_with_both_refs_passes_and_a_blank_ref_counts_as_missing(self):
        self.assertEqual(rooms.g0(entry(synthetic=False, contract_ref="c-1", letter_ref="l-1"), PEOPLE), ([], []))
        fail, _warn = rooms.g0(entry(synthetic=False, contract_ref="c-1", letter_ref="   "), PEOPLE)
        self.assertEqual(len(fail), 1)

    def test_creating_a_real_room_only_warns_because_the_letter_may_not_exist_yet(self):
        fail, warn = rooms.g0(entry(synthetic=False), PEOPLE, creating=True)
        self.assertEqual(fail, [])
        self.assertEqual(len(warn), 2)

    def test_a_synthetic_room_still_only_warns(self):
        fail, warn = rooms.g0(entry(synthetic=True), PEOPLE)
        self.assertEqual(fail, [])
        self.assertEqual(len(warn), 2)

    def test_refs_present_means_no_warning(self):
        fail, warn = rooms.g0(entry(contract_ref="c-1", letter_ref="l-1"), PEOPLE)
        self.assertEqual((fail, warn), ([], []))

    def test_owner_and_partner_must_be_registered_and_different(self):
        self.assertTrue(rooms.g0(entry(partner="jacob"), PEOPLE)[0])
        self.assertTrue(rooms.g0(entry(partner="nobody"), PEOPLE)[0])
        self.assertTrue(rooms.g0(entry(owner="nobody"), PEOPLE)[0])

    def test_a_schema_problem_fails_g0(self):
        e = entry()
        del e["raw_policy"]
        self.assertTrue(rooms.g0(e, PEOPLE)[0])

    def test_no_entry_fails_g0(self):
        self.assertTrue(rooms.g0(None, PEOPLE)[0])


class RegistryFileTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.sealed = self.tmp / "sealed repo"
        (self.sealed / "registry" / "rooms").mkdir(parents=True)

    def test_write_then_load_round_trips_json_content_in_a_yaml_file(self):
        e = entry()
        path = rooms.write_entry(self.sealed, e)
        self.assertEqual(path.name, "rm_0a1b2c3d.yaml")
        self.assertEqual(json.loads(path.read_text()), e)
        self.assertEqual(rooms.load_entry(self.sealed, "rm_0a1b2c3d"), e)

    def test_write_never_overwrites(self):
        rooms.write_entry(self.sealed, entry())
        with self.assertRaises(rooms.RoomError):
            rooms.write_entry(self.sealed, entry())

    def test_write_validates_first_and_leaves_nothing_behind(self):
        with self.assertRaises(rooms.RoomError):
            rooms.write_entry(self.sealed, entry(reuse_ceiling="L3"))
        self.assertEqual([p for p in (self.sealed / "registry" / "rooms").iterdir()], [])

    def test_entry_for_room_finds_the_registry_beside_the_room_folder(self):
        rooms.write_entry(self.sealed, entry())
        room = self.sealed / "rm_0a1b2c3d"
        room.mkdir()
        self.assertEqual(rooms.entry_for_room(room)["room"], "rm_0a1b2c3d")

    def test_entry_for_room_is_none_when_there_is_no_registry(self):
        room = self.tmp / "loose" / "rm_0a1b2c3d"
        room.mkdir(parents=True)
        self.assertIsNone(rooms.entry_for_room(room))

    def test_entry_for_room_refuses_a_symlinked_or_malformed_entry(self):
        room = self.sealed / "rm_0a1b2c3d"
        room.mkdir()
        target = self.tmp / "elsewhere.yaml"
        target.write_text(json.dumps(entry()))
        os.symlink(target, self.sealed / "registry" / "rooms" / "rm_0a1b2c3d.yaml")
        with self.assertRaises(rooms.RoomError):
            rooms.entry_for_room(room)
        os.unlink(self.sealed / "registry" / "rooms" / "rm_0a1b2c3d.yaml")
        (self.sealed / "registry" / "rooms" / "rm_0a1b2c3d.yaml").write_text("{not json")
        with self.assertRaises(rooms.RoomError):
            rooms.entry_for_room(room)

    def test_a_file_whose_room_field_differs_from_its_name_is_refused(self):
        (self.sealed / "registry" / "rooms" / "rm_0a1b2c3d.yaml").write_text(json.dumps(entry(room="rm_ffffffff")))
        with self.assertRaises(rooms.RoomError):
            rooms.load_entry(self.sealed, "rm_0a1b2c3d")

    def test_alias_collisions_are_found_by_normalised_alias_case_width_and_spacing(self):
        n = roomfix.fresh_names()
        rooms.write_entry(self.sealed, entry(n))
        self.assertEqual(rooms.collisions(self.sealed, [n["alias"].upper()]), ["rm_0a1b2c3d"])
        self.assertEqual(rooms.collisions(self.sealed, ["  %s  " % n["short"].upper()]), ["rm_0a1b2c3d"])
        self.assertEqual(rooms.collisions(self.sealed, ["something else entirely"]), [])
        self.assertEqual(rooms.collisions(self.sealed, [n["alias"]], exclude="rm_0a1b2c3d"), [])

    def test_domains_and_canaries_may_not_collide_either(self):
        n = roomfix.fresh_names()
        rooms.write_entry(self.sealed, entry(n))
        self.assertEqual(rooms.collisions(self.sealed, [], domains=[n["domain"].upper()]), ["rm_0a1b2c3d"])
        self.assertEqual(rooms.collisions(self.sealed, [], canaries=[n["canary"]]), ["rm_0a1b2c3d"])

    def test_a_dead_spelling_of_a_domain_still_collides_with_the_live_one(self):
        n = roomfix.fresh_names()
        rooms.write_entry(self.sealed, entry(n))
        for spelling in ("@" + n["domain"].upper(), "https://%s/" % n["domain"], "*." + n["domain"]):
            self.assertEqual(rooms.collisions(self.sealed, [], domains=[spelling]), ["rm_0a1b2c3d"], spelling)
        self.assertEqual(rooms.collisions(self.sealed, [], domains=["not a domain at all"]), [])

    def test_new_room_id_is_opaque_and_retries_on_collision(self):
        (self.sealed / "rm_00000001").mkdir()
        seq = iter(["00000001", "00000001", "0badc0de"])
        self.assertEqual(rooms.new_room_id(self.sealed, hexgen=lambda: next(seq)), "rm_0badc0de")
        rid = rooms.new_room_id(self.sealed)
        self.assertRegex(rid, r"^rm_[0-9a-f]{8}$")

    def test_new_room_id_also_avoids_an_existing_registry_entry(self):
        rooms.write_entry(self.sealed, entry())
        seq = iter(["0a1b2c3d", "0a1b2c3e"])
        self.assertEqual(rooms.new_room_id(self.sealed, hexgen=lambda: next(seq)), "rm_0a1b2c3e")


if __name__ == "__main__":
    unittest.main()
