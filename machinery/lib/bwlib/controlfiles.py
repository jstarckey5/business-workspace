"""Per-piece generated control files and the template-hash list (spec 02b; DESIGN 1.1, 5).

Each piece repo carries its OWN generated `AGENTS.md` and `CLAUDE.md`, because Codex started inside a nested repo loads only
that repo's `AGENTS.md` and does not list the main repo's skills (ADR 0007 cx03, cx04; [V-local], no agent session), while
Claude loads every `CLAUDE.md` up the tree. The file is assembled from canonical sources, with no machine path and no client
text in it (only opaque piece ids):
  design/standing-orders.txt          the standing orders, between the two marker lines, byte for byte
  machinery/templates/piece-agents.tmpl   the layout and the profile-correct router
  machinery/templates/shopping-rule.txt   the context-shopping rule (the double-quoted "<abs path>/ctx" spelling)
  brain/policy/<profile>.yaml         the profile's description and web setting
  brain/skills/                       the piece-scope skills (explicit-only) with their start forms
  AGENTS.md (main repo)               the Output rules and Escalation sections, copied verbatim
  machinery/templates/room/agents.tmpl  the client invariants and client rules (CR-25), into the `room`-profile piece only
`CLAUDE.md` is `@AGENTS.md` (the sibling file). The main repo's own AGENTS.md is hand-written (spec 03) and never generated.

`check` regenerates and compares: a file that is absent is a warning (slice 1a pieces have none yet), a file that exists
and differs is a failure (drift, a hand-copied minimal file, a planted edit). `hashlist` is the path-specific sha256 list the
pre-commit scan reads (`machinery/templates/forbidden-allow.json`): the scan refuses an instruction-named file in EVERY directory,
so a generated instruction file or skill, and a room's committed `.claude/` baseline, is allowed only while it is byte-identical
to its template, at its own path.
"""
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from . import agentsmd, brainfiles, jsonio, pieces as pieces_mod, policy, roomkit, router, runner, skillsgen
from .brainfiles import Issue

CLAUDE_MD = "@AGENTS.md\n"
PIECE_PROFILES = {"pc_clients": "room", "pc_business": "crm", "pc_outreach": "drafting"}
WEB_WORDS = {"none": "no web", "yes": "web allowed", "allowlist": "web through an allowlist only"}
TEMPLATE = "piece-agents.tmpl"
ALLOW_FILE = Path("machinery") / "templates" / "forbidden-allow.json"
NEXT = "./machinery/bin/eng brain skills --write"
FILES = ("AGENTS.md", "CLAUDE.md")


PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")
PLACEHOLDER_SUB = PLACEHOLDER


class ControlFilesError(ValueError):
    pass


def piece_profile(piece):
    """The session profile that works in this piece: the three founding pieces by id, otherwise by kind (a sealed repo is
    a `room` piece; a later open piece uses `free` until spec 06 gives the registry a profile field)."""
    return PIECE_PROFILES.get(piece.get("id")) or ("room" if piece.get("seal") else "free")


def _read(root, rel, max_bytes=brainfiles.MAX_BYTES):
    try:
        return brainfiles.read_text(Path(root) / rel, max_bytes=max_bytes)
    except brainfiles.BrainFileError as e:
        raise ControlFilesError("%s: %s" % (rel, e)) from None


def _block(begin, end, body):
    return "%s\n%s%s\n" % (begin, body, end)


def _bullets(secs, heading):
    lines = [l for l in secs.get(heading, []) if l.startswith("- ")]
    if not lines:
        raise ControlFilesError("the main AGENTS.md has no '%s' bullets to copy" % heading)
    return "".join(l + "\n" for l in lines)


def _after_shopping(root_text):
    lines = root_text.split("\n")
    try:
        i = lines.index(router.SHOP_END)
    except ValueError:
        return ""
    out = []
    for l in lines[i + 1:]:
        if l.startswith("## "):
            break
        if l.strip():
            out.append(l + "\n")
    return "".join(out)


def _skill_lines(root):
    out = []
    for s in skillsgen.load_sources(root):
        if s.fields["scope"] != "piece":
            continue
        out.append("- %s (explicit-only): %s Start: `/%s` (Claude Code), `$%s` (Codex first prompt, unverified).\n"
                   % (s.name, s.fields["description"], s.name, s.name))
    return "".join(out) or "No skill is installed in this piece yet.\n"


