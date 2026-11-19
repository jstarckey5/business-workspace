"""The room's own STATIC Claude settings (owner decision of 2026-11-18: no terminal lock, a client room is entered by `cd`).

A person (or an agent) can `cd rm_<id> && claude`, or open the room folder in VS Code, and the room's rules and hooks apply
with no `eng open`. Claude Code loads the project settings of the folder it starts in (spike s05a2), so the room carries two
files. Both are generated here, never written by hand.

 * `.claude/settings.json` (COMMITTED, one text for every room and every clone, so one hash in the scan's allow list):
   the template's command denies, `Edit` deny rules for the room's own human-act, machine-written and generated-control
   paths (written `./<path>`, relative to the folder claude starts in, so they hold wherever the repo is cloned), and the
   two room hooks. The hooks (`UserPromptSubmit` warn-only, `Stop` block with a ceiling) use the form below: they look for
   `machinery/hooks/<script>` in the folders above the room (the workspace root holds it) and fail open (`exit 0`) when it
   or a Python 3.13 is not found. No `defaultMode`: a plain `claude` asks the person as usual; `eng open` still starts the
   session under `dontAsk` with its own generated `--settings` file (which carries no hooks: these ones serve both starts).
 * `.claude/settings.local.json` (this machine only, never committed: the room's `.gitignore` names it): the deny rules that
   need an absolute path (other rooms, the sealed registry, `rates.yaml`, the credential folders, the control plane the room
   may not write), rendered from the same wall `eng open` uses. A path outside the room folder cannot be written relative to
   it (a rule cannot climb out of the folder), so these are the machine's. Deny rules only (`local_problems`): a file with
   anything else is refused by the pre-launch check. Written by `eng new` and by `eng admin room-baseline`; `eng new` also
   rewrites the other rooms' copies so they name the new room. A machine that has no copy (a fresh clone) holds the relative
   rules only until it runs `eng admin room-baseline --to <room folder>`.
"""
import json
import os
import re
import stat
from pathlib import Path

from . import policy

SETTINGS = "settings.json"
LOCAL = "settings.local.json"
LOCAL_IGNORE = ".claude/settings.local.json"
TIMEOUTS = {"UserPromptSubmit": 5, "Stop": 10}
SCRIPTS = {"UserPromptSubmit": "prompt_warn.py", "Stop": "stop_guard.py"}
PYTHONS = ("/opt/homebrew/bin/python3.13", "/usr/local/bin/python3.13", "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13",
           "python3.13")
MAX_LOCAL_RULES = 4000
RULE = re.compile(r"^(Read|Edit|Bash)\([^\n\0]*\)$")


class RoomSettingsError(ValueError):
    pass


def hook_command(script):
    """One hook command (fail open): find the workspace root by walking up from the folder claude started in, then run the hook
    script with an isolated Python 3.13. Anything missing is a silent `exit 0`: a hook is not a boundary."""
    probe = "machinery/hooks/%s" % script
    py = " ".join('"%s"' % p for p in PYTHONS)
    return ('d="${CLAUDE_PROJECT_DIR:-$PWD}"; while [ "$d" != / ] && [ ! -f "$d/%s" ]; do d="$(dirname "$d")"; done; '
            '[ -f "$d/%s" ] || exit 0; for p in %s; do command -v "$p" >/dev/null 2>&1 && exec "$p" -I "$d/%s"; done; exit 0'
            % (probe, probe, py, probe))


def hooks():
    return {event: [{"hooks": [{"type": "command", "command": hook_command(SCRIPTS[event]), "timeout": TIMEOUTS[event]}]}]
            for event in sorted(SCRIPTS)}


def hooks_problems(h):
    """Problems with a `hooks` object that is not exactly `hooks()`."""
    return [] if h == hooks() else ["the room's hooks are not the generated ones"]


def in_room_paths():
    """Paths inside a room that a session may not write: human-act records, the machine-written folders and files, the
    generated control files and the markers (the same lists the per-launch wall uses, written relative to the room)."""
    out = list(policy.human_act_dirs("room")) + list(policy.ROOM_MACHINE_WRITTEN) + list(policy.ROOM_MACHINE_WRITTEN_FILES)
    out += list(policy.GENERATED_CONTROL) + [policy.CONTAINER_MARKER] + list(policy.DERIVED_VIEWS) + list(policy.GIT_INTERNALS)
    return list(dict.fromkeys(out))


def committed_dict(template):
    """The committed settings of every room, from the parsed settings template (`machinery/templates/claude-project-settings.json`)."""
    if not isinstance(template, dict):
        raise RoomSettingsError("the settings template is not a JSON object")
    deny = [d for d in (template.get("permissions") or {}).get("deny", []) if isinstance(d, str)]
    for p in in_room_paths():
        deny += ["Edit(./%s)" % p, "Edit(./%s/**)" % p]
    deny += ["Edit(%s)" % g for g in policy.EDIT_DENY_GLOBS]
    deny += ["Bash(*%s*)" % n for n in policy.GIT_NAME_SUBSTRINGS]
    out = {k: v for k, v in template.items() if k != "permissions"}
    out["permissions"] = {"deny": list(dict.fromkeys(deny))}
    out["hooks"] = hooks()
    return out


