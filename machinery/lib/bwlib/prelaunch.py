"""Pre-launch checks: run BEFORE any agent process exists (T17a). Fail closed, name the problem, say what to do.

A planted `.claude/settings.json` runs hooks at launch (spike 01a item 5), so the whole `.claude/` directory of
the target (and of its enclosing git root) must equal the committed template byte for byte, `.codex` and
`.mcp.json` must not exist, and the generated settings must not enable any escape hatch.
"""
import os
import stat
from pathlib import Path

NEXT = " Next: remove it, or restore it with `git checkout -- .claude` (the template is machinery/templates/claude-project-settings.json)."


def _git_root(start):
    d = Path(start)
    while True:
        if os.path.lexists(d / ".git"):
            return d
        if d.parent == d:
            return None
        d = d.parent


def _check_one(d, template_bytes):
    out = []
    for name in (".codex", ".mcp.json"):
        if os.path.lexists(d / name):
            out.append("%s exists in %s; a model session must not start with it.%s" % (name, d.name, NEXT))
    c = d / ".claude"
    if os.path.lexists(c):
        st = os.lstat(c)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            out.append(".claude in %s is a symlink or not a directory.%s" % (d.name, NEXT))
        else:
            names = sorted(os.listdir(c))
            if names != ["settings.json"]:
                out.append(".claude in %s holds files other than settings.json (found %d entries).%s" % (d.name, len(names), NEXT))
            sf = c / "settings.json"
            if "settings.json" in names:
                sst = os.lstat(sf)
                if stat.S_ISLNK(sst.st_mode) or not stat.S_ISREG(sst.st_mode):
                    out.append(".claude/settings.json in %s is a symlink or not a regular file.%s" % (d.name, NEXT))
                elif sf.read_bytes() != template_bytes:
                    out.append(".claude/settings.json in %s differs from the template.%s" % (d.name, NEXT))
    return out


def check_dir(target, template_file):
    target = Path(target)
    if not target.is_dir():
        return ["the launch directory does not exist. Next: create it or check the room id."]
    template_bytes = Path(template_file).read_bytes()
    stop = _git_root(target)
    dirs, d = [target], target
    while stop is not None and d != stop:
        d = d.parent
        dirs.append(d)
    problems = []
    for x in dirs:
        problems += _check_one(x, template_bytes)
    return problems


def _walk(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path + (k,), v
            yield from _walk(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, path + (i,))


def check_settings(settings, approved_hooks=None):
    """Refuse keys that open an escape hatch in a settings dict (generated or project). Hooks are refused unless they are
    EXACTLY `approved_hooks` (the dict `claude_adapter.hook_settings` generated for this launch, spec 04b) and that dict is
    itself in the verified form: a hook from any other source, or any alteration of one, is a refusal."""
    from . import claude_adapter
    out = []
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    if hooks:
        if approved_hooks is None:
            out.append("settings define hooks; hooks come only from the per-launch generator (spec 04b)")
        elif hooks != approved_hooks:
            out.append("settings define hooks that are not the approved ones")
        else:
            out += claude_adapter.hooks_problems(hooks)
    rest = {k: v for k, v in settings.items() if k != "hooks"} if isinstance(settings, dict) else settings
    for path, val in _walk(rest):
        key = path[-1]
        if key == "excludedCommands":
            out.append("settings contain excludedCommands (commands that run outside the sandbox)")
        elif key == "allowedDomains":
            out.append("settings contain network.allowedDomains")
        elif key == "allowUnsandboxedCommands" and val is not False:
            out.append("settings allow unsandboxed commands")
        elif key == "enabled" and path[:-1] == ("sandbox",) and val is not True:
            out.append("settings turn the sandbox off")
        elif key == "hooks" and val:
            out.append("settings define hooks; hooks come only from the approved template (spec 04b)")
    return out
