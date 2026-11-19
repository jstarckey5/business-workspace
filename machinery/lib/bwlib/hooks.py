"""The agent hooks built in spec 04b: UserPromptSubmit (warn only) and Stop (block, with a ceiling). The PostToolUse
fence is spec 07a; the git hooks (pre-commit, pre-merge-commit, pre-push) are shell wrappers over `eng`.

Rules this module keeps (ADR 0003, blueprint 7; the per-event table is docs/hooks.md):
 - A hook NEVER prints an `allow` decision (a printed allow is honoured even if the hook then fails) and never `ask`:
   it prints a warning (`systemMessage`, shown to the person, not given to the model), a `block` decision (Stop only) or
   nothing. A test scans the scripts for any other decision.
 - Every entry point catches EVERYTHING. Crash policy is per event: UserPromptSubmit logs and continues (exit 0, no
   output); Stop exits 0 and writes a BLOCKED record (exit 2 on Stop made a session loop, V:R4, and an uncaught Python
   exception is exit 1). The generated command also ends in `|| exit 0` because python exits 2 when it cannot open the
   script, and exit 2 on these events has effects other than on PreToolUse (ADR 0003 N4).
 - Hooks are not a boundary and fail open on a timeout; the wall (profile, deny rules, sandbox) carries the guarantees.
 - The prompt hook's message says only "a restricted identifier": never which one, never which room.
 - CR-23: the Stop hook (the only blocking one) and the permission-mode warning are for a client room only; an open session's settings
   carry the prompt hook alone (bwlib/claude_adapter.py), and the mode warning stays quiet unless the session is a room.
Spec 05a extends this, additively: UserPromptSubmit may also add a fenced first-guess basket from the context shop as
`additionalContext` (bwlib/ctxhook.py; silent for a request that is not about the workspace, and a crash in the basket
code is logged while the warning above still goes out). It adds no decision of any kind. (The `SessionStart` epoch hook and
the ledger were removed in handoff WP4: no dedupe, no epoch.)
The PLAIN-tab hook (handoff group C, D-E; `run_plain`, `machinery/hooks/prompt_ctx.py`, installed by the generated PROJECT settings
file, `bwlib/projectsettings.py`): the same `UserPromptSubmit` event for a session nobody launched. It adds ONLY the shop's basket
(no identifier warning, no permission-mode warning: outside a client room neither applies), takes its universe from the working
folder (bwlib/ctxhook.plain_context), is silent for a launched session (the launcher's own hook serves it) and for a room or the
sealed repo, and fails open on everything (log and continue, exit 0, no output). Its marker is `ContextShop fired`.
Marker: when BW_HOOK_MARKER names a file, each hook appends "<event> fired" to it (what `eng doctor` proves the hook
with). The marker changes nothing else.
"""
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

from . import clock

BLOCK_LIMIT = 2
SESSION = re.compile(r"[A-Za-z0-9_-]{1,64}")
IDENT_MIN = 5          # a squashed alias shorter than this matches innocent text; single short words are review-only
MAX_PROMPT = 200_000
EVENTS = ("UserPromptSubmit", "Stop")


def hook_dir(state_dir):
    return Path(state_dir) / "hooks"


def _private_dir(d):
    old = os.umask(0o077)
    try:
        d.mkdir(parents=True, exist_ok=True)
    finally:
        os.umask(old)
    os.chmod(d, 0o700)


