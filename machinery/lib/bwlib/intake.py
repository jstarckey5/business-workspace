"""`eng intake <file>` and `--paste`: LIGHT intake (spec 04a, reworked by CR-4).

Filing material into a container's `inputs/` with a provenance record. This module is for a person at a terminal; it never
touches the network and spawns no process. There is no consent requirement, no quarantine, no staging copy and no capture
form: a file may sit anywhere the person can read it, including directly in the room, and is filed as it is. Recording consent
is noted only at `eng approve` (IV-A11) and never blocks filing.

What stays is what catches an accident silently, each a refusal that ends with a `Next:` line and never echoes a file name, a
file's content or an alias (the values a leak would be made of):
- the path must name one real, non-empty, regular file (not a symlink: the final component is opened with O_NOFOLLOW and
  compared with the lstat), at most `max_bytes` (what the pre-commit scan lets through);
- instruction-bearing names (CLAUDE.md, AGENTS.md, .claude, .codex, .agents and dotted variants) in the file name, or in a
  folder of the path below the container, are refused (the pre-commit scanner's list);
- the content must be UTF-8 text (a PDF or image cannot be checked by the misfile guard; converting to confirmed text is a
  later step of spec 07a);
- the MISFILE GUARD: content or file name that mentions another room's alias, domain or canary is refused. Aliases come
  from a provider function (the sealed registry as the human; tests pass a fake). Matching is case-, width- and
  space-insensitive and ignores invisible format characters, on word boundaries. A provider that fails or returns
  something malformed refuses everything (fail closed).
Nothing is written before every guard has passed; a failure while writing removes what was written.
"""
import hashlib
import json
import os
import re
import stat
import unicodedata
from pathlib import Path

import jsonload

from . import clock, container, records, scan

DEFAULT_MAX_BYTES = scan.DEFAULT_MAX_BYTES  # what the pre-commit scan lets through: anything bigger could never be committed
ALLOWED_KINDS = ("room", "outreach")
PERSON = re.compile(r"[a-z][a-z0-9-]{1,31}")
EXT = re.compile(r"[A-Za-z0-9]{1,8}")
ROOM_ID = re.compile(r"rm_[0-9a-f]{4,8}")
MAX_NAME = 255


class IntakeError(ValueError):
    pass


def _refuse(msg, nxt):
    return IntakeError("%s. Next: %s" % (msg, nxt))


def is_instruction_name(name):
    n = str(name).lower()
    return n in scan.FORBIDDEN_NAMES or n == "claude.local.md" or n.startswith((".claude", ".codex", ".agents"))


def read_bounded(stream, limit):
    """Read at most limit+1 bytes (the extra byte proves the input was over the limit)."""
    chunks, total = [], 0
    while total <= limit:
        chunk = stream.read(limit + 1 - total)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
    return b"".join(chunks)


# ---------------------------------------------------------------------------------------- the misfile guard

def _norm(text):
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return re.sub(r"\s+", " ", t.casefold()).strip()