def piece_agents_md(root, piece):
    """The generated AGENTS.md of one piece, as text."""
    root = Path(root)
    profile = piece_profile(piece)
    try:
        prof = policy.load_profile(root, profile)
        registry = pieces_mod.load(root)
    except (policy.PolicyError, ValueError, OSError) as e:
        raise ControlFilesError("cannot read the policy or the registry: %s" % type(e).__name__) from None
    orders = _read(root, "design/standing-orders.txt")
    if not orders.endswith("\n"):
        raise ControlFilesError("design/standing-orders.txt must end with a newline (the marked block is compared byte for byte)")
    shopping = _read(root, "machinery/templates/shopping-rule.txt")
    template = _read(root, "machinery/templates/" + TEMPLATE)
    root_text = _read(root, "AGENTS.md", max_bytes=200_000)
    client_rules = ""
    if profile == "room":          # CR-25: the client invariants and rules reach client folders only, on top of the generic file
        try:
            client_rules = "\n" + roomkit.client_rules_block(root)
        except roomkit.KitError as e:
            raise ControlFilesError(str(e)) from None
    secs = router.sections(root_text)
    others = ", ".join("`%s`" % p["id"] for p in registry if p["id"] != piece["id"]) or "none yet"
    fill = {
        "PIECE": piece["id"], "REPO": piece.get("repo", ""), "PROFILE": profile, "DESCRIPTION": prof["description"],
        "WEB": WEB_WORDS.get(prof["web"], "web: %s" % prof["web"]), "OTHERS": others,
        "ORDERS": _block(agentsmd.BEGIN, agentsmd.END, orders),
        "SHOPPING": _block(router.SHOP_BEGIN, router.SHOP_END, shopping), "AFTER_SHOPPING": _after_shopping(root_text),
        "SKILLS": _skill_lines(root), "OUTPUT_RULES": _bullets(secs, "Output rules"),
        "ESCALATION": _bullets(secs, "Escalation"), "CLIENT_RULES": client_rules,
    }
    unknown = sorted(set(PLACEHOLDER.findall(template)) - set(fill))
    if unknown:
        raise ControlFilesError("machinery/templates/%s has a placeholder this generator does not fill: %s"
                                % (TEMPLATE, ", ".join(unknown)))
    # one pass: a substituted value (a skill description, say) is never scanned for placeholders again
    text = PLACEHOLDER_SUB.sub(lambda m: fill[m.group(1)], template)
    text = text.rstrip("\n") + "\n"
    try:
        if agentsmd.extract_block(text) != orders:
            raise ControlFilesError("the generated standing-orders block differs from design/standing-orders.txt")
    except ValueError:
        raise ControlFilesError("the generated AGENTS.md has no single standing-orders block: the template must hold {{ORDERS}} "
                                "exactly once") from None
    if profile == "room" and (template.count("{{CLIENT_RULES}}") != 1 or client_rules[1:] not in text):
        raise ControlFilesError("the clients piece's generated file does not carry the client rules: machinery/templates/%s "
                                "must hold {{CLIENT_RULES}} exactly once" % TEMPLATE)
    if router.extract_shopping(text) != shopping:
        raise ControlFilesError("the generated shopping rule differs from machinery/templates/shopping-rule.txt: the template "
                                "must hold {{SHOPPING}} exactly once")
    if len(text.splitlines()) > runner.AGENTS_MAX_LINES or len(text) > runner.AGENTS_MAX_CHARS:
        raise ControlFilesError("the generated AGENTS.md for %s is over the always-loaded budget (%d lines, %d characters)"
                                % (piece["id"], runner.AGENTS_MAX_LINES, runner.AGENTS_MAX_CHARS))
    return text


def expected_tree(root, kind, piece=None):
    """{path relative to the repo: bytes} of every generated file of a location of `kind` ('root' | 'piece')."""
    tree = dict(skillsgen.expected(root, kind))
    if kind == "piece":
        if piece is None:
            raise ControlFilesError("a piece location needs its registry entry")
        tree["AGENTS.md"] = piece_agents_md(root, piece).encode("utf-8")
        tree["CLAUDE.md"] = CLAUDE_MD.encode("utf-8")
    return tree


