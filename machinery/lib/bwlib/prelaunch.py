"""Pre-launch checks: run BEFORE any agent process exists (T17a). Fail closed, name the problem, say what to do.

A planted `.claude/settings.json` runs hooks at launch (spike 01a item 5), so the whole `.claude/` directory of
the target (and of its enclosing git root) must hold only the committed template settings and the generated skills,
`.codex` and `.mcp.json` must not exist, `.agents` must hold only the generated skills, and the generated `AGENTS.md` and
`CLAUDE.md` of a piece must be byte-identical to what the generator makes. A client room's `.claude/settings.json` is its static
settings (`roomsettings`, in the baseline); its machine-only `settings.local.json` may hold deny rules and nothing else. The generated set is the one `eng brain skills`
writes (spec 02b); a planted skill is model-visible text, so anything else under `.claude/skills` or `.agents/skills` is refused.

`generated` is a callable `locate(directory) -> {relative path: bytes} | None` (bwlib.controlfiles.tree_locator). Without it
nothing is generated anywhere, so `skills` under `.claude` and any `.agents` are refused, exactly as before spec 02b.
`require` names files that must exist in a generated location (Codex loads only the piece's own AGENTS.md, so for it an
absent one would mean no standing orders at all).
"""
import os
import stat
from pathlib import Path

from . import roomsettings, skillsgen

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


def _skill_problems(d, tree, skip_claude=False):
    """Problems with `.claude/skills` and `.agents/skills` of directory `d` against the generated tree (None: none expected).
    A generated file that is MISSING is not a launch problem (the agent just has fewer skills; `eng audit` reports it): any
    extra file, a changed byte, a symlink or a special file is."""
    exp = tree or {}
    try:
        found = skillsgen.compare_expected(d, exp)
    except (OSError, skillsgen.SkillsGenError) as e:
        return ["the generated skills in %s could not be compared (%s).%s" % (d.name, type(e).__name__, NEXT_GEN)]
    return ["%s in %s: %s.%s" % (line.split(": ", 1)[0], d.name, line.split(": ", 1)[1], NEXT_GEN) for line in found
            if not line.endswith(": missing") and not line.endswith(": missing (not generated)")
            and not (skip_claude and line.startswith(skillsgen.CLAUDE_DIR + "/"))]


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


NEXT_ROOM = (" Next: restore it with `git checkout -- .claude`, or refresh the room's baseline with `eng admin "
             "room-baseline` (an admin step); a room's `.claude/` is exactly the committed baseline and nothing else.")


def _baseline_found(claude):
    """({relative path: bytes}, problems) for everything under a room's `.claude/`: plain files and plain directories only."""
    found, problems = {}, []

    def walk(base, rel):
        try:
            names = sorted(os.listdir(base))
        except OSError:
            problems.append("a folder inside .claude cannot be read")
            return
        for n in names:
            p = base / n
            r = "%s/%s" % (rel, n) if rel else n
            try:
                st = os.lstat(p)
            except OSError:
                problems.append("an entry inside .claude cannot be inspected")
                continue
            if stat.S_ISLNK(st.st_mode):
                problems.append("a symlink inside .claude")
            elif stat.S_ISDIR(st.st_mode):
                walk(p, r)
            elif stat.S_ISREG(st.st_mode) and st.st_nlink == 1:
                try:
                    found[r] = p.read_bytes()
                except OSError:
                    problems.append("a file inside .claude cannot be read")
            else:
                problems.append("a special file or hardlink inside .claude")
    walk(claude, "")
    return found, problems


def _check_baseline(d, claude, expected):
    found, problems = _baseline_found(claude)
    out = ["%s in %s.%s" % (p, d.name, NEXT_ROOM) for p in problems]
    if roomsettings.LOCAL in found and roomsettings.LOCAL not in expected:
        # the machine's own deny-only rules (`roomsettings`): accepted when they can only restrict, anything else is refused
        bad = roomsettings.local_problems(found.pop(roomsettings.LOCAL))
        out += ["%s in %s is not a deny-only rules file (%s).%s" % (roomsettings.LOCAL, d.name, bad[0], NEXT_ROOM)] if bad else []
    changed = sum(1 for k, v in expected.items() if k in found and found[k] != v)
    missing = sum(1 for k in expected if k not in found)
    extra = sum(1 for k in found if k not in expected)
    if changed or missing or extra:
        out.append(".claude in %s differs from the room baseline (%d changed, %d missing, %d unexpected).%s"
                   % (d.name, changed, missing, extra, NEXT_ROOM))
    return out


