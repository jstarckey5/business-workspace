"""Minimal JSON-schema subset validator (vendored, standard library only).

Supported: type, required, properties, additionalProperties (true/false), items, enum, pattern.
Annotation keywords are ignored; ANY OTHER keyword raises SchemaError (fail closed: a rule that is
silently skipped is worse than a refusal). Errors name the path and the rule, never the value.
"""
import re

_KEYWORDS = {"type", "required", "properties", "additionalProperties", "items", "enum", "pattern"}
_ANNOTATIONS = {"description", "title", "$schema", "$id", "default", "examples", "$comment"}
_TYPES = {"string", "integer", "number", "boolean", "null", "array", "object"}


class SchemaError(ValueError):
    pass


def _is(value, name):
    if name == "string":
        return isinstance(value, str)
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    if name == "array":
        return isinstance(value, list)
    return isinstance(value, dict)


def _same(a, b):
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    return a == b


def check_schema(schema):
    if not isinstance(schema, dict):
        raise SchemaError("a schema must be an object")
    for key, val in schema.items():
        if key in _ANNOTATIONS:
            continue
        if key not in _KEYWORDS:
            raise SchemaError("unsupported schema keyword %r" % key)
        if key == "type":
            names = val if isinstance(val, list) else [val]
            if not names or any(n not in _TYPES for n in names):
                raise SchemaError("unknown type name in schema")
        elif key == "required":
            if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
                raise SchemaError("required must be a list of names")
        elif key == "properties":
            if not isinstance(val, dict):
                raise SchemaError("properties must be an object")
            for sub in val.values():
                check_schema(sub)
        elif key == "additionalProperties":
            if not isinstance(val, bool):
                raise SchemaError("additionalProperties must be true or false")
        elif key == "items":
            check_schema(val)
        elif key == "enum":
            if not isinstance(val, list):
                raise SchemaError("enum must be a list")
        elif key == "pattern":
            try:
                re.compile(val)
            except (re.error, TypeError):
                raise SchemaError("pattern is not a valid regular expression") from None


def _walk(value, schema, path, out):
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_is(value, n) for n in names):
            out.append("%s: expected type %s" % (path, " or ".join(names)))
            return
    if "enum" in schema and not any(_same(value, e) for e in schema["enum"]):
        out.append("%s: not one of the allowed values" % path)
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        out.append("%s: does not match the required pattern" % path)
    if isinstance(value, dict):
        for name in schema.get("required", []):
            if name not in value:
                out.append("%s: missing required property %r" % (path, name))
        props = schema.get("properties", {})
        for name, sub in props.items():
            if name in value:
                _walk(value[name], sub, "%s.%s" % (path, name), out)
        if schema.get("additionalProperties") is False:
            for name in value:
                if name not in props:
                    out.append("%s: unexpected property %r" % (path, name))
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            _walk(item, schema["items"], "%s[%d]" % (path, i), out)


def validate(instance, schema):
    """Return a list of error strings (empty means valid)."""
    check_schema(schema)
    out = []
    _walk(instance, schema, "$", out)
    return out
