"""registry/pieces.yaml (JSON-compatible YAML in slice 1a; spec 04a owns the full schema)."""
import json
from pathlib import Path

from . import jsonio, tools


def default_pieces():
    o = tools.OWNER
    return [
        {"id": "pc_clients", "kind": "sealed-repo", "path": "pieces/clients", "repo": "bw-clients",
         "owner": o, "seal": True, "pending": True},
        {"id": "pc_business", "kind": "open", "path": "pieces/business", "repo": "bw-business",
         "owner": o, "seal": False, "b_prime": ["**"], "pending": True},
        {"id": "pc_outreach", "kind": "open", "path": "pieces/outreach", "repo": "bw-outreach",
         "owner": o, "seal": False,
         "b_prime": ["drafts/**", "prospect-research/**", "send-log/**", "context/cards/**", "board/**"],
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
    data = jsonio.load_json(registry_path(root))
    if not isinstance(data, list) or not all(isinstance(p, dict) and "id" in p and "repo" in p and "path" in p
                                             for p in data):
        raise ValueError("registry/pieces.yaml must be a list of pieces with id, repo and path")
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