NEXT_ROOM_FILES = " Next: restore it with `eng admin room-baseline --to <the room folder>` (an admin step)."


def _check_room_files(d, room_files):
    """A room's own AGENTS.md and CLAUDE.md (the client rules, CR-25) are trusted instruction text: when present they must be
    the room template's bytes. An absent one is allowed (a room made before CR-25: the clients piece's file carries the same
    rules; `eng admin room-baseline` adds them)."""
    out = []
    for name, want in sorted(room_files.items()):
        f = d / name
        if not os.path.lexists(f):
            continue
        st = os.lstat(f)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            out.append("%s in %s is a symlink or not a plain file.%s" % (name, d.name, NEXT_ROOM_FILES))
        elif f.read_bytes() != want:
            out.append("%s in %s is the room's own instruction file and it differs from the room template.%s"
                       % (name, d.name, NEXT_ROOM_FILES))
    return out


def _check_one(d, template_bytes, tree, require, expected=None, project_bytes=None):
    out = []
    for name in (".codex", ".mcp.json"):
        if os.path.lexists(d / name):
            out.append("%s exists in %s; a model session must not start with it.%s" % (name, d.name, NEXT))
    c = d / ".claude"
    if os.path.lexists(c):
        st = os.lstat(c)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            out.append(".claude in %s is a symlink or not a directory.%s" % (d.name, NEXT))
        elif expected is not None:
            out += _check_baseline(d, c, expected)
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
                elif sf.read_bytes() != template_bytes and (project_bytes is None or sf.read_bytes() != project_bytes):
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
        # a room's `.claude/` (skills included) is judged against its committed baseline above, not against the generated set
        out += _skill_problems(d, tree, skip_claude=expected is not None)
    if tree is not None:
        out += _check_files(d, tree, require)
    return out


def check_dir(target, template_file, generated=None, require=(), expected=None, project_settings=None, room_files=None):
    """Problems with the launch directory and its enclosing directories up to the git root. `expected` (a room's committed
    baseline, `roomkit.baseline_files`) is the exact content the LAUNCH directory's `.claude/` must have; every enclosing
    directory still holds at most the plain template (and the generated skills of a generated location). `project_settings`
    (the text `projectsettings.render` makes for this machine, handoff group C) is the one other `settings.json` that is accepted
    in a non-room directory: the plain-tab context-shop hook; a room's `.claude/` is judged against its baseline and never
    carries it. `room_files`
    ({name: bytes}, `roomkit.room_instruction_files`) are the bytes the LAUNCH directory's own AGENTS.md and CLAUDE.md must
    have when they exist (a room, CR-25)."""
    target = Path(target)
    if not target.is_dir():
        return ["the launch directory does not exist. Next: create it or check the room id."]
    template_bytes = Path(template_file).read_bytes()
    project_bytes = project_settings.encode() if isinstance(project_settings, str) else None
    stop = _git_root(target)
    dirs, d = [target], target
    while stop is not None and d != stop:
        d = d.parent
        dirs.append(d)
    problems = []
    for i, x in enumerate(dirs):
        try:
            tree = generated(x) if generated is not None else None
        except Exception as e:                       # a locator that cannot generate must refuse, never wave through
            problems.append("the generated files for %s cannot be regenerated (%s).%s" % (x.name, e, NEXT_GEN))
            continue
        # `require` binds the launch directory's own git root (the piece); a room folder inside it needs nothing
        problems += _check_one(x, template_bytes, tree, require if x == stop else (), expected if i == 0 else None, project_bytes)
        if i == 0 and room_files:
            problems += _check_room_files(x, room_files)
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
