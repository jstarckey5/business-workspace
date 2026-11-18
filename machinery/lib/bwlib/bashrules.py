"""Bash deny rules that name a PATH, for the rules-only wall (owner decision of 2026-11-17: no profile keeps the OS sandbox).

Under `enforce: rules` a session is held by `Read` and `Edit` deny rules, hooks and review. The `Read` and `Edit` rules do not
cover a shell, so each protected path is also given a `Bash` deny rule in the one form that a live probe showed to hold
(spec 02a status block, "rules-only live checks"):

  * `Bash(*<path>*)` with the path UNQUOTED (a substring match on the command text) stopped `cat`, `head`, `cd <dir> && cat`,
    the double-quoted AND the single-quoted spelling, in a folder whose path has a space (4 of 4 spellings, and no false stop
    on a sibling folder);
  * `Bash(*"<path>*)` (the opening double quote inside the rule) stopped ONLY the double-quoted spelling: a single-quoted
    `cat` ran. It is not emitted;
  * `Bash(cat "<path>/"*)` (a command-specific form) matched nothing. It is not emitted.

What no such rule stops, by construction (the owner's accepted limit, DESIGN 2.4): a path built at run time (`$(printf ...)`,
a variable, a glob such as `rm_*`), a path reached after a `cd` with a relative spelling, an interpreter that decodes the path
(`python3 -c`), `find -exec`, and a symlink the session made. A rule here is an accident catcher, never a boundary.

Two classes. Paths no command has a reason to mention (the sealed repo, other rooms, credential stores, B' sets, human-act
records, generated control files, git internals, markers and derived views) get the substring rule (`read_rules`: any command
that names them is refused, which also stops a write). Control-plane paths that a session may READ (`machinery`, `brain/policy`,
`docs`, `specs`, ...) get a WRITER rule instead (`cp`, `tee`, `rm`, a redirect, ... naming the path), because a substring rule on
`machinery` would also stop the run of an allowed binary that lives there. Paths that carry a character a rule
cannot hold (`*`, a parenthesis, a double quote, a backslash, a line break) get NO Bash rule and are listed in `unsafe_paths`
so a test and `eng doctor` can say so; their `Read` and `Edit` rules are unchanged.
"""
WRITERS = ("rm", "mv", "cp", "tee", "touch", "mkdir", "ln", "chmod", "truncate", "dd", "install", "rsync", "sed")
# instruction files and folders, wherever they sit: the Edit rules use `**/NAME`, a command rule uses the NAME as a substring
INSTRUCTION_NAMES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "AGENTS.override.md", ".claude", ".codex", ".agents")
_BAD = set('*()"\\\n\0\r')


def safe(path):
    """True when `path` can be written inside a `Bash(...)` rule as it is."""
    return isinstance(path, str) and path.startswith("/") and not (_BAD & set(path))


def _spellings(path, home):
    """The absolute path, and for a path under the home folder the `~` and `$HOME` spellings a shell expands itself."""
    out = [path]
    if home:
        h = str(home).rstrip("/")
        if h and path.startswith(h + "/"):
            rel = path[len(h):]
            out += ["~" + rel, "$HOME" + rel, "${HOME}" + rel]
    return out


def _minimal(paths):
    """Drop a path that lies under another one of the list (the shorter substring already matches it)."""
    keep = []
    for p in sorted(set(paths), key=lambda x: (len(x), x)):
        if not any(p == k or p.startswith(k.rstrip("/") + "/") for k in keep):
            keep.append(p)
    return keep


def read_rules(paths, home=None):
    """([rules], [unsafe paths]) for the paths a session must not read: one substring rule per path and spelling."""
    rules, unsafe = [], []
    for p in _minimal(paths):
        if not safe(p):
            unsafe.append(p)
            continue
        for s in _spellings(p, home):
            rule = "Bash(*%s*)" % s
            if rule not in rules:
                rules.append(rule)
    return rules, unsafe


def writer_rules(paths, home=None, covered_by=(), instruction_names=()):
    """([rules], [unsafe paths]) for control-plane paths a session may READ but not write: each writer command, and a redirect,
    that names the path (a substring rule would also stop the run of an allowed binary that lives under `machinery`). A path
    that a `read_rules` path already covers (`covered_by`) is skipped, and so is one under another listed path."""
    rules, unsafe = [], []
    reads = [c.rstrip("/") for c in covered_by]
    todo = [p for p in paths if not any(p == r or p.startswith(r + "/") for r in reads)]
    for p in _minimal(todo):
        if not safe(p):
            unsafe.append(p)
            continue
        for s in _spellings(p, home):
            for w in WRITERS:
                rules.append("Bash(%s *%s*)" % (w, s))
            rules.append("Bash(*>*%s*)" % s)
    for n in instruction_names:
        for w in WRITERS:
            rules.append("Bash(%s *%s*)" % (w, n))
        rules.append("Bash(*>*%s*)" % n)
    return list(dict.fromkeys(rules)), unsafe