def committed_text(template_text):
    try:
        template = json.loads(template_text)
    except ValueError:
        raise RoomSettingsError("the settings template is not valid JSON") from None
    return json.dumps(committed_dict(template), indent=1, sort_keys=True) + "\n"


# ------------------------------------------------------------------------------------------------ the local, absolute rules

def local_text(deny):
    return json.dumps({"permissions": {"deny": list(deny)}}, indent=1, sort_keys=True) + "\n"


def local_problems(data):
    """Problems with a `.claude/settings.local.json` of a room (bytes): it may hold deny rules and nothing else, so a planted copy
    can only restrict."""
    try:
        obj = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return ["it is not valid JSON"]
    if not (isinstance(obj, dict) and set(obj) == {"permissions"} and isinstance(obj["permissions"], dict)
            and set(obj["permissions"]) == {"deny"} and isinstance(obj["permissions"]["deny"], list)):
        return ["it holds something other than permissions.deny"]
    deny = obj["permissions"]["deny"]
    if len(deny) > MAX_LOCAL_RULES or not all(isinstance(r, str) and RULE.match(r) for r in deny):
        return ["a deny rule is not a Read, Edit or Bash rule"]
    return []


def local_deny(root, room_dir):
    """The absolute deny rules of the room at `room_dir` on THIS machine: `policy.permission_denies` of the same wall `eng open`
    builds (the room profile, every room of the sealed repo, the real home, config and state folders). Raises
    RoomSettingsError when the wall cannot be built here (no registry, no policy file, a name that is not a room)."""
    from . import jsonio, paths
    root, room_dir = Path(root), Path(room_dir)
    rid, sealed = room_dir.name, room_dir.parent
    try:
        pieces = jsonio.load_json(root / "registry" / "pieces.yaml")
        prof = policy.load_profile(root, "room")
        rooms = sorted(p.name for p in sealed.glob("rm_*") if p.is_dir())
        try:
            from . import tools
            enforce = (tools.read_config(paths.config_dir() / "tools.json") or {}).get("enforce")
        except (ValueError, OSError, ImportError):
            enforce = None
        env = policy.Env(root=root, home=Path(os.path.expanduser("~")), sealed=sealed, config_dir=Path(paths.config_dir()),
                         state_dir=Path(paths.state_dir()), pieces=pieces, rooms=rooms, room=rid, enforce=enforce)
        return policy.permission_denies(policy.generate(prof, env))
    except (policy.PolicyError, ValueError, OSError, KeyError, TypeError) as e:
        raise RoomSettingsError("the room's machine rules could not be built (%s)" % type(e).__name__) from None


def write_local(root, room_dir):
    """Write `<room>/.claude/settings.local.json` for this machine. Returns True when written, False when the wall cannot be built
    here (nothing is touched) or the target is not a plain file. Atomic; never follows a link."""
    room_dir = Path(room_dir)
    try:
        text = local_text(local_deny(root, room_dir))
    except RoomSettingsError:
        return False
    claude = room_dir / ".claude"
    try:
        cst = os.lstat(claude)
        if not stat.S_ISDIR(cst.st_mode):
            return False
        target = claude / LOCAL
        if os.path.lexists(target) and not stat.S_ISREG(os.lstat(target).st_mode):
            return False
        tmp = claude / (".%s.%s.tmp" % (LOCAL, os.urandom(4).hex()))
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "w") as fh:
            fh.write(text)
        os.replace(str(tmp), str(target))
    except OSError:
        return False
    return True


def ensure_ignored(room_dir):
    """The room's `.gitignore` names the local file (idempotent; a room without a plain `.gitignore` is left alone)."""
    f = Path(room_dir) / ".gitignore"
    try:
        st = os.lstat(f)
        if not stat.S_ISREG(st.st_mode):
            return
        text = f.read_text()
        if LOCAL_IGNORE in text.splitlines():
            return
        with open(f, "a") as fh:
            fh.write(("" if text.endswith("\n") or not text else "\n") + LOCAL_IGNORE + "\n")
    except OSError:
        pass


def refresh_all(root, sealed, skip=None):
    """Rewrite the local file of every room of `sealed` that already has one (so each names a newly created room). Best effort."""
    n = 0
    try:
        names = sorted(p.name for p in Path(sealed).glob("rm_*") if p.is_dir() and not p.is_symlink())
    except OSError:
        return 0
    for name in names:
        d = Path(sealed) / name
        if name != skip and os.path.lexists(d / ".claude" / LOCAL) and write_local(root, d):
            n += 1
    return n
