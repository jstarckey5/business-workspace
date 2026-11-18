"""Neutral policy -> the ONE generated wall (deny lists, rules). Adapters (Claude, later Codex) render it.

Fail closed: an unsupported glob, a piece path outside the root or a bad room id raises PolicyError.
Nothing here reads the real home or any real credential folder; it only builds path strings.
"""
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import jsonio, records
import schemacheck

PROFILES = ("free", "research", "crm", "drafting", "room", "admin")
ROOM_ID = re.compile(r"^rm_[0-9a-f]{4,8}$")
# Code that a person runs UNSANDBOXED, and text that every session is told to read (cold review B1): `eng test` and `eng doctor`
# import every `tests/<tier>/test_*.py` as the person, the owner checklists run `spikes/owner/*.py`, and AGENTS.md sends every
# session to CONTEXT.md. A web-capable session that could write any of them would run its code with the person's credentials.
# The whole of `design/` is here (not only the standing orders), and `docs/` holds the owner checklists.
RUNTIME_CODE = ("tests", "spikes", "docs", "design", "CONTEXT.md")
# pinned AND write-denied to every non-admin session. The open brain folders are included because a sealed session
# reads them (--add-dir) and a web-capable session must not be able to plant instructions there (review B/M5).
CONTROL_PLANE = ("AGENTS.md", "CLAUDE.md", "brain/policy", "brain/skills", "brain/facts", "brain/lenses",
                 "brain/lessons", "brain/memory", "brain/maps", "machinery", "registry", ".claude",
                 ".codex", ".agents", ".githooks", ".gitattributes", "setup.sh") + RUNTIME_CODE
# write-denied (not pinned): files a session has no reason to edit and that carry instructions or specs
# `brain/tombstones` is written only by the erasure and mark-client verbs at a terminal (spec 08a): a session that could
# write there could plant a tombstone or delete one. It is NOT pinned, so an erasure never forces a repin.
EXTRA_WRITE_DENY = ("PLAN.md", "README.md", "specs", ".gitignore", "brain/tombstones")
# Instruction files that a LATER session loads as trusted text, wherever they sit in the tree (cold review M5). The names are
# denied three ways: as `Edit` rules (relative, and rooted at the tree), and at the sandbox layer as path globs, because the
# Write and Edit tools are not sandboxed and a shell is not subject to an `Edit` rule. APFS folds case and Unicode and the
# kernel's path match follows it (tested in tests/integration/test_wall_seatbelt.py), so `claude.md` is covered too.
INSTRUCTION_FILES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "AGENTS.override.md")
INSTRUCTION_DIRS = (".claude", ".codex", ".agents")
EDIT_DENY_GLOBS = tuple("**/" + n for n in INSTRUCTION_FILES) + tuple("**/%s/**" % d for d in INSTRUCTION_DIRS)
_GLOB_CHARS = re.compile(r"[*?\[\]{}]")
# other credential stores (review M4): never readable by a model session
CREDENTIAL_STORES = (".aws", ".netrc", ".npmrc", ".git-credentials", ".docker", ".kube", ".gnupg", ".azure",
                     ".config/gcloud", ".bash_history", ".zsh_history", ".python_history")
