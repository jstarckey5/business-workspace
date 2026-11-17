"""brain/facts: verified facts the agents may rely on, each with its source (spec 03).

`brain/facts/ft_<8 hex>.json`, one fact per file:
  id, subject (a slug: what the fact is about), value (short text: what is true), claim (one sentence),
  source_url (https, no query string or fragment, no credentials), quote (at most 60 words, copied from the source),
  as_of (date retrieved), expires (a later date), tags (slugs).
Other files in the folder (README.md, rules.json) are not facts and are ignored here. Messages name the file and the
rule, never a value.
"""
import datetime as dt
import re
from pathlib import Path

import jsonload

from . import brainfiles
from .brainfiles import Issue

FIELDS = ("id", "subject", "value", "claim", "source_url", "quote", "as_of", "expires", "tags")
ID = re.compile(r"ft_[0-9a-f]{8}")
SLUG = re.compile(r"[a-z][a-z0-9-]{1,40}")
FILE = re.compile(r"ft_[0-9a-f]{8}\.json")
QUOTE_WORDS = 60
URL = re.compile(r"https://[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?(:[0-9]{1,5})?(/[A-Za-z0-9._~!$&'()*+,;=:@%/-]*)?")


def _date(v):
    try:
        return dt.date.fromisoformat(v) if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else None
    except ValueError:
        return None


def _text(v, cap):
    return isinstance(v, str) and bool(v.strip()) and len(v) <= cap and "\n" not in v


def validate_record(rec):
    """Problems (strings; never values) with one parsed fact."""
    if not isinstance(rec, dict):
        return ["a fact must be a JSON object"]
    out = []
    for k in FIELDS:
        if k not in rec:
            out.append("missing field %r" % k)
    for k in rec:
        if k not in FIELDS:
            out.append("unexpected field")
    if out:
        return out
    if not (isinstance(rec["id"], str) and ID.fullmatch(rec["id"])):
        out.append("id must look like ft_<8 hex>")
    if not (isinstance(rec["subject"], str) and SLUG.fullmatch(rec["subject"])):
        out.append("subject must be a lower-case slug")
    if not _text(rec["value"], 120):
        out.append("value must be one short line of text")
    if not _text(rec["claim"], 200):
        out.append("claim must be one short line of text")
    url = rec["source_url"]
    if not (isinstance(url, str) and URL.fullmatch(url)):
        out.append("source_url must be an https URL with no query string, fragment, credentials or spaces")
    q = rec["quote"]
    if not (isinstance(q, str) and q.strip()):
        out.append("quote must be present (the words copied from the source)")
    elif len(q.split()) > QUOTE_WORDS:
        out.append("quote is longer than %d words" % QUOTE_WORDS)
    a, e = _date(rec["as_of"]), _date(rec["expires"])
    if a is None:
        out.append("as_of must be a date (YYYY-MM-DD)")
    if e is None:
        out.append("expires must be a date (YYYY-MM-DD)")
    if a and e and e <= a:
        out.append("expires must be later than as_of")
    tags = rec["tags"]
    if not (isinstance(tags, list) and tags and all(isinstance(t, str) and SLUG.fullmatch(t) for t in tags)):
        out.append("tags must be a non-empty list of lower-case slugs")
    return out


def _load_file(path):
    return jsonload.loads(brainfiles.read_text(path, max_bytes=16 * 1024))


def load(root):
    """[(path, record)] for every parseable fact file (problems are reported by `check`)."""
    out = []
    for p in brainfiles.list_files(Path(root) / "brain" / "facts", ".json"):
        if not FILE.fullmatch(p.name):
            continue
        try:
            out.append((p, _load_file(p)))
        except (brainfiles.BrainFileError, ValueError):
            continue
    return out


def check(root, today=None):
    today = today or dt.date.today()
    issues = []
    for p in brainfiles.list_files(Path(root) / "brain" / "facts", ".json"):
        if not FILE.fullmatch(p.name):
            continue
        where = "brain/facts/" + p.name
        try:
            rec = _load_file(p)
        except (brainfiles.BrainFileError, ValueError):
            issues.append(Issue("fact", where, "cannot be read as a JSON fact"))
            continue
        problems = validate_record(rec)
        for pr in problems:
            issues.append(Issue("fact", where, pr))
        if problems:
            continue
        if rec["id"] + ".json" != p.name:
            issues.append(Issue("fact", where, "the id does not match the file name"))
        if _date(rec["as_of"]) > today:
            issues.append(Issue("fact", where, "as_of is in the future"))
        if _date(rec["expires"]) < today:
            issues.append(Issue("expired-fact", where, "expired on its expiry date; re-verify it against its source or "
                                                       "delete it", level="warn", next="eng audit"))
    return issues


def contradictions(records, today=None):
    """Pairs of live facts about the same subject that state different values, as (lower id, higher id)."""
    today = today or dt.date.today()
    live = sorted((r for r in records if isinstance(r, dict) and _date(r.get("expires")) and _date(r["expires"]) >= today),
                  key=lambda r: r.get("id", ""))
    out = []
    for i, a in enumerate(live):
        for b in live[i + 1:]:
            if a.get("subject") == b.get("subject") and a.get("value") != b.get("value"):
                out.append((a, b))
    return out
