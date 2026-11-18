"""registry/pieces.yaml (JSON-compatible YAML in slice 1a; spec 04a owns the schema and the validation).

`validate` returns problems that name the entry and the rule, never a value. The b_prime patterns are exactly the
three forms bwlib/policy.py can turn into deny paths: `**`, `dir/**`, or a plain path (never `..`, never absolute).
"""
import json
import os
import re
import stat
from pathlib import Path

import jsonload
import schemacheck

from . import jsonio, tools

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "pieces.schema.json"
ID = re.compile(r"pc_[a-z][a-z0-9_]{1,23}")
REPO = re.compile(r"bw-[a-z0-9][a-z0-9-]{0,60}")
OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
SEGMENT = re.compile(r"[A-Za-z0-9._-]+")
MAX_BYTES = 256 * 1024


def _safe(msg):
    return re.sub(r"unexpected property '.*'", "unexpected property", msg)


def _where(raw):
    return "pieces" + raw.replace("$", "", 1)


def _path_ok(p):
    parts = p.split("/")
    return all(SEGMENT.fullmatch(s) and s not in (".", "..") for s in parts)


def bprime_problem(pat):
    """None if `pat` is one of `**`, `dir/**`, a plain relative path; else the rule it breaks."""
    if not isinstance(pat, str) or not pat:
        return "must be a non-empty string"
    if pat == "**":
        return None
    base = pat[:-3] if pat.endswith("/**") else pat
    if not base or "*" in base or not _path_ok(base):
        return "unsupported pattern (only '**', 'dir/**' or a plain relative path without '.' or '..' segments)"
    return None


def validate(data):
    """Problems (strings; never values) with an already-parsed pieces document (a list of entries)."""
    out = []
    for e in schemacheck.validate(data, jsonload.load(SCHEMA)):
        where, _, rule = e.partition(": ")
        out.append("%s: %s" % (_where(where), _safe(rule)))
    if out:
        return out
    if not data:
        return ["pieces: at least one piece is required"]
    seen = {"id": {}, "path": {}, "repo": {}}
    for i, p in enumerate(data):
        at = "pieces[%d]" % i
        if not ID.fullmatch(p["id"]):
            out.append("%s.id: does not match the required pattern" % at)
        if not _path_ok(p["path"]):
            out.append("%s.path: must be a relative path inside the repo root (no '.', '..' or empty segments)" % at)
        if not REPO.fullmatch(p["repo"]):
            out.append("%s.repo: does not match the required pattern" % at)
        if not OWNER.fullmatch(p["owner"]):
            out.append("%s.owner: does not match the required pattern" % at)
        if (p["kind"] == "sealed-repo") != p["seal"]:
            out.append("%s.seal: must be true for a sealed-repo piece and false for an open piece" % at)
        if p["kind"] == "sealed-repo" and p.get("b_prime"):
            out.append("%s.b_prime: only open pieces have a B' path set" % at)
        patterns = p.get("b_prime", [])
        for j, pat in enumerate(patterns):
            problem = bprime_problem(pat)
            if problem:
                out.append("%s.b_prime[%d]: %s" % (at, j, problem))
        if len(set(patterns)) != len(patterns):
            out.append("%s.b_prime: duplicate pattern" % at)
        for key in ("id", "path", "repo"):
            norm = p[key].lower()
            if norm in seen[key]:
                out.append("%s.%s: duplicate (also pieces[%d])" % (at, key, seen[key][norm]))
            else:
                seen[key][norm] = i
    paths = [(i, p["path"].lower()) for i, p in enumerate(data)]
    for a in range(len(paths)):
        for b in range(a + 1, len(paths)):
            (i, pi), (j, pj) = paths[a], paths[b]
            if pi != pj and (pj.startswith(pi + "/") or pi.startswith(pj + "/")):
                out.append("pieces[%d].path: nested inside or around pieces[%d].path" % (j, i))
    return out


def default_pieces():
    o = tools.OWNER
    return [
        {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients",
         "owner": o, "seal": True, "pending": True},
        {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business",
         "owner": o, "seal": False, "b_prime": ["**"], "pending": True},
        {"id": "pc_outreach", "kind": "open", "path": "pieces/outreach", "repo": "bw-outreach",
         "owner": o, "seal": False,
         "b_prime": ["drafts/**", "prospect-research/**", "send-log/**", "context/cards/**", "board/**", "inputs/**",
                     ".derived/**"],
         "pending": True},
    ]


def registry_path(root):
    return Path(root) / "registry" / "pieces.yaml"


def ensure_registry(root):
    f = registry_path(root)
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(default_pieces(), indent=2) + "\n")
    return f


def load(root):
    """The validated list of pieces; a ValueError names every rule that is broken (never a value)."""
    f = registry_path(root)
    lst = os.lstat(f)  # OSError when missing, as before
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > MAX_BYTES:
        raise ValueError("registry/pieces.yaml must be a plain file of reasonable size")
    data = jsonio.load_json(f)
    problems = validate(data)
    if problems:
        raise ValueError("registry/pieces.yaml is invalid: %s" % "; ".join(problems))
    return data


def destinations(root, cfg):
    """[(id, repo, absolute destination)] honouring tools.json's sealed_repo_path."""
    rows = []
    for p in load(root):
        dest = str(Path(root) / p["path"])
        if p["id"] == "pc_clients" and cfg.get("sealed_repo_path"):
            dest = cfg["sealed_repo_path"]
            if not dest.startswith("/"):
                raise ValueError("sealed_repo_path must be absolute")
        if any(c in dest for c in "\t\n\r") or any(c in p["repo"] for c in "\t\n\r/ "):
            raise ValueError("a destination or repo name contains a control character")
        rows.append((p["id"], p["repo"], dest))
    return rows
