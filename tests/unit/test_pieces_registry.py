"""Spec 04a PR2: registry/pieces.yaml schema and validation (04a owns it)."""
import copy
import json
import unittest
from pathlib import Path

from tests import support
import schemacheck
from bwlib import pieces, policy

DEFAULTS = pieces.default_pieces()


def probs(data):
    return pieces.validate(copy.deepcopy(data))


def with_piece(index, **changes):
    d = copy.deepcopy(DEFAULTS)
    for k, v in changes.items():
        if v is KeyError:
            d[index].pop(k, None)
        else:
            d[index][k] = v
    return d


class DefaultsTests(unittest.TestCase):
    def test_default_entries_validate(self):
        self.assertEqual(pieces.validate(pieces.default_pieces()), [])

    def test_committed_registry_validates_and_equals_the_defaults(self):
        data = json.loads((support.ROOT / "registry" / "pieces.yaml").read_text())
        self.assertEqual(pieces.validate(data), [])
        strip = lambda ds: [{k: v for k, v in d.items() if k != "pending"} for d in ds]  # `pending` flips when a repo is created
        self.assertEqual(strip(data), strip(DEFAULTS))

    def test_the_schema_file_exists_is_well_formed_and_accepts_the_defaults(self):
        schema = json.loads((support.ROOT / "machinery" / "schemas" / "pieces.schema.json").read_text())
        schemacheck.check_schema(schema)
        self.assertEqual(schemacheck.validate(DEFAULTS, schema), [])

    def test_the_schema_file_rejects_a_structural_error(self):
        schema = json.loads((support.ROOT / "machinery" / "schemas" / "pieces.schema.json").read_text())
        for bad in (with_piece(0, kind="other"), with_piece(0, seal="yes"), with_piece(0, extra=1),
                    with_piece(0, id="clients"), with_piece(1, b_prime=["**"])):          # b_prime is gone (D-D)
            self.assertTrue(schemacheck.validate(bad, schema))


class FieldRuleTests(unittest.TestCase):
    def test_structure(self):
        for bad in ({}, "x", [], [1], [{}], None):
            self.assertTrue(probs(bad), repr(bad))

    def test_required_fields(self):
        for f in ("id", "kind", "path", "repo", "owner", "seal", "pending"):
            self.assertTrue(probs(with_piece(1, **{f: KeyError})), f)

    def test_unknown_fields_refused(self):
        self.assertTrue(probs(with_piece(1, surprise=True)))

    def test_id_pattern(self):
        for bad in ("clients", "pc_", "pc_Clients", "pc_x\n", "pc-x", "pc_a b", "pc_" + "x" * 40, "PC_x", ""):
            self.assertTrue(probs(with_piece(1, id=bad)), repr(bad))
        for ok in ("pc_crm", "pc_a1", "pc_new_piece"):
            self.assertEqual(probs(with_piece(1, id=ok)), [], ok)

    def test_kind_enum_and_seal_consistency(self):
        self.assertTrue(probs(with_piece(1, kind="closed")))
        self.assertTrue(probs(with_piece(0, seal=False)))        # a sealed-repo that is not sealed
        self.assertTrue(probs(with_piece(1, seal=True)))         # an open piece that claims to be sealed

    def test_path_rules(self):
        for bad in ("", "/abs/place", "..", "../x", "a/../b", "./a", "a/", "a//b", "a\\b", "a b", ".", "a/./b",
                    "~/x", "a\nb", "a\tb"):
            self.assertTrue(probs(with_piece(1, path=bad)), repr(bad))
        for ok in ("pieces/business", "work-1/x.y", "a"):
            self.assertEqual(probs(with_piece(1, path=ok)), [], ok)

    def test_repo_name_rules(self):
        for bad in ("business", "bw business", "bw-x/y", "", "bw-", "BW-x", "bw-x\n", "bw-" + "x" * 80):
            self.assertTrue(probs(with_piece(1, repo=bad)), repr(bad))

    def test_owner_is_a_github_login(self):
        for bad in ("", "a b", "-x", "x\n", "a" * 50):
            self.assertTrue(probs(with_piece(1, owner=bad)), repr(bad))

    def test_booleans_must_be_booleans(self):
        for f in ("seal", "pending"):
            for bad in ("true", 1, None, 0):
                self.assertTrue(probs(with_piece(1, **{f: bad})), (f, bad))

    def test_there_is_no_b_prime_field_any_more(self):
        """The CRM and outreach are ordinary folders (client-only handoff, D-D): the field is refused, not ignored."""
        self.assertTrue(probs(with_piece(1, b_prime=["**"])))
        self.assertTrue(probs(with_piece(1, b_prime=[])))
        self.assertFalse(hasattr(pieces, "bprime_problem"))

    def test_uniqueness(self):
        for f, v in (("id", "pc_clients"), ("path", "pieces/clients"), ("repo", "bw-clients")):
            self.assertTrue(any("duplicate" in p for p in probs(with_piece(1, **{f: v}))), f)

    def test_a_path_nested_inside_another_pieces_path_is_refused(self):
        self.assertTrue(probs(with_piece(1, path="pieces/clients/inner")))
        self.assertTrue(probs(with_piece(1, path="pieces")))

    def test_pieces_with_the_same_leading_text_but_different_directories_are_fine(self):
        self.assertEqual(probs(with_piece(1, path="pieces/clients2")), [])

    def test_messages_never_echo_values(self):
        secret = "SENSITIVE-value"
        for change in ({"id": secret}, {"path": "../" + secret}, {"repo": secret}, {"owner": secret + " "},
                       {"kind": secret}, {secret: 1}):
            msgs = probs(with_piece(1, **change))
            self.assertTrue(msgs, change)
            self.assertNotIn("SENSITIVE", " ".join(msgs))
            self.assertTrue(all("pieces[" in m or m.startswith("pieces") for m in msgs), msgs)


class LoadTests(support.TempCase):
    def write(self, text):
        d = self.tmp / "work space" / "registry"
        d.mkdir(parents=True, exist_ok=True)
        (d / "pieces.yaml").write_text(text)
        return self.tmp / "work space"

    def test_load_returns_the_entries_when_valid(self):
        root = self.write(json.dumps(DEFAULTS))
        self.assertEqual(pieces.load(root), DEFAULTS)

    def test_load_refuses_an_invalid_registry_and_names_the_rule(self):
        root = self.write(json.dumps(with_piece(1, path="../escape")))
        with self.assertRaises(ValueError) as c:
            pieces.load(root)
        self.assertIn("pieces[1].path", str(c.exception))
        self.assertNotIn("escape", str(c.exception))

    def test_destinations_and_load_share_the_check(self):
        root = self.write(json.dumps(with_piece(1, repo="bad repo")))
        with self.assertRaises(ValueError):
            pieces.destinations(root, {})

    def test_ensure_registry_writes_something_that_validates(self):
        f = pieces.ensure_registry(self.tmp / "fresh")
        self.assertEqual(pieces.validate(json.loads(f.read_text())), [])


if __name__ == "__main__":
    unittest.main()
