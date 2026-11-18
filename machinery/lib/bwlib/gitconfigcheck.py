"""The repo-local git configuration, checked for the keys that run code or send credentials (cold review round 3, M5).

A session that can write `.git/config` (it is not an `Edit` target of any older wall) plants `core.hooksPath`, `core.fsmonitor`,
`core.sshCommand`, an `alias.*` that starts with `!`, an `include`, or its own `credential.*` helper, and the next git command the
PERSON runs executes it or hands it the token. The write is now denied (policy.GIT_INTERNALS); this module is the second layer: it
READS the file and names every such key that is not one this project sets itself. It never runs git (no process, no hook).

What is expected, and so accepted: `core.hooksPath` (checked elsewhere against the main repo's hooks), `user.*`, `remote.*`,
`branch.*`, `core.*` housekeeping, and the one credential setup the owner made for the isolated `gh` folder:
`credential.https://github.com.helper` equal to an empty value and then
`!GH_CONFIG_DIR=<the recorded gh_config_dir> <gh> auth git-credential`. Anything else under `credential.*` is a problem.
"""
import os
import re
from pathlib import Path

DANGEROUS_CORE = ("fsmonitor", "sshcommand", "gitproxy", "askpass", "editor", "pager")
HELPER = re.compile(r"^!GH_CONFIG_DIR=[\"']?(?P<dir>[^\"'!;&|`$<>]+?)[\"']? (?:\S*/)?gh auth git-credential$")


def git_dir(repo):
    """The real git directory of a working tree (a `.git` folder, or the `gitdir:` a linked worktree points at; for a linked
    worktree the shared config lives in its `commondir`). None when there is none."""
    g = Path(repo) / ".git"
    try:
        if g.is_dir():
            return g
        if g.is_file():
            text = g.read_text().strip()
            if text.startswith("gitdir:"):
                d = Path(text[7:].strip())
                if not d.is_absolute():
                    d = Path(repo) / d
                cd = d / "commondir"
                if cd.is_file():
                    c = Path(cd.read_text().strip())
                    return c if c.is_absolute() else (d / c)
                return d
    except OSError:
        return None
    return None


def parse(text):
    """[(key, value)] from a git config file: `section.subsection.key` with the section and key lower-cased and the subsection
    as written. A key without `=` is a boolean true (value "")."""
    out, section = [], None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        m = re.match(r'^\[\s*([A-Za-z0-9.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]\s*(.*)$', line)
        if m:
            section = m.group(1).lower() + ("." + m.group(2) if m.group(2) is not None else "")
            line = m.group(3).strip()
            if not line:
                continue
        if section is None:
            continue
        k, eq, v = line.partition("=")
        out.append(("%s.%s" % (section, k.strip().lower()), v.strip() if eq else ""))
    return out


def problems(repo, gh_config_dir=None):
    """Plain-language problems with a repo's local config; [] when it holds nothing that runs code or sends credentials."""
    d = git_dir(repo)
    if d is None or not (d / "config").is_file():
        return []
    try:
        entries = parse((d / "config").read_text(errors="replace"))
    except OSError:
        return ["the repo-local git config in %s cannot be read" % Path(repo).name]
    out, helpers = [], {}
    for key, val in entries:
        low = key.lower()
        if low.startswith("core.") and low[5:] in DANGEROUS_CORE:
            out.append("core.%s is set in %s (it runs a program the next time git is used)" % (low[5:], Path(repo).name))
        elif low.startswith("alias."):
            out.append("an alias (%s) is set in %s" % (key.split(".", 1)[1], Path(repo).name))
        elif low.startswith(("include.", "includeif.")):
            out.append("an include of another git config is set in %s" % Path(repo).name)
        elif low.startswith(("filter.", "diff.", "merge.", "mergetool.", "difftool.")) and low.rsplit(".", 1)[-1] in (
                "process", "clean", "smudge", "external", "driver", "cmd", "textconv"):
            out.append("a program hook (%s) is set in %s" % (low.rsplit(".", 1)[-1], Path(repo).name))
        elif low.startswith("credential."):
            helpers.setdefault(low, []).append(val)
        elif low == "core.hookspath":
            pass                                         # compared with the main repo's hooks by the doctor
    for key, vals in helpers.items():
        if key != "credential.https://github.com.helper":
            out.append("credential setting %s is not the project's own in %s" % (key, Path(repo).name))
            continue
        extra = [v for v in vals if v != ""]
        ok = len(extra) <= 1 and all(
            (m := HELPER.match(v)) is not None and (gh_config_dir is None or os.path.realpath(m.group("dir")) == os.path.realpath(gh_config_dir))
            for v in extra)
        if not ok:
            out.append("the credential helper in %s is not the project's isolated `gh` helper" % Path(repo).name)
    return out