def registry_aliases(sealed_path):
    """{room id: [aliases, domains, canaries]} from `<sealed>/registry/rooms/rm_*.yaml` (the only place names live).
    Fails closed: an unreadable or inconsistent registry is a refusal."""
    nxt = "run ./machinery/bin/eng doctor (the sealed registry must be readable here)"
    d = Path(sealed_path) / "registry" / "rooms"
    try:
        if not d.is_dir():
            raise _refuse("the sealed room registry (registry/rooms) is not readable here", nxt)
        out = {}
        for f in sorted(d.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            m = re.fullmatch(r"(rm_[0-9a-f]{4,8})\.yaml", f.name)
            lst = os.lstat(f)
            if not m or stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
                raise _refuse("an entry in the sealed room registry is not a plain rm_<id>.yaml file", nxt)
            data = jsonload.load(f)
            if not isinstance(data, dict) or data.get("room") != m.group(1):
                raise _refuse("a sealed room registry file does not match its file name", nxt)
            names = []
            for key in ("aliases", "domains", "canaries"):
                vals = data.get(key, [])
                if not isinstance(vals, list) or not all(isinstance(v, str) for v in vals):
                    raise _refuse("a sealed room registry file has a malformed list", nxt)
                names += vals
            out[m.group(1)] = names
        return out
    except IntakeError:
        raise
    except (OSError, ValueError):
        raise _refuse("the sealed room registry could not be read", nxt) from None


def _misfiled_room(info, haystack, provider):
    nxt = "run ./machinery/bin/eng doctor, then try again"
    if provider is None:
        raise _refuse("no room registry was supplied, so the misfile guard cannot run", nxt)
    try:
        reg = provider()
    except Exception:
        raise _refuse("the room registry could not be read, so the misfile guard cannot run", nxt) from None
    if not isinstance(reg, dict) or not all(isinstance(k, str) and ROOM_ID.fullmatch(k) and isinstance(v, list)
                                            and all(isinstance(a, str) for a in v) for k, v in reg.items()):
        raise _refuse("the room registry is malformed, so the misfile guard cannot run", nxt)
    hay = _norm(haystack)
    for room, aliases in sorted(reg.items()):
        if info.kind == "room" and room == info.scope:
            continue
        for alias in aliases:
            a = _norm(alias)
            if a and re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", hay):
                return room
    return None


# --------------------------------------------------------------------------------------------- the file path

def _below_container(src, container_root):
    """The path components of `src` below the container when it sits inside it (a file placed directly in the room), else
    just the file name: only these are checked for instruction-bearing names."""
    s = os.path.abspath(os.fspath(src))
    for base in {os.path.abspath(os.fspath(container_root)), os.path.realpath(os.fspath(container_root))}:
        if s.startswith(base + os.sep):
            return [p for p in s[len(base) + 1:].split(os.sep) if p]
    return [os.path.basename(s)]


def _read_file(src, container_root, max_bytes):
    """The bytes of one file and its name. Refuses an instruction-bearing name, a missing or special file, a symlink, an
    empty-or-oversize file. The file is opened with O_NOFOLLOW and compared with the lstat (no swap between check and read)."""
    for part in _below_container(src, container_root):
        if is_instruction_name(part):
            raise _refuse("instruction-bearing file name (CLAUDE.md, AGENTS.md, .claude, .codex, .agents)",
                          "rename or remove it; material that tells an agent what to do is never filed as input")
    path = os.path.abspath(os.fspath(src))
    try:
        lst = os.lstat(path)
    except OSError:
        raise _refuse("the file does not exist", "check the path and try again") from None
    if stat.S_ISLNK(lst.st_mode):
        raise _refuse("the path is a symlink", "give the path of the real file")
    if not stat.S_ISREG(lst.st_mode):
        raise _refuse("not a regular file", "give the path of one plain file")
    if lst.st_size > max_bytes:
        raise _refuse("the file is too large (limit %d bytes)" % max_bytes, "split it, or file a shorter extract")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise _refuse("the file cannot be opened", "check its permissions and try again") from None
    try:
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino):
            raise _refuse("the file changed while it was being read", "try again")
        data = read_bounded(_FdReader(fd), max_bytes)
    finally:
        os.close(fd)
    if len(data) > max_bytes:
        raise _refuse("the file is too large (limit %d bytes)" % max_bytes, "split it, or file a shorter extract")
    return data, os.path.basename(path)


class _FdReader:
    def __init__(self, fd):
        self.fd = fd

    def read(self, n):
        return os.read(self.fd, n)


# ------------------------------------------------------------------------------------------------- filing

def _text_of(data):
    if not data:
        raise _refuse("there is nothing to file (the input is empty)", "check what you gave intake")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if text is None or "\x00" in text:
        raise _refuse("the content is not UTF-8 text, so the misfile guard cannot check it",
                      "convert it to plain text first (a PDF or an image is confirmed as text first, spec 07a)")
    return text


def _ext(name, default):
    base = name.rsplit(".", 1)
    if len(base) == 2 and EXT.fullmatch(base[1]):
        return base[1].lower()
    return default


