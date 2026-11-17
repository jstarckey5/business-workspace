"""A fake `gh` for spec 06 tests: it answers only what the new-piece script asks, backed by LOCAL bare repos.
No network, no account. It records every call so tests can assert what was (not) asked."""
import json
import shutil
import subprocess
from pathlib import Path

from tests import support


class FakeGh:
    def __init__(self, tmp, env, login="jstarckey5", collaborators=None, make_public=False):
        self.base = Path(tmp) / "fake github"
        self.base.mkdir(parents=True, exist_ok=True)
        self.env, self.login = env, login
        self.collaborators = collaborators if collaborators is not None else [login]
        self.make_public = make_public
        self.calls = []

    def bare(self, name):
        return self.base / (name + ".git")

    def __call__(self, args):
        self.calls.append(list(args))
        a = list(args)
        if a[:2] == ["api", "user"]:
            return (0, self.login + "\n") if self.login else (1, "")
        if a[:2] == ["repo", "create"]:
            slug = a[2]
            owner, _, name = slug.partition("/")
            if "--private" not in a or "--public" in a:
                return 1, "refused: not private"
            if self.bare(name).exists():
                return 1, "name already exists"
            support.git(self.base, "init", "-q", "--bare", "-b", "main", str(self.bare(name)), env=self.env)
            seed = self.base / ("seed " + name)
            support.init_repo(seed, self.env, name="seed", email="seed@example.invalid")
            (seed / "README.md").write_text("# %s\n" % name)
            support.git(seed, "add", "-A", env=self.env)
            support.git(seed, "commit", "-q", "-m", "Initial commit", env=self.env)
            support.git(seed, "push", "-q", str(self.bare(name)), "HEAD:refs/heads/main", env=self.env)
            shutil.rmtree(seed)
            return 0, "https://github.com/%s\n" % slug
        if a[0] == "api" and a[1].startswith("repos/"):
            parts = a[1].split("/")
            owner, name = parts[1], parts[2]
            if not self.bare(name).exists():
                return 1, "not found"
            if len(parts) == 4 and parts[3] == "collaborators":
                return 0, "\n".join(self.collaborators) + "\n"
            if len(parts) == 3:
                return 0, json.dumps({"private": not self.make_public, "owner": owner}) + "\n"
        return 1, "fake gh: unsupported: %s" % " ".join(a)

    def remote_url(self, repo_name):
        return str(self.bare(repo_name))
