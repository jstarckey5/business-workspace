"""`rates.yaml` in the sealed repo (spec 07b; CR-11; formats.md): the rate band every build-hours line is held to.

    {"rate_band": {"low": 40, "high": 60, "unit": "per-hour"}, "currency": "USD"}      (JSON; the `.yaml` name is the repo's)

The file is the owner's configuration: a room session may not read it (the room profile denies the rates file by rule, CR-2), so
the band reaches a session only through `engctl rates` and a cost line's `rate`; the gate reads it as the PERSON (unsandboxed
`eng status`). It is looked up beside the room (`<sealed>/rates.yaml`, a room folder's parent is the sealed repo). A missing or
unreadable file is a named problem for the price gate, never a silent default: a band nobody wrote down is not a band.
"""
import os
import re
import stat
from pathlib import Path

import jsonload

FILE = "rates.yaml"
MAX_BYTES = 8 * 1024
CURRENCY = re.compile(r"[A-Z]{3}\Z")


class RatesError(ValueError):
    pass


def _plain_text(path):
    try:
        lst = os.lstat(path)
    except OSError:
        raise RatesError("there is no rates file (rates.yaml) in the sealed repo") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_BYTES:
        raise RatesError("rates.yaml must be a small plain file (no symlink, no hardlink)")
    try:
        return Path(path).read_bytes()
    except OSError:
        raise RatesError("rates.yaml cannot be read") from None


def parse(data):
    """The validated band `{low, high, unit, currency}` from the bytes of a rates file. Raises RatesError naming the rule."""
    try:
        doc = jsonload.loads(data)
    except (ValueError, RecursionError):
        raise RatesError("rates.yaml is not valid JSON (or has a duplicate key)") from None
    if not isinstance(doc, dict) or not isinstance(doc.get("rate_band"), dict):
        raise RatesError("rates.yaml needs a rate_band")
    band = doc["rate_band"]
    if set(band) != {"low", "high", "unit"} or band["unit"] != "per-hour":
        raise RatesError("rate_band holds low, high and unit (per-hour) and nothing else")
    for k in ("low", "high"):
        v = band[k]
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not v == v or v <= 0:
            raise RatesError("rate_band %s must be a number above zero" % k)
    if band["low"] > band["high"]:
        raise RatesError("rate_band low must not be above high")
    cur = doc.get("currency")
    if cur is not None and not (isinstance(cur, str) and CURRENCY.match(cur)):
        raise RatesError("currency is a three-letter code")
    if set(doc) - {"rate_band", "currency"}:
        raise RatesError("rates.yaml holds a rate_band and an optional currency and nothing else")
    return {"low": band["low"], "high": band["high"], "unit": band["unit"], "currency": cur or ""}


def load(sealed):
    return parse(_plain_text(Path(sealed) / FILE))


def for_room(room_dir):
    """The band of the sealed repo beside a room folder. Raises RatesError when there is none or it is not valid."""
    return load(Path(room_dir).parent)


def within(band, rate):
    return isinstance(rate, (int, float)) and not isinstance(rate, bool) and band["low"] <= rate <= band["high"]
