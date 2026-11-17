"""registry/people.yaml: the operators, and who the invoking person is (spec 04a).

The file is JSON content in a `.yaml` file (ADR 0001): `{"people": [{"id": "jacob", "emails": [...]}, ...]}`.
The invoking person is mapped from the REPO-LOCAL git email only (`git config --local user.email`): never a global
setting, never the environment, never a flag. An unknown address is a refusal with a `Next:` line.
Messages name the file and the rule, never an address (an address is a value).
"""
import os
import re
import stat
import subprocess
from pathlib import Path

import jsonload
import schemacheck

GIT_FALLBACK = "/usr/bin/git"
SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "people.schema.json"
PERSON_ID = re.compile(r"[a-z][a-z0-9-]{1,31}")
EMAIL = re.compile(r"[^\s@]+@[^\s@]+")
MAX_BYTES = 64 * 1024


class PeopleError(ValueError):
    pass


def registry_path(root):
    return Path(root) / "registry" / "people.yaml"


def _norm(email):
    return email.strip().lower() if isinstance(email, str) else ""


def _safe(msg):
    """Strip the one place the vendored validator echoes data (an unexpected property's name)."""
    return re.sub(r"unexpected property '.*'", "unexpected property", msg)


def _path(raw):
    raw = raw.replace("$", "", 1).lstrip(".")
    return raw or "(top level)"


def validate(data):
    """Problems (strings; never values) with an already-parsed people document."""
    schema = jsonload.load(SCHEMA)
    out = []
    for e in schemacheck.validate(data, schema):
        where, _, rule = e.partition(": ")
        out.append("people.yaml: %s: %s" % (_path(where), _safe(rule)))
    if out:
        return out
    seen_ids, seen_emails = {}, {}
    for i, person in enumerate(data["people"]):
        if not PERSON_ID.fullmatch(person["id"]):
            out.append("people.yaml: people[%d].id: does not match the required pattern" % i)
        elif person["id"] in seen_ids:
            out.append("people.yaml: people[%d].id: duplicate id (also people[%d])" % (i, seen_ids[person["id"]]))
        else:
            seen_ids[person["id"]] = i
        for j, email in enumerate(person["emails"]):
            if not EMAIL.fullmatch(email):
                out.append("people.yaml: people[%d].emails[%d]: not a valid address" % (i, j))
                continue
            key = _norm(email)
            if key in seen_emails:
                at = seen_emails[key]
                out.append("people.yaml: people[%d].emails[%d]: duplicate address (also people[%d].emails[%d])"
                           % (i, j, at[0], at[1]))
            else:
                seen_emails[key] = (i, j)
    if not data["people"]:
        out.append("people.yaml: people: at least one person is required")
    return out


def load(root):
    """The validated list of people, or a PeopleError that says how to fix the registry."""
    path = registry_path(root)
    nxt = "Next: restore registry/people.yaml from git (an admin session edits it; the other operator approves)."
    try:
        lst = os.lstat(path)
    except OSError:
        raise PeopleError("registry/people.yaml is missing. %s" % nxt) from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_BYTES:
        raise PeopleError("registry/people.yaml must be a plain file of reasonable size. %s" % nxt)
    try:
        data = jsonload.load(path)
    except (ValueError, OSError):
        raise PeopleError("registry/people.yaml is not valid JSON (or has a duplicate key). %s" % nxt) from None
    problems = validate(data)
    if problems:
        raise PeopleError("registry/people.yaml is invalid: %s. %s" % ("; ".join(problems), nxt))
    return data["people"]


def ids(root):
    return {p["id"] for p in load(root)}


def person_for_email(people, email):
    key = _norm(email)
    if not key:
        return None
    for p in people:
        if any(_norm(e) == key for e in p["emails"]):
            return p["id"]
    return None


def _git_env(env):
    e = dict(os.environ if env is None else env)
    for var in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_CEILING_DIRECTORIES"):
        e.pop(var, None)
    return e


def local_email(repo, git=GIT_FALLBACK, env=None):
    """`git config --local user.email` run in `repo` (or None when unset). Never reads global or system config."""
    try:
        r = subprocess.run([git, "config", "--local", "--get", "user.email"], cwd=str(repo), env=_git_env(env),
                           capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.strip() or None


def identify(root, repo, git=GIT_FALLBACK, env=None):
    """The registered person id for the repo-local email of `repo`; PeopleError (with `Next:`) otherwise."""
    registry = load(root)
    email = local_email(repo, git=git, env=env)
    if not email:
        raise PeopleError("no repo-local git email is set for this repository. "
                          "Next: git config --local user.email <your address from registry/people.yaml>")
    who = person_for_email(registry, email)
    if who is None:
        raise PeopleError("the repo-local git email is not in registry/people.yaml. "
                          "Next: set a registered address with `git config --local user.email`, or ask the owner "
                          "to add yours in an admin session")
    return who
