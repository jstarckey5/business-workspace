"""Claude Code adapter: renders the neutral wall as --settings JSON and a launch argv.

Forms are the ones spikes 01a verified on 2.1.287 (ADR 0002, 0006): `--setting-sources project` only, an absolute
`--settings` file, `--strict-mcp-config` with an empty `--mcp-config`, explicit `--tools=<csv>`, `--add-dir=<abs>`,
`--append-system-prompt-file`, `--permission-mode dontAsk`. NEVER a bare `Read`/`Edit`/`Write`/`Bash` allow rule
(a bare allow lifts the working-directory confinement). The first prompt carries an opaque room id at most.

CR-23 (owner decision of 2026-11-18): security applies to client rooms only. The `room` profile is generated as described above. Every
other profile (free, crm, drafting, research, admin) is an OPEN working context: `render_open` gives it no `dontAsk` mode, no allow
list, no command-name deny rule, no sandbox and no blocking hook, and `build_argv` starts it with no `--permission-mode` and with the
user's own settings as well as the project's. Only the `room` profile keeps `--setting-sources project` and `--permission-mode
dontAsk`. (The path rules for B', credentials and the control plane are a separate change, handoff items 1, 3 and 4.)

The enforcement layer is the wall's `enforce` (CR-20, owner decision of 2026-11-17): `rules` (every profile's default) renders deny
rules and hooks and NO `sandbox` key; `os` also renders the sandbox (kept, opt-in). Under `rules` there is no sandbox to auto-allow
commands, so a profile that had `bash_auto_allow` (free, admin) gets one `Bash(*)` allow with every deny rule in front of it.
"""
import os
import re
from pathlib import Path

from . import policy

SETTING_SOURCES = "project"                      # a client room: the project layer only
OPEN_SETTING_SOURCES = "user,project"            # CR-23: an open session is a normal tab, the person's own settings apply too
MAX_PROMPT = 300


class AdapterError(ValueError):
    pass


# The agent hooks of spec 04b (the commit and push hooks are shell scripts in .githooks). Generated here, into the
# per-launch settings file ONLY: never a hook entry in a committed `.claude/settings.json` (the wall is not installed in
# the builder's own folder), and the pre-launch check refuses any other hook source. Form (ADR 0003 R5, N4, N5): every
# path quoted, absolute interpreter, `-I`, and `|| exit 0` because python exits 2 when it cannot open its script and
# exit 2 on these events has effects other than on PreToolUse.
HOOK_EVENTS = {"UserPromptSubmit": ("prompt_warn.py", 5), "Stop": ("stop_guard.py", 10)}
# CR-23: the Stop hook BLOCKS "done", so it is installed in a client room only; an open session gets the warn-only prompt hook (it also
# carries the context shop's basket) and nothing that can stop or refuse anything.
OPEN_HOOK_EVENTS = ("UserPromptSubmit",)
HOOK_COMMAND = re.compile(r'^"(/[^"\n\0]+)" -I "(/[^"\n\0]+)" \|\| exit 0$')


def is_room(profile_or_wall):
    """True for the one profile that is held by rules: `room` (a profile name or a `policy.Wall`)."""
    return getattr(profile_or_wall, "profile", profile_or_wall) == "room"


def hook_settings(python, root, profile="room"):
    """The `hooks` object for the generated settings: {event: [{"hooks": [{"type", "command", "timeout"}]}]}. A client room gets every
    hook of HOOK_EVENTS; any other profile gets the warn-only ones (OPEN_HOOK_EVENTS). An unknown profile is refused."""
    for label, p in (("interpreter", python), ("root", root)):
        if not isinstance(p, (str, Path)) or not str(p).startswith("/") or any(c in str(p) for c in '"\n\0'):
            raise AdapterError("the hook %s must be an absolute path without quotes or line breaks" % label)
    if profile not in policy.PROFILES:
        raise AdapterError("no hooks are defined for profile %r" % (profile,))
    out = {}
    for event, (script, timeout) in HOOK_EVENTS.items():
        if not is_room(profile) and event not in OPEN_HOOK_EVENTS:
            continue
        path = str(Path(root) / "machinery" / "hooks" / script)
        out[event] = [{"hooks": [{"type": "command", "command": '"%s" -I "%s" || exit 0' % (python, path),
                                  "timeout": timeout}]}]
    return out


def hooks_problems(hooks):
    """Problems with a `hooks` object that does not have exactly the shape `hook_settings` makes."""
    if not isinstance(hooks, dict) or not hooks:
        return ["hooks must be a non-empty object"]
    out = []
    for event, entries in hooks.items():
        if event not in HOOK_EVENTS:
            out.append("a hook for an event that is not approved")
            continue
        ok = (isinstance(entries, list) and len(entries) == 1 and isinstance(entries[0], dict) and set(entries[0]) == {"hooks"}
              and isinstance(entries[0]["hooks"], list) and len(entries[0]["hooks"]) == 1)
        if not ok:
            out.append("the %s hook has an unexpected shape" % event)
            continue
        h = entries[0]["hooks"][0]
        if (not isinstance(h, dict) or set(h) != {"type", "command", "timeout"} or h["type"] != "command"
                or not isinstance(h["command"], str) or not HOOK_COMMAND.match(h["command"])):
            out.append("the %s hook command is not in the verified quoted absolute form" % event)
    return out


def build_settings(wall, cwd, root=None, hooks=None):
    """The per-launch settings object. A client room: `wall.enforce` picks the renderer (CR-20): `rules` (the default) or `os`. Any
    other profile is an open context (CR-23): `render_open`, whatever `enforce` says (there is no OS layer of ours outside a room)."""
    if not is_room(wall):
        return render_open(wall, cwd, hooks)
    if wall.enforce == "os":
        return render_os(wall, cwd, hooks)
    return render_rules(wall, cwd, hooks)


