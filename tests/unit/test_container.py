"""Spec 04a PR2: the container marker (.bw-container.json) reader shared by index, status and intake."""
import json
import os
import unittest

from tests import support
from bwlib import container


class MarkerTests(support.TempCase):
    def mk(self, name, marker):
        d = self.tmp / name
        d.mkdir(parents=True, exist_ok=True)
        if marker is not None:
            (d / ".bw-container.json").write_text(marker if isinstance(marker, str) else json.dumps(marker))
        return d

    def test_room_reads_kind_piece_scope_and_is_sealed(self):
        info = container.read(self.mk("a room", {"kind": "room", "scope": "rm_7f3a"}))
        self.assertEqual((info.kind, info.piece, info.scope, info.sealed), ("room", "pc_clients", "rm_7f3a", True))

    def test_room_scope_defaults_to_the_directory_name_when_it_is_a_room_id(self):
        info = container.read(self.mk("rm_00ab", {"kind": "room"}))
        self.assertEqual(info.scope, "rm_00ab")

    def test_a_room_without_a_determinable_scope_is_refused(self):
        with self.assertRaises(container.ContainerError):
            container.read(self.mk("a room", {"kind": "room"}))

    def test_crm_and_outreach_defaults(self):
        c = container.read(self.mk("biz", {"kind": "crm"}))
        self.assertEqual((c.piece, c.scope, c.sealed), ("pc_business", "pc_business", False))
        o = container.read(self.mk("out", {"kind": "outreach", "piece": "pc_outreach"}))
        self.assertEqual((o.piece, o.scope, o.sealed), ("pc_outreach", "pc_outreach", False))

    def test_bad_markers_are_refused(self):
        for marker in ('{"kind": "castle"}', "{", '{"kind": "room", "kind": "crm"}', "[]", '{"kind": "crm", "piece": "x y"}',
                       '{"kind": "room", "scope": "../x"}', None):
            with self.assertRaises(container.ContainerError, msg=marker):
                container.read(self.mk("c", marker))

    def test_keys_this_module_does_not_use_are_ignored_so_later_specs_can_add_theirs(self):
        self.assertEqual(container.read(self.mk("c", {"kind": "crm", "extra": 1})).kind, "crm")

    def test_a_symlinked_marker_is_refused(self):
        d = self.mk("c", None)
        real = self.tmp / "real.json"
        real.write_text('{"kind": "crm"}')
        os.symlink(real, d / ".bw-container.json")
        with self.assertRaises(container.ContainerError):
            container.read(d)

    def test_explicit_kind_without_marker_is_allowed_for_tools_that_pass_it(self):
        d = self.mk("nomark", None)
        self.assertEqual(container.read(d, kind="crm").kind, "crm")
        with self.assertRaises(container.ContainerError):
            container.read(d, kind="castle")

    def test_error_messages_do_not_echo_marker_values(self):
        with self.assertRaises(container.ContainerError) as c:
            container.read(self.mk("c", '{"kind": "SENSITIVE-kind"}'))
        self.assertNotIn("SENSITIVE", str(c.exception))


if __name__ == "__main__":
    unittest.main()
