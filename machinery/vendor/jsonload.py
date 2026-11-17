"""Duplicate-rejecting, non-finite-rejecting JSON loader (vendored, standard library only).

Why: a repeated key silently keeps the last value, which lets a second, later key override a
reviewed one. There is no YAML in slice 1a, so this is the only record loader (ADR 0001).
Error messages name keys and positions, never values.
"""
import json
import math


class DuplicateKeyError(ValueError):
    pass


def _pairs(pairs):
    seen = set()
    for key, _ in pairs:
        if key in seen:
            raise DuplicateKeyError("duplicate key %r" % key)
        seen.add(key)
    return dict(pairs)


def _constant(name):
    raise ValueError("non-finite number is not allowed")


def _float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite number is not allowed")
    return value


def loads(source):
    if isinstance(source, (bytes, bytearray)):
        source = bytes(source).decode("utf-8")
    elif not isinstance(source, str):
        raise TypeError("source must be str or bytes")
    if source.startswith("﻿"):
        raise ValueError("a byte order mark is not allowed")
    return json.loads(source, object_pairs_hook=_pairs, parse_constant=_constant, parse_float=_float)


def load(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        return loads(raw)
    except DuplicateKeyError as e:
        raise DuplicateKeyError("%s: %s" % (path, e)) from None
    except ValueError as e:
        raise ValueError("%s: %s" % (path, e)) from None
