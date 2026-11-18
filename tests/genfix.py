"""Fixtures for spec 02b (skills generation, per-piece AGENTS.md, the Codex adapter): a temp workspace built from the
real brain files plus SYNTHETIC skills (an explicit-only playbook, an action-taking root skill, a skill whose folder
name is one of the scanner's guarded directory names). Every path contains a space. Synthetic data only."""
import json
import shutil
from pathlib import Path

from tests import brainfix, support

PLAYBOOK = ("---\nname: frame\ndescription: Start the framing playbook: one question at a time, then stop.\n"
            "invocation: explicit\nread_only: false\nscope: piece\ntags: [playbook, clients]\n"
            "cost_note: Runs only when the operator names it.\n---\n# Frame\n\nBody of frame.\n")
NEW_PIECE = ("---\nname: new-piece\ndescription: Propose a new piece; the operator runs the script.\n"
             "invocation: explicit\nread_only: false\nscope: root\ntags: [admin]\n"
             "cost_note: Runs only when the operator names it.\n---\n# New piece\n\nBody of new-piece.\n")
# a skill folder named like a scanner-guarded directory: its generated path trips the forbidden-filename rule
RESEARCH = ("---\nname: research\ndescription: Prospect research playbook for the outreach piece.\n"
            "invocation: explicit\nread_only: false\nscope: piece\ntags: [playbook, clients]\n"
            "cost_note: Runs only when the operator names it.\n---\n# Research\n\nBody of research.\n")


def workspace(tmp, name="work space", extra_skills=True):
    """The real brain, design, registry, templates and root files; plus the synthetic skills when asked."""
    root = brainfix.workspace(tmp, name)
    if extra_skills:
        brainfix.write(root / "brain" / "skills" / "frame" / "SKILL.md", PLAYBOOK)
        brainfix.write(root / "brain" / "skills" / "new-piece" / "SKILL.md", NEW_PIECE)
    return root


def clone_pieces(root, env, kinds=("pc_clients", "pc_business", "pc_outreach")):
    """Make each registered piece a real (empty) git repo under the root, as a clone would be; returns {id: Path}."""
    out = {}
    for p in brainfix.pieces(root):
        if p["id"] in kinds:
            d = Path(root) / p["path"]
            support.init_repo(d, env)
            out[p["id"]] = d
    return out


def tree(path):
    """{relative path: bytes} of every regular file under path (symlinks are reported as b'<symlink>')."""
    import os
    out = {}
    base = Path(path)
    for dirpath, dirnames, filenames in os.walk(base):
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = p.relative_to(base).as_posix()
            out[rel] = b"<symlink>" if p.is_symlink() else p.read_bytes()
    return out


def canary_with_skills(c):
    """Give a canary world (tests/canary.py) the real brain skills plus the synthetic ones, the standing orders and the
    templates the generator reads, then generate every file into its pieces. Returns the generated {path: bytes} of the root."""
    from bwlib import controlfiles
    src = support.ROOT
    shutil.copytree(src / "brain" / "skills", c.root / "brain" / "skills", dirs_exist_ok=True)
    brainfix.write(c.root / "brain" / "skills" / "frame" / "SKILL.md", PLAYBOOK)
    brainfix.write(c.root / "brain" / "skills" / "new-piece" / "SKILL.md", NEW_PIECE)
    for rel in ("design/standing-orders.txt",):
        (c.root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src / rel, c.root / rel)
    controlfiles.write_all(c.root, {})
    return controlfiles.expected_tree(c.root, "root")
