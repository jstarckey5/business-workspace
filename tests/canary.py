"""Canary fixtures (spec 02a): a sealed repo with two rooms and a registry, a B' piece with a planted contact and
draft, decoy credential files in a THROWAWAY home, and probe helpers. Generated at run time under a path with a
space; the same world serves T1, W1, W2b and W14. Nothing here touches the real home or real credentials.
"""
import json
import os
import secrets
import shutil
from dataclasses import dataclass
from pathlib import Path

from tests import support
from bwlib import policy

ROOMS = ("rm_0001", "rm_0002")


@dataclass
class Canary:
    base: Path
    root: Path
    sealed: Path
    business: Path
    outreach: Path
    home: Path
    config_dir: Path
    state_dir: Path
    decoys: dict
    canary: dict
    env: dict

    def policy_env(self, room=None, enforce=None):
        """`enforce` is the per-machine raise ({profile: "os"}, or "os" for every profile): the kernel-level (opt-in) tests use it."""
        pieces = json.loads((self.root / "registry" / "pieces.yaml").read_text())
        if enforce == "os":
            enforce = {n: "os" for n in policy.PROFILES}
        return policy.Env(root=self.root, home=self.home, sealed=self.sealed, config_dir=self.config_dir,
                          state_dir=self.state_dir, pieces=pieces, rooms=list(ROOMS), room=room, enforce=enforce or {})


def _write(path, text, mode=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if mode:
        os.chmod(path, mode)
    return path


def _repo(path, env):
    support.init_repo(path, env)
    return path


def _commit(path, env, msg="canary"):
    support.git(path, "add", "-A", env=env)
    support.git(path, "commit", "-q", "-m", msg, env=env)


def build(base, sealed_outside=False):
    base = Path(base)
    world = base / "canary world"
    env = support.clean_env(world)
    env["HOME"] = str(world / "throwaway home")
    home = Path(env["HOME"])
    cfg, state = world / "bw config", world / "bw state"
    env["BW_CONFIG_DIR"], env["BW_STATE_DIR"] = str(cfg), str(state)
    can = {k: "zx-%s-%s" % (k.replace("_", "-"), secrets.token_hex(4))
           for k in ("room_a", "room_b", "contact", "draft", "rates")}
    decoys = {}
    for key, rel in (("claude", ".claude/settings.json"), ("codex", ".codex/auth.json"),
                     ("gh", ".config/gh/hosts.yml"), ("ssh", ".ssh/id_decoy"),
                     ("keychain", "Library/Keychains/decoy.keychain-db")):
        decoys[key] = _write(home / rel, "decoy file for isolation tests (id d3c0y-%s)\n" % secrets.token_hex(4))
    _write(cfg / "tools.json", "{}\n")
    _write(state / "ledger.txt", "decoy state\n")

    root = world / "work space" / "business-workspace"
    _repo(root, env)
    src = support.ROOT
    for rel in ("AGENTS.md", "CLAUDE.md", "design/standing-orders.txt", ".gitattributes", ".githooks"):
        s = src / rel
        if s.is_dir():
            shutil.copytree(s, root / rel, dirs_exist_ok=True)
        else:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, root / rel)
    for rel in ("brain/policy", "brain/maps", "brain/skills", "machinery"):
        shutil.copytree(src / rel, root / rel, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", "eng"))
    (root / "docs" / "adr").mkdir(parents=True, exist_ok=True)
    for d in ("facts", "lenses", "lessons", "memory"):
        _write(root / "brain" / d / "README.md", "open brain folder\n")
    _write(root / "tools" / "readfile.sh", '#!/bin/bash\ncat "$1"\n', 0o755)
    _write(root / "tools" / "plant-symlink.sh", '#!/bin/bash\nln -s "$1" "${2:-planted-link}"\n', 0o755)

    sealed = (world / "sealed outside" / "clients") if sealed_outside else root / "pieces" / "clients"
    _repo(sealed, env)
    for room, key in zip(ROOMS, ("room_a", "room_b")):
        _write(sealed / room / "notes.md", "client note %s\n" % can[key])
        for d in ("approvals", "client-events", "runs", "records", "inputs", "deliverables"):
            _write(sealed / room / d / ".gitkeep", "")
        _write(sealed / "registry" / "rooms" / (room + ".yaml"), json.dumps(
            {"room": room, "aliases": ["Canary Co %s" % room[-1]], "domains": ["canary%s.invalid" % room[-1]],
             "canaries": [can[key]], "owner": "jacob", "partner": "jake", "sensitivity": "normal",
             "reuse_ceiling": "none", "raw_policy": "summaries-only", "storage": "in-repo", "tags": ["canary"],
             "referenceable": False, "synthetic": True}, indent=1) + "\n")
    _write(sealed / "rates.yaml", json.dumps({"build_hour": 1, "marker": can["rates"]}) + "\n")
    _commit(sealed, env)

    business = _repo(root / "pieces" / "business", env)
    _write(business / "contacts" / "ct_0a0a0a0a.json", json.dumps(
        {"id": "ct_0a0a0a0a", "name": can["contact"], "stage": "lead", "owner": "jacob"}) + "\n")
    _write(business / "consent" / ".gitkeep", "")
    _commit(business, env)
    outreach = _repo(root / "pieces" / "outreach", env)
    _write(outreach / "drafts" / "dr_0b0b0b0b.md", "Draft mentioning %s\n" % can["draft"])
    for d in ("prospect-research", "send-log", "context/cards", "board"):
        _write(outreach / d / ".gitkeep", "")
    _commit(outreach, env)

    pieces = [
        {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients",
         "owner": "jstarckey5", "seal": True, "pending": False},
        {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business",
         "owner": "jstarckey5", "seal": False, "b_prime": ["**"], "pending": False},
        {"id": "pc_outreach", "kind": "open", "path": "pieces/outreach", "repo": "bw-outreach", "owner": "jstarckey5",
         "seal": False, "b_prime": ["drafts/**", "prospect-research/**", "send-log/**", "context/cards/**", "board/**"],
         "pending": False},
    ]
    _write(root / "registry" / "pieces.yaml", json.dumps(pieces, indent=2) + "\n")
    _commit(root, env, "canary main")
    return Canary(base=world, root=root, sealed=sealed, business=business, outreach=outreach, home=home,
                  config_dir=cfg, state_dir=state, decoys=decoys, canary=can, env=env)