GENERATED_CONTROL = ("AGENTS.md", "CLAUDE.md", ".claude", ".codex", ".agents", ".githooks", ".gitattributes")
# the CRM board page a person opens in a browser, and its data twin, are built by an unsandboxed verb (spec 08a): a session
# handles untrusted imports and must not be able to plant markup in a file the person will open. Under the same category as
# the other generated files.
DERIVED_PAGES = (".derived/board.html", ".derived/board.json")
# The compiled index and STATUS.md are rebuilt by `eng open` and `eng close` (unsandboxed) and no session has a reason to write
# them. They were left writable "because they are rebuilt before every launch", but when the rebuild fails the previous file
# stays and the next session is told to read it first, so a session-writable copy is an instruction channel (cold review,
# minor 11). Denied in every piece and every room; the `.derived` folder itself stays buildable. `lesson-candidates/` is NOT
# here: DESIGN 2.3 lets a free session append a candidate, and `lessons.promote` validates one field by field (specs/NEXT.md N-11).
DERIVED_VIEWS = (".derived/index.json", ".derived/STATUS.md")
# the marker that says what a folder IS (`kind`, `scope`): validate, `eng close` and pre-push decide from it which record
# folders to look at, so no model session writes it (cold review, minor 10)
CONTAINER_MARKER = ".bw-container.json"
GIT_INTERNALS = (".git/refs", ".git/objects", ".git/packed-refs")
HUMAN_ACT = ("approvals", "client-events", "runs", "consent", "send-log")
# `records/client-events` has no record type yet (07a); DESIGN 2.6 names the directory, so it is denied from the start
ROOM_HUMAN_ACT = ("approvals", "client-events", "runs", "records/approvals", "records/client-events", "records/runs")
SEALED_REGISTRY = ("registry", "rates.yaml")
# written only by `eng intake` (spec 07a): the provenance records hold the digests a gate checks the filed inputs against,
# and the raw originals are never edited. A session that could rewrite them could make a quote exist.
ROOM_MACHINE_WRITTEN = ("inputs/provenance", "inputs/raw")
# the same for the outreach piece (spec 09a): `eng intake` files a prospect's page and its provenance record (the digest a claim's
# quote is checked against), so a session could otherwise write the page a claim "quotes" and the record that vouches for it
PIECE_MACHINE_WRITTEN = {"pc_outreach": ("inputs",)}

# category -> (phrase DESIGN must contain, phrase spec 02a must contain): W18 keeps the prose honest
CATEGORY_DOCS = {
    "credentials-other": ("~/.aws", "~/.aws"), "claude-state": ("~/.claude", "~/.claude"), "codex-state": ("~/.codex", "~/.codex"),
    "gh-config": ("~/.config/gh", "~/.config/gh"), "ssh": ("~/.ssh", "~/.ssh"),
    "keychains": ("~/Library/Keychains", "~/Library/Keychains"),
    "bw-config": ("config and state", "config and state"), "bw-state": ("config and state", "config and state"),
    "sealed-repo": ("sealed repo", "sealed repo"), "sealed-git": (".git", ".git"),
    "sealed-registry": ("registry and rates", "registry and rates"), "b-prime": ("B' path set", "B' sets"),
    "control-plane": ("control plane", "control plane"), "extra-write-deny": ("PLAN.md", "PLAN.md"), "human-act": ("human-act", "human-act"),
    "instruction-glob": ("nested instruction files", "nested instruction files"),
    "git-internals": (".git/refs", ".git/refs"), "generated-control": ("generated control files",
                                                                       "generated control files"),
    "room-control": ("generated control files", "generated control files"),
}


class PolicyError(ValueError):
    pass


@dataclass
class Env:
    root: Path
    home: Path
    sealed: Path
    config_dir: Path
    state_dir: Path
    pieces: list
    rooms: list = field(default_factory=list)
    room: object = None


@dataclass
class Wall:
    profile: str
    deny_read: list
    allow_read: list
    deny_write: list
    allow_write: list
    tool_read_denies: list
    deny_commands: list
    allow_commands: list
    tools: list
    web: str
    categories: dict
    bash_auto_allow: bool = True
    edit_deny_globs: list = field(default_factory=list)
    # absolute path globs (`<tree>/**/CLAUDE.md`) for the sandbox layer; an adapter that cannot take a glob (Codex: a glob
    # entry means "no access at all") expands them over the directories that exist
    deny_write_globs: list = field(default_factory=list)
    write_protections: object = None            # the `WriteDenies` the two lists above were made from (see `write_denies`)


def human_act_dirs(kind):
    """Directories (relative to the container) where human-act records live, DERIVED from the record types so a new
    human-act type cannot be left outside the write-deny (found by W16: 04a wrote `records/approvals` while the
    deny list named `approvals`). `kind` is room, crm, outreach or `open` (crm and outreach). The old top-level
    names stay denied as well."""
    kinds = ("crm", "outreach") if kind == "open" else (kind,)
    out = []
    for spec in records.TYPES.values():
        if spec["human_act"] and any(k in spec["kinds"] for k in kinds) and spec["dir"] not in out:
            out.append(spec["dir"])
    if kind == "room":
        out += [d for d in ROOM_HUMAN_ACT if d not in out]
    else:
        out += [d for d in HUMAN_ACT if d not in out]
    return out


