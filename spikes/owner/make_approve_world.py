#!/usr/bin/env python3
"""Build the THROWAWAY world for the owner-run checks of spec 04b (docs/checklists/04b.md), and print the lines to paste.

One new directory whose path contains a space holds: a per-machine config and state directory of its own (so your real
`~/.config/business-workspace` is never touched), a practice room, a CRM folder with one contact, an outreach folder with
one draft, and a local bare "origin" with two clones and one review branch written by "jake". Every git repository gets a
REPO-LOCAL identity only; no global git setting, no real credential, no network, no real client data.

usage: make_approve_world.py [--dest DIR]
  --dest DIR   a directory that does NOT exist yet (the world is DIR/world). Default: a new temporary directory.
"""
import json
import os
import secrets
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for _p in (ROOT / "machinery" / "lib", ROOT / "machinery" / "vendor"):
    sys.path.insert(0, str(_p))

from bwlib import outreachrules, sentinel  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_world import inside_real_config, refused  # noqa: E402

GIT = "/usr/bin/git"
MARKER = ".bw-owner-world"


def git(cwd, *args):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(cwd), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    subprocess.run([GIT, *args], cwd=str(cwd), env=env, check=True, capture_output=True)


def repo(path, email):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "--local", "user.name", "practice")
    git(path, "config", "--local", "user.email", email)
    return path


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def registered_email(person):
    people = json.loads((ROOT / "registry" / "people.yaml").read_text())["people"]
    for p in people:
        if p["id"] == person and p["emails"]:
            return p["emails"][0]
    return None


def build(dest):
    world = Path(dest) / "world"
    me = registered_email("jacob")
    if not me:
        raise SystemExit("registry/people.yaml has no address for jacob; nothing was built")
    jake = registered_email("jake") or "jake@example.invalid"
    world.mkdir(parents=True)
    write(world / MARKER, "throwaway world for spec 04b; safe to delete the whole directory\n")
    cfg, state = world / "config", world / "state"
    for d in (cfg, state):
        d.mkdir()
        os.chmod(d, 0o700)
    sentinel.ensure(cfg)
    h = lambda: secrets.token_hex(4)  # noqa: E731
    ct, dr = "ct_%s" % h(), "dr_%s" % h()
    # the practice room
    room = repo(world / "sealed" / "rm_0001", me)
    write(room / ".bw-container.json", json.dumps({"kind": "room", "scope": "rm_0001"}) + "\n")
    write(room / "records" / "requirements" / "rq_00000001.json", json.dumps(
        {"id": "rq_00000001", "created": "2026-11-01", "kind": "need", "statement": "Export invoices monthly",
         "quote": "we need the export", "source": "typed", "source_ref": "inputs/notes.md:3"}, indent=1) + "\n")
    write(room / "deliverables" / "playback-1" / "what-we-heard.md", "# What we heard\n\nPractice text only.\n")
    # the CRM and outreach folders
    crm = repo(world / "business", me)
    write(crm / ".bw-container.json", json.dumps({"kind": "crm"}) + "\n")
    write(crm / "organisations" / "og_00000001.json", json.dumps(
        {"id": "og_00000001", "created": "2026-11-01", "name": "Practice Org", "domain": "practice.invalid",
         "stage": "contacted"}, indent=1) + "\n")
    write(crm / "contacts" / (ct + ".json"), json.dumps(
        {"id": ct, "created": "2026-11-01", "name": "Practice Person", "org": "og_00000001", "stage": "contacted",
         "owner": "jacob"}, indent=1) + "\n")
    out = repo(world / "outreach", me)
    write(out / ".bw-container.json", json.dumps({"kind": "outreach"}) + "\n")
    write(out / "drafts" / (dr + ".json"), json.dumps(
        {"id": dr, "created": "2026-11-01", "contact": ct, "claims": [], "body_file": "drafts/%s.md" % dr,
         "unsubscribe_line": True, "state": "draft"}, indent=1) + "\n")
    # a draft that passes every send check (spec 09a): no personal claim, the unsubscribe line, no link; the contact's
    # consent basis is for the owner to record in item 3 of the checklist
    write(out / "drafts" / (dr + ".md"), "Hello,\n\nI help teams tidy their shipping data. Would a short call next week suit "
          "you?\n\n%s\n\nBest,\nJacob\n" % outreachrules.load().unsubscribe_lines[0])
    # a local bare origin, two clones and one review branch by jake
    origin = world / "origin.git"
    git(world, "init", "-q", "--bare", "-b", "main", str(origin))
    jk = repo(world / "jake-clone", jake)
    write(jk / "README.md", "practice repository\n")
    git(jk, "add", "-A")
    git(jk, "commit", "-q", "-m", "base")
    git(jk, "remote", "add", "origin", str(origin))
    git(jk, "push", "-q", "origin", "main")
    git(jk, "checkout", "-q", "-b", "review/jake/x1")
    write(jk / "change.txt", "a change for review\n")
    git(jk, "add", "-A")
    git(jk, "commit", "-q", "-m", "work for review")
    git(jk, "push", "-q", "origin", "review/jake/x1")
    jc = world / "jacob-clone"
    git(world, "clone", "-q", str(origin), str(jc))
    git(jc, "config", "--local", "user.name", "practice")
    git(jc, "config", "--local", "user.email", me)
    for repo_dir in (room, crm, out):
        git(repo_dir, "add", "-A")
        git(repo_dir, "commit", "-q", "-m", "practice fixture")
    return {"world": world, "cfg": cfg, "state": state, "room": room, "crm": crm, "outreach": out, "clone": jc,
            "contact": ct, "draft": dr}


def main(argv):
    dest = None
    if argv[:1] == ["--dest"] and len(argv) == 2:
        dest = argv[1]
    elif argv:
        print("usage: make_approve_world.py [--dest DIR]")
        return 2
    if dest is not None and inside_real_config(dest):
        return refused("that destination is inside a real configuration folder.")
    if dest is not None and os.path.exists(dest):
        return refused("that destination already exists.")
    dest = dest or tempfile.mkdtemp(prefix="bw approve ")
    w = build(dest)
    q = shlex.quote
    print("World built at %s" % q(str(w["world"])))
    print("Paste these three lines into EVERY terminal window you use for the checklist:")
    print("export BW_CONFIG_DIR=%s" % q(str(w["cfg"])))
    print("export BW_STATE_DIR=%s" % q(str(w["state"])))
    print("export BW_WORLD=%s" % q(str(w["world"])))
    print("Contact id: %s    Draft id: %s" % (w["contact"], w["draft"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
