"""`options/dialbox.yaml` (spec 07b; DESIGN 3.5 morphological decomposition; T26): the dial box of one room.

JSON in a `.yaml` file (day-one decision D7), loaded through the duplicate-rejecting loader, so a YAML object tag, a duplicate key
or anything that is not plain JSON is refused. Shape:

    {"dimensions": [{"name": "who runs it", "settings": ["us", "the client"], "brand": false}, ...],
     "inconsistent": [[{"dimension": "a", "setting": "x"}, {"dimension": "b", "setting": "y"}]],     (pairwise consistency)
     "kept": [{"who runs it": "us", ...}, ...],                                                       (the kept combinations)
     "context_needs": [{"dimension": "a", "setting": "x", "need": "...", "type": "<record type>", "tags": ["..."]}],
     "declared_lenses": [...], "lens_answers": [{"lens": ..., "answer": ...}],
     "falsification": [{"claim_id": ..., "attempt": ..., "result": ...}]}

`brand: true` marks a dimension that only names a vendor or brand: it never counts toward the distance between two options
(two options that differ only in brand are not different options). `context_needs` is DATA ONLY (what the context shop should
fetch for a setting, as `type=` or `tags=` needs): nothing here shops. The lens answers and the falsification list are the
playbook's reasoning output (an obligation a person samples, never a protection); their absence is a WARNING.

Every message names the rule, never a value (a setting may be client text).
"""
import os
import re
import stat
from pathlib import Path

import jsonload

REL = Path("options") / "dialbox.yaml"
MAX_BYTES = 256 * 1024
MIN_SETTINGS = 2
MAX_DIMENSIONS = 30
MAX_SETTINGS = 30
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/+-]{0,39}\Z")      # a record type or a tag
MIN_DISTANCE = 3


class DialboxError(ValueError):
    pass


def _read(room):
    cur = Path(os.path.realpath(room))
    for part in REL.parts[:-1]:
        cur = cur / part
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            return None
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise DialboxError("options must be a real folder (no symlink)")
    path = cur / REL.name
    try:
        lst = os.lstat(path)
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > MAX_BYTES:
        raise DialboxError("the dial box must be a plain file of reasonable size (no symlink, no hardlink)")
    fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fst = os.fstat(fd)
        if (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino):
            raise DialboxError("the dial box changed while it was being read")
        data = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_BYTES:
        raise DialboxError("the dial box is too large")
    return data


def _plain(x):
    """A dimension name or a setting: one printable line of 1 to 80 characters with no edge space (client words are allowed)."""
    return isinstance(x, str) and 1 <= len(x) <= 80 and x == x.strip() and x.isprintable()