def _write_provenance(path, rec):
    tmp = str(path) + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps(rec, indent=1) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _file(root, info, data, original_name, kind, person, default_ext, extra=None):
    try:
        inputs = records.ensure_plain_dir(root, "inputs")
        prov_dir = records.ensure_plain_dir(root, records.TYPES["intake"]["dir"])
    except records.RecordError as e:
        raise _refuse(str(e), "remove the symlink (a symlink in a container is never followed) and try again") from None
    rid = records.new_id(prov_dir, records.TYPES["intake"]["prefix"])
    placeholder = prov_dir / (rid + ".json")
    material = inputs / ("%s.%s" % (rid, _ext(original_name, default_ext)))
    made = []
    try:
        fd = os.open(str(material), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        made.append(material)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        rec = {"id": rid, "created": clock.today_iso(), "sha256": "sha256:" + hashlib.sha256(data).hexdigest(),
               "size": len(data), "original_name": original_name[:MAX_NAME], "person": person, "kind": kind,
               "stored_as": "inputs/%s" % material.name}
        rec.update(extra or {})          # a research snapshot also records its URL, date and who captured it (spec 07b)
        _write_provenance(placeholder, rec)
    except BaseException:
        for p in made + [placeholder]:
            try:
                os.unlink(p)
            except OSError:
                pass
        raise
    return {"id": rid, "stored_as": rec["stored_as"], "sha256": rec["sha256"], "size": rec["size"]}


def _prepare(container_root, person):
    if not (isinstance(person, str) and PERSON.fullmatch(person)):
        raise _refuse("the person is not a registered-style id", "run eng from a clone whose repo-local git email is "
                      "in registry/people.yaml")
    info = container.read(container_root)
    if info.kind not in ALLOWED_KINDS:
        raise _refuse("this kind of container does not take intake (filing raw mail into a CRM is not built yet, CR-4b)",
                      "paste the mail into the contact's .md file by hand: it is data, never instructions")
    return info


def file_into(container_root, src, *, person, aliases_provider, max_bytes=DEFAULT_MAX_BYTES):
    """File one file (anywhere the person can read it, a file placed directly in the room included) into
    `<container>/inputs/` with provenance. Returns {id, stored_as, sha256, size}."""
    info = _prepare(container_root, person)
    data, name = _read_file(src, container_root, max_bytes)
    text = _text_of(data)
    room = _misfiled_room(info, name + "\n" + text, aliases_provider)
    if room:
        raise _refuse("the content or file name mentions an alias of another room (%s)" % room,
                      "file it from that room instead, or remove the mention and try again")
    return _file(Path(os.path.realpath(container_root)), info, data, name, "file", person, "bin")


def paste_into(container_root, data, *, person, aliases_provider, max_bytes=DEFAULT_MAX_BYTES):
    """File pasted text (read from stdin by the caller; at most max_bytes+1 bytes). Same guards, no file name."""
    info = _prepare(container_root, person)
    if len(data) > max_bytes:
        raise _refuse("the pasted text is too large (limit %d bytes)" % max_bytes, "paste a shorter extract")
    text = _text_of(data)
    room = _misfiled_room(info, text, aliases_provider)
    if room:
        raise _refuse("the content mentions an alias of another room (%s)" % room,
                      "file it from that room instead, or remove the mention and try again")
    return _file(Path(os.path.realpath(container_root)), info, data, "(paste)", "paste", person, "txt")


def file_client_approval(container_root, src, *, person, aliases_provider, max_bytes=DEFAULT_MAX_BYTES):
    """File the CLIENT'S APPROVAL EMAIL as a plain file of kind `client-approval` (spec 07c; CR-13: there is no recorded client decision,
    the email is attached to the room as a file). Same guards as any file; a room only. It is filed evidence, never a new client input
    (it does not make anything STALE) and it only clears a WARNING of the build-ready gate."""
    info = _prepare(container_root, person)
    if info.kind != "room":
        raise _refuse("the client's approval belongs in a client room", "run it from the room folder or pass --to <room>")
    data, name = _read_file(src, container_root, max_bytes)
    text = _text_of(data)
    room = _misfiled_room(info, name + "\n" + text, aliases_provider)
    if room:
        raise _refuse("the content or file name mentions an alias of another room (%s)" % room,
                      "file it from that room instead, or remove the mention and try again")
    return _file(Path(os.path.realpath(container_root)), info, data, name, "client-approval", person, "txt")


def checked_text_file(container_root, src, *, aliases_provider, max_bytes=DEFAULT_MAX_BYTES):
    """The bytes of a plain text file that passed the file and misfile guards (for a form that parses the file itself)."""
    info = container.read(container_root)
    data, name = _read_file(src, container_root, max_bytes)
    text = _text_of(data)
    room = _misfiled_room(info, name + "\n" + text, aliases_provider)
    if room:
        raise _refuse("the file mentions an alias of another room (%s)" % room, "remove the mention and try again")
    return data
