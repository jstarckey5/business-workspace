"""The control-plane pin (DESIGN 2.5): sealed launches are built only from approved code.

The trust anchor is a per-machine manifest in the config directory (denied to every model session), written only
by `repin`, which shows what changed since the last pin and needs the person to type the new digest's first 12
characters on the terminal. Reading policy from `origin/main` is never the anchor (a session could forge that ref).
Manifest keys are relative paths; diffs name paths only, never contents.
"""
import hashlib
import json
import os
import stat
from pathlib import Path

from . import policy

SKIP_DIRS = {".git"}
SKIP_SUFFIX = (".pyc",)
MANIFEST = "pin-manifest.json"
CONFIRM_LEN = 12


class PinError(ValueError):
    pass


def _hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def interpreter_sha(cfg):
    """The interpreter's REAL hash when its path is recorded (recomputed every time), else the recorded value."""
    py = (cfg or {}).get("python") or {}
    if py.get("path"):
        try:
            return _hash(os.path.realpath(py["path"]))
        except OSError:
            raise PinError("the recorded Python interpreter cannot be read. Next: ./setup.sh") from None
    return py.get("sha256") or ""


def _walk(base, rel, out):
    full = Path(base) / rel
    try:
        st = os.lstat(full)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(st.st_mode):
        raise PinError("a symlink inside the control plane is not allowed: %s" % rel)
    if stat.S_ISREG(st.st_mode):
        if not rel.endswith(SKIP_SUFFIX):
            out[rel] = _hash(full)
        return
    if stat.S_ISDIR(st.st_mode):
        if os.path.basename(rel) == "__pycache__":
            raise PinError("a __pycache__ folder inside the control plane (compiled code is not hashed): %s. "
                           "Next: find machinery -name __pycache__ -type d -prune -exec rm -rf {} +" % rel)
        for name in sorted(os.listdir(full)):
            if name in SKIP_DIRS:
                continue
            _walk(base, "%s/%s" % (rel, name), out)
        return
    raise PinError("an unexpected file type inside the control plane: %s" % rel)


def manifest(root, pieces):
    out = {}
    for rel in policy.CONTROL_PLANE:
        _walk(root, rel, out)
    for piece in pieces:
        if piece.get("seal"):
            continue
        for name in policy.GENERATED_CONTROL:
            _walk(root, "%s/%s" % (piece["path"].rstrip("/"), name), out)
    return out


def digest(man, interpreter_sha=""):
    blob = json.dumps({"files": man, "interpreter": interpreter_sha}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def diff(old, new):
    old = old or {}
    return {"added": sorted(set(new) - set(old)), "removed": sorted(set(old) - set(new)),
            "changed": sorted(k for k in set(old) & set(new) if old[k] != new[k])}


def _summary(d, limit=40):
    lines = []
    for kind in ("added", "removed", "changed"):
        items = d[kind]
        lines.append("%s: %d" % (kind, len(items)))
        lines += ["  %s %s" % ({"added": "+", "removed": "-", "changed": "~"}[kind], p) for p in items[:limit]]
        if len(items) > limit:
            lines.append("  ... and %d more" % (len(items) - limit))
    return "\n".join(lines)


def _load(config_dir):
    f = Path(config_dir) / MANIFEST
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text())
        if not isinstance(data.get("files"), dict) or not isinstance(data.get("digest"), str):
            raise ValueError
        return data
    except ValueError:
        raise PinError("the stored pin is unreadable") from None


def _write(config_dir, data):
    d = Path(config_dir)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / (MANIFEST + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
    os.replace(tmp, d / MANIFEST)


def repin(root, pieces, config_dir, interpreter_sha, confirm):
    """Compute the manifest, show the diff via `confirm(digest, summary)`, store only on the exact typed prefix."""
    new = manifest(root, pieces)
    try:
        old = _load(config_dir)
    except PinError:
        old = None
    d = digest(new, interpreter_sha)
    summary = _summary(diff(old["files"] if old else None, new))
    typed = confirm(d, summary)
    if not isinstance(typed, str) or len(typed) != CONFIRM_LEN or typed != d[:CONFIRM_LEN]:
        return False
    _write(config_dir, {"digest": d, "interpreter": interpreter_sha, "files": new})
    tools_file = Path(config_dir) / "tools.json"
    if tools_file.exists():
        try:
            cfg = json.loads(tools_file.read_text())
            cfg.setdefault("pin", {})["control_plane_sha256"] = d
            tools_file.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n")
        except ValueError:
            pass
    return True


def verify(root, pieces, config_dir, interpreter_sha):
    """Return a list of problems (empty means the tree equals the pin)."""
    try:
        stored = _load(config_dir)
    except PinError as e:
        return ["%s. Next: run `eng admin repin` at a terminal" % e]
    if stored is None:
        return ["no control-plane pin exists. Next: review the tree and run `eng admin repin` at a terminal"]
    try:
        current = manifest(root, pieces)
    except PinError as e:
        return ["%s. Next: remove it, then run `eng admin repin`" % e]
    d = digest(current, interpreter_sha)
    if d == stored["digest"]:
        return []
    ch = diff(stored["files"], current)
    names = ch["added"] + ch["removed"] + ch["changed"]
    why = ", ".join(names[:8]) if names else "the interpreter changed"
    return ["the control plane differs from the pin (%s). Next: review it and run `eng admin repin` at a terminal" % why]


def tty_confirm(digest_hex, summary):
    """Terminal-only confirmation: show the diff and read the typed prefix from /dev/tty.

    Two handles: `open("/dev/tty", "r+")` raises on Python 3.13 on macOS even with a controlling terminal
    (ADR 0005 bug 1, cold review M3)."""
    try:
        out = open("/dev/tty", "w")
        inp = open("/dev/tty", "r")
    except OSError:
        raise PinError("repin needs a real terminal (no controlling tty)") from None
    with out, inp:
        out.write("Control-plane changes since the last pin:\n%s\n\nType the first %d characters of %s to approve: "
                  % (summary, CONFIRM_LEN, digest_hex))
        out.flush()
        return inp.readline().strip()
