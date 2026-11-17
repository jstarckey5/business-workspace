"""Small TOML writer (vendored, standard library only): tables, strings, ints, floats, bools, lists.

Lists of tables are written as arrays of inline tables. Output is deterministic (dict order, scalars
before sub-tables). Errors name the type, never the value or key. Verified by round trip through tomllib.
"""
import math
import re

_BARE = re.compile(r"^[A-Za-z0-9_-]+$")
_ESCAPES = {"\\": "\\\\", '"': '\\"', "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


class TomlError(ValueError):
    pass


def _string(s):
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        raise TomlError("string is not valid Unicode") from None
    out = []
    for ch in s:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append("\\u%04X" % ord(ch))
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _key(k):
    if not isinstance(k, str):
        raise TomlError("keys must be strings (got %s)" % type(k).__name__)
    return k if _BARE.match(k) else _string(k)


def _value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if not math.isfinite(v):
            raise TomlError("non-finite floats are not supported")
        return repr(v)
    if isinstance(v, str):
        return _string(v)
    if isinstance(v, list):
        return "[" + ", ".join(_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join("%s = %s" % (_key(k), _value(x)) for k, x in v.items()) + " }" if v else "{}"
    raise TomlError("unsupported value of type %s" % type(v).__name__)


def _table(d, path, out):
    for k, v in d.items():
        if not isinstance(v, dict):
            out.append("%s = %s" % (_key(k), _value(v)))
    for k, v in d.items():
        if isinstance(v, dict):
            sub = path + [_key(k)]
            out.append("")
            out.append("[" + ".".join(sub) + "]")
            _table(v, sub, out)


def dumps(data):
    if not isinstance(data, dict):
        raise TomlError("the top level must be a table")
    out = []
    _table(data, [], out)
    return "\n".join(out).strip("\n") + "\n"
