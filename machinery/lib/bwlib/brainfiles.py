"""Small parsers shared by the brain checks (spec 03): the Issue type, a labelled-lines format (lenses, memory notes)
and a flat front matter (skills). Strict on purpose: a line that is not a field is an error, and an error message names
the file and the rule, never the line (a note may one day hold text nobody should echo).
"""
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 64 * 1024
FIELD = re.compile(r"([A-Za-z][A-Za-z _-]{0,30}):(?: (.*))?")
KEY = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,30}")


class BrainFileError(ValueError):
    pass


def _clean(text):
    return "".join("?" if (ord(c) < 32 or ord(c) == 127) else c for c in str(text))


@dataclass(frozen=True)
class Issue:
    """One audit finding. level: fail | warn | info. `next` is the command that fixes it (DESIGN: every block ends
    with the next command)."""
    code: str
    where: str
    message: str
    level: str = "fail"
    next: str = ""

    def line(self):
        out = "%s %s %s: %s" % (self.level.upper(), self.code, _clean(self.where), _clean(self.message))
        if self.next:
            out += "\nNext: " + _clean(self.next)
        return out


def read_text(path, max_bytes=MAX_BYTES):
    """Read a small UTF-8 text file: a plain file only (no symlink), size-capped."""
    p = Path(path)
    try:
        lst = os.lstat(p)
    except OSError:
        raise BrainFileError("%s: cannot be read" % p.name) from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
        raise BrainFileError("%s: must be a plain file (not a symlink)" % p.name)
    if lst.st_size > max_bytes:
        raise BrainFileError("%s: larger than %d bytes" % (p.name, max_bytes))
    try:
        return p.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise BrainFileError("%s: cannot be read as UTF-8 text" % p.name) from None


def list_files(directory, suffix, skip=("README.md",)):
    """Plain files in `directory` ending in `suffix`, sorted by name; symlinks, dot files, README.md and other types
    are skipped."""
    d = Path(directory)
    try:
        names = sorted(os.listdir(d))
    except OSError:
        return []
    out = []
    for n in names:
        if not n.endswith(suffix) or n.startswith(".") or n in skip:
            continue
        try:
            lst = os.lstat(d / n)
        except OSError:
            continue
        if stat.S_ISREG(lst.st_mode):
            out.append(d / n)
    return out


def parse_labelled(text):
    """`# Title` then `Key: value` lines. Returns (title, {key: value}). Blank lines are ignored."""
    title, fields = None, {}
    for raw in text.split("\n"):
        line = raw.rstrip()
        if not line.strip():
            continue
        if title is None:
            if not line.startswith("# ") or not line[2:].strip():
                raise BrainFileError("the first line must be '# <title>'")
            title = line[2:].strip()
            continue
        m = FIELD.fullmatch(line)
        if not m:
            raise BrainFileError("a line is not a 'Key: value' field")
        key, value = m.group(1), (m.group(2) or "").strip()
        if key in fields:
            raise BrainFileError("duplicate field %r" % key)
        fields[key] = value
    if title is None:
        raise BrainFileError("the first line must be '# <title>'")
    return title, fields


def _scalar(value):
    v = value.strip()
    if v == "true":
        return True
    if v == "false":
        return False
    if v.startswith("[") and v.endswith("]"):
        inner = v[1:-1].strip()
        return [x.strip() for x in inner.split(",") if x.strip()] if inner else []
    return v


def parse_frontmatter(text):
    """`---` / `key: value` lines / `---` then a body. Values: text, true, false or `[a, b]`. Returns (fields, body)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        raise BrainFileError("the file must start with a '---' front matter block")
    fields, end = {}, None
    for n in range(1, len(lines)):
        line = lines[n].rstrip()
        if line == "---":
            end = n
            break
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        if not sep or not KEY.fullmatch(key.strip()):
            raise BrainFileError("a front matter line is not 'key: value'")
        k = key.strip()
        if k in fields:
            raise BrainFileError("duplicate front matter key %r" % k)
        fields[k] = _scalar(value)
    if end is None:
        raise BrainFileError("the front matter block is not closed with '---'")
    return fields, "\n".join(lines[end + 1:])
