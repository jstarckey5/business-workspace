"""The clock seam (spec 04a): every overdue computation asks this module for the time.

Tests override it with `set_clock` or `frozen`; it is deliberately not driven by any process-level flag (PLAN
rule 3.3: never a switch outside the code for behaviour). A source is a `datetime`, a `date`, or a zero-argument callable
returning one of those. `today()` is the date of `now()` in its own time zone (local time in production).
"""
import contextlib
import datetime as _dt

_UTC = _dt.timezone.utc
_source = None


def _coerce(value):
    if isinstance(value, _dt.datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=_UTC)
    if isinstance(value, _dt.date):
        return _dt.datetime(value.year, value.month, value.day, tzinfo=_UTC)
    raise TypeError("a clock source must give a datetime or a date")


def set_clock(source):
    """Install a source (or None for the real clock). Returns the previous source."""
    global _source
    if source is not None and not callable(source):
        _coerce(source)  # raises TypeError for anything that is not a datetime or a date
    previous, _source = _source, source
    return previous


@contextlib.contextmanager
def frozen(value):
    previous = set_clock(value)
    try:
        yield
    finally:
        set_clock(previous)


def now():
    if _source is None:
        return _dt.datetime.now().astimezone()
    return _coerce(_source() if callable(_source) else _source)


def today():
    return now().date()


def today_iso():
    return today().isoformat()


def now_iso():
    """UTC, second precision, `Z` suffix (the provenance stamp format)."""
    return now().astimezone(_UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
