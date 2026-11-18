"""Spec 07d / 02a: `eng doctor --install-wall` (the same code path as `eng admin install-wall`) installs the project wall on the
OWNER's real folder: it writes `.claude/settings.json` from `machinery/templates/claude-project-settings.json`, so a plain
`claude` started in the tree gets the deny rules. Plain starts stay outside every guarantee (DESIGN 2.3); this is the cheap
extra layer for the accident of starting an agent by hand where no launcher ran.

What it refuses, and what it never does:
 - It is a person-only verb: `approve.run_admin` runs the sentinel, the agent-ancestry check and a terminal first, and this module
   asks for a typed confirmation of the content digest. It is never part of a plain `eng doctor`, never run by a hook, a bridge
   or a session, and it installs nothing by default.
 - It refuses inside the builder's checkout: a linked git worktree (every builder worktree is one, and sits under
   `.claude/worktrees/`) and any folder without a plain `.git` directory. It also refuses until the real-data gate is RECORDED:
   `docs/decisions.md` holds a line `Real-data gate: open YYYY-MM-DD` (the 07d record; the last such line wins, so a later
   `Real-data gate: closed ...` line shuts it again). Lines inside a code block are examples, not records. A change to that file is a
   control-plane change the other operator approves, so the record is not one person's say-so.
 - Idempotent: a file equal to the template is a no-op. A different file is described by KEY NAMES only (never a value: it may hold
   a token) and refused unless the owner passes `--replace`.
 - The file is the template byte for byte. A template with a `sandbox` block is refused (the default is `enforce: rules`: a project
   settings file with a sandbox block would turn the OS sandbox on for every launch directory that carries it) and so is one that holds
   a machine path. It is written atomically (a temporary file in `.claude`, then a rename), never through a symlink or a hard link, and
   the other files in `.claude` are left alone. The file stays untracked (`.gitignore`) and the pre-launch baseline check (T17a) accepts
   it and refuses anything else.
Messages name files, keys and rules, never a value.
"""
import datetime
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

import jsonload

TEMPLATE = Path("machinery") / "templates" / "claude-project-settings.json"
TARGET = Path(".claude") / "settings.json"
DECISIONS = Path("docs") / "decisions.md"
MAX_DECISIONS = 2 * 1024 * 1024
MAX_SETTINGS = 64 * 1024
CONFIRM_LEN = 12
GATE_LINE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*)?real-data gate(?::\*\*|\*\*:|:)\s*(?:\*\*)?(open|closed)\s+(\d{4}-\d{2}-\d{2})\b", re.I)
FENCE = re.compile(r"^\s*(```|~~~)")
MACHINE_PATH = re.compile(r"/(?:Users|home|var|private|tmp)/")
NEXT_GATE = ("Next: when the owner has been through docs/checklists/07d.md, add the line `Real-data gate: open YYYY-MM-DD` to "
             "docs/decisions.md (the other operator approves that change), then run eng doctor --install-wall again")
USAGE = "usage: eng doctor --install-wall [--replace]   (the same as eng admin install-wall [--replace])"


class WallError(Exception):
    def __init__(self, msg, code=1):
        super().__init__(msg)
        self.code = code


def _plain_text(path, limit):
    try:
        lst = os.lstat(path)
    except OSError:
        return None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > limit:
        raise WallError("%s must be a plain file of reasonable size (no symlink, no hard link). Next: restore it from git"
                        % Path(path).name)
    try:
        return Path(path).read_bytes()
    except OSError:
        raise WallError("%s cannot be read. Next: eng doctor" % Path(path).name) from None


def gate_state(root):
    """('open'|'closed', 'YYYY-MM-DD') from the LAST valid gate line of docs/decisions.md, or None when there is none. Lines inside
    a fenced code block are examples. A line whose date is not a real date is not a record."""
    try:
        raw = _plain_text(Path(root) / DECISIONS, MAX_DECISIONS)
    except WallError:
        return None
    if raw is None:
        return None
    state, fenced = None, False
    for line in raw.decode("utf-8", "replace").splitlines():
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = GATE_LINE.match(line)
        if not m:
            continue
        try:
            datetime.date.fromisoformat(m.group(2))
        except ValueError:
            continue
        state = (m.group(1).lower(), m.group(2))
    return state


def load_template(root):
    """(bytes, parsed) of the committed template, or a WallError. Refuses a sandbox block and a machine path."""
    raw = _plain_text(Path(root) / TEMPLATE, MAX_SETTINGS)
    if raw is None:
        raise WallError("the committed settings template is missing (%s). Next: restore it from git" % TEMPLATE.as_posix())
    try:
        data = jsonload.load(Path(root) / TEMPLATE)
    except (ValueError, OSError):
        raise WallError("the settings template is not valid JSON (or has a duplicate key). Next: restore it from git") from None
    if not isinstance(data, dict):
        raise WallError("the settings template must be a JSON object. Next: restore it from git")
    found = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "sandbox":
                    found.append("sandbox")
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and MACHINE_PATH.search(o):
            found.append("path")
    walk(data)
    if "sandbox" in found:
        raise WallError("the settings template has a sandbox block: the default is enforce: rules, and a project settings file "
                        "with a sandbox block would turn the OS sandbox on for every folder that carries it. Next: remove it "
                        "from machinery/templates/claude-project-settings.json (an admin change)")
    if "path" in found:
        raise WallError("the settings template holds a machine path: it must be generic. Next: fix "
                        "machinery/templates/claude-project-settings.json (an admin change)")
    return raw, data


