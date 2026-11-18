"""The per-machine tools file may name this project's own gh config folder (`gh_config_dir`): every `eng` verb then runs its
gh calls (doctor, new-piece) against that folder, so a machine-wide `gh auth switch` elsewhere cannot change the account."""
import json
import os
import unittest

from tests import support
from bwlib import tools


class GhConfigDirTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.cfg = self.tmp / "cfg dir"
        self.cfg.mkdir()
        self.old = {k: os.environ.get(k) for k in ("BW_CONFIG_DIR", "GH_CONFIG_DIR")}
        os.environ["BW_CONFIG_DIR"] = str(self.cfg)
        os.environ.pop("GH_CONFIG_DIR", None)
        self.addCleanup(self.restore)

    def restore(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def test_the_named_folder_is_exported_for_gh(self):
        (self.cfg / "tools.json").write_text(json.dumps({"gh_config_dir": str(self.tmp / "gh iso")}))
        tools.apply_gh_config_dir()
        self.assertEqual(os.environ["GH_CONFIG_DIR"], str(self.tmp / "gh iso"))

    def test_the_file_wins_over_a_stray_environment_value(self):
        os.environ["GH_CONFIG_DIR"] = str(self.tmp / "other")
        (self.cfg / "tools.json").write_text(json.dumps({"gh_config_dir": str(self.tmp / "gh iso")}))
        tools.apply_gh_config_dir()
        self.assertEqual(os.environ["GH_CONFIG_DIR"], str(self.tmp / "gh iso"))

    def test_no_key_changes_nothing(self):
        (self.cfg / "tools.json").write_text(json.dumps({"commit_email": "x"}))
        tools.apply_gh_config_dir()
        self.assertNotIn("GH_CONFIG_DIR", os.environ)

    def test_a_missing_or_unreadable_file_changes_nothing_and_never_raises(self):
        tools.apply_gh_config_dir()
        (self.cfg / "tools.json").write_text("{")
        tools.apply_gh_config_dir()
        self.assertNotIn("GH_CONFIG_DIR", os.environ)

    def test_a_non_string_value_is_ignored(self):
        (self.cfg / "tools.json").write_text(json.dumps({"gh_config_dir": 5}))
        tools.apply_gh_config_dir()
        self.assertNotIn("GH_CONFIG_DIR", os.environ)

    def test_a_setup_record_keeps_the_key(self):
        merged = tools.merge_config({"gh_config_dir": "/x/gh"}, {}, None, None)
        self.assertEqual(merged["gh_config_dir"], "/x/gh")


if __name__ == "__main__":
    unittest.main()
