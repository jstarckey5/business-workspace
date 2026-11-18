"""Codex adapter (spec 02b): renders the neutral wall (bwlib/policy.py Wall) as a Codex config (TOML), a launch argv and a
clean environment. It plugs into the launch function (bwlib/launch.py) behind the same pin, pre-launch, concurrency and
tmp rules as the Claude adapter, and behind a stricter gate: Codex is `open-pieces-only`.

EVERYTHING Codex-specific here is data about codex-cli 0.169.0, tagged in FACTS:
  [V-local]    seen on this build without a model call: `codex debug prompt-input`, `codex features list`, `codex sandbox`
               (ADR 0007, spikes/codex/results, and tests/integration/test_codex_adapter_live.py);
  [R]          reported by the binary's own help text or sample config, not exercised;
  [unverified] needs a real agent session (docs/checklists/01b.md). No model call is made by this module or its tests.

What the adapter does:
  * the filesystem wall as a `[permissions.bw.filesystem]` table on a `:minimal` base with the system tool directory listed
    back: `none` for every denied read, `read` for every write-only deny inside the tree, `write` for the working directory
    and a per-launch temp directory, and `none` for `/tmp`, `/private/tmp`, `/var/tmp` and `/private/var/tmp` (`:minimal`
    leaves all four readable AND writable, so one session could leave data for the next);
  * `approval_policy = "never"` (a refusal is returned to the model, never escalated: Claude's `dontAsk`), no subagent tools
    (`[agents] enabled = false`), no bundled skills, apps, plugins, browser, computer use or memories;
  * a per-launch CODEX_HOME (minimal config, an `auth.json` PLACEHOLDER created 0600 in the denied state directory) and a clean
    per-launch HOME, because `$HOME/.agents/skills` survives a fresh CODEX_HOME (ADR 0007 cx08);
  * an environment built from scratch: no real home, no CODEX_HOME, no credential variable.
What it refuses: the sealed `room` profile (Codex is `open-pieces-only`), any launch directory that has the sealed repo under
it or is inside it, headless use (O-3 is unanswered) and a prompt that is not one short line with no path.
What it cannot do, declared in `declared_gaps`: a command allowlist, glob write-denies for nested instruction files, a read
fence for tool output, and a verified history containment.
Nothing here reads or lists `~/.codex`, `~/.claude`, `~/.config`, `~/.ssh` or a keychain: it builds path strings.
"""
import os
import re
import stat
from pathlib import Path

import tomlw

from . import claude_adapter, policy
from .claude_adapter import AdapterError

