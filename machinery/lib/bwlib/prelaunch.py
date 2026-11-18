"""Pre-launch checks: run BEFORE any agent process exists (T17a). Fail closed, name the problem, say what to do.

A planted `.claude/settings.json` runs hooks at launch (spike 01a item 5), so the whole `.claude/` directory of
the target (and of its enclosing git root) must hold only the committed template settings and the generated skills,
`.codex` and `.mcp.json` must not exist, `.agents` must hold only the generated skills, and the generated `AGENTS.md` and
`CLAUDE.md` of a piece must be byte-identical to what the generator makes. The generated set is the one `eng brain skills`
writes (spec 02b); a planted skill is model-visible text, so anything else under `.claude/skills` or `.agents/skills` is refused.

`generated` is a callable `locate(directory) -> {relative path: bytes} | None` (bwlib.controlfiles.tree_locator). Without it
nothing is generated anywhere, so `skills` under `.claude` and any `.agents` are refused, exactly as before spec 02b.
`require` names files that must exist in a generated location (Codex loads only the piece's own AGENTS.md, so for it an
absent one would mean no standing orders at all).
"""
import os
import stat
from pathlib import Path

from . import skillsgen

NEXT = " Next: remove it, or restore it with `git checkout -- .claude` (the template is machinery/templates/claude-project-settings.json)."
NEXT_GEN = " Next: ./machinery/bin/eng brain skills --write (it regenerates the per-piece files and skills), then retry."
CLAUDE_ALLOWED = ("settings.json",)
GENERATED_ALLOWED = ("skills",)
GENERATED_FILES = ("AGENTS.md", "CLAUDE.md")


def _git_root(start):
    d = Path(start)
    while True:
        if os.path.lexists(d / ".git"):
            return d
        if d.parent == d:
            return None
        d = d.parent


def _plain_dir(p):
    st = os.lstat(p)
    return stat.S_ISDIR(st.st_mode)


def _skill_problems(d, tree):
    """Problems with `.claude/skills` and `.agents/skills` of directory `d` against the generated tree (None: none expected).
    A generated file that is MISSING is not a launch problem (the agent just has fewer skills; `eng audit` reports it): any
    extra file, a changed byte, a symlink or a special file is."""
    exp = tree or {}
    try:
        found = skillsgen.compare_expected(d, exp)
    except (OSError, skillsgen.SkillsGenError) as e:
        return ["the generated skills in %s could not be compared (%s).%s" % (d.name, type(e).__name__, NEXT_GEN)]
    return ["%s in %s: %s.%s" % (line.split(": ", 1)[0], d.name, line.split(": ", 1)[1], NEXT_GEN) for line in found
            if not line.endswith(": missing") and not line.endswith(": missing (not generated)")]


def _check_files(d, tree, require):
    out = []
    for name in GENERATED_FILES:
        want = tree.get(name)
        f = d / name
        if want is None:
            continue
        if not os.path.lexists(f):
            if name in require:
                out.append("%s is missing in %s, so the agent would load no standing orders from this piece.%s" % (name, d.name, NEXT_GEN))
            continue
        st = os.lstat(f)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            out.append("%s in %s is a symlink or not a plain file.%s" % (name, d.name, NEXT_GEN))
        elif f.read_bytes() != want:
            out.append("%s in %s differs from the generated file.%s" % (name, d.name, NEXT_GEN))
    return out


def _check_one(d, template_bytes, tree, require):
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
            allowed = CLAUDE_ALLOWED + (GENERATED_ALLOWED if tree is not None else ())
            odd = [n for n in names if n not in allowed]
            if odd:
                out.append(".claude in %s holds files other than settings.json and the generated skills (found %d unexpected "
                           "entries).%s" % (d.name, len(odd), NEXT))
            sf = c / "settings.json"
            if "settings.json" in names:
                sst = os.lstat(sf)
                if stat.S_ISLNK(sst.st_mode) or not stat.S_ISREG(sst.st_mode):
                    out.append(".claude/settings.json in %s is a symlink or not a regular file.%s" % (d.name, NEXT))
                elif sf.read_bytes() != template_bytes:
                    out.append(".claude/settings.json in %s differs from the template.%s" % (d.name, NEXT))
    a = d / ".agents"
    if os.path.lexists(a):
        st = os.lstat(a)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            out.append(".agents in %s is a symlink or not a directory.%s" % (d.name, NEXT_GEN))
        else:
            odd = [n for n in os.listdir(a) if n not in (GENERATED_ALLOWED if tree is not None else ())]
            if odd:
                out.append(".agents in %s holds entries other than the generated skills (found %d).%s" % (d.name, len(odd), NEXT_GEN))
    if not any("symlink or not a directory" in p for p in out):          # a link is already refused above
        out += _skill_problems(d, tree)
    if tree is not None:
        out += _check_files(d, tree, require)
    return out


def check_dir(target, template_file, generated=None, require=()):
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
        try:
            tree = generated(x) if generated is not None else None
        except Exception as e:                       # a locator that cannot generate must refuse, never wave through
            problems.append("the generated files for %s cannot be regenerated (%s).%s" % (x.name, e, NEXT_GEN))
            continue
        # `require` binds the launch directory's own git root (the piece); a room folder inside it needs nothing
        problems += _check_one(x, template_bytes, tree, require if x == stop else ())
    return problems


def _walk(obj, path=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield path + (k,), v
            yield from _walk(v, path + (k,))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk(v, path + (i,))


def check_settings(settings):
    """Refuse keys that open an escape hatch in a settings dict (generated or project)."""
    out = []
    for path, val in _walk(settings):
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
