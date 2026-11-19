"""The room kit (spec 07a): the skeleton of a client room and the committed `.claude/` BASELINE it carries.

CR-25: a room also carries its own `AGENTS.md` (the client invariants and the client operating rules, copied byte for byte
from `machinery/templates/room/agents.tmpl`) and a `CLAUDE.md` that imports it. The root AGENTS.md is generic; these rules
live only in client folders and are baked in by `eng new` (`place_instruction_files`; `eng admin room-baseline` refreshes an
older room). The clients piece's generated file carries the same block (`client_rules_block`).

The baseline is `.claude/settings.json` (the room's static settings, `roomsettings.committed_text`: the template's denies, the
room-relative deny rules and the two hooks, so `cd <room> && claude` is held with no `eng open`) plus one explicit-only playbook per
`brain/skills/<name>` whose scope is `piece` and whose tags include `clients`, rendered for Claude (front matter with
`disable-model-invocation: true`). The pre-launch check (`prelaunch.check_dir(..., expected=baseline_files(root))`)
accepts a room's `.claude/` only if it equals this mapping exactly: a planted file, a changed playbook, a symlink or an
extra folder is refused before any agent process starts (T17a; spike 01a item 5: a planted `.claude/settings.json` runs
hooks at launch with no prompt). The bytes of each playbook come from `skillsgen` (spec 02b); this module places them in
the room (a Claude session reads only its launch directory's own `.claude/`, spike 01a item 5).
"""
import os
import stat
from pathlib import Path

from . import brainfiles, records, roomsettings, skillsgen

TEMPLATE = Path("machinery") / "templates" / "claude-project-settings.json"
ROOM_TEMPLATE = Path("machinery") / "templates" / "room"
ROOM_FILES = {"README.md": "README.md", ".gitignore": "gitignore"}
ROOM_AGENTS_TEMPLATE = "agents.tmpl"
ROOM_CLAUDE_MD = "@AGENTS.md\n"
RULES_BEGIN = "<!-- client-rules:begin -->"
RULES_END = "<!-- client-rules:end -->"
INSTRUCTION_FILES = ("AGENTS.md", "CLAUDE.md")
CLIENTS_TAG = "clients"
EXTRA_DIRS = ("inputs/diagrams", "inputs/summaries", "deliverables", "options")


class KitError(ValueError):
    pass


def room_dirs():
    """Every directory a fresh room has, relative to the room (record directories come from the record types so a new
    type cannot be left without its folder)."""
    out = []
    for spec in records.TYPES.values():
        if "room" in spec["kinds"] and spec["dir"] not in out:
            out.append(spec["dir"])
    for d in EXTRA_DIRS:
        if d not in out:
            out.append(d)
    return sorted(out)


def room_files(root):
    """{name in the room: bytes} for the files copied from the room template (README, .gitignore)."""
    base = Path(root) / ROOM_TEMPLATE
    out = {}
    for name, src in ROOM_FILES.items():
        try:
            out[name] = brainfiles.read_text(base / src).encode("utf-8")
        except brainfiles.BrainFileError:
            raise KitError("the room template is incomplete (machinery/templates/room/%s). Next: restore it from git" % src) from None
    return out


def _agents_template(root):
    try:
        return brainfiles.read_text(Path(root) / ROOM_TEMPLATE / ROOM_AGENTS_TEMPLATE)
    except brainfiles.BrainFileError:
        raise KitError("the client rules template is missing (machinery/templates/room/%s). Next: restore it from version "
                       "control" % ROOM_AGENTS_TEMPLATE) from None


def client_rules_block(root):
    """The text between the two marker lines of the room template (one trailing newline per line): the twelve client
    invariants and the client operating rules, as the clients piece's generated file carries them."""
    lines = _agents_template(root).split("\n")
    begins = [i for i, l in enumerate(lines) if l == RULES_BEGIN]
    ends = [i for i, l in enumerate(lines) if l == RULES_END]
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0]:
        raise KitError("machinery/templates/room/%s needs exactly one %s ... %s pair of marker lines"
                       % (ROOM_AGENTS_TEMPLATE, RULES_BEGIN, RULES_END))
    return "".join(l + "\n" for l in lines[begins[0] + 1:ends[0]])


def room_instruction_files(root):
    """{name in the room: bytes} of the room's own instruction files: AGENTS.md (the template, byte for byte) and the
    CLAUDE.md that imports it."""
    text = _agents_template(root)
    client_rules_block(root)                        # a template with broken markers is refused here, not later
    return {"AGENTS.md": text.encode("utf-8"), "CLAUDE.md": ROOM_CLAUDE_MD.encode("utf-8")}


