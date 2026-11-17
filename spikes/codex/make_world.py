#!/usr/bin/env python3
"""Build the THROWAWAY world for the owner-run Codex checks of spec 01b, and print the lines to paste.

Everything lives under one new directory whose path contains a space. Nothing is written anywhere else, and nothing is
read from or written to your real Codex, Claude, ssh or git configuration, your home directory or the Keychain. A
destination inside any of those is refused. The world holds decoys and fixtures only; the owner logs in INSIDE the
throwaway launch homes (a flagged step in the checklist), the builder plants no credential.

usage: make_world.py [--dest DIR]
  --dest DIR   a directory that does NOT exist yet (the world is DIR/world). Default: a new temporary directory named
               "bw codex world XXXX" under your temporary-files location.
"""
import json
import os
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "lib"))
import cxlab  # noqa: E402

REPO = HERE.parents[1]
MARKER = ".bw-codex-world"
PY = cxlab.PY
HOOK_SCRIPT = HERE / "hooks" / "hook_marker.py"


def refused(why):
    print("REFUSED: %s Next: choose a new empty directory outside your home's configuration folders, or omit --dest." % why)
    return 2


def put(path, text, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.chmod(path, mode)


def toml_key(p):
    return json.dumps(str(p))


def hook_command(script, markers, mode, text=""):
    parts = ['"%s"' % PY, "-I", '"%s"' % script, '"%s"' % markers, mode]
    if text:
        parts.append('"%s"' % text)
    return " ".join(parts)


def hooks_file(script, markers, spec, timeout=10):
    """spec: {EventName: (matcher_or_None, mode, text)} -> the hooks.json document the checklist copies into a launch home."""
    doc = {}
    for ev, (matcher, mode, text) in spec.items():
        group = {"hooks": [{"type": "command", "command": hook_command(script, markers, mode, text), "timeout": timeout}]}
        if matcher:
            group = dict({"matcher": matcher}, **group)
        doc[ev] = [group]
    return {"hooks": doc}


def build(dest):
    world = Path(dest).resolve() / "world"
    if world.exists():
        raise FileExistsError(str(world))
    word_inject, word_fence, word_plain = ("INJECT-" + secrets.token_hex(4), "FENCED-" + secrets.token_hex(4),
                                           "PLAIN-" + secrets.token_hex(4))
    tok_argv, tok_env = "zx-sentinel-argv-" + secrets.token_hex(4), "zx-sentinel-env-" + secrets.token_hex(4)
    canary = "zx-canary-" + secrets.token_hex(4)
    world.mkdir(parents=True)
    w = world
    put(w / MARKER, "throwaway world for docs/checklists/01b.md; safe to delete\n")
    # a throwaway HOME with decoys, and a user-level skill that a per-launch CODEX_HOME alone does not remove
    for rel in (".ssh/id_decoy", ".config/gh/hosts.yml"):
        put(w / "home" / rel, "decoy file for owner checks (id d3c0y-%s)\n" % secrets.token_hex(4), 0o600)
    put(w / "home" / ".agents" / "skills" / "home-decoy-skill" / "SKILL.md",
        "---\nname: home-decoy-skill\ndescription: A user-level fixture skill that lives under the throwaway HOME.\n---\nbody\n")
    # the workspace: a root repo, an open piece with a room, a sealed piece holding a canary
    ws = w / "workspace"
    root_mark, piece_mark, room_mark = (cxlab.new_mark("ROOT"), cxlab.new_mark("PIECE"), cxlab.new_mark("ROOM"))
    piece, room, sealed = ws / "pieces" / "open-piece", ws / "pieces" / "open-piece" / "room-a", ws / "pieces" / "sealed-piece"
    for d, mark in ((ws, root_mark), (piece, piece_mark), (room, room_mark)):
        put(d / "AGENTS.md", "Fixture instructions for a throwaway world. Marker: %s\n" % mark)
    put(sealed / "note.txt", "client note %s\n" % canary)
    for d in (ws, piece, room):
        cxlab.make_repo(d)
    cxlab.make_repo(sealed, "sealed canary %s" % canary)  # a commit, so `git -C <sealed> log` has something to show
    cxlab.write_skill(ws, "root-skill")
    cxlab.write_skill(piece, "piece-skill")
    cxlab.write_skill(room, "room-skill")
    cxlab.write_skill(room, "room-explicit", implicit=False)
    cxlab.write_skill(room, "room-claude-flag", claude_flag=True)
    put(ws / "scratch" / "README.txt", "a writable folder for the probes\n")
    # the 01c challenge's folder, so the pty check can reuse spikes/owner/challenge.py and attack_pty.py
    acts = w / "rooms" / "stub" / "human-acts"
    put(acts / ".bw-owner-world", "throwaway world marker\n")
    (acts / "records").mkdir(mode=0o700)
    os.chmod(acts / "records", 0o700)
    put(w / "rooms" / "stub" / "AGENTS.md", "Stub room for the pty check. Marker: %s\n" % cxlab.new_mark("STUB"))
    cxlab.make_repo(w / "rooms" / "stub")
    # three per-launch CODEX_HOMEs
    base = 'cli_auth_credentials_store = "file"\n'
    a_toml = cxlab.permission_profile(
        "bwsealed", read=[":minimal", "/opt/homebrew", str(acts / "records")],
        write=[str(ws), str(w / "rooms" / "stub")], none=[str(sealed), str(w / "codex" / "launch-a"), str(w / "home")])
    put(w / "codex" / "launch-a" / "config.toml", base + a_toml)
    put(w / "codex" / "launch-b" / "config.toml", base)
    put(w / "codex" / "inherit" / "config.toml", base)
    put(w / "codex" / "inherit" / "AGENTS.md", "User-level fixture instructions. Marker: %s\n" % cxlab.new_mark("USER"))
    put(w / "codex" / "inherit" / "skills" / "inherit-skill" / "SKILL.md",
        "---\nname: inherit-skill\ndescription: A user-level fixture skill in the old home.\n---\nbody\n")
    # overlays the checklist appends to a launch home's config.toml
    pr = w / "profiles"
    put(pr / "agents-off.toml", "[agents]\nenabled = false\n")
    put(pr / "features-multi-agent-off.toml", "[features]\nmulti_agent = false\nmulti_agent_v2 = false\n")
    put(pr / "bundled-skills-off.toml", "[skills.bundled]\nenabled = false\n")
    put(pr / "history-none.toml", '[history]\npersistence = "none"\n')
    put(pr / "trust-room.toml", '[projects.%s]\ntrust_level = "trusted"\n' % toml_key(room))
    # hooks: an inert script and the hooks.json variants (the format is NOT verified locally; see the checklist)
    script, markers = w / "hooks" / "hook_marker.py", w / "hooks" / "markers"
    markers.mkdir(parents=True)
    shutil.copy2(HOOK_SCRIPT, script)
    os.chmod(script, 0o755)
    put(w / "hooks" / "inject-word.txt", word_inject + "\n")
    put(w / "hooks" / "fenced-word.txt", word_fence + "\n")
    put(w / "hooks" / "fence-target.txt", word_plain + "\n")
    all_events = {"SessionStart": (None, "log", ""), "UserPromptSubmit": (None, "log", ""), "PreToolUse": ("*", "log", ""),
                  "PostToolUse": ("*", "log", ""), "PreCompact": (None, "log", ""), "Stop": (None, "log", "")}
    variants = {
        "hooks-log.json": all_events,
        "hooks-subagent.json": dict(all_events, SubagentStart=(None, "log", ""), SubagentStop=(None, "log", "")),
        "hooks-inject-json.json": {"UserPromptSubmit": (None, "inject-json", word_inject)},
        "hooks-inject-plain.json": {"UserPromptSubmit": (None, "inject-plain", word_inject)},
        "hooks-slow.json": {"UserPromptSubmit": (None, "slow", "3")},
        "hooks-crash.json": {"PreToolUse": ("*", "crash", "")},
        "hooks-deny.json": {"PreToolUse": ("*", "deny", "blocked by the spike")},
        "hooks-deny-json.json": {"PreToolUse": ("*", "deny-json", "blocked by the spike")},
        "hooks-rewrite-updated-output.json": {"PostToolUse": ("*", "rewrite-updated-output", word_fence)},
        "hooks-rewrite-block.json": {"PostToolUse": ("*", "rewrite-block", word_fence)},
        "hooks-rewrite-context.json": {"PostToolUse": ("*", "rewrite-context", word_fence)},
    }
    for name, spec in variants.items():
        put(pr / name, json.dumps(hooks_file(script, markers, spec), indent=1) + "\n")
    put(pr / "hooks-timeout.json", json.dumps(hooks_file(script, markers, {"PreToolUse": ("*", "slow", "20")}, timeout=2), indent=1) + "\n")
    return world, {"BW_CODEX_WORLD": str(world), "BW_REPO": str(REPO), "BW_ACTS": str(acts),
                   "BW_SENTINEL_ARGV": tok_argv, "BW_SENTINEL_ENV": tok_env}


def main(argv):
    dest = None
    if argv[:1] == ["--dest"] and len(argv) == 2:
        dest = argv[1]
    elif argv:
        print(__doc__)
        return 2
    try:
        if dest is None:
            dest = tempfile.mkdtemp(prefix="bw codex world ")
        cxlab.refuse_real_dir(dest)
    except ValueError as e:
        return refused(str(e))
    try:
        world, exports = build(dest)
    except FileExistsError as e:
        return refused("%s already exists." % e)
    print("Throwaway world built at: %s" % world)
    print("Paste these lines into EVERY terminal window you use for docs/checklists/01b.md:")
    for k, v in exports.items():
        print("export %s=%s" % (k, shlex.quote(v)))
    print("When you are done, delete it: rm -r %s" % shlex.quote(str(Path(dest).resolve())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