def _append(state_dir, name, rec):
    """Append one typed JSON line to <state>/hooks/<name>. Never raises."""
    try:
        d = hook_dir(state_dir)
        _private_dir(d)
        fd = os.open(str(d / name), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
    except Exception:
        pass


def blocked_record(state_dir, event, code, error=None):
    """The BLOCKED record: a hook that could not do its job says so here (typed fields only: no prompt, no path)."""
    rec = {"event": event, "at": clock.now_iso(), "code": code}
    if error:
        rec["error"] = type(error).__name__
    _append(state_dir, "blocked.jsonl", rec)


def mark(event, environ=None):
    path = (environ if environ is not None else os.environ).get("BW_HOOK_MARKER")
    if path:
        try:
            with open(path, "a") as fh:
                fh.write("%s fired\n" % event)
        except OSError:
            pass


def _squash(text):
    t = unicodedata.normalize("NFKD", text)
    t = "".join(c for c in t if unicodedata.category(c) not in ("Cf", "Mn", "Mc", "Me"))
    return "".join(c for c in t.casefold() if c.isalnum())


def find_identifier(prompt, names):
    """True when the prompt contains a restricted name. Matches over squashed characters (separators, case, accents,
    zero-width characters removed), so `A c m e` and `ACME-Corp` are caught; an accident catcher, not a boundary."""
    hay = _squash(prompt[:MAX_PROMPT])
    for n in names:
        s = _squash(n)
        if len(s) >= IDENT_MIN and s in hay:
            return True
    return False


# ------------------------------------------------------------------------------------------------ the two events

def prompt_warn(event, names_fn, mode_check=True):
    """UserPromptSubmit: warn only. Returns the JSON object to print, or None. `mode_check` is False outside a client room (CR-23): an
    open session has no `dontAsk` mode to warn about."""
    msgs = []
    prompt = event.get("prompt")
    if isinstance(prompt, str) and prompt:
        try:
            if find_identifier(prompt, names_fn()):
                msgs.append("This prompt seems to contain a restricted identifier. Nothing was blocked; check it before "
                            "anything goes further.")
        except Exception:
            msgs.append("Restricted identifiers could not be checked here, so this prompt was not screened. Next: eng doctor")
    mode = event.get("permission_mode")
    if mode_check and isinstance(mode, str) and mode != "dontAsk":
        msgs.append("The permission mode is not dontAsk, so this session is not as locked as designed. Next: close it and "
                    "start it again with eng open.")
    return {"systemMessage": " ".join(msgs)} if msgs else None


def _count_file(state_dir, session):
    return hook_dir(state_dir) / ("stop-%s.count" % session)


def stop_guard(event, state_dir, problems_fn):
    """Stop: block "done" while the records in the working folder do not validate, at most BLOCK_LIMIT times per
    session and never when the harness says the stop hook is already active. `problems_fn(cwd)` returns the number of
    blocking validation errors (0 when the folder is not a client-room container, CR-23)."""
    if event.get("stop_hook_active") is True:
        return None
    session = event.get("session_id")
    if not isinstance(session, str) or not SESSION.fullmatch(session):
        session = "unknown"
    cwd = event.get("cwd")
    if not isinstance(cwd, str) or not cwd.startswith("/"):
        return None
    n = problems_fn(cwd)
    if not n:
        return None
    f = _count_file(state_dir, session)
    try:
        used = int(f.read_text().strip())
    except (OSError, ValueError):
        used = 0
    if used >= BLOCK_LIMIT:
        return None
    _private_dir(hook_dir(state_dir))
    f.write_text(str(used + 1))
    return {"decision": "block",
            "reason": "The records here have %d validation error(s). Run engctl validate, fix what it lists, then finish." % n}


def _validation_errors(cwd):
    from . import container, records
    try:
        info = container.read(cwd)
    except container.ContainerError:
        return 0
    if info.kind != "room":      # CR-23: the Stop guard is for a client room alone (the CRM and outreach are open work)
        return 0
    return len([p for p in records.validate(cwd, info.kind) if p.level == "error" and p.blocks])


def _names():
    from . import identifiers, paths, tools
    root = paths.tool_root()
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
    except (ValueError, OSError):
        cfg = {}
    return identifiers.provider(root, cfg)()


def _in_room(event, state):
    """Is this prompt in a client room (CR-23: the permission-mode warning is for a room only)? The launcher's own session record
    when there is one (found by process ancestry, never the payload); else, for a start by hand, whether the payload's folder or one
    above it is marked as a room. An open session, or anything that cannot be told, is not a room: no warning."""
    from . import container, ctxhook
    rec = ctxhook.resolve_session(state)
    if rec is not None:
        return rec.get("profile") == "room"
    cwd = event.get("cwd")
    if not isinstance(cwd, str) or not cwd.startswith("/"):
        return False
    d = Path(cwd)
    for _ in range(12):
        try:
            if container.marker_kind(d) == "room":
                return True
        except container.ContainerError:
            pass
        if d.parent == d:
            break
        d = d.parent
    return False


def _context(event, state):
    """The context shop's first-guess basket for this prompt (spec 05a), or None."""
    from . import ctxhook, paths
    return ctxhook.prompt_context(event, state, paths.tool_root())


def _with_context(out, event, state, context_fn):
    """Add the shop's basket as `additionalContext` to the warning (if any). A crash in the basket code is logged and the
    warning still goes out; a basket that is not non-empty text is dropped."""
    try:
        text = context_fn(event, state)
    except BaseException as e:
        _append(state, "errors.jsonl", {"event": "UserPromptSubmit", "at": clock.now_iso(), "error": type(e).__name__,
                                        "part": "context"})
        return out
    if isinstance(text, str) and text:
        out = dict(out or {})
        out["hookSpecificOutput"] = {"hookEventName": "UserPromptSubmit", "additionalContext": text}
    return out


def run(event_name, stdin_text, *, state_dir=None, names_fn=None, problems_fn=None, environ=None, context_fn=None, room_fn=None):
    """The whole of one hook: returns (exit code, text to print). NEVER raises and NEVER returns 2."""
    from . import paths
    try:
        mark(event_name, environ)
        state = state_dir if state_dir is not None else paths.state_dir()
        try:
            event = json.loads(stdin_text) if stdin_text and stdin_text.strip() else {}
            if not isinstance(event, dict):
                raise ValueError("event is not an object")
            if event_name == "UserPromptSubmit":
                try:
                    in_room = bool((room_fn or _in_room)(event, state))
                except BaseException:
                    in_room = False        # cannot tell: say nothing about the mode rather than warn every open session
                out = _with_context(prompt_warn(event, names_fn or _names, in_room), event, state, context_fn or _context)
            elif event_name == "Stop":
                out = stop_guard(event, state, problems_fn or _validation_errors)
            else:
                return 0, ""
        except BaseException as e:   # the per-event crash policy
            if event_name == "Stop":
                blocked_record(state, event_name, "internal-error", e)
            else:
                _append(state, "errors.jsonl", {"event": event_name, "at": clock.now_iso(), "error": type(e).__name__})
            return 0, ""
        return 0, (json.dumps(out) + "\n") if out else ""
    except BaseException:
        return 0, ""


PLAIN_EVENT = "ContextShop"


def _plain_context(event, state):
    from . import ctxhook, paths
    return ctxhook.plain_context(event, state, paths.tool_root())


def run_plain(stdin_text, *, state_dir=None, environ=None, context_fn=None):
    """The whole of the plain-tab hook: returns (exit code, text to print). NEVER raises and NEVER returns 2; a crash is logged
    (type name only) and the prompt goes on untouched."""
    from . import paths
    try:
        mark(PLAIN_EVENT, environ)
        state = state_dir if state_dir is not None else paths.state_dir()
        try:
            event = json.loads(stdin_text) if stdin_text and stdin_text.strip() else {}
            if not isinstance(event, dict):
                raise ValueError("event is not an object")
            out = _with_context(None, event, state, context_fn or _plain_context)
        except BaseException as e:
            _append(state, "errors.jsonl", {"event": PLAIN_EVENT, "at": clock.now_iso(), "error": type(e).__name__})
            return 0, ""
        return 0, (json.dumps(out) + "\n") if out else ""
    except BaseException:
        return 0, ""


def main_plain(stdin=None, stdout=None):
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    try:
        text = stdin.read()
    except BaseException:
        text = ""
    code, out = run_plain(text)
    try:
        if out:
            stdout.write(out)
            stdout.flush()
    except BaseException:
        pass
    return code


def main(event_name, stdin=None, stdout=None):
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    try:
        text = stdin.read()
    except BaseException:
        text = ""
    code, out = run(event_name, text)
    try:
        if out:
            stdout.write(out)
            stdout.flush()
    except BaseException:
        pass
    return code
