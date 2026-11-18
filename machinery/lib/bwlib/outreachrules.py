"""The outreach rules file (spec 09a; ADR 0009): the numbers and lists the draft gates read, in ONE reviewed file.

`machinery/outreach/rules.json` is part of the control plane (pinned, write-denied to every model session), so a session
cannot raise the volume guard, add a host to the allowlist or reword the unsubscribe line. The loader refuses anything it does
not understand (a duplicate key, an unknown key, a wrong type, a symlink); there is no default that replaces a bad file, because
a gate that quietly falls back to "no limit" is no gate. Messages name the key, never a value.
"""
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

import jsonload

RULES_PATH = Path(__file__).resolve().parents[2] / "outreach" / "rules.json"
KEYS = {"version", "volume_per_day", "max_body_bytes", "max_path_chars", "unsubscribe_lines", "own_domains", "own_terms"}
DOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
TERM = re.compile(r"[^\W\d_][\w'’-]*")
MAX_BYTES = 64 * 1024


class RulesError(ValueError):
    pass


@dataclass(frozen=True)
class Rules:
    volume_per_day: int
    max_body_bytes: int
    max_path_chars: int
    unsubscribe_lines: tuple
    own_domains: tuple
    own_terms: tuple


def _int(data, key, lo, hi):
    v = data[key]
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise RulesError("the outreach rules file: %s must be a whole number from %d to %d" % (key, lo, hi))
    return v


def _strings(data, key):
    v = data[key]
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise RulesError("the outreach rules file: %s must be a list of strings" % key)
    return v


def load(path=None):
    path = Path(path) if path is not None else RULES_PATH
    try:
        lst = os.lstat(path)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > MAX_BYTES:
            raise RulesError("the outreach rules file must be a plain file of reasonable size")
        data = jsonload.load(path)
    except RulesError:
        raise
    except (OSError, ValueError):
        raise RulesError("the outreach rules file cannot be read as JSON (missing, or a duplicate key). "
                         "Next: restore machinery/outreach/rules.json from version control") from None
    if not isinstance(data, dict):
        raise RulesError("the outreach rules file must be a JSON object")
    missing, extra = KEYS - set(data), set(data) - KEYS
    if missing:
        raise RulesError("the outreach rules file lacks a key: %s" % ", ".join(sorted(missing)))
    if extra:
        raise RulesError("the outreach rules file has a key it does not know (%d)" % len(extra))
    if data["version"] != 1 or isinstance(data["version"], bool):
        raise RulesError("the outreach rules file has an unsupported version")
    unsub = _strings(data, "unsubscribe_lines")
    if not unsub or any(not l.strip() or "\n" in l or "unsubscribe" not in l.casefold() for l in unsub):
        raise RulesError("the outreach rules file: unsubscribe_lines needs at least one single line that says unsubscribe")
    domains = _strings(data, "own_domains")
    if any(not DOMAIN.fullmatch(d) or "xn--" in d for d in domains):
        raise RulesError("the outreach rules file: own_domains holds plain lower-case ASCII domains (no scheme, no path)")
    terms = _strings(data, "own_terms")
    if any(not TERM.fullmatch(t) for t in terms):
        raise RulesError("the outreach rules file: own_terms holds single words")
    return Rules(volume_per_day=_int(data, "volume_per_day", 1, 10000), max_body_bytes=_int(data, "max_body_bytes", 1000, 1000000),
                 max_path_chars=_int(data, "max_path_chars", 1, 500), unsubscribe_lines=tuple(unsub),
                 own_domains=tuple(domains), own_terms=tuple(terms))