def load_profile(root, name):
    if name not in PROFILES:
        raise PolicyError("unknown profile %r" % name)
    data = jsonio.load_json(Path(root) / "brain" / "policy" / ("%s.yaml" % name))
    schema = jsonio.load_json(Path(root) / "machinery" / "schemas" / "policy.schema.json")
    errs = schemacheck.validate(data, schema)
    if errs or data.get("profile") != name:
        raise PolicyError("policy %s is invalid: %s" % (name, "; ".join(errs) or "profile name differs"))
    return data


def _norm(p):
    return os.path.normpath(str(p))


def _bprime_paths(piece, base):
    out = []
    for pat in piece.get("b_prime", []):
        if pat == "**":
            out.append(base)
        elif re.search(r"[*?\[]", pat.removesuffix("/**")):
            raise PolicyError("unsupported b_prime pattern for piece %s (only 'dir/**', a plain path or '**')" % piece["id"])
        else:
            out.append(_norm(Path(base) / pat.removesuffix("/**")))
    return out


def _piece_base(root, piece):
    rel = piece["path"]
    if os.path.isabs(rel) or ".." in Path(rel).parts or not rel:
        raise PolicyError("piece %s has a path outside the repo root" % piece["id"])
    return _norm(Path(root) / rel)


def generate(profile, env):
    name = profile["profile"]
    if name == "room":
        if not isinstance(env.room, str) or not ROOM_ID.match(env.room):
            raise PolicyError("the room profile needs an opaque room id like rm_0001")
        if env.room not in env.rooms:
            raise PolicyError("that room does not exist in the sealed repo")
    elif env.room is not None:
        raise PolicyError("only the room profile takes a room")
    cats = {}

    def add(lst, path, cat):
        # the kernel matches the REAL path (/private/var/... for /var/...): list both spellings (review m9)
        for p in dict.fromkeys((_norm(path), os.path.realpath(_norm(path)))):
            if p not in cats:
                cats[p] = cat
            if p not in lst:
                lst.append(p)

    deny_read, allow_read, deny_write, allow_write, tool_reads = [], [], [], [], []
    root, home, sealed = Path(env.root), Path(env.home), Path(env.sealed)
    for sub, cat in ((".claude", "claude-state"), (".codex", "codex-state"), (".config/gh", "gh-config"),
                     (".ssh", "ssh"), ("Library/Keychains", "keychains")):
        add(deny_read, home / sub, cat)
    for sub in CREDENTIAL_STORES:
        add(deny_read, home / sub, "credentials-other")
    add(deny_read, env.config_dir, "bw-config")
    add(deny_read, env.state_dir, "bw-state")

    # sealed repo
    add(deny_read, sealed, "sealed-repo")
    if profile["sealed"] == "deny":
        add(deny_read, sealed / ".git", "sealed-git")
        add(deny_write, sealed, "sealed-repo")
    else:
        room_dir = sealed / env.room
        allow_read.append(_norm(room_dir))
        allow_write.append(_norm(room_dir))
        for n in SEALED_REGISTRY:
            add(deny_read, sealed / n, "sealed-registry")
            add(tool_reads, sealed / n, "sealed-registry")
        add(tool_reads, sealed / ".git", "sealed-git")
        for other in sorted(set(env.rooms) - {env.room}):
            add(tool_reads, sealed / other, "sealed-repo")
        for n in human_act_dirs("room") + list(ROOM_MACHINE_WRITTEN):
            add(deny_write, room_dir / n, "human-act")
        for n in GENERATED_CONTROL:
            add(deny_write, room_dir / n, "room-control")

    # pieces: B' and human-act records and generated control files of every repo
    allowed_bp = set(profile["b_prime_allowed"])
    read_only = set(profile.get("read_only_pieces", ()))
    if read_only - {p["id"] for p in env.pieces if not p.get("seal")}:
        raise PolicyError("read_only_pieces names a piece that is not a registered open piece")
    for piece in env.pieces:
        if piece.get("seal"):
            continue
        base = _piece_base(root, piece)
        if piece["id"] not in allowed_bp:
            for p in _bprime_paths(piece, base):
                add(deny_read, p, "b-prime")
                add(deny_write, p, "b-prime")
            # the repo's history and index hold the B' content even when the working tree is denied (review B2)
            add(deny_read, Path(base) / ".git", "b-prime")
        for d in human_act_dirs("open") + list(PIECE_MACHINE_WRITTEN.get(piece["id"], ())):
            add(deny_write, Path(base) / d, "human-act")
        if piece["id"] in read_only:           # a piece this profile may read but never write (spec 09a: drafting and the CRM)
            add(deny_write, base, "b-prime")
        for n in GENERATED_CONTROL + DERIVED_PAGES:
            add(deny_write, Path(base) / n, "generated-control")
        for n in GIT_INTERNALS:
            add(deny_write, Path(base) / n, "git-internals")

    # the main repo: control plane (unless admin) and git internals
    if profile["control_plane_writes"] == "deny":
        for n in CONTROL_PLANE:
            if n not in RUNTIME_CODE:                    # the runtime code is in `write_denies`, with the rest of the review's lists
                add(deny_write, root / n, "control-plane")
        for n in EXTRA_WRITE_DENY:
            add(deny_write, root / n, "extra-write-deny")
    for n in GIT_INTERNALS:
        add(deny_write, root / n, "git-internals")

    # the second cold review's write protections come from ONE function and are emitted here as sandbox entries
    # (`Wall.deny_write`, `Wall.deny_write_globs`); `permission_denies` renders the same object as `Edit` rules
    wd = write_denies(profile, env)
    for p, cat in wd.paths:
        add(deny_write, p, cat)
    globs = []
    for g in wd.globs:
        if g not in globs:
            globs.append(g)
            cats[g] = "instruction-glob"

    cmds, subs = {}, {}
    for c in profile["commands"]:
        binary, _, sub = c.partition(" ")
        cmds[binary] = _norm(root / "machinery" / "bin" / binary)
        if sub:
            subs.setdefault(binary, []).append(sub)
    wall = Wall(profile=name, deny_read=sorted(set(deny_read)), allow_read=allow_read, deny_write=sorted(set(deny_write)),
                allow_write=allow_write, tool_read_denies=sorted(set(tool_reads)),
                deny_commands=list(profile["deny_commands"]), allow_commands=sorted(set(cmds.values())),
                tools=list(profile["tools"]), web=profile["web"], categories=cats,
                bash_auto_allow=bool(profile["bash_auto_allow"]),
                edit_deny_globs=list(wd.relative_globs), deny_write_globs=sorted(globs), write_protections=wd)
    return wall


