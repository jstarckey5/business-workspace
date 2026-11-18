"""`engctl`: the internal verbs a room session may call (`new-id`, `validate`, `digest`). Every path argument is
realpath-confined to the container (the current directory); a literal `../b` is refused here, not by the agent.
"""
import os
import sys

from . import container, jsonio, records

MARKER = container.MARKER


class ConfineError(ValueError):
    pass


def confine(root, path):
    """Return the real path of `path` (relative to root unless absolute) if it stays inside root's real path."""
    real_root = os.path.realpath(root)
    cand = os.path.realpath(path if os.path.isabs(path) else os.path.join(real_root, path))
    if cand != real_root and not cand.startswith(real_root + os.sep):
        raise ConfineError("path escapes the container")
    return cand


def _kind(root, given):
    if given:
        if given not in ("room", "crm", "outreach"):
            raise ValueError("unknown container kind")
        return given
    return container.marker_kind(root)  # refuses a symlinked or hardlinked marker; raises a ValueError subclass


def _opts(argv, allowed):
    out, rest, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a in allowed and i + 1 < len(argv):
            out[a[2:]] = argv[i + 1]
            i += 2
        elif a.startswith("-"):
            raise ValueError("unknown option %s" % a)
        else:
            rest.append(a)
            i += 1
    return out, rest


def cmd_new_id(argv, root):
    o, rest = _opts(argv, {"--dir", "--kind"})
    if len(rest) != 1 or rest[0] not in records.TYPES:
        raise ValueError("usage: engctl new-id <type> [--dir <path inside the container>]")
    spec = records.TYPES[rest[0]]
    kind = _kind(root, o.get("kind"))
    if kind not in spec["kinds"]:
        raise ValueError("%s records do not belong in a %s container" % (rest[0], kind))
    if spec["human_act"] or spec.get("internal"):
        raise ValueError("%s records are created only by terminal verbs (eng approve, eng intake), never by engctl"
                         % rest[0])
    d = confine(root, o["dir"]) if "dir" in o else confine(root, spec["dir"])
    print(records.new_id(d, spec["prefix"]))
    return 0


def cmd_validate(argv, root):
    o, rest = _opts(argv, {"--root", "--kind"})
    if rest:
        raise ValueError("usage: engctl validate [--root <path inside the container>] [--kind K]")
    base = confine(root, o["root"]) if "root" in o else os.path.realpath(root)
    probs = records.validate(base, _kind(base if "root" in o else root, o.get("kind")))
    for p in probs:
        print("%s %s: %s" % (p.level, p.path, p.message))
    return 1 if any(p.level == "error" for p in probs) else 0


def cmd_digest(argv, root):
    """`engctl digest requirements`: the roll-up digest of the room's requirements, which tasks are stamped with (read-only).
    A session cannot compute a sha256 itself, and a task stamped with an old digest makes the plan stale."""
    if argv != ["requirements"]:
        raise ValueError("usage: engctl digest requirements")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("requirements belong to a room: run it inside a client room")
    print(records.requirements_digest(base))
    return 0


def main(argv):
    root = os.getcwd()
    try:
        if not argv or argv[0] not in ("new-id", "validate", "digest"):
            raise ValueError("usage: engctl <new-id|validate|digest> ...")
        return {"new-id": cmd_new_id, "validate": cmd_validate, "digest": cmd_digest}[argv[0]](argv[1:], root)
    except (ValueError, OSError, records.RecordError, jsonio.jsonload.DuplicateKeyError) as e:
        print("engctl: %s" % e, file=sys.stderr)
        return 2
