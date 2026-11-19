"""The checks behind `eng approve --sent <message id>` for a CLIENT MESSAGE (spec 07c; CR-17, IV-A6, IV-A4; T31b).

A client message is drafted at any step (`message` record, body in `messages/<id>.md`) and a PERSON sends it from their own mailbox;
`eng approve --sent` only RECORDS that they did, bound to the digest of the body, with no second-person approval (IV-N10). Before it
asks the person anything it checks the draft, at the moment of recording (a send-time re-check, never a stored result):

- the body is one plain, readable, non-empty UTF-8 file of reasonable size (no link, no hardlink);
- no internal record id, hash or gate name is in the text;
- EVERY figure in it comes from the cost lines (IV-A4): a money amount, an amount of time, a bare number of three digits or more or a
  spelled-out figure next to a money or time word. A figure must equal a number the cost lines hold (a line's low, likely or bad-day
  value or rate, an option's totals, a first-year total); a percentage or a spelled-out figure can never be checked, so it is refused.
  Dates, clock times and years are not figures. A message with a figure is also refused while the options or cost lines are STALE or
  incomplete (a late input or a changed option): the figure would come from a line that is no longer true;
- the same body was not recorded before.

Messages name the rule and end with `Next:`; they never print the draft.
"""
import hashlib
import os
import re
import stat

from . import optionsgates, optionsmodel as M, packagedoc, render, roomgates

MAX_BODY = 20_000
ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
CLOCK = re.compile(r"\b\d{1,2}:\d{2}(?::\d{2})?\b")
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
UNIT = (r"k\b|m\b|usd|eur|gbp|dollars?|euros?|pounds?|%|hours?|hrs?|days?|weeks?|months?|years?")
FIGURE = re.compile(r"(?P<money>[$€£¥]\s*(?P<mv>\d[\d,]*(?:\.\d+)?)(?P<ms>\s*[km]\b)?)"
                    r"|(?P<un>(?P<uv>\d[\d,]*(?:\.\d+)?)\s*(?P<unit>%s))"
                    r"|(?P<bare>(?<![\w.,])(?P<bv>\d{3,}(?:,\d{3})*(?:\.\d+)?)(?![\w]))" % UNIT, re.I)


class MessageError(ValueError):
    pass


def _num(s):
    return float(s.replace(",", ""))


def figure_values(text):
    """The figures in a text, in order, as floats (percent figures are returned as None: they can never be checked)."""
    t = ISO.sub(" ", text)
    t = CLOCK.sub(" ", t)
    t = YEAR.sub(" ", t)
    out = []
    for m in FIGURE.finditer(t):
        if m.group("money"):
            v = _num(m.group("mv"))
            suf = (m.group("ms") or "").strip().lower()
            out.append(v * 1000 if suf == "k" else v * 1_000_000 if suf == "m" else v)
        elif m.group("un"):
            unit = m.group("unit").lower()
            v = _num(m.group("uv"))
            out.append(None if unit == "%" else v * 1000 if unit == "k" else v * 1_000_000 if unit == "m" else v)
        else:
            out.append(_num(m.group("bv")))
    return out


def spelled(text):
    return bool(packagedoc.SPELLED.search(roomgates.fold(text)))


def allowed_values(costs, options):
    """Every number the cost lines hold or derive: a line's low, likely, bad-day and rate; an option's one-off, monthly and hour totals;
    its first-year totals; the build-hours money. Rounded to two places."""
    vals = set()

    def add(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            vals.add(round(float(v), 2))
    for x in costs.values():
        for k in ("low", "likely", "bad_day", "rate"):
            add(x.get(k))
        m = M.money(x)
        if m:
            for v in m[1]:
                add(v)
    for oid in options:
        t = M.option_totals(costs, oid)
        for key in ("once", "month", "hours"):
            for v in t[key]:
                add(v)
        for v in packagedoc._first_year(t):
            add(v)
        for payee, row in M.totals(costs, oid).items():
            for key in ("once", "month", "hours"):
                for v in row[key]:
                    add(v)
    return vals


def read_body(root, rel):
    """The bytes of a message body, read safely, or MessageError naming the rule."""
    if not isinstance(rel, str) or not re.fullmatch(r"messages/ms_[0-9a-f]{8}\.md", rel):
        raise MessageError("the message has no body file of the right name")
    cur = str(root)
    try:
        d = os.path.join(cur, "messages")
        if stat.S_ISLNK(os.lstat(d).st_mode):
            raise MessageError("the messages folder must be a real folder (no symlink)")
        path = os.path.join(cur, rel)
        lst = os.lstat(path)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
            raise MessageError("the body must be one plain file (no link)")
        if lst.st_size > MAX_BODY:
            raise MessageError("the body is longer than %d characters" % MAX_BODY)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            data = os.read(fd, MAX_BODY + 1)
        finally:
            os.close(fd)
    except OSError:
        raise MessageError("the body file cannot be read (write it under messages/ first)") from None
    if len(data) > MAX_BODY:
        raise MessageError("the body is longer than %d characters" % MAX_BODY)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise MessageError("the body is not UTF-8 text") from None
    if not text.strip():
        raise MessageError("the body is empty")
    return data


def body_digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def check(root, mid, valid, requirements_digest, registry=None, approvals_list=None):
    """([problems], body digest or None) for recording `mid` as sent NOW. Problems are rule names, never the draft's words."""
    m = valid["message"].get(mid)
    if m is None:
        return ["no such message in this room"], None
    try:
        data = read_body(root, m["body_file"])
    except MessageError as e:
        return [str(e)], None
    digest = body_digest(data)
    text = data.decode("utf-8")
    out = []
    if any(s.search(roomgates.fold(text)) for s in render.SHAPES):
        out.append("an internal record id, hash or gate name is in the text (the client never sees those)")
    if any(r["message"] == mid and r["inputs_digest"] == digest for r in valid["sent"].values()):
        out.append("this exact text was already recorded as sent")
    vals = figure_values(text)
    if spelled(text):
        out.append("a figure is spelled out in words, and a spelled figure cannot be checked against the cost lines (every figure comes "
                   "from a cost line, IV-A4: write it as a number a cost line holds, or leave it out)")
    if vals:
        ctx = {"root": root, "records": valid, "requirements_digest": requirements_digest, "registry": registry,
               "approvals": approvals_list or []}
        stale = optionsgates.pack_problems(ctx)
        if stale:
            out.append("the message has a figure, and the options or cost lines it would come from are STALE or incomplete (%d "
                       "problem(s): run eng status, fix them, then record it)" % len(stale))
        else:
            allowed = allowed_values(valid["cost-line"], valid["option"])
            bad = sum(1 for v in vals if v is None or round(v, 2) not in allowed)
            if bad:
                out.append("%d figure(s) in the message are not in the cost lines (every figure a client sees comes from a cost line, "
                           "IV-A4)" % bad)
    return out, digest
