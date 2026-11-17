"""Claude Code adapter: renders the neutral wall as --settings JSON and a launch argv.

Forms are the ones spikes 01a verified on 2.1.287 (ADR 0002, 0006): `--setting-sources project` only, an absolute
`--settings` file, `--strict-mcp-config` with an empty `--mcp-config`, explicit `--tools=<csv>`, `--add-dir=<abs>`,
`--append-system-prompt-file`, `--permission-mode dontAsk`. NEVER a bare `Read`/`Edit`/`Write`/`Bash` allow rule
(a bare allow lifts the working-directory confinement). The first prompt carries an opaque room id at most.
"""
import os
import re

from . import policy

SETTING_SOURCES = "project"
MAX_PROMPT = 300


class AdapterError(ValueError):
    pass


def build_settings(wall, cwd, root=None):
    fs = {"denyRead": list(wall.deny_read), "denyWrite": list(wall.deny_write)}
    if wall.allow_read:
        fs["allowRead"] = list(wall.allow_read)
    if wall.allow_write:
        fs["allowWrite"] = list(wall.allow_write)
    allow = list(policy.bash_allow_rules(wall))
    if "Edit" in wall.tools or "Write" in wall.tools:
        allow.append("Edit(/%s/**)" % os.path.normpath(str(cwd)))
    return {
        "sandbox": {"enabled": True, "autoAllowBashIfSandboxed": bool(wall.bash_auto_allow),
                    "allowUnsandboxedCommands": False,
                    "filesystem": fs},
        "disableClaudeAiConnectors": True,
        "permissions": {"defaultMode": "dontAsk", "deny": policy.permission_denies(wall), "allow": allow},
    }


def _abs(label, p):
    if not isinstance(p, str) or not p.startswith("/") or "\n" in p or "\0" in p:
        raise AdapterError("%s must be an absolute path" % label)
    return p


def check_prompt(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        raise AdapterError("the first prompt is empty")
    if len(prompt) > MAX_PROMPT or "\n" in prompt or "/" in prompt or "@" in prompt:
        raise AdapterError("the first prompt must be one short line with no paths: it reaches argv, "
                           "which other processes can read (DESIGN 2.3)")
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
    argv += ["--setting-sources", SETTING_SOURCES, "--settings", _abs("settings file", settings_file),
             "--strict-mcp-config", "--mcp-config", _abs("mcp file", mcp_file),
             "--permission-mode", "dontAsk", "--tools=" + ",".join(wall.tools)]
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
