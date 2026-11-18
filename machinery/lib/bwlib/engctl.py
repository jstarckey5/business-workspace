"""`engctl`: the internal verbs a room session may call (`new-id`, `validate`, `digest`, `quote-hash`). Every path argument is
realpath-confined to the container (the current directory); a literal `../b` is refused here, not by the agent.
"""
import json
import os
import re
import secrets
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
    if rest == ["gap"] and not o:
        # CR-8: a frame gap's id (`gp_<8 hex>`) is opaque like every id, but a gap lives inside the frame record, so there is
        # no file to create: the id is printed and the session writes it into the frame
        if _kind(root, None) != "room":
            raise ValueError("gaps belong to a room's frame: run it inside a client room")
        print("gp_" + secrets.token_hex(4))
        return 0
    if len(rest) != 1 or rest[0] not in records.TYPES:
        raise ValueError("usage: engctl new-id <type|gap> [--dir <path inside the container>]")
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
    """`engctl digest requirements`: the roll-up digest of the room's requirements, which the frame and its tasks are stamped
    with (read-only). `engctl digest inputs`: the manifest of filed inputs as one JSON list, which the frame records (CR-7).
    A session cannot compute a sha256, and a frame or task stamped with an old digest is STALE."""
    if argv not in (["requirements"], ["inputs"]):
        raise ValueError("usage: engctl digest <requirements|inputs>")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("requirements belong to a room: run it inside a client room")
    if argv == ["inputs"]:
        recs = records.load_all(base, "room")[0]["intake"]
        print(json.dumps(sorted(i for i, r in recs.items() if "stored_as" in r and r["kind"] != "snapshot")))
        return 0
    print(records.requirements_digest(base))
    return 0


def cmd_quote_hash(argv, root):
    """`engctl quote-hash <input id> <first line> <last line>`: the hash a personal-data requirement stores for lines of a filed
    input (read-only; a session cannot compute a sha256, and the gate recomputes the same value). Prints only the hash."""
    if len(argv) != 3 or not re.fullmatch(r"in_[0-9a-f]{8}", argv[0]) or not all(re.fullmatch(r"[0-9]{1,6}", a) for a in argv[1:]):
        raise ValueError("usage: engctl quote-hash <input id> <first line> <last line>")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("inputs belong to a room: run it inside a client room")
    from . import roomgates
    print(roomgates.personal_span_hash(base, argv[0], int(argv[1]), int(argv[2])))
    return 0


def cmd_page(argv, root):
    """`engctl page <in_xxxxxxxx>` (spec 09a): the visible text of one FILED prospect page, fenced as data. Only in an outreach
    container, only a page whose bytes still match its provenance record, never the raw file."""
    import re
    from . import outreach, outreachtext
    if len(argv) != 1 or not re.fullmatch(r"in_[0-9a-f]{8}", argv[0]):
        raise ValueError("usage: engctl page <input id like in_0123abcd>")
    if container.read(root).kind != "outreach":
        raise ValueError("pages are filed in an outreach folder; run this there")
    inp = records.load_all(root, "outreach")[0]["intake"].get(argv[0])
    if inp is None or "stored_as" not in inp:
        raise ValueError("no filed page has that id (file one with eng intake)")
    text = outreach.page_text(root, inp, {})
    if text is None:
        raise ValueError("that page cannot be read, or it no longer matches its provenance record (it changed after filing)")
    print(outreachtext.fence(text))
    return 0


VERBS = {"new-id": cmd_new_id, "validate": cmd_validate, "digest": cmd_digest, "quote-hash": cmd_quote_hash,
         "page": cmd_page}


def main(argv):
    root = os.getcwd()
    try:
        if not argv or argv[0] not in VERBS:
            raise ValueError("usage: engctl <%s> ..." % "|".join(VERBS))
        return VERBS[argv[0]](argv[1:], root)
    except (ValueError, OSError, records.RecordError, jsonio.jsonload.DuplicateKeyError) as e:
        print("engctl: %s" % e, file=sys.stderr)
        return 2