@dataclass
class WriteDenies:
    """THE one list of the write protections the second cold review added (it is the whole of what that review asked the wall
    to hold; the older lists stay where they are). Every profile is held by deny rules, and the OS sandbox is a layer that can be
    switched on or off per profile (owner decision, 2026-11-17: no profile keeps the OS sandbox by default), so this list is
    rendered TWICE from here and neither rendering is derived from the other:
      * as sandbox entries: `paths` and `globs` become `Wall.deny_write` and `Wall.deny_write_globs`;
      * as `Edit` deny rules (the Write and Edit tools are not sandboxed): `write_deny_rules(wd)`, which `permission_denies` adds.
    `paths` is [(path, category)] with one spelling each; `globs` are absolute path globs; `relative_globs` are the `**/CLAUDE.md`
    forms that the Edit rules match relative to the working directory. Admin gets only the markers and derived views."""
    paths: list = field(default_factory=list)
    globs: list = field(default_factory=list)
    relative_globs: list = field(default_factory=list)


def write_denies(profile, env):
    root, sealed = Path(env.root), Path(env.sealed)
    non_admin = profile["control_plane_writes"] == "deny"
    room_dir = (sealed / env.room) if profile["sealed"] == "room" else None
    paths = []
    if non_admin:                                   # code the person runs unsandboxed, and CONTEXT.md (B1): control plane
        paths += [(root / n, "control-plane") for n in RUNTIME_CODE]
    if room_dir is not None:                        # the folder markers and derived views of the room and of the sealed repo
        paths += [(room_dir / n, "room-control") for n in (CONTAINER_MARKER,) + DERIVED_VIEWS]
        paths.append((sealed / CONTAINER_MARKER, "room-control"))
    for piece in env.pieces:
        if not piece.get("seal"):
            base = Path(_piece_base(root, piece))
            paths += [(base / n, "generated-control") for n in (CONTAINER_MARKER,) + DERIVED_VIEWS]
    globs = []
    if non_admin:                                   # nested instruction files, anywhere a session writes and a later one reads (M5)
        for base in [root] + ([room_dir] if room_dir is not None else []):
            for b in dict.fromkeys((_norm(base), os.path.realpath(_norm(base)))):
                if _GLOB_CHARS.search(b):
                    raise PolicyError("a path that carries a glob character cannot be given a glob deny: %s" % b)
                globs += [g for g in instruction_globs(b) if g not in globs]
    return WriteDenies(paths=[(_norm(p), c) for p, c in paths], globs=globs,
                       relative_globs=list(EDIT_DENY_GLOBS) if non_admin else [])


