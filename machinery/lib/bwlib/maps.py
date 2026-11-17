"""brain/maps: the piece map, the flows and CHANGE-IMPACT.md, with a drift check (spec 03; DESIGN 3.3).

PIECES.md   `- pc_x: kind=open repo=bw-x path=pieces/x seal=no` (an optional `; holds: ...` tail is prose). One line per
            piece; `render_piece_line` is the one writer (spec 06 appends with it).
FLOWS.md    `- <profile>: started=<where> web=<yes|none|allowlist>` for exactly the profiles `brain/policy` defines.
CHANGE-IMPACT.md
            `- fact: <kind> (<piece id>/<glob or opaque room id>) -> re-check: <piece id> <what>[, ...]; owner: <person|both>`.
            Opaque piece and room ids only: a name in a map is refused.
Drift = the maps disagree with `registry/pieces.yaml`, with `brain/policy`, or with what is cloned.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import brainfiles, jsonio, paths, people, pieces, policy
from .brainfiles import Issue

FACT_KINDS = ("price", "claim", "recommendation", "consent", "retention-date", "contact-status")
PIECE_ID = re.compile(r"pc_[a-z][a-z0-9_]{1,23}")
ROOM_ID = re.compile(r"rm_[0-9a-f]{4,8}")
KV = re.compile(r"([a-z_]+)=(\S+)")
IMPACT = re.compile(r"- fact: (?P<fact>[a-z-]+) \((?P<piece>[a-z0-9_]+)/(?P<glob>[a-z0-9_.*/-]+)\) -> "
                    r"re-check: (?P<rc>[^;]+); owner: (?P<owner>[a-z][a-z0-9-]*)")
RECHECK = re.compile(r"(pc_[a-z][a-z0-9_]{1,23}) (\S.*)")
WEBS = ("yes", "none", "allowlist")


class MapError(ValueError):
    pass


@dataclass
class Clones:
    present: set = field(default_factory=set)        # registered piece ids that are cloned here
    unregistered: list = field(default_factory=list)  # relative paths of cloned folders the registry does not know


def render_piece_line(p):
    return "- %s: kind=%s repo=%s path=%s seal=%s" % (p["id"], p["kind"], p["repo"], p["path"], "yes" if p["seal"] else "no")


def parse_pieces(text):
    out = []
    for raw in text.split("\n"):
        if not raw.startswith("- "):
            continue
        head, sep, tail = raw[2:].partition(":")
        if not PIECE_ID.fullmatch(head.strip() or "-") or not sep:
            raise MapError("a piece-map line must start with '- pc_<id>:'")
        body = tail.split(";", 1)[0]
        kvs = KV.findall(body)
        keys = [k for k, _ in kvs]
        d = dict(kvs)
        if len(keys) != len(set(keys)) or set(d) != {"kind", "repo", "path", "seal"}:
            raise MapError("a piece-map line needs exactly kind=, repo=, path= and seal= once each")
        if d["seal"] not in ("yes", "no"):
            raise MapError("seal must be yes or no")
        out.append({"id": head.strip(), "kind": d["kind"], "repo": d["repo"], "path": d["path"], "seal": d["seal"] == "yes"})
    return out


def parse_flows(text):
    out = {}
    for raw in text.split("\n"):
        if not raw.startswith("- "):
            continue
        head, sep, tail = raw[2:].partition(":")
        if not sep or not re.fullmatch(r"[a-z]+", head.strip()):
            raise MapError("a flows line must start with '- <profile>:'")
        kv = dict(KV.findall(tail.split(";", 1)[0]))
        if head.strip() in out or "started" not in kv or "web" not in kv:
            raise MapError("a flows line needs started= and web= once per profile")
        out[head.strip()] = kv
    return out


def parse_impact(text):
    out = []
    for raw in text.split("\n"):
        if not raw.startswith("- "):
            continue
        m = IMPACT.fullmatch(raw.rstrip())
        if not m:
            raise MapError("an impact line must read '- fact: <kind> (<piece>/<glob>) -> re-check: <piece> <what>; "
                           "owner: <person|both>'")
        rechecks = []
        for part in m.group("rc").split(","):
            r = RECHECK.fullmatch(part.strip())
            if not r:
                raise MapError("every re-check item must start with a piece id")
            rechecks.append((r.group(1), r.group(2)))
        out.append({"fact": m.group("fact"), "piece": m.group("piece"), "glob": m.group("glob"), "recheck": rechecks,
                    "owner": m.group("owner")})
    return out


def find_clones(root, cfg):
    """Which registered pieces are cloned here, and which cloned folders under pieces/ the registry does not know."""
    root = Path(root)
    rows = pieces.destinations(root, cfg)
    present, known = set(), set()
    for pid, _repo, dest in rows:
        known.add(os.path.realpath(dest))
        if os.path.lexists(os.path.join(dest, ".git")):
            present.add(pid)
    unregistered = []
    base = root / "pieces"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        names = []
    for n in names:
        d = base / n
        if os.path.realpath(d) not in known and not d.is_symlink() and os.path.lexists(d / ".git"):
            unregistered.append("pieces/" + n)
    return Clones(present=present, unregistered=unregistered)


def _read(root, name, issues):
    try:
        return brainfiles.read_text(Path(root) / "brain" / "maps" / name)
    except brainfiles.BrainFileError:
        issues.append(Issue("map-drift", "brain/maps/" + name, "the file is missing or unreadable"))
        return None


def _check_pieces(root, reg, clones, issues):
    text = _read(root, "PIECES.md", issues)
    if text is None:
        return
    try:
        mapped = {p["id"]: p for p in parse_pieces(text)}
    except MapError as e:
        issues.append(Issue("map-drift", "brain/maps/PIECES.md", str(e)))
        return
    by_id = {p["id"]: p for p in reg}
    for pid in sorted(set(mapped) - set(by_id)):
        issues.append(Issue("map-drift", "brain/maps/PIECES.md", "lists %s, which registry/pieces.yaml does not have" % pid))
    for pid in sorted(set(by_id) - set(mapped)):
        issues.append(Issue("map-drift", "brain/maps/PIECES.md", "registry/pieces.yaml has %s, which the map does not list"
                            % pid))
    for pid in sorted(set(mapped) & set(by_id)):
        for k in ("kind", "repo", "path", "seal"):
            if mapped[pid][k] != by_id[pid][k]:
                issues.append(Issue("map-drift", "brain/maps/PIECES.md", "%s: field %r differs from registry/pieces.yaml"
                                    % (pid, k)))
    for path in sorted(clones.unregistered):
        issues.append(Issue("map-drift", "pieces", "%s is cloned here but is not in registry/pieces.yaml or the map" % path,
                            next="register it through the new-piece script, or remove the folder"))
    for pid in sorted(by_id):
        if not by_id[pid].get("pending", True) and pid not in clones.present:
            issues.append(Issue("map-drift", "brain/maps/PIECES.md", "%s is registered as existing but is not cloned here" % pid,
                                level="warn", next="./setup.sh"))


def _check_flows(root, issues):
    text = _read(root, "FLOWS.md", issues)
    if text is None:
        return
    try:
        flows = parse_flows(text)
    except MapError as e:
        issues.append(Issue("map-drift", "brain/maps/FLOWS.md", str(e)))
        return
    for name in sorted(set(policy.PROFILES) - set(flows)):
        issues.append(Issue("map-drift", "brain/maps/FLOWS.md", "profile %s is defined in brain/policy but not in the flows" % name))
    for name in sorted(set(flows) - set(policy.PROFILES)):
        issues.append(Issue("map-drift", "brain/maps/FLOWS.md", "profile %s is in the flows but brain/policy has none" % name))
    for name in sorted(set(flows) & set(policy.PROFILES)):
        if flows[name]["web"] not in WEBS:
            issues.append(Issue("map-drift", "brain/maps/FLOWS.md", "%s: web must be one of %s" % (name, ", ".join(WEBS))))
            continue
        try:
            data = jsonio.load_json(Path(root) / "brain" / "policy" / ("%s.yaml" % name))
        except (OSError, ValueError):
            issues.append(Issue("map-drift", "brain/policy/%s.yaml" % name, "the policy file is missing or unreadable"))
            continue
        if data.get("web") != flows[name]["web"]:
            issues.append(Issue("map-drift", "brain/maps/FLOWS.md", "%s: web differs from brain/policy/%s.yaml" % (name, name)))


def _check_impact(root, reg, issues):
    text = _read(root, "CHANGE-IMPACT.md", issues)
    if text is None:
        return
    where = "brain/maps/CHANGE-IMPACT.md"
    try:
        entries = parse_impact(text)
    except MapError as e:
        issues.append(Issue("impact", where, str(e)))
        return
    ids = {p["id"] for p in reg}
    try:
        owners = people.ids(root) | {"both"}
    except (people.PeopleError, ValueError, OSError):
        owners = None
    for e in entries:
        if e["fact"] not in FACT_KINDS:
            issues.append(Issue("impact", where, "unknown fact kind (allowed: %s)" % ", ".join(FACT_KINDS)))
        sealed = next((p["seal"] for p in reg if p["id"] == e["piece"]), False)
        if sealed:
            if e["glob"] != "*" and not ROOM_ID.fullmatch(e["glob"]):
                issues.append(Issue("impact", where, "a sealed piece is cited as '*' or by an opaque room id (rm_ and "
                                                     "4 to 8 hex digits), never by a name"))
        elif any(seg.startswith("rm_") and not ROOM_ID.fullmatch(seg) for seg in e["glob"].split("/")):
            issues.append(Issue("impact", where, "a room is cited by its opaque id (rm_ and 4 to 8 hex digits)"))
        for pid in [e["piece"]] + [r[0] for r in e["recheck"]]:
            if pid not in ids:
                issues.append(Issue("dangling-reference", where, "%s is not in registry/pieces.yaml" % pid))
        if owners is not None and e["owner"] not in owners:
            issues.append(Issue("impact", where, "owner must be a person id from registry/people.yaml, or 'both'"))


def check(root, clones=None, cfg=None):
    """Drift issues. `clones` is the seam for what is cloned (default: look at the tree)."""
    root = Path(root)
    issues = []
    try:
        reg = pieces.load(root)
    except (ValueError, OSError):
        return [Issue("map-drift", "registry/pieces.yaml", "the registry is missing or invalid, so the maps cannot be checked")]
    if clones is None:
        clones = find_clones(root, cfg or {})
    _check_pieces(root, reg, clones, issues)
    _check_flows(root, issues)
    _check_impact(root, reg, issues)
    return issues
