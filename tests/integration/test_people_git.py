"""Spec 04a PR2: map the invoking person from the REPO-LOCAL git email."""
import json
import unittest

from tests import support
from bwlib import people

REG = {"people": [{"id": "jacob", "emails": ["1+jstarckey5@users.noreply.github.com"]},
                  {"id": "jake", "emails": ["jake@example.invalid"]},
                  {"id": "nomail", "emails": []}]}


class IdentifyTests(support.TempCase):
    def setUp(self):
        super().setUp()
        self.root = self.tmp / "work space"
        (self.root / "registry").mkdir(parents=True)
        (self.root / "registry" / "people.yaml").write_text(json.dumps(REG))
        self.repo = support.init_repo(self.tmp / "a repo", self.env, email="1+jstarckey5@users.noreply.github.com")

    def who(self, repo=None, **kw):
        return people.identify(self.root, repo or self.repo, env=self.env, **kw)

    def test_maps_the_local_email_to_the_person(self):
        self.assertEqual(self.who(), "jacob")
        support.git(self.repo, "config", "--local", "user.email", "Jake@Example.Invalid", env=self.env)
        self.assertEqual(self.who(), "jake")

    def test_works_from_a_subdirectory(self):
        sub = self.repo / "pieces dir" / "x"
        sub.mkdir(parents=True)
        self.assertEqual(self.who(sub), "jacob")

    def test_unknown_email_is_refused_with_next_and_never_echoes_the_address(self):
        support.git(self.repo, "config", "--local", "user.email", "SENSITIVE-stranger@example.invalid", env=self.env)
        with self.assertRaises(people.PeopleError) as c:
            self.who()
        msg = str(c.exception)
        self.assertIn("Next:", msg)
        self.assertIn("registry/people.yaml", msg)
        self.assertNotIn("SENSITIVE", msg)
        self.assertNotIn("stranger", msg)

    def test_a_global_or_environment_email_is_never_used(self):
        support.git(self.repo, "config", "--local", "user.email", "stranger@example.invalid", env=self.env)
        env = dict(self.env, GIT_AUTHOR_EMAIL="1+jstarckey5@users.noreply.github.com",
                   GIT_COMMITTER_EMAIL="1+jstarckey5@users.noreply.github.com", EMAIL="jake@example.invalid")
        gcfg = self.tmp / "global.cfg"
        gcfg.write_text("[user]\n\temail = 1+jstarckey5@users.noreply.github.com\n")
        env["GIT_CONFIG_GLOBAL"] = str(gcfg)
        with self.assertRaises(people.PeopleError):
            people.identify(self.root, self.repo, env=env)

    def test_no_local_email_at_all_is_refused_even_if_a_global_one_exists(self):
        support.git(self.repo, "config", "--local", "--unset", "user.email", env=self.env)
        gcfg = self.tmp / "global.cfg"
        gcfg.write_text("[user]\n\temail = 1+jstarckey5@users.noreply.github.com\n")
        env = dict(self.env, GIT_CONFIG_GLOBAL=str(gcfg))
        with self.assertRaises(people.PeopleError) as c:
            people.identify(self.root, self.repo, env=env)
        self.assertIn("Next:", str(c.exception))

    def test_not_a_repository_is_refused(self):
        plain = self.tmp / "plain dir"
        plain.mkdir()
        with self.assertRaises(people.PeopleError) as c:
            self.who(plain)
        self.assertIn("Next:", str(c.exception))

    def test_person_with_no_registered_address_can_never_be_identified(self):
        support.git(self.repo, "config", "--local", "user.email", "", env=self.env)
        with self.assertRaises(people.PeopleError):
            self.who()

    def test_git_dir_in_the_environment_does_not_redirect_the_lookup(self):
        other = support.init_repo(self.tmp / "other repo", self.env, email="jake@example.invalid")
        env = dict(self.env, GIT_DIR=str(other / ".git"))
        self.assertEqual(people.identify(self.root, self.repo, env=env), "jacob")

    def test_a_broken_registry_blocks_identification(self):
        (self.root / "registry" / "people.yaml").write_text("{")
        with self.assertRaises(people.PeopleError):
            self.who()


if __name__ == "__main__":
    unittest.main()
