"""Fixtures for the spec 03 tests: a temp workspace (its path contains a space) built from the real brain files, so a
planted defect is always a one-line change to a known-good tree. Synthetic names only."""
import json
import shutil
from pathlib import Path

from tests import support

ROOT_FILES = ("AGENTS.md", "CLAUDE.md", "CONTEXT.md", "PLAN.md")
TREES = ("design", "specs", "brain", "registry", "docs", "machinery/audit", "machinery/templates", "machinery/bin",
         "machinery/schemas")


def workspace(tmp, name="work space"):
    """Copy the always-loaded files, brain, design, specs, registry and the audit data into `tmp/name`."""
    dest = Path(tmp) / name
    dest.mkdir(parents=True, exist_ok=True)
    for f in ROOT_FILES:
        if (support.ROOT / f).is_file():
            shutil.copy2(support.ROOT / f, dest / f)
    for t in TREES:
        src = support.ROOT / t
        if src.is_dir():
            shutil.copytree(src, dest / t, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    return dest


def edit(path, old, new, count=1):
    """Replace `old` by `new` in a file; fails loudly when `old` is not there (a plant must really change the file)."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    assert old in text, "fixture bug: %r not found in %s" % (old, p)
    p.write_text(text.replace(old, new, count), encoding="utf-8")


def write(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def put_json(path, data):
    return write(path, json.dumps(data, indent=2) + "\n")


def pieces(root):
    return json.loads((Path(root) / "registry" / "pieces.yaml").read_text())


def no_names():
    """An identifier provider for a machine where no client exists (the seam; never reads a real registry)."""
    return []


def names(*vals):
    return lambda: list(vals)
