"""`engctl`: the internal verbs a room session may call (`new-id`, `validate`, `digest`, `quote-hash`, and for the options and
price step `snapshot`, `rates` and `reference`, spec 07b). Every path argument is realpath-confined to the container (the current
directory); a literal `../b` is refused here, not by the agent.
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
    if len(argv) == 2 and argv[0] == "option" and re.fullmatch(r"op_[0-9a-f]{8}", argv[1]):
        return _digest_option(argv[1], root)
    if argv not in (["requirements"], ["inputs"], ["options"], ["costs"]):
        raise ValueError("usage: engctl digest <requirements|inputs|options|costs|option <op id>>")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("requirements belong to a room: run it inside a client room")
    if argv in (["options"], ["costs"]):
        from . import optionsmodel
        recs = records.load_all(base, "room")[0]
        print(optionsmodel.options_digest(recs["option"]) if argv == ["options"] else optionsmodel.cost_digest(recs["cost-line"]))
        return 0
    if argv == ["inputs"]:
        from . import roomgates
        recs = records.load_all(base, "room")[0]["intake"]
        print(json.dumps(sorted(i for i, r in recs.items() if "stored_as" in r and r["kind"] not in roomgates.NOT_CLIENT_INPUT)))
        return 0
    print(records.requirements_digest(base))
    return 0


def _digest_option(op_id, root):
    """`engctl digest option <op id>`: the digest a cost line stamps as `priced_against.option_digest` (read-only; a session cannot
    compute a sha256, and a cost line stamped with an old digest is STALE: a changed option makes its prices stale, CR-7)."""
    from . import optionsmodel
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("options belong to a room: run it inside a client room")
    opt = records.load_all(base, "room")[0]["option"].get(op_id)
    if opt is None:
        raise ValueError("no valid option has that id")
    print(optionsmodel.option_digest(opt))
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


def _snapshot_deps():
    """The real person, registry names, resolver and curl runner. Tests replace this function."""
    from . import intake, paths, people, pieces
    root = paths.tool_root()
    return {"person": lambda room: people.identify(root, room), "resolver": None, "run": None,
            "names": lambda room: [n for names in intake.registry_aliases(os.path.dirname(os.path.realpath(room))).values()
                                   for n in names]}


def cmd_snapshot(argv, root):
    """`engctl snapshot <url>` (spec 07b): fetch ONE page on a domain a person confirmed (`eng approve --domains`), under the URL
    rules of `snapurl`, and file the raw page as a snapshot input. Prints the new input id, which a claim names as its `snapshot`."""
    from . import intake, people, snapshot
    if len(argv) != 1:
        raise ValueError("usage: engctl snapshot <https URL>")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("snapshots belong to a room: run it inside a client room")
    deps = _snapshot_deps()
    try:
        names = deps["names"](base)
        person = deps["person"](base)
        res = snapshot.fetch(base, argv[0], person=person, names=names, resolver=deps.get("resolver"), run=deps.get("run"))
    except (snapshot.SnapshotError, intake.IntakeError, people.PeopleError) as e:
        raise ValueError(str(e)) from None
    print("%s filed (%d bytes, %d characters of visible text)%s" % (
        res["id"], res["size"], res["visible"],
        ". Next: this page shows little text, so it may be built by JavaScript: save it from a browser and run "
        "eng intake --snapshot <URL> <file>" if res["visible"] < snapshot.THIN_PAGE else ""))
    return 0


def cmd_rates(argv, root):
    """`engctl rates` (spec 07b): the rate band every build-hours line is held to (the rates file itself is denied to a room by
    rule, so this is how a session learns it). Read-only."""
    from . import rates
    if argv:
        raise ValueError("usage: engctl rates")
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("rates belong to a room: run it inside a client room")
    try:
        band = rates.for_room(base)
    except rates.RatesError as e:
        raise ValueError("%s. Next: a person writes rates.yaml in the sealed repo (docs/checklists/07b.md)" % e) from None
    print("rate band: %s to %s %s%s (cite it as rate_source rates:rate_band)" % (
        band["low"], band["high"], band["unit"], " in %s" % band["currency"] if band["currency"] else ""))
    return 0


def cmd_reference(argv, root):
    """`engctl reference <task class>` (spec 07b, CR-11): the anonymous pricing history for one task class, as a reference class for
    an estimate. Read-only; the entries are filled by hand until the relay verb is built."""
    from . import optionsmodel, pricing
    if len(argv) != 1 or argv[0] not in optionsmodel.TASK_CLASSES:
        raise ValueError("usage: engctl reference <%s>" % "|".join(optionsmodel.TASK_CLASSES))
    base = os.path.realpath(root)
    if _kind(base, None) != "room":
        raise ValueError("estimates belong to a room: run it inside a client room")
    try:
        ref = pricing.reference(pricing.load(pricing.business_dir()), argv[0])
    except pricing.PricingError as e:
        raise ValueError("%s. Say reference_class none on the estimate and note that there is no history" % e) from None
    if ref is None:
        print("no pricing history for %s yet: say reference_class none on the estimate" % argv[0])
        return 0
    word = "y" if ref["n"] == 1 else "ies"
    if ref["thin"]:
        print("reference class %s: %d entr%s (thin: fewer than %d, so no figure of any engagement is quoted); the likely effort sits "
              "in the range of %s. Name the class on the estimate and note that the history is thin"
              % (argv[0], ref["n"], word, pricing.THIN, ref["bucket"]))
        return 0
    print("reference class %s: %d entr%s; hours low %s, likely %s, bad-day %s%s" % (
        argv[0], ref["n"], word, ref["low"], ref["likely"], ref["bad_day"],
        "; actual median %s over %d" % (ref["actual"], ref["actuals_n"]) if ref["actual"] is not None else ""))
    return 0


VERBS = {"new-id": cmd_new_id, "validate": cmd_validate, "digest": cmd_digest, "quote-hash": cmd_quote_hash,
         "page": cmd_page, "snapshot": cmd_snapshot, "rates": cmd_rates, "reference": cmd_reference}


def main(argv):
    root = os.getcwd()
    try:
        if not argv or argv[0] not in VERBS:
            raise ValueError("usage: engctl <%s> ..." % "|".join(VERBS))
        return VERBS[argv[0]](argv[1:], root)
    except (ValueError, OSError, records.RecordError, jsonio.jsonload.DuplicateKeyError) as e:
        print("engctl: %s" % e, file=sys.stderr)
        return 2
