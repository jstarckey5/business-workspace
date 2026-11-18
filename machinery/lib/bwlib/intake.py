"""`eng intake <file>` and `--paste` basics (spec 04a; DESIGN 2.2, 4.1; blueprint section 2).

Filing material into a container's `inputs/` with a provenance record. This module is for a human at a terminal; it
is not on any session's allowlist. It never touches the network and spawns no process.

Guards, in order, each a refusal that ends with a `Next:` line and never echoes a file name, a file's content or an
alias (those are the values a leak would be made of):
- the file must be a real path inside the configured STAGING directory (lexically and by real path): no `..`, no
  symlink at any component, a regular file, a single link (no hardlink), opened with O_NOFOLLOW and compared with the
  lstat (no swap between check and read), at most `max_bytes`, not empty;
- instruction-bearing names (CLAUDE.md, AGENTS.md, .claude, .codex, .agents and dotted variants) in any path
  component are refused (reusing the pre-commit scanner's list);
- the content must be UTF-8 text (a PDF or image cannot be checked by the misfile guard; converting to confirmed
  text is spec 07a);
- the MISFILE GUARD: content or file name that mentions another room's alias, domain or canary is refused. Aliases
  come from a provider function (the sealed registry as the human; tests pass a fake). Matching is case-,
  width- and space-insensitive and ignores invisible format characters, on word boundaries. A provider that fails
  or returns something malformed refuses everything (fail closed).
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

def _locate(src, staging):
    """(real staging dir, [path components below it]) if `src` is lexically inside the staging directory."""
    try:
        staging_real = os.path.realpath(os.fspath(staging))
        ok = os.path.isdir(staging_real)
    except (OSError, TypeError):
        ok = False
    if not ok:
        raise _refuse("the staging directory does not exist", "create it with mkdir -m 700, copy the file into it, "
                      "then run intake again")
    s = os.path.abspath(os.fspath(src))
    for base in sorted({os.path.abspath(os.fspath(staging)), staging_real}, key=len, reverse=True):
        if s.startswith(base + os.sep):
            parts = s[len(base) + 1:].split(os.sep)
            if all(parts):
                return staging_real, parts
    raise _refuse("the file is not inside the staging directory", "copy it into the staging directory first, then "
                  "run intake again (intake never reads from anywhere else)")


def _read_staged(staging_real, parts, max_bytes):
    """The bytes of one staged file. The path is walked one component at a time from the staging directory's own
    file descriptor with O_NOFOLLOW, so a component swapped for a symlink after the check cannot redirect the read.
    Returns (bytes, original name)."""
    for part in parts:
        if is_instruction_name(part):
            raise _refuse("instruction-bearing file name (CLAUDE.md, AGENTS.md, .claude, .codex, .agents)",
                          "rename or remove it; material that tells an agent what to do is never filed as input")
    dirfd = os.open(staging_real, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            try:
                nxt = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=dirfd)
            except OSError:
                try:
                    lst = os.lstat(part, dir_fd=dirfd)
                except OSError:
                    raise _refuse("the file does not exist in the staging directory",
                                  "check the path and try again") from None
                if stat.S_ISLNK(lst.st_mode):
                    raise _refuse("a symlink is in the path", "copy the real file into the staging directory") from None
                raise _refuse("the path goes through something that is not a directory", "check the path") from None
            os.close(dirfd)
            dirfd = nxt
        name = parts[-1]
        try:
            lst = os.lstat(name, dir_fd=dirfd)
        except OSError:
            raise _refuse("the file does not exist in the staging directory", "check the path and try again") from None
        if stat.S_ISLNK(lst.st_mode):
            raise _refuse("a symlink is in the path", "copy the real file into the staging directory")
        if not stat.S_ISREG(lst.st_mode):
            raise _refuse("not a regular file", "give the path of one plain file in the staging directory")
        if lst.st_nlink > 1:
            raise _refuse("the file has more than one hardlink", "copy it to a new file in the staging directory")
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dirfd)
        except OSError:
            raise _refuse("the file cannot be opened", "check its permissions and try again") from None
    finally:
        os.close(dirfd)
    try:
        fst = os.fstat(fd)
        if (not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino)
                or fst.st_nlink > 1):
            raise _refuse("the file changed while it was being read", "try again")
        if fst.st_size > max_bytes:
            raise _refuse("the file is too large (limit %d bytes)" % max_bytes,
                          "split it, or file a shorter extract")
        data = read_bounded(_FdReader(fd), max_bytes)
    finally:
        os.close(fd)
    if len(data) > max_bytes:
        raise _refuse("the file is too large (limit %d bytes)" % max_bytes, "split it, or file a shorter extract")
    return data, name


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
                      "convert it to plain text first (PDFs and images arrive with the clients intake, spec 07a)")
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


def _file(root, info, data, original_name, kind, person, default_ext):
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


def file_into(container_root, src, staging, *, person, aliases_provider, max_bytes=DEFAULT_MAX_BYTES):
    """File one staged file into `<container>/inputs/` with provenance. Returns {id, stored_as, sha256, size}."""
    info = _prepare(container_root, person)
    staging_real, parts = _locate(src, staging)
    data, name = _read_staged(staging_real, parts, max_bytes)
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