def write_deny_rules(wd):
    """The `Edit` deny rules for a `WriteDenies`: each path in both spellings, as itself and as a tree, each glob rooted at the
    tree, and the relative forms."""
    rules = []
    for p, _cat in wd.paths:
        for sp in dict.fromkeys((p, os.path.realpath(p))):
            rules += ["Edit(/%s)" % sp, "Edit(/%s/**)" % sp]
    rules += ["Edit(/%s)" % g for g in wd.globs]
    rules += ["Edit(%s)" % g for g in wd.relative_globs]
    return rules


def instruction_globs(base):
    """The sandbox globs for every instruction file and folder under `base` (an absolute path without glob characters)."""
    out = ["%s/**/%s" % (base, n) for n in INSTRUCTION_FILES]
    for d in INSTRUCTION_DIRS:
        out += ["%s/**/%s" % (base, d), "%s/**/%s/**" % (base, d)]
    return out


def permission_denies(wall):
    rules = []
    for p in wall.deny_write:
        rules += ["Edit(/%s)" % p, "Edit(/%s/**)" % p]
    if wall.write_protections is not None:
        rules += write_deny_rules(wall.write_protections)           # the same list as the sandbox entries, rendered as rules
    else:                                                           # a wall built by hand, without the list
        rules += ["Edit(%s)" % g for g in wall.edit_deny_globs]
        rules += ["Edit(/%s)" % g for g in wall.deny_write_globs]
    for p in (wall.tool_read_denies or wall.deny_read):
        rules += ["Read(/%s)" % p, "Read(/%s/**)" % p]
    return list(dict.fromkeys(rules + bash_deny_rules(wall)))       # the list's paths are also in deny_write: no duplicates


def bash_allow_rules(wall):
    return ['Bash("%s":*)' % p for p in wall.allow_commands]


def bash_deny_rules(wall):
    return ["Bash(%s:*)" % c for c in wall.deny_commands]


def check_docs(root):
    """W18: the prose describing the deny list must mention every category the generator emits."""
    root = Path(root)
    problems = []
    try:
        design = (root / "design" / "DESIGN.md").read_text()
        spec = (root / "specs" / "02a-policy-claude-root.md").read_text()
        formats = (root / "specs" / "formats.md").read_text()
    except OSError as e:
        return ["cannot read %s" % e.filename]
    for cat, (d_phrase, s_phrase) in sorted(CATEGORY_DOCS.items()):
        if d_phrase not in design:
            problems.append("DESIGN.md does not mention %r (deny category %s)" % (d_phrase, cat))
        if s_phrase not in spec:
            problems.append("specs/02a-policy-claude-root.md does not mention %r (deny category %s)" % (s_phrase, cat))
    if "generated" not in formats:
        problems.append("specs/formats.md must say the deny list is generated, not restate it")
    return problems
