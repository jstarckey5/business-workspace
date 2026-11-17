"""Spec 03: the identifier provider seam (the scanner's source of client names), fail closed (DESIGN 2.2)."""
import json
import unittest

from tests import brainfix, support
from bwlib import identifiers

PIECES = [
    {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients", "owner": "jstarckey5",
     "seal": True, "pending": False},
    {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business", "owner": "jstarckey5",
     "seal": False, "b_prime": ["**"], "pending": False},
]


class ProviderTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        self.write_registry(PIECES)

    def write_registry(self, pcs):
        brainfix.put_json(self.root / "registry" / "pieces.yaml", pcs)

    def room(self, base, rid, aliases, domains=(), canaries=()):
        brainfix.put_json(base / "registry" / "rooms" / (rid + ".yaml"),
                          {"room": rid, "aliases": list(aliases), "domains": list(domains), "canaries": list(canaries)})

    def test_pending_sealed_piece_means_no_names_exist_yet(self):
        pcs = [dict(PIECES[0], pending=True), PIECES[1]]
        self.write_registry(pcs)
        self.assertEqual(identifiers.provider(self.root, {})(), [])

    def test_present_sealed_repo_gives_aliases_domains_and_canaries(self):
        sealed = self.root / "pieces" / "clients"
        (sealed / ".git").mkdir(parents=True)
        self.room(sealed, "rm_7f3a", ["Example Co", "example"], ["example.invalid"], ["zx-canary-91"])
        self.room(sealed, "rm_9e21", ["Other Co"])
        got = identifiers.provider(self.root, {})()
        self.assertEqual(sorted(got), sorted(["Example Co", "example", "example.invalid", "zx-canary-91", "Other Co"]))

    def test_sealed_repo_outside_the_tree_through_the_config(self):
        outside = self.tmp / "sealed elsewhere"
        (outside / ".git").mkdir(parents=True)
        self.room(outside, "rm_7f3a", ["Example Co"])
        self.assertEqual(identifiers.provider(self.root, {"sealed_repo_path": str(outside)})(), ["Example Co"])

    def test_expected_but_not_cloned_fails_closed(self):
        with self.assertRaises(identifiers.IdentifiersUnavailable) as cm:
            identifiers.provider(self.root, {})()
        self.assertIn("Next:", str(cm.exception))

    def test_a_cloned_sealed_repo_with_no_rooms_yet_has_no_names(self):
        sealed = self.root / "pieces" / "clients"
        (sealed / ".git").mkdir(parents=True)
        self.assertEqual(identifiers.provider(self.root, {})(), [])

    def test_unreadable_registry_fails_closed(self):
        import os
        sealed = self.root / "pieces" / "clients"
        (sealed / ".git").mkdir(parents=True)
        d = sealed / "registry" / "rooms"
        d.mkdir(parents=True)
        os.chmod(d, 0o000)
        self.addCleanup(os.chmod, d, 0o755)
        with self.assertRaises(identifiers.IdentifiersUnavailable):
            identifiers.provider(self.root, {})()

    def test_malformed_room_file_fails_closed(self):
        sealed = self.root / "pieces" / "clients"
        (sealed / ".git").mkdir(parents=True)
        brainfix.write(sealed / "registry" / "rooms" / "rm_7f3a.yaml", "{")
        with self.assertRaises(identifiers.IdentifiersUnavailable):
            identifiers.provider(self.root, {})()

    def test_a_broken_main_registry_fails_closed(self):
        (self.root / "registry" / "pieces.yaml").write_text("not json")
        with self.assertRaises(identifiers.IdentifiersUnavailable):
            identifiers.provider(self.root, {})()

    def test_the_error_never_names_a_client(self):
        sealed = self.root / "pieces" / "clients"
        (sealed / ".git").mkdir(parents=True)
        brainfix.write(sealed / "registry" / "rooms" / "rm_7f3a.yaml", json.dumps({"room": "rm_0000", "aliases": ["Leaky Name"]}))
        with self.assertRaises(identifiers.IdentifiersUnavailable) as cm:
            identifiers.provider(self.root, {})()
        self.assertNotIn("Leaky", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
