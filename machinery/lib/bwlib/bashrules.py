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

Round 3 of the cold review (follow-up PR): a free or admin session works FROM the repo root, so every rule above also has its
root-relative spelling (`relative_read_rules`, `relative_writer_rules`: `pieces/clients`, `machinery/`, ` docs/` after a command
word, ...); credential stores also have their bare-name and `"$HOME"/...` spellings (`credential_name_rules`); the writer list
gained `perl`, `patch`, `tar`, `git apply|checkout|restore`, `curl -o`, `wget -O`, and `sed` only counts as a writer with `-i`
(`sed -n 1,40p` reads). A `cp` or `mv` that merely READS a protected path is still refused (a glob cannot tell the source from
the destination); read with `cat` or the Read tool instead. `network_rules` denies `git push`, `gh` and their absolute spellings
for the profiles that are not meant to push (`bw-push` stays reachable by its quoted absolute path).
"""
# the left side of a writer rule `Bash(<left> *<path>*)`: a command that writes (or edits in place, or fetches into) a path
WRITERS = ("rm", "mv", "cp", "tee", "touch", "mkdir", "ln", "chmod", "truncate", "dd", "install", "rsync", "perl", "patch", "tar",
           "git apply", "git checkout", "git restore", "sed* -i*", "sed* --in-place*", "curl* -o", "curl* --output",
           "wget* -O", "wget* --output-document")
# the commonest of them, for the root-relative spellings (a rule per name and writer would be too many)
COMMON_WRITERS = ("rm", "mv", "cp", "tee", "touch", "mkdir", "ln", "perl", "sed* -i*", "git checkout", "git restore")
# credential stores in the home folder: distinctive enough to be refused as a bare name (`cat id_x` after `cd ~/.ssh` has no
# path, but `cd .ssh`, `cat ~/.ssh/...`, `cat "$HOME"/.ssh/...` all name it)
CRED_BARE_NAMES = (".ssh", ".aws", ".netrc", ".npmrc", ".git-credentials", ".gnupg", ".kube", ".docker", ".azure",
                   ".bash_history", ".zsh_history", ".python_history", ".config/gcloud", ".config/gh", "Library/Keychains")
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
            out += ["~" + rel, "$HOME" + rel, "${HOME}" + rel, '"$HOME"' + rel, '"${HOME}"' + rel]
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
            rules.append("Bash(*tee *%s*)" % s)           # `... | tee <path>`
    for n in instruction_names:
        for w in WRITERS:
            rules.append("Bash(%s *%s*)" % (w, n))
        rules.append("Bash(*>*%s*)" % n)
    return list(dict.fromkeys(rules)), unsafe


def _rel(path, root):
    r = str(root).rstrip("/")
    return path[len(r) + 1:] if r and path.startswith(r + "/") else None


def relative_read_rules(paths, root, room_id_pattern=None):
    """Root-relative substring rules for read-protected paths under `root` (`pieces/clients`, `pieces/business/...`), plus, for a
    path whose last part is an opaque room id, the bare id (`rm_0002`: a relative `../rm_0002/notes.md` from a sibling room names
    it). A free or admin session works from the root, so the absolute spelling alone is the less likely one."""
    rules = []
    for rel in _minimal([r for r in (_rel(p, root) for p in paths) if r]):
        if _BAD & set(rel):
            continue
        rules.append("Bash(*%s*)" % rel)
    if room_id_pattern is not None:
        for p in paths:
            base = p.rsplit("/", 1)[-1]
            if room_id_pattern.match(base) and not (_BAD & set(base)):
                rules.append("Bash(*%s*)" % base)
    return list(dict.fromkeys(rules))


def relative_writer_rules(paths, root):
    """Root-relative writer rules for control-plane paths under `root`. A name with a slash, or one of the distinctive top-level
    folders, is a plain substring (`machinery/`, `brain/policy`); a generic top-level name (`docs`, `tests`, `design`, `specs`,
    `README.md`) only counts right after a command word or `./`, so `pieces/outreach/docs` is not caught."""
    rules = []
    distinct = ("machinery", ".githooks", "spikes", "brain")
    rels = _minimal([r for r in (_rel(p, root) for p in paths) if r and not (_BAD & set(r))])
    for rel in rels:
        if "/" in rel or rel in distinct:
            for w in WRITERS:
                rules.append("Bash(%s *%s*)" % (w, rel.rstrip("/")))
            rules.append("Bash(*>*%s*)" % rel.rstrip("/"))
            continue
        for w in COMMON_WRITERS:
            rules.append("Bash(%s* %s*)" % (w, rel))
            rules.append("Bash(%s* ./%s*)" % (w, rel))
        for form in ("*> %s*", "*>%s*", "*> ./%s*", "*>./%s*"):
            rules.append("Bash(%s)" % (form % rel))
    return list(dict.fromkeys(rules))


def credential_name_rules(home_rels):
    """Bare-name substring rules for credential stores under the home (`.ssh`, `.aws`, `.config/gh`, ...): `cd ~ && cat .ssh/id`
    names no path a rule could match, but it names the store. `home_rels` are the stores' paths relative to the home."""
    out = []
    for rel in home_rels:
        if rel in CRED_BARE_NAMES and not (_BAD & set(rel)):
            out.append("Bash(*%s*)" % rel)
    return out


def network_rules():
    """The commands that send work out under the person's token: `git push` in every spelling (`git -C <dir> push`, an absolute
    git), and every `gh`. Under the rules-only wall a plain `git push` would authenticate as the owner through the repo-local
    credential helper; the one door is `bw-push` (its quoted absolute path is not matched by any of these)."""
    return ["Bash(git push:*)", "Bash(git -C * push*)", "Bash(git -c * push*)", "Bash(git --git-dir=* push*)",
            "Bash(*/git push*)", "Bash(*/git -C * push*)", 'Bash(*/git" push*)', 'Bash(*/git" -C * push*)',
            "Bash(env git push*)", "Bash(command git push*)", "Bash(gh:*)", "Bash(*/gh *)", "Bash(*/gh)",
            'Bash(*/gh" *)', "Bash(env gh*)", "Bash(command gh*)"]


GIT_CONFIG_KEYS = ("hookspath", "hooksPath", "fsmonitor", "sshcommand", "sshCommand", "gitproxy", "askpass", "alias.", "credential",
                   "include", "core.pager", "core.editor")


def git_config_rules():
    """`git config` naming a key that runs code or sends credentials (the same keys `gitconfigcheck` looks for), with and without
    `-C <dir>`. Reading the config (`git config --list`, `--get user.name`) is not matched."""
    out = []
    for k in GIT_CONFIG_KEYS:
        out += ["Bash(git config*%s*)" % k, "Bash(git -C * config*%s*)" % k, "Bash(*/git config*%s*)" % k]
    return out