VERIFIED_BUILD = "codex-cli 0.169.0"
PROFILE_NAME = "bw"
OPEN_PROFILES = ("free", "research", "crm", "drafting", "admin")
SYSTEM_TOOL_PREFIXES = ("/opt/homebrew", "/usr/local")
TMP_DIRS = ("/tmp", "/private/tmp", "/var/tmp", "/private/var/tmp")
DISABLED_FEATURES = ("apps", "plugins", "browser_use", "computer_use", "remote_plugin")
ENV_ALLOW = ("PATH", "USER", "LOGNAME", "SHELL", "TERM", "COLORTERM", "LANG")
SPAWN_TOOLS = ("spawn_agent", "list_agents", "send_message", "followup_task", "wait_agent", "interrupt_agent")
EXPECTED_TOOLS = frozenset({"exec", "wait", "request_user_input", "request_user_input_async", "sleep"})
SKILL_NAME = re.compile(r"[a-z][a-z0-9-]{1,40}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_STRICT = {"none": 3, "read": 2, "write": 1}
# nested instruction files are listed one by one for the directories that exist at launch (see `build_permissions`); a tree with
# more directories than this is refused, because a half-protected tree is worse than a clear "start it in a smaller folder"
MAX_NESTED_DIRS = 300

OPEN_PIECES_ONLY_REASONS = (
    "no read fence: no known Codex hook can rewrite a tool result (T29), the likeliest permanent blocker "
    "(docs/checklists/01b.md item 1)",
    "the removal of the subagent spawn tools (`[agents] enabled = false`) was seen only in the model-visible input, not in "
    "a real session (item 2)",
    "history and session files under CODEX_HOME are not shown to be contained or purgeable (item 4)",
    "the filesystem deny, the zero-connector tool list and the skill list are not yet confirmed in a real session, and the "
    "owner has not recorded them (items 6 to 9)",
    "spec 02c has written no `sealed-ok` verdict for this build",
)

# (tag, fact). V-local = seen on codex-cli 0.169.0 without a model call; R = from the binary's help or sample config;
# unverified = needs a real agent session (the checklist item or the owner is named).
FACTS = (
    ("V-local", "`-c agents.enabled=false` removes the six spawn and messaging tools and the multi-agent prompt block from the "
                "model-visible input (`debug prompt-input`); `features.multi_agent*` alone does not (ADR 0007 cx10)."),
    ("V-local", "`[skills.bundled] enabled = false` removes the four bundled skills from the model-visible list (cx05); "
                "`agents/openai.yaml` `allow_implicit_invocation: false` hides a skill from the model and Claude's flag does not (cx05)."),
    ("V-local", "A `default_permissions` profile overrides `sandbox_mode`: the rendered permissions text says `workspace-write` "
                "with the profile's write path as the writable root whatever `sandbox_mode` says, and `approval_policy = never` "
                "renders as 'Approval policy is currently never' (this build, `debug prompt-input`)."),
    ("V-local", "A config that defines `[permissions]` profiles without `default_permissions`, a `default_permissions` without the "
                "table, a bad mode or a relative path is a startup ERROR, not a silent default; an unknown top-level key is "
                "silently ignored (`--strict-config` is refused by the local commands), so each key is checked by its EFFECT."),
    ("V-local", "Codex reads AGENTS.md THROUGH the permission profile: a start directory the profile does not grant fails the start "
                "('failed to load AGENTS.md instructions ... Operation not permitted') instead of dropping the file. That is why the "
                "launch directory is a `write` entry, and why a session started at the root with a piece profile cannot start."),
    ("V-local", "A `read` entry GRANTS read where nothing else does, and inside a `write` parent it makes the path read-only (also a "
                "path that does not exist yet: `mkdir approvals` and a touch inside it are refused). So the generated table lists a "
                "write-protected path only inside a writable root and grants nothing of the main repo to a piece session."),
    ("V-local", "A plain `codex sandbox` without `-P` still applies `default_permissions` from the config home, so a control run "
                "needs an empty CODEX_HOME; without any profile the default sandbox reads everything and (no profile, no config) is "
                "read-only for writes."),
    ("V-local", "Under `:minimal` neither the home directory nor CODEX_HOME is readable even without a `none` entry, but `/tmp`, "
                "`/var/tmp` and their `/private` spellings are readable AND writable; a `none` entry on each denies both, and a "
                "`write` entry for a per-launch directory under a `none` parent is writable while its siblings are not."),
    ("V-local", "A command run under `codex sandbox` with a profile has no network (`CODEX_SANDBOX_NETWORK_DISABLED=1`; a socket "
                "connect to a local listener fails with PermissionError), and the environment's TMPDIR reaches the command."),
    ("V-local", "`$HOME/.agents/skills` survives a per-launch CODEX_HOME, so the launcher gives a clean HOME too (cx08); a project "
                "`.codex/config.toml` loads only if that exact path is trusted in the user-level config (cx09), so no trust entry is written."),
    ("V-local", "The interactive `codex` command has no `-P/--permission-profile` flag in 0.169.0 (only `codex sandbox` has): the profile "
                "is chosen by `default_permissions` in the per-launch config and repeated as `-c default_permissions=\"bw\"`."),
    ("R", "The binary's help lists `--no-daemon`, `--strict-config`, `-a/--ask-for-approval never` and `-c key=value` for the session."),
    ("unverified", "That `--strict-config` is accepted with a profile config in a real session and does not reject a key this adapter "
                   "writes (the owner's first session passes it; docs/checklists/01b.md steps 8.2 and 9.4)."),
    ("unverified", "That `web_search = \"disabled\"` removes the hosted web search tool: it is not in the local tool list at all, so "
                   "only a real session (checklist item 8) can show it."),
    ("unverified", "That an `auth.json` holding `{}` is accepted as 'not logged in' and that a login written into the per-launch home "
                   "keeps mode 0600 and stays out of the Keychain (checklist steps 0.4 and 6.6); the adapter only places the file."),
    ("unverified", "That the profile, `approval_policy = never` and the tool list behave as the local renderings show in a real "
                   "session, including through `apply_patch` and an approval escalation (checklist items 2, 7 and 8)."),
    ("unverified", "That `$<skill>` as the first prompt starts an explicit-only skill (checklist step 9.3)."),
    ("unverified", "That the shell tool's TMPDIR is the per-launch directory in a real session (it is, under `codex sandbox`); if a "
                   "tool ignores it, `/tmp` is denied and the tool fails closed."),
)

_GAPS = (
    "no read fence: a Codex hook that rewrites tool output is not known, so tool results reach the model unfenced (T29)",
    "no glob write-denies: a glob entry in a Codex permission table means `none` (no access at all), which would hide the "
    "generated AGENTS.md, so nested instruction files (`AGENTS.md`, `CLAUDE.md`, `.claude`, `.codex`, `.agents` and the "
    "like) are write-protected one by one in the directories that exist at launch; a directory created during a session "
    "can still hold one",
    "history and session files live under the per-launch CODEX_HOME in the denied state directory; their containment and purge "
    "are unverified (checklist item 4)",
    "no hook, so no lesson injection and no prompt-time shopping basket for Codex (no hook has passed the owner checklist, item 1); "
    "the standing orders and the shopping rule reach it only through the generated AGENTS.md",
    "no telemetry switch: Claude's DISABLE_TELEMETRY has no verified Codex equivalent (a guessed key would fail `--strict-config`)",
)
_GAP_ALLOWLIST = ("no command allowlist: this profile lists the only commands that may run (Claude `bash_auto_allow = false`); "
                  "Codex runs any command inside the sandbox, so `commands` and `deny_commands` are not enforced")


def _next_open_pieces():
    return ("Next: do this work in an open piece (crm, drafting, free) with Codex, or open the client room with Claude; Codex "
            "reaches `sealed-ok` only after the owner records docs/checklists/01b.md and spec 02c writes the verdict")


def check_profile(profile):
    if profile == "room":
        raise AdapterError("Codex is `open-pieces-only` and is refused a sealed room: %s. %s"
                           % ("; ".join(OPEN_PIECES_ONLY_REASONS), _next_open_pieces()))
    if profile not in OPEN_PROFILES:
        raise AdapterError("the Codex adapter has no mapping for profile %r. %s" % (profile, _next_open_pieces()))


def check_launch_dir(cwd, sealed):
    """Refuse a directory that has the sealed repo under it or is inside it (spec 02c: an `open-pieces-only` agent is never
    started where a sealed repo is under its working directory unless the root probe W2b passed; nothing writes that yet).
    Both sides are resolved first, so a symlink into the sealed repo does not get past it. A sealed repo that does not exist
    (the admin clone has no pieces; a pending piece) is nothing to protect."""
    if not os.path.lexists(str(sealed)):
        return
    c, s = Path(os.path.realpath(str(cwd))), Path(os.path.realpath(str(sealed)))
    if c == s or c.is_relative_to(s) or s.is_relative_to(c):
        raise AdapterError("Codex is `open-pieces-only`: it is never started where the sealed repo is under its working directory "
                           "or inside it (the root probe W2b has not passed). Next: start Codex in an open piece, or keep "
                           "the sealed repo outside the workspace tree (D8)")


def tool_dirs(cfg):
    """The system tool directories to list back under `:minimal`: /opt/homebrew always, /usr/local when a recorded tool lives there."""
    dirs = ["/opt/homebrew"]
    for key in ("python", "git", "gh", "jq", "codex", "claude"):
        entry = (cfg or {}).get(key)
        real = (entry.get("real_path") or entry.get("path")) if isinstance(entry, dict) else None
        if isinstance(real, str) and real.startswith("/"):
            for prefix in SYSTEM_TOOL_PREFIXES:
                if (real == prefix or real.startswith(prefix + "/")) and prefix not in dirs:
                    dirs.append(prefix)
    return dirs


def _spell(path, label="path"):
    p = str(path)
    if not p.startswith("/") or _CONTROL.search(p):
        raise AdapterError("%s must be an absolute path without control characters" % label)
    n = os.path.normpath(p)
    return list(dict.fromkeys((n, os.path.realpath(n))))


def _inside(child, parent):
    return child == parent or child.startswith(parent.rstrip("/") + "/")


def build_permissions(wall, cwd, cfg=None, tmp_dir=None):
    """{path or ':minimal': 'none' | 'read' | 'write'} for `[permissions.bw.filesystem]` (sorted by path).

    Least privilege, like Claude's default of "this directory and nothing else": the session may write its launch directory
    and its per-launch temp directory, and read what `:minimal` and the tool directories give it. Nothing of the main repo
    outside the launch directory is granted. A `read` entry GRANTS read where nothing else does, so a write-protected path
    (control plane, human-act folder, generated control file, git internals) gets one only when it lies inside a writable
    root, where it means "read-only"; outside every writable root it is already unwritable and is left out.

    A deeper entry overrides its parent in Codex (seen locally under `codex sandbox`, cx06 and the checks behind FACTS):
    that is how a per-launch temp directory is writable under the denied state directory and how a human-act folder is
    read-only inside the writable tree. It is also why a launch directory inside a denied path is REFUSED here: its own
    `write` entry would silently re-open the parent. The stricter mode wins when one path is asked for twice (none > read >
    write)."""
    if tmp_dir is None:
        raise AdapterError("the per-launch temp directory is required (`/tmp` is denied, so the session needs its own)")
    entries = {}

    def put(path, mode, weak=False):
        for p in ([path] if path == ":minimal" else _spell(path)):
            if p in entries and (weak or _STRICT[entries[p]] >= _STRICT[mode]):
                continue
            entries[p] = mode

    for p in wall.deny_read:
        put(p, "none")
    for t in TMP_DIRS:
        put(t, "none")
    start = _spell(cwd, "the launch directory")
    _spell(tmp_dir, "the temp directory")                                 # validated; its entry is written below
    for c in start:
        # the per-launch directories (research starts in one) sit inside the denied state directory by design; anything
        # else that contains the launch directory is a path the wall denies, and a `write` entry would re-open it
        if any(m == "none" and _inside(c, p) and wall.categories.get(p) != "bw-state" for p, m in entries.items()):
            raise AdapterError("the launch directory is inside a path the wall denies: refused, not widened")
    put(cwd, "write")
    put(tmp_dir, "write")
    for p in wall.allow_write:
        put(p, "write")
    writable = [p for p, m in entries.items() if m == "write"]

    def denied_above(sp):
        """True when a `none` entry strictly contains `sp`: the path is already out of reach, and a deeper entry would
        reopen it (a deeper entry wins in Codex: the CRM's `consent/` folder was readable by a free session that way)."""
        return any(m == "none" and p != sp and _inside(sp, p) for p, m in entries.items() if p != ":minimal")

    for p in wall.deny_write:
        sps = _spell(p)
        if any(_inside(sp, w) for sp in sps for w in writable) and not any(denied_above(sp) for sp in sps):
            put(p, "read")
    # a per-launch directory (research starts in one, inside the denied state directory) is read by nobody later
    if wall.deny_write_globs and not any(denied_above(sp) for sp in start):
        for d in _existing_dirs(os.path.realpath(os.path.normpath(str(cwd))), entries):
            for n in policy.INSTRUCTION_FILES + policy.INSTRUCTION_DIRS:
                put(os.path.join(d, n), "read")
    if any(entries.get(c) == "read" for c in start):
        raise AdapterError("the launch directory is write-protected by the wall")
    for d in tool_dirs(cfg):
        put(d, "read", weak=True)
    put(":minimal", "read", weak=True)
    for p in wall.allow_read:
        put(p, "read", weak=True)
    return dict(sorted(entries.items()))


def _existing_dirs(top, entries):
    """The real directories at and under `top`, breadth first and sorted: a symlink is not followed, `.git` is not entered, and
    a directory that is already read-only or denied is left alone (everything under it is protected). Raises when there are
    more than MAX_NESTED_DIRS."""
    out, queue = [], [top]
    while queue:
        d = queue.pop(0)
        out.append(d)
        if len(out) > MAX_NESTED_DIRS:
            raise AdapterError("this tree has more than %d directories, so its nested instruction files cannot be listed one by "
                               "one for Codex. Next: start Codex in a smaller folder, or use Claude" % MAX_NESTED_DIRS)
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if n == ".git":
                continue
            p = os.path.join(d, n)
            try:
                if not stat.S_ISDIR(os.lstat(p).st_mode):
                    continue
            except OSError:
                continue
            if any(m in ("none", "read") and p != ":minimal" and (p == e or _inside(p, e)) for e, m in entries.items()):
                continue
            queue.append(p)
    return out


def build_config(wall, cwd, cfg=None, tmp_dir=None):
    """The per-launch `config.toml` as a dict (render with `render_config`)."""
    check_profile(wall.profile)
    out = {
        "approval_policy": "never",
        "sandbox_mode": "workspace-write",
        "default_permissions": PROFILE_NAME,
        "cli_auth_credentials_store": "file",
    }
    if wall.web == "none":
        out["web_search"] = "disabled"
    out["agents"] = {"enabled": False}
    out["skills"] = {"bundled": {"enabled": False}}
    out["features"] = {f: False for f in (*DISABLED_FEATURES, "multi_agent", "multi_agent_v2", "memories")}
    out["permissions"] = {PROFILE_NAME: {"filesystem": build_permissions(wall, cwd, cfg=cfg, tmp_dir=tmp_dir)}}
    return out


def render_config(config):
    return tomlw.dumps(config)


def config_flags(wall):
    """The `-c` and `--disable` pairs of the launch argv: repeated on the command line so a config that failed to apply
    cannot leave a feature on. The same list is what the local checks pass to `codex debug prompt-input` (which refuses
    the session-only flags such as `--no-daemon` and `--strict-config`)."""
    flags = []
    for f in DISABLED_FEATURES:
        flags += ["--disable", f]
    for kv in ('default_permissions="%s"' % PROFILE_NAME, "agents.enabled=false", "skills.bundled.enabled=false",
               "features.multi_agent=false", "features.multi_agent_v2=false"):
        flags += ["-c", kv]
    if wall.web == "none":
        flags += ["-c", 'web_search="disabled"']
    return flags


def check_prompt(prompt):
    claude_adapter.check_prompt(prompt)
    if prompt.lstrip().startswith("-"):
        raise AdapterError("the first prompt must not start with '-': it would be read as an option")
    return prompt


def build_argv(codex, wall, prompt, mode="interactive"):
    if mode != "interactive":
        raise AdapterError("a scripted Codex session is not built: O-3 (OpenAI's terms for scripted use on a subscription plan) "
                           "is unanswered. Next: start Codex interactively")
    if not isinstance(codex, str) or not codex.startswith("/") or "\n" in codex or "\0" in codex:
        raise AdapterError("codex must be an absolute path")
    return [codex, "--no-daemon", "--strict-config", "-a", "never"] + config_flags(wall) + [check_prompt(prompt)]


def build_env(environ, home, codex_home, tmp):
    env = {k: v for k, v in environ.items() if k in ENV_ALLOW or k.startswith("LC_")}
    env["HOME"], env["CODEX_HOME"], env["TMPDIR"] = str(home), str(codex_home), str(tmp)
    return env


def auth_placeholder():
    """Contents of the 0600 `auth.json` placed in the per-launch CODEX_HOME. A placeholder only: this module never reads an
    existing credential. Where the login comes from is the owner's decision (docs/checklists/01b.md step 0.4)."""
    return "{}\n"


def playbook_prompt(name):
    """The Codex first-prompt form for an explicit-only skill: `$<name>` (unverified until checklist step 9.3)."""
    if not isinstance(name, str) or not SKILL_NAME.fullmatch(name):
        raise AdapterError("a skill name is a lower-case slug")
    return "$" + name


def tool_list_problems(tools):
    """Problems with a tool list read from `debug prompt-input` (or, by the owner, from a real session): any spawn or
    messaging tool, and any tool outside the expected set (connector, app, plugin, browser, computer use, an unknown one).
    An empty list is not evidence either."""
    names = sorted({t for t in tools if isinstance(t, str)})
    if not names:
        return ["the tool list is empty: that is not evidence of anything"]
    out = []
    for t in names:
        if t in SPAWN_TOOLS:
            out.append("%s: a subagent spawn or messaging tool is present" % t)
        elif t not in EXPECTED_TOOLS:
            out.append("%s: not an expected tool (a connector, app, plugin, browser, computer-use or unknown tool): fail closed" % t)
    return out


def declared_gaps(wall):
    """What this adapter cannot do for this wall: the behaviours that Claude's wall has and Codex's does not."""
    gaps = list(_GAPS)
    if not wall.bash_auto_allow:
        gaps.append(_GAP_ALLOWLIST)
    return gaps
