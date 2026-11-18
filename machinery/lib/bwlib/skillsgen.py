"""Skills generation (spec 02b; DESIGN 5, 14): one source in `brain/skills/`, generated per agent as COPIES (never
symlinks) into `<target>/.claude/skills/` (Claude Code) and `<target>/.agents/skills/` (Codex).

Each agent's copy carries only what that agent needs:
  * Claude: `name`, `description` and, for an explicit-only skill, `disable-model-invocation: true`.
  * Codex:  `name`, `description` and, for an explicit-only skill, `agents/openai.yaml` with
            `policy.allow_implicit_invocation: false`. Never Claude's flag: Codex ignores it (ADR 0007 cx05).
The source-only keys (invocation, read_only, scope, tags, cost_note) stay in `brain/`. A skill's other plain files
(templates, references) are copied verbatim to both agents.

Which skills go where: `scope: root` skills are generated at the main repo root, `scope: piece` skills at each piece repo
(`kind` = "root" | "piece"). `compare` regenerates in memory and diffs against the disk: any difference (a one-byte edit, a
missing or extra file, a symlink in place of a copy) is a failure, and a problem line names the path, never the content.

Nothing here reads outside the source tree and the target it is given.
"""
import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from . import brainfiles, skills

CLAUDE_DIR = ".claude/skills"
CODEX_DIR = ".agents/skills"
SKILL_ROOTS = (CLAUDE_DIR, CODEX_DIR)
KINDS = ("root", "piece")
OPENAI_YAML = b"policy:\n  allow_implicit_invocation: false\n"
OPENAI_YAML_PATH = "agents/openai.yaml"
MAX_FILE = 256 * 1024
MAX_FILES = 200
MAX_DEPTH = 8
MAX_SCAN = 5000
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MARK = "<!-- generated from brain/skills/%s/SKILL.md by `eng brain skills`; do not edit (a check regenerates and compares) -->\n"


class SkillsGenError(ValueError):
    pass


@dataclass
class Source:
    name: str
    fields: dict
    body: str
    extras: dict = field(default_factory=dict)       # relative path (posix) -> bytes

    @property
    def explicit(self):
        return self.fields["invocation"] == "explicit"


def _extras(folder):
    out, count = {}, 0
    for dirpath, dirnames, filenames in os.walk(folder, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d != "__pycache__")
        for d in list(dirnames):
            if os.path.islink(os.path.join(dirpath, d)):
                raise SkillsGenError("%s: a symlinked folder inside a skill is not copied" % folder.name)
        for fn in sorted(filenames):
            full = Path(dirpath) / fn
            rel = full.relative_to(folder).as_posix()
            if rel == "SKILL.md" or fn.startswith("."):
                continue
            lst = os.lstat(full)
            if not stat.S_ISREG(lst.st_mode):
                raise SkillsGenError("%s: %s is not a plain file" % (folder.name, rel))
            if lst.st_size > MAX_FILE:
                raise SkillsGenError("%s: %s is larger than %d bytes" % (folder.name, rel, MAX_FILE))
            parts = rel.split("/")
            if len(parts) > MAX_DEPTH or not all(PART.fullmatch(p) for p in parts):
                raise SkillsGenError("%s: %s has a name that is not a plain relative path" % (folder.name, rel))
            if rel.lower() in ("skill.md", OPENAI_YAML_PATH):
                raise SkillsGenError("%s: %s would shadow a generated file" % (folder.name, rel))
            count += 1
            if count > MAX_FILES:
                raise SkillsGenError("%s: more than %d extra files" % (folder.name, MAX_FILES))
            out[rel] = full.read_bytes()
    return out


def load_sources(root):
    """Every skill source, validated by the brain's own checks first (an invalid source generates nothing)."""
    root = Path(root)
    bad = [i for i in skills.check(root) if i.level == "fail"]
    if bad:
        raise SkillsGenError("brain/skills is invalid, so nothing is generated: " + "; ".join(
            "%s: %s" % (i.where, i.message) for i in bad[:5]))
    out = []
    for folder in skills._folders(root):
        try:
            fields, body = brainfiles.parse_frontmatter(brainfiles.read_text(folder / "SKILL.md"))
        except brainfiles.BrainFileError as e:
            raise SkillsGenError("brain/skills/%s: %s" % (folder.name, e)) from None
        out.append(Source(folder.name, fields, body, _extras(folder)))
    return out


def _front(src, agent):
    lines = ["---", "name: %s" % src.name, "description: %s" % json.dumps(src.fields["description"])]
    if agent == "claude" and src.explicit:
        lines.append("disable-model-invocation: true")
    return "\n".join(lines) + "\n---\n"


def render(src, agent):
    """{relative path inside the skill folder: bytes} for one skill and one agent."""
    if agent not in ("claude", "codex"):
        raise SkillsGenError("unknown agent %r" % agent)
    files = {"SKILL.md": (_front(src, agent) + MARK % src.name + src.body).encode("utf-8")}
    files.update(src.extras)
    if agent == "codex" and src.explicit:
        files[OPENAI_YAML_PATH] = OPENAI_YAML
    return files


def expected(root, kind):
    """{path relative to the target: bytes} of every generated skill file of `kind` (both agents)."""
    if kind not in KINDS:
        raise SkillsGenError("kind must be one of %s" % ", ".join(KINDS))
    out = {}
    for src in load_sources(root):
        if src.fields["scope"] != kind:
            continue
        for agent, base in (("claude", CLAUDE_DIR), ("codex", CODEX_DIR)):
            for rel, data in render(src, agent).items():
                out["%s/%s/%s" % (base, src.name, rel)] = data
    return out


