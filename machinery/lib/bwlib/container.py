"""The container marker `.bw-container.json`: which kind of record container a directory is (spec 04a).

A container is a client room, the CRM repo or the outreach repo. The marker is `{"kind": "room|crm|outreach"}` with
optional `piece` (a `pc_` id) and `scope` (for a room, its opaque `rm_` id). Keys this module does not use are
ignored so later specs can add their own. The marker is read like every other file an unsandboxed processor reads:
no symlinks, no hardlinks, one read, duplicate keys refused. Messages never echo the marker's values.
"""
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

import jsonload

MARKER = ".bw-container.json"
KINDS = ("room", "crm", "outreach")
PIECE_OF = {"room": "pc_clients", "crm": "pc_business", "outreach": "pc_outreach"}
ROOM_ID = re.compile(r"rm_[0-9a-f]{4,8}")
PIECE_ID = re.compile(r"pc_[a-z][a-z0-9_]{1,23}")
SCOPE_ID = re.compile(r"[a-z][a-z0-9_]{1,39}")
MAX_MARKER_BYTES = 4096


class ContainerError(ValueError):
    pass


@dataclass(frozen=True)
class Info:
    kind: str
    piece: str
    scope: str
    sealed: bool


def _load_marker(root):
    """The parsed marker dict, or None when there is no marker."""
    path = Path(root) / MARKER
    try:
        lst = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError:
        raise ContainerError("the container marker cannot be read") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
        raise ContainerError("the container marker must be a plain file (no symlink, no hardlink)")
    if lst.st_size > MAX_MARKER_BYTES:
        raise ContainerError("the container marker is too large")
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise ContainerError("the container marker cannot be read") from None
    try:
        fst = os.fstat(fd)
        if (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino):
            raise ContainerError("the container marker changed while it was being read")
        raw = os.read(fd, MAX_MARKER_BYTES + 1)
    except OSError:
        raise ContainerError("the container marker cannot be read") from None
    finally:
        os.close(fd)
    try:
        data = jsonload.loads(raw)
    except ValueError:
        raise ContainerError("the container marker is not valid JSON (or has a duplicate key)") from None
    if not isinstance(data, dict):
        raise ContainerError("the container marker must be a JSON object")
    return data


def marker_kind(root):
    """The kind named by the marker (engctl's default when `--kind` is not given)."""
    data = _load_marker(root)
    if data is None:
        raise ContainerError("no container marker: add %s or pass --kind" % MARKER)
    kind = data.get("kind")
    if kind not in KINDS:
        raise ContainerError("the container marker has no valid kind (room, crm or outreach)")
    return kind


def read(root, kind=None):
    """Kind, piece, scope and sealed flag of the container at `root`. `kind` is used only when there is no marker."""
    root = Path(root)
    if not root.is_dir():
        raise ContainerError("the container is not a directory")
    data = _load_marker(root)
    if data is None:
        if kind is None:
            raise ContainerError("no container marker: add %s to the container" % MARKER)
        data = {"kind": kind}
    k = data.get("kind")
    if k not in KINDS:
        raise ContainerError("the container marker has no valid kind (room, crm or outreach)")
    piece = data.get("piece", PIECE_OF[k])
    if not isinstance(piece, str) or not PIECE_ID.fullmatch(piece):
        raise ContainerError("the container marker has a bad piece id")
    scope = data.get("scope")
    if scope is None:
        if k == "room":
            scope = root.name if ROOM_ID.fullmatch(root.name) else None
        else:
            scope = piece
    if scope is None:
        raise ContainerError("a room container needs a scope: add \"scope\": \"rm_xxxx\" to %s" % MARKER)
    if not isinstance(scope, str) or not SCOPE_ID.fullmatch(scope) or (k == "room" and not ROOM_ID.fullmatch(scope)):
        raise ContainerError("the container marker has a bad scope id")
    return Info(kind=k, piece=piece, scope=scope, sealed=(k == "room"))
