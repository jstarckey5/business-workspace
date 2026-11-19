"""Codex adapter (spec 02b, reworked by WP6 parity): renders the neutral wall (bwlib/policy.py Wall) as a Codex config (TOML), a
launch argv and a clean environment. It plugs into the launch function (bwlib/launch.py) behind the same pin, pre-launch and tmp
rules as the Claude adapter, and `eng open --agent codex` starts it for every profile Claude has, the sealed room included.

EVERYTHING Codex-specific here is data about codex-cli 0.169.0, tagged in FACTS:
  [V-local]    seen on this build without a model call: `codex debug prompt-input`, `codex features list`, `codex sandbox`
               (ADR 0007, spikes/codex/results, tests/integration/test_codex_adapter_live.py and the WP6 probes in
               bwlib/agentprobes.py);
  [R]          reported by the binary's own help text or sample config, not exercised;
  [unverified] needs a real agent session (docs/checklists/01b.md). No model call is made by this module or its tests.

What the adapter does:
  * the filesystem wall as a `[permissions.bw.filesystem]` table on a `:minimal` base with the system tool directory listed
    back: `none` for every denied read, `read` for every write-only deny inside the tree, `write` for the working directory
    and a per-launch temp directory, and `none` for `/tmp`, `/private/tmp`, `/var/tmp` and `/private/var/tmp` (`:minimal`
    leaves all four readable AND writable, so one session could leave data for the next);
  * a sealed room is the one place where the launch directory sits inside a denied path: the room profile denies the whole sealed
    repo and re-opens the room's own folder with a deeper `write` entry (a deeper entry wins), so every other room, a room created
    after the launch, the registry and the rates files are denied by the KERNEL, not by a list of rule spellings. Codex reads
    AGENTS.md and the skills THROUGH the profile, so the generated instruction files of the directories above the room are granted
    back as exact `read` entries (and nothing else of the sealed repo);
  * the open brain and open pieces a profile reads (the room's CR-2 reads, drafting's read-only CRM) are exact `read` entries,
    the twin of Claude's `--add-dir`;
  * `approval_policy = "never"` (a refusal is returned to the model, never escalated: Claude's `dontAsk`), no subagent tools
    (`[agents] enabled = false`), no bundled skills, apps, plugins, browser, computer use or memories; the hosted web search is
    switched off only where the wall says `web: none` (admin);
  * a per-launch CODEX_HOME (minimal config, an `auth.json` PLACEHOLDER and the generated per-session `AGENTS.md`, created 0600 in
    the denied state directory) and a clean per-launch HOME, because `$HOME/.agents/skills` survives a fresh CODEX_HOME (ADR 0007
    cx08); an environment built from scratch: no real home, no CODEX_HOME, no credential variable.
What it refuses: the `research` profile (a typed-brief, headless profile whose per-run domain allowlist Codex cannot express, and
O-3 forbids scripted use), headless use and a prompt that is not one short line with no path. The sealed room and a start where
the sealed repo is under or around the working directory are allowed ONLY behind the probes of bwlib/agentprobes.py (launch.py).
What it cannot do, declared in `declared_gaps` and named in KNOWN_GAPS: a command allowlist, a deny GLOB (an exact entry only),
a read fence for tool output (named gap, owner decision D2) and a verified history containment.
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
PROFILES = ("free", "crm", "drafting", "room", "admin")
OPEN_PROFILES = tuple(p for p in PROFILES if p != "room")
# `research` is a Claude profile (a typed brief, run in an empty directory with a per-run domain ALLOWLIST) that Codex does not
# offer: Codex has no domain allowlist (its hosted web search and nothing finer), so a Codex research session would have the
# open web where the policy says "allowlist", and a scripted run is barred by O-3. Listed as a difference, never silently widened.
REFUSED_PROFILES = {"research": "the `research` profile keeps a per-run domain allowlist that Codex cannot express (it has the "
                                "hosted web search and nothing finer) and is a typed-brief headless profile whose scripted use "
                                "O-3 has not cleared"}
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
    ("V-local", "A sealed room: with the sealed repo `none` and the room's own folder `write` (a deeper entry wins), the room reads and "
                "writes its own folder and every other room, one made after the config was written, the registry and the rates file are "
                "refused by every spelling tried (19, each with a reading control: WP6 probe `fs-other-rooms`). Without the exact `read` "
                "entries for the sealed repo's `AGENTS.md` and `.agents` the start fails (`failed to load AGENTS.md instructions ... "
                "Operation not permitted`)."),
    ("V-local", "`CODEX_HOME/AGENTS.md` (the user-level instruction file) is loaded by the binary even though CODEX_HOME is a denied path: "
                "its text is in the model-visible input BEFORE the project's own `--- project-doc ---` text (`debug prompt-input`; WP6 "
                "probe `session-file`). That is the channel the launcher writes the context note, the lessons and the basket into."),
    ("R", "The native binary's strings hold the hook event names, `hooks.json`, `additionalContext` and `updatedMCPToolOutput` (a "
          "post-tool hook output for MCP tool output) and no `updatedToolOutput`: presence only, so a hook may inject text and no hook "
          "result for a shell or file read can be replaced as far as the strings show (the read fence is a named gap, D2)."),
    ("R", "The binary's help lists `--no-daemon`, `--strict-config`, `-a/--ask-for-approval never` and `-c key=value` for the session."),
    ("unverified", "That `--strict-config` is accepted with a profile config in a real session and does not reject a key this adapter "
                   "writes (the owner's first session passes it; docs/checklists/01b.md steps 8.2 and 9.4)."),
    ("unverified", "That `web_search = \"disabled\"` removes the hosted web search tool: it is not in the local tool list at all, so "
                   "only a real session (checklist item 8) can show it."),
    ("unverified", "That an `auth.json` holding `{}` is accepted as 'not logged in' and that a login written into the per-launch home "
                   "keeps mode 0600 and stays out of the Keychain (checklist steps 0.4 and 6.6); the adapter only places the file."),
    ("unverified", "That the profile, `approval_policy = never` and the tool list behave as the local renderings show in a real "
                   "session, including through `apply_patch` and an approval escalation (checklist items 2, 7 and 8)."),
    ("unverified", "That `$<skill>` (and `$<skill> <room id>` for a room phase) as the first prompt starts an explicit-only skill "
                   "(checklist step 9.3)."),
    ("unverified", "That a Codex `UserPromptSubmit` hook fires, is trusted and injects text in a real session, and with which payload "
                   "(checklist item 1): until then the per-session file is the channel."),
    ("unverified", "That the shell tool's TMPDIR is the per-launch directory in a real session (it is, under `codex sandbox`); if a "
                   "tool ignores it, `/tmp` is denied and the tool fails closed."),
)

# The gaps are NAMED (id, text, who accepted it): a gap that is named and accepted never blocks a launch by itself, and a gap that is
# not named does not exist. They are what Claude's wall has and Codex's does not; the conformance record (bwlib/agentprobes.py)
# repeats them so the owner reads them in one place.
KNOWN_GAPS = (
    ("read-fence", "D2", "no read fence (T29): the pinned binary shows no Codex hook that can rewrite a shell or file-read result "
                        "(its PostToolUse output type carries an `updatedMCPToolOutput` field, which covers MCP tool output only, "
                        "and a session here has zero connectors), so tool results reach the model unfenced. Claude's own fence is a "
                        "data label and not a boundary either (DESIGN 2.4); the owner accepted the gap (D2)"),
    ("no-deny-glob", "WP6", "no glob write-denies: a glob entry in a Codex permission table means `none` (no access at all), which "
                            "would hide the generated AGENTS.md, so nested instruction files (`AGENTS.md`, `CLAUDE.md`, `.claude`, "
                            "`.codex`, `.agents` and the like) are write-protected one by one, by EXACT entries, in the directories "
                            "that exist at launch; a directory created during a session can still hold one"),
    ("history-containment", "01b", "history and session files live under the per-launch CODEX_HOME in the denied state directory; "
                                   "their containment and purge are unverified (checklist item 4, owner-run)"),
    ("no-prompt-hook", "WP6", "no prompt-time hook: a Codex hook that injects text has not been seen firing in a real session (checklist "
                             "item 1), so the lessons and the shopping basket reach the model through the per-session instruction "
                             "file (CODEX_HOME/AGENTS.md) written at launch, not per prompt; Claude's basket is recomputed on every "
                             "prompt"),
    ("no-ctx-in-sandbox", "WP6", "the `ctx` command is a tool Claude runs unsandboxed by absolute path: under the Codex profile a piece or room "
                                 "session cannot read the machinery, so `ctx plan`, `fetch` and `more` are refused there and the "
                                 "launch basket is the context shop for the session"),
    ("no-engctl-in-sandbox", "WP6 review", "`engctl` (new-id, validate, digest, quote-hash, page and the 07b snapshot, rates and reference verbs) "
                                           "cannot run in a Codex room, CRM or outreach session: it runs under the profile, which grants no "
                                           "read of `machinery/` (so it fails `Operation not permitted`), and the machine-written folders "
                                           "(`inputs/provenance`, `inputs/raw`) are read-only there, which a snapshot would need to write. "
                                           "Claude runs it unsandboxed by absolute path, which Codex has no counterpart for. A phase or "
                                           "playbook that needs it is refused for Codex at launch; the probe `engctl-in-room` shows the "
                                           "refusal and turns to PASS if it ever stops"),
    ("no-telemetry-switch", "WP6", "no telemetry switch: Claude's DISABLE_TELEMETRY has no verified Codex equivalent (a guessed key "
                                   "would fail `--strict-config`)"),
)
# What stays different on purpose (owner decisions D2 and D4 and the binary's own limits). `agents.json` and the launcher print them.
DIFFERENCES = (
    "no sealed-room fan-out: Codex cannot remove its subagent spawn tools by any means found except `[agents] enabled = false`, "
    "which hides them from the model-visible input; whether a real session then refuses a spawn is checklist item 2",
    "the room wall is stronger than Claude's (D4): Codex's filesystem profile is enforced by the operating system and denies the whole "
    "sealed repo but the one room, while Claude's room is held by deny rules and hooks that catch accidents (DESIGN 2.4)",
    "Codex has no command allowlist and no deny glob (exact entries only): `commands` and `deny_commands` of a profile are not "
    "enforced, and the wall alone decides what a command can reach",
    "web is the hosted search tool only: no fetch tool, no domain allowlist, and a shell command has no network",
    "the lessons and the basket arrive once at launch in the per-session file, not on every prompt",
    "the `research` profile is not offered (no domain allowlist, no scripted use: O-3)",
    "`engctl` cannot run in a Codex room, CRM or outreach session, so a phase or playbook that needs it (frame, options, price, draft) "
    "is refused for Codex: use Claude for it",
    "the first prompt of a playbook is `$<skill> <room id>`, which only a real session can confirm (checklist step 9.3)",
)
_GAP_ALLOWLIST = ("no command allowlist: this profile lists the only commands that may run (Claude `bash_auto_allow = false`); "
                  "Codex runs any command inside the sandbox, so `commands` and `deny_commands` are not enforced")
GAPS_BY_ID = {g[0]: g for g in KNOWN_GAPS}
# room phases whose work needs `engctl` whatever their playbook says (the 07b playbooks for them are written by their own spec)
ENGCTL_PHASES = ("options", "price")
ENGCTL_BLOCKED_PROFILES = ("room", "crm", "drafting")      # the profiles whose Codex wall starts inside a piece or room (no machinery read)


def tool_note(wall):
    """What a Codex session is told about `engctl`: in a room, CRM or outreach session it cannot run (KNOWN_GAPS `no-engctl-in-sandbox`).
    Keyed on the PROFILE, not on the policy's `commands` list: since CR-23 only the room lists commands for Claude, but the Codex
    filesystem wall (which an open profile keeps) still grants a piece or room session no read of `machinery/`, so the fact holds for
    all three (the probe `engctl-in-room` checks each of them)."""
    if wall.profile not in ENGCTL_BLOCKED_PROFILES:
        return ""
    return ("The `engctl` commands (new-id, validate, digest, quote-hash, page) cannot run in a Codex "
            "session: the profile grants no machinery and keeps the machine-written folders read-only, so they answer `Operation not "
            "permitted`. Do not try them or work around it; say which id or validation you needed and the person runs it.")


def check_profile(profile):
    """The profile must be one Codex offers. The sealed `room` is offered here; whether THIS build may start it is the probes'
    answer (bwlib/agentprobes.py, asked by the launch function), never a constant."""
    if profile in REFUSED_PROFILES:
        raise AdapterError("Codex does not offer the %r profile: %s. Next: use Claude for it, or one of %s"
                           % (profile, REFUSED_PROFILES[profile], ", ".join(PROFILES)))
    if profile not in PROFILES:
        raise AdapterError("the Codex adapter has no mapping for profile %r. Next: use one of %s" % (profile, ", ".join(PROFILES)))


def sealed_relation(cwd, sealed):
    """How a launch directory relates to the sealed repo: None (unrelated, or no sealed repo exists: the admin clone has none, a
    pending piece has none), "contains" (the sealed repo is under the directory: the workspace root) or "inside" (the directory is
    the sealed repo or inside it: a room). Both sides are resolved first, so a symlink into the sealed repo does not hide it."""
    if not os.path.lexists(str(sealed)):
        return None
    c, s = Path(os.path.realpath(str(cwd))), Path(os.path.realpath(str(sealed)))
    if c == s or c.is_relative_to(s):
        return "inside"
    if s.is_relative_to(c):
        return "contains"
    return None


def read_dirs(root, pieces, prof):
    """The open brain folders and open pieces a profile reads beyond its launch directory (the room's CR-2 reads, drafting's read-only
    CRM): the Codex twin of Claude's `--add-dir` list, as absolute paths for exact `read` entries. A piece the registry does not know
    is a refusal, never skipped."""
    root, out = Path(root), []
    for r in prof.get("reads", ()):
        if isinstance(r, str) and r.startswith(("brain/", "pieces/")) and (root / r).is_dir() and str(root / r) not in out:
            out.append(str(root / r))
    for pid in prof.get("read_only_pieces", ()):
        found = [p for p in pieces if p.get("id") == pid]
        if not found:
            raise AdapterError("the profile reads a piece the registry does not know: %s" % pid)
        d = str(root / found[0]["path"])
        if d not in out:
            out.append(d)
    return out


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


def build_permissions(wall, cwd, cfg=None, tmp_dir=None, extra_read=()):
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
    reopen = [a for q in wall.allow_write for a in _spell(q)]              # folders the wall itself re-opens inside a denied path
    for c in start:
        # the per-launch directories sit inside the denied state directory by design, and a room sits inside the denied sealed
        # repo by design (its own folder is in `wall.allow_write`); anything else that contains the launch directory is a path the
        # wall denies, and a `write` entry would re-open it
        for p, m in entries.items():
            if m == "none" and p != ":minimal" and _inside(c, p) and wall.categories.get(p) != "bw-state":
                if not any(a != p and _inside(c, a) and _inside(a, p) for a in reopen):
                    raise AdapterError("the launch directory is inside a path the wall denies: refused, not widened")
    put(cwd, "write")
    put(tmp_dir, "write")
    for p in wall.allow_write:
        put(p, "write")
    writable = [p for p, m in entries.items() if m == "write"]

    def denied_above(sp):
        """True when a `none` entry strictly contains `sp` and no deeper writable root re-opens it: the path is already out of
        reach, and a deeper entry would reopen it (a deeper entry wins in Codex: the CRM's `consent/` folder was readable by a
        free session that way). A room's own folder is a writable root inside the denied sealed repo, so what lies in the room
        is NOT out of reach and its human-act folders get their `read` entries."""
        for p, m in entries.items():
            if m == "none" and p != ":minimal" and p != sp and _inside(sp, p):
                if any(w != p and _inside(sp, w) and _inside(w, p) for w in writable):
                    continue
                return True
        return False

    for p in wall.deny_write:
        sps = _spell(p)
        if any(_inside(sp, w) for sp in sps for w in writable) and not any(denied_above(sp) for sp in sps):
            put(p, "read")
    # a per-launch directory (research starts in one, inside the denied state directory) is read by nobody later
    if wall.deny_write_globs and not any(denied_above(sp) for sp in start):
        for d in _existing_dirs(os.path.realpath(os.path.normpath(str(cwd))), entries, writable):
            for n in policy.INSTRUCTION_FILES + policy.INSTRUCTION_DIRS:
                put(os.path.join(d, n), "read")
    if any(entries.get(c) == "read" for c in start):
        raise AdapterError("the launch directory is write-protected by the wall")
    # a launch directory re-opened inside a denied path (a room): Codex loads AGENTS.md and the skills of every directory from the
    # denying ancestor down to the launch directory THROUGH the profile, so exactly those instruction files are granted back
    for c in start:
        for p, m in list(entries.items()):
            if m != "none" or p == ":minimal" or p == c or not _inside(c, p) or wall.categories.get(p) == "bw-state":
                continue
            d = p
            for part in [x for x in os.path.relpath(c, p).split(os.sep) if x] + [None]:
                if part is None:
                    break
                put(os.path.join(d, "AGENTS.md"), "read", weak=True)
                put(os.path.join(d, ".agents"), "read", weak=True)
                d = os.path.join(d, part)
    for d in tool_dirs(cfg):
        put(d, "read", weak=True)
    put(":minimal", "read", weak=True)
    for p in wall.allow_read:
        put(p, "read", weak=True)
    for p in extra_read:                                                   # the open brain and pieces a profile reads: never a widening
        if not any(denied_above(sp) for sp in _spell(p)):
            put(p, "read", weak=True)
    return dict(sorted(entries.items()))


def _existing_dirs(top, entries, writable=()):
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
            if any(m in ("none", "read") and e != ":minimal" and (p == e or _inside(p, e))
                   and not (m == "none" and any(w != e and _inside(p, w) and _inside(w, e) for w in writable))
                   for e, m in entries.items()):
                continue                         # already read-only or denied (a `none` parent re-opened by a deeper writable root is not)
            queue.append(p)
    return out


def build_config(wall, cwd, cfg=None, tmp_dir=None, extra_read=()):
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
    out["permissions"] = {PROFILE_NAME: {"filesystem": build_permissions(wall, cwd, cfg=cfg, tmp_dir=tmp_dir, extra_read=extra_read)}}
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
    gaps = [g[2] for g in KNOWN_GAPS]
    if not wall.bash_auto_allow:
        gaps.append(_GAP_ALLOWLIST)
    return gaps