def model_visible(root, kind):
    return sorted(s.name for s in load_sources(root) if s.fields["scope"] == kind and not s.explicit)


def explicit_only(root, kind):
    return sorted(s.name for s in load_sources(root) if s.fields["scope"] == kind and s.explicit)


# ----------------------------------------------------------------------------------------------- reading the disk
_SYMLINK, _SPECIAL, _OVERSIZE = object(), object(), object()


def _scan(base, rel="", depth=0, budget=None):
    """{rel path: bytes | marker} of everything under base/rel. Never follows a symlink; bounded."""
    budget = budget if budget is not None else [MAX_SCAN]
    out = {}
    full = os.path.join(base, rel) if rel else base
    try:
        entries = sorted(os.scandir(full), key=lambda e: e.name)
    except OSError:
        return out
    for e in entries:
        budget[0] -= 1
        if budget[0] < 0:
            out["(too many entries)"] = _SPECIAL
            return out
        r = "%s/%s" % (rel, e.name) if rel else e.name
        if e.is_symlink():
            out[r] = _SYMLINK
        elif e.is_dir(follow_symlinks=False):
            if depth >= MAX_DEPTH:
                out[r] = _SPECIAL
            else:
                out.update(_scan(base, r, depth + 1, budget))
        elif e.is_file(follow_symlinks=False):
            out[r] = _OVERSIZE if e.stat(follow_symlinks=False).st_size > MAX_FILE else Path(e.path).read_bytes()
        else:
            out[r] = _SPECIAL
    return out


def _lexists(p):
    return os.path.lexists(p)


def _plain_dir(p):
    try:
        st = os.lstat(p)
    except OSError:
        return None
    return stat.S_ISDIR(st.st_mode)


def _guard_parents(target):
    """Refuse a symlink or a non-directory at `.claude`, `.agents` or the skills roots (writing through one could
    land outside the target)."""
    problems = []
    for sub in (".claude", ".agents", CLAUDE_DIR, CODEX_DIR):
        p = Path(target) / sub
        if _lexists(p) and not _plain_dir(p):
            problems.append("%s: is a symlink or not a directory" % sub)
    return problems


def compare(root, target, kind, exp=None):
    """Problem lines (empty when the target's generated skills equal a fresh regeneration)."""
    return compare_expected(target, expected(root, kind) if exp is None else exp)


def compare_expected(target, exp):
    """Like `compare`, against an expected dict already in hand (keys outside the two skill roots are ignored, so a whole
    generated tree, AGENTS.md and CLAUDE.md included, may be passed)."""
    target = Path(target)
    problems = _guard_parents(target)
    if problems:
        return problems
    for base in SKILL_ROOTS:
        want = {p[len(base) + 1:]: d for p, d in exp.items() if p.startswith(base + "/")}
        have = _scan(str(target / base)) if _lexists(target / base) else None
        if have is None:
            if want:
                problems.append("%s: missing (not generated)" % base)
            continue
        for rel in sorted(set(want) | set(have)):
            path = "%s/%s" % (base, rel)
            if rel not in have:
                problems.append("%s: missing" % path)
            elif have[rel] is _SYMLINK:
                problems.append("%s: is a symlink, not a copy" % path)
            elif have[rel] is _SPECIAL or have[rel] is _OVERSIZE:
                problems.append("%s: is not a plain file of a sensible size" % path)
            elif rel not in want:
                problems.append("%s: unexpected file (not in the generated set)" % path)
            elif have[rel] != want[rel]:
                problems.append("%s: differs from the generated copy" % path)
    return problems


# ----------------------------------------------------------------------------------------------- writing
def _write_file(path, data):
    path = Path(path)
    try:
        if os.path.lexists(path) and stat.S_ISREG(os.lstat(path).st_mode) and path.read_bytes() == data:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp-gen")
    if os.path.lexists(tmp):
        os.unlink(tmp)
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return True


def _remove_unexpected(base_abs, want_rels):
    """Delete everything under base_abs that is not an expected file or a directory on the way to one."""
    keep_dirs = {""}
    for rel in want_rels:
        parts = rel.split("/")
        keep_dirs.update("/".join(parts[:i]) for i in range(1, len(parts)))
    for dirpath, dirnames, filenames in os.walk(base_abs, topdown=False, followlinks=False):
        reldir = os.path.relpath(dirpath, base_abs)
        reldir = "" if reldir == "." else reldir.replace(os.sep, "/")
        for fn in filenames:
            rel = "%s/%s" % (reldir, fn) if reldir else fn
            if rel not in want_rels:
                os.unlink(os.path.join(dirpath, fn))
        for dn in dirnames:
            full = os.path.join(dirpath, dn)
            rel = "%s/%s" % (reldir, dn) if reldir else dn
            if os.path.islink(full):
                os.unlink(full)
            elif rel not in keep_dirs:
                try:
                    os.rmdir(full)
                except OSError:
                    pass


def write(root, target, kind):
    """Make `<target>/.claude/skills` and `<target>/.agents/skills` equal the generated set. Returns the relative paths
    of the files the generated set holds. Refuses a symlink where a directory belongs."""
    exp = expected(root, kind)
    target = Path(target)
    problems = _guard_parents(target)
    if problems:
        raise SkillsGenError("; ".join(problems))
    for base in SKILL_ROOTS:
        want = {p[len(base) + 1:]: d for p, d in exp.items() if p.startswith(base + "/")}
        base_abs = target / base
        if _lexists(base_abs):
            _remove_unexpected(str(base_abs), set(want))
        for rel, data in want.items():
            _write_file(base_abs / rel, data)
        if not want:
            for d in (base_abs, base_abs.parent):
                try:
                    os.rmdir(d)
                except OSError:
                    pass
    return sorted(exp)