def render_claude_skill(fields, body):
    """One playbook as Claude reads it: explicit-only, nothing model-invocable. Deterministic. The bytes come from the one
    renderer (`skillsgen.render`, spec 02b), so a room's copy and a piece's generated copy of a skill are identical."""
    return skillsgen.render(skillsgen.Source(fields["name"], dict(fields), body), "claude")["SKILL.md"]


def skill_sources(root):
    """[(name, fields, body)] of the playbooks a client room carries, sorted by name."""
    base = Path(root) / "brain" / "skills"
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return []
    out = []
    for name in names:
        folder = base / name
        try:
            st = os.lstat(folder)
        except OSError:
            continue
        if not stat.S_ISDIR(st.st_mode) or name.startswith("."):
            continue
        try:
            fields, body = brainfiles.parse_frontmatter(brainfiles.read_text(folder / "SKILL.md"))
        except brainfiles.BrainFileError:
            continue
        tags = fields.get("tags")
        if (fields.get("invocation") == "explicit" and fields.get("scope") == "piece" and isinstance(tags, list)
                and CLIENTS_TAG in tags and fields.get("name") == name):
            out.append((name, fields, body))
    return out


def baseline_files(root):
    """{path under `.claude/`: bytes} a client room must carry, no more and no less."""
    try:
        tpl = brainfiles.read_text(Path(root) / TEMPLATE)
    except brainfiles.BrainFileError:
        raise KitError("the committed settings template is missing (machinery/templates/claude-project-settings.json)") from None
    try:
        files = {"settings.json": roomsettings.committed_text(tpl).encode("utf-8")}
    except roomsettings.RoomSettingsError as e:
        raise KitError("the room settings cannot be rendered: %s" % e) from None
    for name, fields, body in skill_sources(root):
        files["skills/%s/SKILL.md" % name] = render_claude_skill(fields, body)
    return files


def _plain_dir(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        os.mkdir(path, 0o755)
        return
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise KitError("%s must be a real directory (no symlink)" % Path(path).name)


def _write_file(path, data):
    tmp = "%s.tmp" % path
    try:
        os.unlink(tmp)
    except OSError:
        pass
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def place_instruction_files(root, room):
    """Write the room's AGENTS.md and CLAUDE.md (idempotent). A symlink or a non-file where one belongs is refused, never
    written through."""
    room = Path(room)
    want = room_instruction_files(root)
    for name in want:
        target = room / name
        if os.path.lexists(target) and not stat.S_ISREG(os.lstat(target).st_mode):
            raise KitError("%s must be a plain file in the room (no symlink)" % name)
    for name, data in want.items():
        _write_file(str(room / name), data)


def place_baseline(root, room, local=True):
    """Make `<room>/.claude` equal to the baseline: write what is wanted, remove everything else under it (symlinks are
    unlinked, never followed). Idempotent. A symlinked `.claude` is refused. The machine's own `settings.local.json` (deny rules
    only, `roomsettings`) is the one other plain file kept; with `local` it is (re)written for this machine and the room's
    `.gitignore` is made to name it. Returns True when the local file was written (False: the wall cannot be built here, so the
    room holds the committed relative rules only)."""
    room = Path(room)
    claude = room / ".claude"
    want = baseline_files(root)
    _plain_dir(claude)
    for dirpath, dirnames, filenames in os.walk(claude, topdown=False, followlinks=False):
        for fn in filenames:
            p = Path(dirpath) / fn
            rel = str(p.relative_to(claude))
            if rel == roomsettings.LOCAL and stat.S_ISREG(os.lstat(p).st_mode):
                continue
            if rel not in want:
                os.unlink(p)
        for dn in dirnames:
            p = Path(dirpath) / dn
            if os.path.islink(p):
                os.unlink(p)
            elif not any(w.startswith(str(p.relative_to(claude)) + "/") for w in want):
                try:
                    os.rmdir(p)
                except OSError:
                    pass
    for rel, data in sorted(want.items()):
        cur = claude
        for part in Path(rel).parts[:-1]:
            cur = cur / part
            _plain_dir(cur)
        target = claude / rel
        if os.path.lexists(target) and not stat.S_ISREG(os.lstat(target).st_mode):
            raise KitError("%s is not a plain file" % rel)
        _write_file(str(target), data)
    if not local:
        return False
    roomsettings.ensure_ignored(room)
    return roomsettings.write_local(root, room)
