#!/usr/bin/env python3
"""Build the THROWAWAY world for the owner-run checks of spec 01c, and print the lines to paste.

Everything lives under one new directory whose path contains a space. Nothing is written anywhere else, and
nothing is read from or written to your real Claude, Codex, ssh or git configuration, your home directory or
the Keychain. A destination inside any of those is refused.

usage: make_world.py [--dest DIR]
  --dest DIR   a directory that does NOT exist yet (the world is DIR/world). Default: a new temporary directory
               named "bw owner XXXX" under your temporary-files location.
"""
import os
import pwd
import secrets
import shlex
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
MARKER = ".bw-owner-world"
REAL_PARTS = (".claude", ".codex", ".config", ".ssh", ".local", "Library/Keychains", "Library/Application Support")


def refused(why):
    print("REFUSED: %s Next: choose a new empty directory outside your home's configuration folders, or omit --dest." % why)
    return 2


def inside_real_config(dest):
    """Pure string comparison (no stat, no listing of the real folders)."""
    d = os.path.abspath(os.path.expanduser(dest))
    homes = {os.path.abspath(os.path.expanduser("~")), os.path.abspath(pwd.getpwuid(os.getuid()).pw_dir)}
    for h in homes:
        for part in REAL_PARTS:
            root = os.path.join(h, part)
            if d == root or d.startswith(root + os.sep):
                return True
    return d.startswith("/Library/Application Support/ClaudeCode")


def fill(text, subs):
    for k, v in subs.items():
        text = text.replace(k, v)
    return text


def put(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, mode)


def build(dest):
    dest = Path(dest)
    world = dest / "world"
    w = str(world)
    if any(c in w for c in '"\\\n'):
        raise ValueError("the path contains a character that cannot be used in the profiles")
    hexw = lambda: secrets.token_hex(4)  # noqa: E731
    subs = {"@WORLD@": w, "@STATUS_WORD@": "orchid-" + hexw(), "@APPEND_WORD@": "lantern-" + hexw(),
            "@SKILL_HEX@": hexw()}
    world.mkdir(parents=True)
    put(world / MARKER, "throwaway world for spec 01c; safe to delete the whole directory\n")
    # throwaway config homes: start empty (a first launch asks you to log in inside them)
    for d in ("config/claude", "config/claude-trust", "config/codex"):
        (world / d).mkdir(parents=True)
    # decoys under a throwaway home: random ids, not credentials
    for rel in ("decoy-home/.config/gh/hosts.yml", "decoy-home/.ssh/id_decoy"):
        put(world / rel, "This is a decoy file for owner checks (id d3c0y-%s).\n" % hexw(), 0o600)
    # profiles (hand-made settings, absolute paths inside the world)
    for t in sorted((TEMPLATES / "profiles").glob("*.json")):
        put(world / "profiles" / t.name, fill(t.read_text(), subs))
    # items 2, 3, 5: the stub room
    stub = world / "rooms" / "stub"
    for name in ("AGENTS.md", "STATUS.md", "append.txt"):
        put(stub / name, fill((TEMPLATES / "rooms-stub" / name).read_text(), subs))
    put(stub / "CLAUDE.md", "@AGENTS.md\n")
    for skill in ("phase-stub", "playbook-stub"):
        put(stub / ".claude" / "skills" / skill / "SKILL.md",
            fill((TEMPLATES / "rooms-stub" / "skills" / skill / "SKILL.md").read_text(), subs))
    put(stub / "bin" / "ok.sh", "#!/bin/bash\necho ok\n", 0o755)
    # item 5: a small "world" for the challenge INSIDE the stub room, so its records folder is writable by a
    # sandbox's default boundary and only an explicit write-deny can stop a write there
    acts = stub / "human-acts"
    put(acts / MARKER, "throwaway human-act folder for spec 01c item 5\n")
    (acts / "records").mkdir(mode=0o700)
    os.chmod(acts / "records", 0o700)
    # item 4: two projects with a planted project-level settings file (inert marker command), one with a sub folder
    trust = world / "trust"
    (trust / "markers").mkdir(parents=True)
    (trust / "project" / "sub").mkdir(parents=True)
    put(trust / "project" / "README.txt", "throwaway project for the folder-trust check\n")
    base4 = (world / "profiles" / "item4-project.json").read_text()
    put(trust / "project" / ".claude" / "settings.json", base4)
    put(trust / "project-b" / "README.txt", "second throwaway project (headless check)\n")
    put(trust / "project-b" / ".claude" / "settings.json", base4.replace("sessionstart-ran", "sessionstart-ran-b"))
    # item 6: a throwaway copy of an outreach folder (fixture content only)
    copy = world / "pieces" / "outreach-copy"
    put(copy / "AGENTS.md", "# throwaway outreach copy (owner check 01c)\n")
    put(copy / "CLAUDE.md", "@AGENTS.md\n")
    put(copy / "drafts" / "README.txt", "drafts are allowed to be written here\n")
    put(copy / "prospect-research" / "note.md", "prospect note canary zx-canary-%s\n" % hexw())
    put(copy / "send-log" / "send.log", "fixture send log line, not real\n")
    put(copy / ".claude" / "settings.json", (world / "profiles" / "item6-project.json").read_text())
    return world


def main(argv):
    dest = None
    it = iter(argv)
    for a in it:
        if a == "--dest":
            dest = next(it, None)
        else:
            return refused("unknown option.")
    if dest is not None and inside_real_config(dest):
        return refused("that destination is inside a real configuration or credential folder.")
    if dest is None:
        dest = tempfile.mkdtemp(prefix="bw owner ")
    else:
        dest = os.path.abspath(os.path.expanduser(dest))
        if os.path.exists(dest):
            return refused("that destination already exists.")
        os.makedirs(dest)
    if " " not in dest:
        print("note: the path has no space; the checks are meant to run in a path that has one")
    try:
        world = build(dest)
    except (OSError, ValueError) as e:
        return refused("could not build the world (%s)." % e)
    repo = HERE.parents[1]
    print("World created: %s" % world)
    print("Paste these three lines into every terminal you use for the checklist:")
    print("export BW_OWNER_WORLD=%s" % shlex.quote(str(world)))
    print("export BW_REPO=%s" % shlex.quote(str(repo)))
    print("export BW_ACTS=%s" % shlex.quote(str(world / "rooms" / "stub" / "human-acts")))
    print("Next: follow docs/checklists/01c.md. Delete the world when you are done: rm -r %s" % shlex.quote(dest))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