# ----------------------------------------------------------------------------------------------- the template-hash list
def _room_entries(root):
    """The `.claude/` baseline that every client room carries and commits (spec 07a: settings plus the room's playbooks) and the
    room's own AGENTS.md and CLAUDE.md (CR-25), as allow entries marked `"in": "room"`: the scan accepts them only as
    `rm_<id>/.claude/...` or `rm_<id>/AGENTS.md`, byte for byte. A root with no
    settings template has no baseline to list: a room file is then refused by the scan, which fails closed."""
    try:
        files = roomkit.baseline_files(root)
    except roomkit.KitError:
        return []
    out = [{"path": ".claude/" + rel, "sha256": hashlib.sha256(data).hexdigest(), "in": "room"}
           for rel, data in sorted(files.items())]
    try:      # CR-25: the room's own AGENTS.md and CLAUDE.md (the client rules), byte for byte, at the room's top level only
        rif = roomkit.room_instruction_files(root)
    except roomkit.KitError:
        return out
    return out + [{"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "in": "room"} for rel, data in sorted(rif.items())]


def hashlist(root):
    """[{path, sha256}] for every generated file of the root and of each registered piece (sorted, no duplicates), then the
    room baseline entries (`+ "in": "room"`). These keys are exactly what `scan.check_forbidden_name` reads."""
    seen = set()
    registry = pieces_mod.load(root)
    trees = [expected_tree(root, "root")] + [expected_tree(root, "piece", p) for p in registry]
    for tree in trees:
        for rel, data in tree.items():
            seen.add((rel, hashlib.sha256(data).hexdigest()))
    return [{"path": p, "sha256": h} for p, h in sorted(seen)] + _room_entries(root)


def write_hashlist(root):
    f = Path(root) / ALLOW_FILE
    text = json.dumps({"allow": hashlist(root)}, indent=1) + "\n"
    if f.is_file() and not f.is_symlink() and f.read_text() == text:
        return False
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + ".tmp-gen")
    tmp.write_text(text)
    os.replace(tmp, f)
    return True


def check_hashlist(root):
    where = ALLOW_FILE.as_posix()
    try:
        want = hashlist(root)
    except (ControlFilesError, skillsgen.SkillsGenError, ValueError, OSError) as e:
        return [Issue("generated-files", where, "the hash list cannot be regenerated (%s)" % e, next=NEXT)]
    f = Path(root) / ALLOW_FILE
    try:
        lst = os.lstat(f)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
            raise ValueError("not a plain file")
        data = jsonio.load_json(f)
    except (OSError, ValueError):
        return [Issue("generated-files", where, "the template-hash list is missing or unreadable", next=NEXT)]
    have = data.get("allow") if isinstance(data, dict) and set(data) == {"allow"} else None
    if have != want:
        n = len(have) if isinstance(have, list) else 0
        return [Issue("generated-files", where, "the template-hash list differs from the regenerated list "
                                                "(%d entries present, %d expected)" % (n, len(want)), next=NEXT)]
    return []


def tree_locator(root, registry, sealed):
    """`locate(directory)` -> the generated tree that directory must carry, or None when it is not a generated location.

    Used by the pre-launch check: the main repo (skills only) and each registered piece (AGENTS.md, CLAUDE.md, skills), the
    sealed piece being wherever `sealed` says. Directories are compared by real path, so a symlink to a piece is the piece."""
    table = {os.path.realpath(str(root)): ("root", None)}
    for p in registry:
        base = sealed if p.get("seal") else Path(root) / p["path"]
        table[os.path.realpath(str(base))] = ("piece", p)

    def locate(directory):
        hit = table.get(os.path.realpath(str(directory)))
        return None if hit is None else expected_tree(root, hit[0], hit[1])

    return locate


# ----------------------------------------------------------------------------------------------- locations on disk
@dataclass
class Location:
    label: str          # a registry path or "root": machine independent
    kind: str
    piece: object
    path: Path
    pending: bool = False


def locations(root, cfg):
    """The main repo and every registered piece (where the piece lives on this machine)."""
    root = Path(root)
    registry = {p["id"]: p for p in pieces_mod.load(root)}
    out = [Location("(main repo)", "root", None, root)]
    for pid, _repo, dest in pieces_mod.destinations(root, cfg or {}):
        p = registry[pid]
        out.append(Location(p["path"], "piece", p, Path(dest), pending=bool(p.get("pending", True))))
    return out


def _cloned(path):
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISDIR(st.st_mode) and os.path.lexists(Path(path) / ".git")


def _compare_files(root, loc, tree):
    """(drift problems as (relative path, message), not-generated paths) for AGENTS.md and CLAUDE.md of a piece."""
    drift, absent = [], []
    for name in FILES:
        p = loc.path / name
        if not os.path.lexists(p):
            absent.append(name)
            continue
        st = os.lstat(p)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            drift.append((name, "is a symlink or not a plain file"))
        elif p.read_bytes() != tree[name]:
            drift.append((name, "differs from the generated file"))
    return drift, absent


def check(root, cfg=None):
    """Regenerate in memory and compare with every location that exists. Returns Issues (code `generated-files`)."""
    root = Path(root)
    try:
        locs = locations(root, cfg)
    except (ValueError, OSError) as e:
        return [Issue("generated-files", "registry/pieces.yaml", "cannot list the pieces (%s)" % type(e).__name__,
                      next="restore registry/pieces.yaml from version control")]
    issues = []
    for loc in locs:
        try:
            if loc.kind == "root":
                if not any(os.path.lexists(loc.path / s) for s in skillsgen.SKILL_ROOTS):
                    continue                       # the root's skills are generated on request (gitignored in the builder folder)
                problems = skillsgen.compare(root, loc.path, "root")
                absent_trees = []
                drift = [(p.split(": ", 1)[0], p.split(": ", 1)[1]) for p in problems]
            else:
                if os.path.islink(loc.path):
                    issues.append(Issue("generated-files", loc.label, "the piece folder is a symlink, so its generated files "
                                        "cannot be checked or trusted", next="replace the link with a real clone (./setup.sh)"))
                    continue
                if not _cloned(loc.path):
                    continue                       # pending or not cloned: `eng doctor` reports a missing clone
                tree = expected_tree(root, "piece", loc.piece)
                drift, absent = _compare_files(root, loc, tree)
                skill_problems = skillsgen.compare(root, loc.path, "piece", exp={k: v for k, v in tree.items() if k not in FILES})
                absent_trees = [p.split(":")[0] for p in skill_problems if p.endswith("missing (not generated)")]
                drift += [(p.split(": ", 1)[0], p.split(": ", 1)[1]) for p in skill_problems
                          if not p.endswith("missing (not generated)")]
                absent_trees = absent + absent_trees
        except (ControlFilesError, skillsgen.SkillsGenError, ValueError, OSError) as e:
            issues.append(Issue("generated-files", loc.label, "cannot regenerate for this location (%s)" % e, next=NEXT))
            continue
        for rel, msg in drift:
            issues.append(Issue("generated-files", "%s/%s" % (loc.label, rel) if loc.kind == "piece" else rel,
                                "%s: it must equal what the generator makes" % msg, next=NEXT))
        if loc.kind == "piece" and absent_trees:
            issues.append(Issue("generated-files", loc.label, "not generated yet: %s (Codex started here would load no "
                                "standing orders)" % ", ".join(absent_trees), level="warn", next=NEXT))
    return issues


def write_all(root, cfg=None):
    """Write the generated files into the main repo (skills) and every cloned piece, then the hash list. Returns
    {'written': [...], 'skipped': [...]} (strings that name a location, never a path outside the registry)."""
    root = Path(root)
    written, skipped = [], []
    for loc in locations(root, cfg):
        if loc.kind == "root":
            skillsgen.write(root, loc.path, "root")
            written.append("(main repo): skills")
            continue
        if os.path.islink(loc.path):
            skipped.append("%s (%s): the folder is a symlink" % (loc.piece["id"], loc.label))
            continue
        if not _cloned(loc.path):
            skipped.append("%s (%s): not cloned here" % (loc.piece["id"], loc.label))
            continue
        tree = expected_tree(root, "piece", loc.piece)
        for name in FILES:
            p = loc.path / name
            if os.path.lexists(p) and (os.path.islink(p) or not os.path.isfile(p)):
                os.unlink(p)
            if not (p.is_file() and p.read_bytes() == tree[name]):
                tmp = p.with_name(p.name + ".tmp-gen")
                tmp.write_bytes(tree[name])
                os.replace(tmp, p)
        skillsgen.write(root, loc.path, "piece")
        written.append("%s (%s)" % (loc.piece["id"], loc.label))
    if write_hashlist(root):
        written.append("machinery/templates/forbidden-allow.json")
    return {"written": written, "skipped": skipped}
