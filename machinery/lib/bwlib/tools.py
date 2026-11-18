"""The per-machine tool-versions file ($BW_CONFIG_DIR/tools.json): record, merge, read, write."""
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from . import jsonio, paths

OWNER = "jstarckey5"
SCHEMA_VERSION = 1
TOOL_KEYS = ("python", "git", "gh", "jq", "claude", "codex")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def describe_tool(path):
    if not isinstance(path, str) or not os.path.isabs(path):
        raise ValueError("tool path must be absolute")
    if not (os.path.isfile(path) and os.access(path, os.X_OK)):
        raise ValueError("tool is not an executable file: %s" % path)
    real = os.path.realpath(path)
    version = None
    try:
        r = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=15)
        if r.returncode == 0:
            for line in (r.stdout or r.stderr).splitlines():
                if line.strip():
                    version = line.strip()
                    break
    except (OSError, subprocess.SubprocessError):
        version = None
    return {"path": path, "real_path": real, "sha256": sha256_file(real), "version": version}


def valid_email(email):
    return isinstance(email, str) and re.fullmatch(r"[^\s@]+@[^\s@]+", email) is not None


def noreply_email(github_id):
    if not re.fullmatch(r"[0-9]+", str(github_id)):
        raise ValueError("GitHub id must be numeric")
    return "%s+%s@users.noreply.github.com" % (github_id, OWNER)


def merge_config(old, fresh_tools, email, model_pin):
    m = dict(old)
    for key in TOOL_KEYS:
        if key in fresh_tools:
            m[key] = fresh_tools[key]
    m["schema_version"] = SCHEMA_VERSION
    m["github_owner"] = OWNER
    m.setdefault("expected_collaborators", 1)
    m.setdefault("sealed_repo_path", None)
    m.setdefault("effort", None)
    m.setdefault("pin", {"control_plane_sha256": None})
    if model_pin is not None:
        m["model_pin"] = model_pin
    else:
        m.setdefault("model_pin", None)
    if email is not None:
        m["commit_email"] = email
    else:
        m.setdefault("commit_email", None)
    return m


def dumps(cfg):
    return json.dumps(cfg, indent=2, sort_keys=True) + "\n"


def write_config(path, cfg):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = dumps(cfg)
    if path.exists() and path.read_text() == text:
        os.chmod(path, 0o600)
        return
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)


def read_config(path):
    path = Path(path)
    if not path.exists():
        return {}
    return jsonio.load_json(path)


def apply_gh_config_dir():
    """Export this project's own gh config folder (tools file key `gh_config_dir`) as GH_CONFIG_DIR, so every gh call of an
    `eng` verb uses that folder's account and a machine-wide `gh auth switch` elsewhere changes nothing. Never raises: a
    missing, unreadable or odd file leaves the environment alone."""
    import os
    try:
        v = read_config(paths.config_dir() / "tools.json").get("gh_config_dir")
    except Exception:
        return
    if isinstance(v, str) and v:
        os.environ["GH_CONFIG_DIR"] = v