def render_os(wall, cwd, hooks=None):
    """The sandbox renderer, kept as it was (opt-in, `enforce: os`): the sandbox is on and carries the read and write denies (the
    globs for nested instruction files are matched by the sandbox's own path matcher). Golden file test:
    tests/golden/claude-os-settings.json."""
    fs = {"denyRead": list(wall.deny_read), "denyWrite": list(wall.deny_write) + list(wall.deny_write_globs)}
    if wall.allow_read:
        fs["allowRead"] = list(wall.allow_read)
    if wall.allow_write:
        fs["allowWrite"] = list(wall.allow_write)
    allow = list(policy.bash_allow_rules(wall))
    if "Edit" in wall.tools or "Write" in wall.tools:
        allow.append("Edit(/%s/**)" % os.path.normpath(str(cwd)))
    settings = {
        "sandbox": {"enabled": True, "autoAllowBashIfSandboxed": bool(wall.bash_auto_allow),
                    "allowUnsandboxedCommands": False,
                    "filesystem": fs},
        "disableClaudeAiConnectors": True,
        "permissions": {"defaultMode": "dontAsk", "deny": policy.permission_denies_os(wall), "allow": allow},
    }
    if hooks:
        settings["hooks"] = hooks
    return settings


def render_rules(wall, cwd, hooks=None):
    """The rules renderer (the default): permission deny rules (`Read`, `Edit`, `Bash` with absolute paths) and hooks, and NO
    `sandbox` key. There is no sandbox to auto-allow commands, so a profile that was "any command, sandboxed" (free, admin) gets
    one `Bash(*)` allow with every deny rule in front of it (a deny beats an allow); the others list the commands they may run, in
    the quoted form (DESIGN 2.3). The web tools are allowed by name where the profile has web (dontAsk refuses a tool that is not
    allowed)."""
    allow = []
    if wall.bash_auto_allow and "Bash" in wall.tools:
        allow.append("Bash(*)")
    elif "Bash" in wall.tools:
        allow += policy.bash_allow_rules(wall)
    if "Edit" in wall.tools or "Write" in wall.tools:
        allow.append("Edit(/%s/**)" % os.path.normpath(str(cwd)))
    if wall.web == "yes":
        allow += [t for t in ("WebSearch", "WebFetch") if t in wall.tools]
    settings = {
        "disableClaudeAiConnectors": True,
        "permissions": {"defaultMode": "dontAsk", "deny": policy.permission_denies(wall), "allow": allow},
    }
    if hooks:
        settings["hooks"] = hooks
    return settings


def render_open(wall, cwd=None, hooks=None):
    """The settings of an open profile (CR-23: free, crm, drafting, research, admin): connectors off, no `defaultMode`, no `allow`
    list, no command-name deny, no sandbox and no blocking hook. What is left in `permissions.deny` is the PATH rules (B', credentials,
    the sealed repo, the control plane) that handoff items 1, 3 and 4 remove; with no mode set, Claude's own default and the person's
    own settings decide what asks. The deny list is the rules form: no sandbox carries the paths here."""
    settings = {"disableClaudeAiConnectors": True}
    deny = policy.permission_denies(wall)
    if deny:
        settings["permissions"] = {"deny": deny}
    if hooks:
        settings["hooks"] = hooks
    return settings


def _abs(label, p):
    if not isinstance(p, str) or not p.startswith("/") or "\n" in p or "\0" in p:
        raise AdapterError("%s must be an absolute path" % label)
    return p


# an explicit-only playbook is started by its slash command (spec 07a): one leading `/<name>`, then plain words
SLASH_COMMAND = re.compile(r"/[a-z][a-z0-9-]{0,39}(?: [^/@\x00-\x1f\x7f]*)?")


def check_prompt(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        raise AdapterError("the first prompt is empty")
    if len(prompt) > MAX_PROMPT or "\n" in prompt or "@" in prompt or ("/" in prompt and not SLASH_COMMAND.fullmatch(prompt)):
        raise AdapterError("the first prompt must be one short line with no paths (a leading /<playbook> is the one "
                           "exception): it reaches argv, which other processes can read (DESIGN 2.3)")
    return prompt


def build_argv(claude, wall, settings_file, mcp_file, append_file, model, prompt, mode="interactive",
               add_dirs=(), effort=None):
    if mode not in ("interactive", "headless"):
        raise AdapterError("mode must be interactive or headless")
    argv = [_abs("claude", claude)]
    if mode == "headless":
        argv.append("-p")
    argv.append(check_prompt(prompt))  # before any variadic flag
    if mode == "headless":
        argv += ["--output-format", "stream-json", "--verbose", "--no-session-persistence"]
    room = is_room(wall)
    argv += ["--setting-sources", SETTING_SOURCES if room else OPEN_SETTING_SOURCES, "--settings", _abs("settings file", settings_file),
             "--strict-mcp-config", "--mcp-config", _abs("mcp file", mcp_file)]
    if room:                                       # CR-23: only a client room is started under `dontAsk`
        argv += ["--permission-mode", "dontAsk"]
    argv.append("--tools=" + ",".join(wall.tools))
    if model:
        if not re.fullmatch(r"[A-Za-z0-9._\-]+", model):
            raise AdapterError("bad model id")
        argv += ["--model", model]
    if effort:
        if effort not in ("low", "medium", "high", "xhigh", "max"):
            raise AdapterError("bad effort level")
        argv += ["--effort", effort]
    if append_file:
        argv += ["--append-system-prompt-file", _abs("append file", append_file)]
    for d in add_dirs:
        argv.append("--add-dir=" + _abs("add-dir", d))
    return argv
