"""The room kit (spec 07a): the skeleton of a client room and the committed `.claude/` BASELINE it carries.

The baseline is `.claude/settings.json` (the committed generic template, byte for byte) plus one explicit-only playbook per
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

from . import brainfiles, records, skillsgen

TEMPLATE = Path("machinery") / "templates" / "claude-project-settings.json"
ROOM_TEMPLATE = Path("machinery") / "templates" / "room"
ROOM_FILES = {"README.md": "README.md", ".gitignore": "gitignore"}
CLIENTS_TAG = "clients"
EXTRA_DIRS = ("records/client-events", "inputs/diagrams", "inputs/summaries", "deliverables", "options")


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
        tpl = brainfiles.read_text(Path(root) / TEMPLATE).encode("utf-8")
    except brainfiles.BrainFileError:
        raise KitError("the committed settings template is missing (machinery/templates/claude-project-settings.json)") from None
    files = {"settings.json": tpl}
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


def place_baseline(root, room):
    """Make `<room>/.claude` equal to the baseline: write what is wanted, remove everything else under it (symlinks are
    unlinked, never followed). Idempotent. A symlinked `.claude` is refused."""
    room = Path(room)
    claude = room / ".claude"
    want = baseline_files(root)
    _plain_dir(claude)
    for dirpath, dirnames, filenames in os.walk(claude, topdown=False, followlinks=False):
        for fn in filenames:
            p = Path(dirpath) / fn
            if str(p.relative_to(claude)) not in want:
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