def _strs(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def validate(box):
    """(problems, warnings): lists of rule names for one parsed dial box. Problems make the box unusable for the gate's
    distance and consistency checks; warnings are obligations the playbook owes (lens answers, falsification)."""
    bad, warn = [], []
    if not isinstance(box, dict):
        return ["the dial box is not an object"], warn
    allowed = {"dimensions", "inconsistent", "kept", "context_needs", "declared_lenses", "lens_answers", "falsification"}
    if set(box) - allowed:
        bad.append("the dial box has a field that is not part of its format")
    dims = box.get("dimensions")
    if not isinstance(dims, list) or not dims or len(dims) > MAX_DIMENSIONS:
        return bad + ["the dial box needs a list of dimensions (1 to %d)" % MAX_DIMENSIONS], warn
    names, settings = [], {}
    for d in dims:
        if (not isinstance(d, dict) or set(d) - {"name", "settings", "brand"} or "name" not in d or "settings" not in d
                or not _plain(d["name"])
                or "brand" in d and not isinstance(d["brand"], bool)):
            bad.append("a dimension needs a plain name, its settings and optionally brand (true or false)")
            continue
        s = d["settings"]
        if not _strs(s) or not (MIN_SETTINGS <= len(s) <= MAX_SETTINGS) or len(set(s)) != len(s) \
                or not all(_plain(x) for x in s):
            bad.append("a dimension needs %d to %d distinct plain settings" % (MIN_SETTINGS, MAX_SETTINGS))
            continue
        if d["name"] in settings:
            bad.append("two dimensions share a name")
            continue
        names.append(d["name"])
        settings[d["name"]] = set(s)
    if bad:
        return bad, warn
    for name in ("inconsistent", "context_needs", "declared_lenses", "lens_answers", "falsification"):
        if name in box and not isinstance(box[name], list):
            return bad + ["%s must be a list" % name], warn
    if "kept" in box and not isinstance(box["kept"], list):
        return bad + ["kept must be a list"], warn
    pairs = []
    for pr in box.get("inconsistent", []):
        ok = (isinstance(pr, list) and len(pr) == 2 and all(
            isinstance(e, dict) and set(e) == {"dimension", "setting"} and e["dimension"] in settings
            and e["setting"] in settings[e["dimension"]] for e in pr) and pr[0]["dimension"] != pr[1]["dimension"])
        if not ok:
            bad.append("an inconsistent pair must name a setting of two different dimensions")
        else:
            pairs.append(((pr[0]["dimension"], pr[0]["setting"]), (pr[1]["dimension"], pr[1]["setting"])))
    kept = box.get("kept")
    if not isinstance(kept, list) or not kept:
        bad.append("the dial box needs its kept combinations")
        kept = []
    seen = []
    for combo in kept:
        if not (isinstance(combo, dict) and set(combo) == set(names)
                and all(isinstance(v, str) and v in settings[k] for k, v in combo.items())):
            bad.append("a kept combination must give every dimension one of its settings")
            continue
        if combo in seen:
            bad.append("a combination is kept twice")
        seen.append(combo)
        for a, b in pairs:
            if combo[a[0]] == a[1] and combo[b[0]] == b[1]:
                bad.append("a kept combination contains a pair marked inconsistent")
                break
    for need in box.get("context_needs", []):
        ok = (isinstance(need, dict) and set(need) <= {"dimension", "setting", "need", "type", "tags"}
              and {"dimension", "setting", "need"} <= set(need) and need["dimension"] in settings
              and need["setting"] in settings[need["dimension"]] and isinstance(need["need"], str) and need["need"].strip()
              and ("type" in need or "tags" in need)
              and ("type" not in need or isinstance(need["type"], str) and TOKEN.match(need["type"]))
              and ("tags" not in need or _strs(need["tags"]) and all(TOKEN.match(t) for t in need["tags"])))
        if not ok:
            bad.append("a context need names a dimension and setting that exist, what is needed, and a type or tags")
    if not isinstance(box.get("falsification", []), list) or not box.get("falsification"):
        warn.append("the dial box falsification list is empty (an obligation of every playbook)")
    declared = box.get("declared_lenses", [])
    answers = box.get("lens_answers", [])
    if not _strs(declared) or not isinstance(answers, list) or not all(
            isinstance(a, dict) and set(a) == {"lens", "answer"} and isinstance(a["lens"], str)
            and isinstance(a["answer"], str) for a in answers):
        bad.append("the lens fields are malformed")
    else:
        answered = {a["lens"] for a in answers if a["answer"].strip()}
        if not declared:
            warn.append("the options step declares no lens")
        elif any(x not in answered for x in declared):
            warn.append("a declared lens of the options step has no answer")
    fals = box.get("falsification", [])
    if isinstance(fals, list) and not all(isinstance(f, dict) and set(f) == {"claim_id", "attempt", "result"}
                                          and all(isinstance(v, str) for v in f.values()) for f in fals):
        bad.append("a falsification entry holds claim_id, attempt and result")
    return bad, warn


def load(room):
    """(box, problems, warnings). `box` is None when there is no file (not a problem here: the gate says so) or when the file
    is unusable (then `problems` says why)."""
    try:
        data = _read(room)
    except DialboxError as e:
        return None, [str(e)], []
    except OSError:
        return None, ["the dial box cannot be read"], []
    if data is None:
        return None, [], []
    try:
        box = jsonload.loads(data)
    except (ValueError, RecursionError):
        return None, ["the dial box is not plain JSON (a YAML tag, a duplicate key or other syntax is refused)"], []
    problems, warnings = validate(box)
    return (None if problems else box), problems, warnings


def distance(a, b, box):
    """The number of NON-brand dimensions on which two settings maps differ (brand dimensions never count)."""
    brand = {d["name"] for d in box["dimensions"] if d.get("brand")}
    return sum(1 for k in set(a) | set(b) if k not in brand and a.get(k) != b.get(k))