def state(root):
    """'not installed' | 'installed' (equals the template) | 'differs'. Never raises."""
    try:
        template, _data = load_template(root)
        have = _plain_text(Path(root) / TARGET, MAX_SETTINGS)
    except WallError:
        return "differs" if os.path.lexists(Path(root) / TARGET) else "not installed"
    if have is None:
        return "not installed"
    return "installed" if have == template else "differs"


def _check_location(root):
    git = Path(root) / ".git"
    try:
        lst = os.lstat(git)
    except OSError:
        raise WallError("install-wall: this folder is not a git checkout. Next: run it in your own clone of the workspace")
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISDIR(lst.st_mode):
        raise WallError("install-wall: this is a linked git worktree (the builder's checkout), not the owner's real folder; the "
                        "wall is never installed here. Next: run it in the primary clone of the workspace, in your own terminal")
    if "/.claude/worktrees/" in os.path.realpath(str(root)).replace(os.sep, "/") + "/":
        raise WallError("install-wall: this folder is under .claude/worktrees (a builder worktree). Next: run it in the primary "
                        "clone of the workspace, in your own terminal")


def _check_gate(root):
    st = gate_state(root)
    if st is None:
        raise WallError("install-wall: the real-data gate is not recorded in docs/decisions.md, so the wall is not installed "
                        "(the building session must be able to write the control plane until then). %s" % NEXT_GATE)
    if st[0] != "open":
        raise WallError("install-wall: the real-data gate is recorded as closed (%s) in docs/decisions.md. %s" % (st[1], NEXT_GATE))


def _inspect_target(root):
    """The existing settings file's bytes (None if absent), after refusing every unsafe shape."""
    claude = Path(root) / ".claude"
    try:
        lst = os.lstat(claude)
    except FileNotFoundError:
        return None
    except OSError:
        raise WallError("install-wall: .claude cannot be read. Next: eng doctor") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISDIR(lst.st_mode):
        raise WallError("install-wall: .claude is a symlink or not a folder, so nothing is written there. Next: remove it "
                        "yourself, then run it again")
    return _plain_text(Path(root) / TARGET, MAX_SETTINGS)


def _describe_difference(have, template_data):
    """Key names only: how the existing file differs from the template, without any value (it may hold a token)."""
    try:
        mine = json.loads(have.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "it is not valid JSON"
    if not isinstance(mine, dict):
        return "it is not a JSON object"
    only_file = sorted(set(mine) - set(template_data))
    only_tpl = sorted(set(template_data) - set(mine))
    changed = sorted(k for k in set(mine) & set(template_data) if mine[k] != template_data[k])
    parts = []
    if only_file:
        parts.append("top-level keys only in the file: %s" % ", ".join(only_file))
    if only_tpl:
        parts.append("top-level keys only in the template: %s" % ", ".join(only_tpl))
    if changed:
        parts.append("top-level keys with other contents: %s" % ", ".join(changed))
    return "; ".join(parts) or "the contents differ only in layout"


def _write(root, data):
    claude = Path(root) / ".claude"
    if not os.path.lexists(claude):
        os.mkdir(claude, 0o755)
    fd, tmp = tempfile.mkstemp(prefix=".settings.json.", dir=str(claude))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp, 0o644)
        os.replace(tmp, str(Path(root) / TARGET))
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def install(argv, deps):
    """Returns the lines to print on success; raises WallError on every refusal (the caller maps the exit code)."""
    if argv not in ([], ["--replace"]):
        raise WallError(USAGE, 2)
    replace = argv == ["--replace"]
    root = Path(deps.root)
    _check_location(root)
    _check_gate(root)
    template, tdata = load_template(root)
    have = _inspect_target(root)
    if have == template:
        return ["install-wall: .claude/settings.json is already installed (equal to the template); nothing changed."]
    if have is not None and not replace:
        raise WallError("install-wall: .claude/settings.json already exists and differs from the template (%s). Nothing was "
                        "changed. Next: read it, and if it should go, run eng doctor --install-wall --replace"
                        % _describe_difference(have, tdata))
    digest = hashlib.sha256(template).hexdigest()
    summary = ("Install the project wall of this folder:\n  file: .claude/settings.json (%d bytes, the committed template)\n  "
               "contents:\n%s\n  sha256:%s\n%s"
               % (len(template), "\n".join("    " + l for l in template.decode("utf-8").splitlines()), digest,
                  "  It REPLACES the existing file.\n" if have is not None else ""))
    from . import terminal
    try:
        tty = deps.open_tty()
    except terminal.TerminalError as e:
        raise WallError("REFUSED: %s" % e, 4) from None
    try:
        tty.say(summary)
        typed = tty.ask("Type the first %d characters of the sha256 above to install: " % CONFIRM_LEN)
    except terminal.TerminalError as e:
        raise WallError("REFUSED: %s" % e, 4) from None
    finally:
        tty.close()
    if not isinstance(typed, str) or len(typed) != CONFIRM_LEN or typed != digest[:CONFIRM_LEN]:
        raise WallError("not confirmed; nothing was changed.", 5)
    again = _inspect_target(root)            # the file may have changed while the owner was reading
    if again != have:
        raise WallError("install-wall: .claude/settings.json changed while you were confirming. Nothing was written. Next: run it again")
    try:
        _write(root, template)
    except OSError as e:
        raise WallError("install-wall: cannot write .claude/settings.json (%s). Next: eng doctor" % (e.strerror or "an operating-system error"))
    return ["install-wall: installed .claude/settings.json (%d bytes). Plain starts in this folder now get the deny rules; sessions "
            "opened by `eng open` carry their own settings." % len(template),
            "Next: eng doctor"]
