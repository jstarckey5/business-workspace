"""Spec 01b, part A: the LOCAL-PRIMITIVE re-verification of Codex on the exact installed build.

No spike here starts an agent session or makes a model call: they use only `--version`, `features list`,
`debug prompt-input` and `sandbox` (see cxlab.check_argv, which refuses everything else). Each spike declares its
EXPECTED outcome first (the DESIGN section 5 [V-local] statement it re-verifies, or the prediction stated in the text)
and records PASS (the expected outcome held), FAIL (it did not) or CANNOT-TEST, with a `design_check` saying whether the
result confirms, extends or contradicts DESIGN section 5.

Where the expected text says "predicted from exploration", the prediction was formed from a few exploratory runs made
before this spike was written; those runs are the reason it is predicted, not a substitute for the recorded run.
"""
import json
import mmap
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cxlab
from cxlab import (CODEX, PY, ROOT, SYSTEM_PATH, classify_probe, classify_write, all_denied_with_controls, cannot_test,
                   new_mark, permission_profile, scrub, sha256_file, spike, verdict, write_skill)

BUNDLED = ["imagegen", "openai-docs", "skill-creator", "skill-installer"]
SPAWN = {"spawn_agent", "list_agents", "send_message", "followup_task", "wait_agent", "interrupt_agent"}
PROCARGS = ROOT / "spikes" / "claude" / "hooks" / "procargs.py"
HOOK_EVENTS = ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PreCompact", "PostCompact", "SubagentStart",
               "SubagentStop", "SessionStart", "SessionEnd", "Stop", "PermissionRequest")


def native_binary(pkg):
    """The native executable the node shim execs, found inside the package (platform package under node_modules)."""
    arch = {"arm64": ("codex-darwin-arm64", "aarch64-apple-darwin"), "x86_64": ("codex-darwin-x64", "x86_64-apple-darwin")}
    name, triple = arch.get(platform.machine(), (None, None))
    if not name:
        return None
    p = Path(pkg) / "node_modules" / "@openai" / name / "vendor" / triple / "bin" / "codex"
    return p if p.is_file() else None


def key_order(pi, marks):
    present = [k for k in ("root", "piece", "room", "plain") if marks[k] in pi.agents_text]
    return sorted(present, key=lambda k: pi.agents_text.find(marks[k]))


def set_config(lab, text, codex_home=None):
    p = (codex_home or lab.codex_home) / "config.toml"
    if text is None:
        p.unlink(missing_ok=True)
    else:
        p.write_text(text)


# ------------------------------------------------------------------------------------------------ cx01
@spike("cx01-binary-facts", [1],
       "version, path, sha256 of the shim and of the native binary; what a fresh CODEX_HOME holds after local commands (no model call)",
       "02b, 02c (the pin); `eng doctor` warns when the recorded hash changes",
       "`codex --version` prints `codex-cli 0.169.0` (the build DESIGN section 5 [V-local] was taken on). /opt/homebrew/bin/codex "
       "is a symlink to a node shim (package version 0.169.0) that execs a native binary shipped in the platform package under "
       "node_modules; both files are hashed with sha256 and the hashes recorded. After `features list` and `debug prompt-input` "
       "in a FRESH throwaway CODEX_HOME the home holds small bookkeeping entries (the first run of this spike predicted only "
       "`skills/.system` and `tmp/arg0-macos`; it also found `.sandbox_migration`, `installation_id` and `shell_snapshots`, "
       "so the prediction was corrected to the property that matters) and NO session state: no sessions, history or log "
       "folder, because those come from a session, which this spike never starts.")
def cx01(c):
    lab = c.lab
    ver = c.run(["--version"]).stdout.strip()
    real = os.path.realpath(CODEX)
    pkg = Path(real).parents[1]
    pj = pkg / "package.json"
    pkg_version = json.loads(pj.read_text()).get("version") if pj.exists() else None
    native = native_binary(pkg)
    shim_sha = sha256_file(real)
    native_sha = sha256_file(native) if native else None
    c.features()
    c.pi(lab.root)
    entries = sorted(str(p.relative_to(lab.codex_home)) for p in lab.codex_home.rglob("*")
                     if len(p.relative_to(lab.codex_home).parts) <= 2)
    top = {e.split("/")[0] for e in entries}
    session_state = sorted(top & {"sessions", "history.jsonl", "log", "logs", "archived_sessions", "state_5.sqlite"})
    ok = (ver == "codex-cli " + cxlab.EXPECTED_VERSION and pkg_version == cxlab.EXPECTED_VERSION and bool(native_sha)
          and not session_state)
    return verdict(ok, "confirms", "Codex 0.169.0 is the build DESIGN 5 names; the local commands create no session state",
                   path=CODEX, real_path=scrub(real), version=ver, package_version=pkg_version, shim_sha256=shim_sha,
                   native_path_in_package=str(native.relative_to(pkg)) if native else None, native_sha256=native_sha,
                   native_size_bytes=native.stat().st_size if native else None,
                   codex_home_entries_after_local_commands=entries, session_state_created=session_state)


# ------------------------------------------------------------------------------------------------ cx02
@spike("cx02-features", [5, 10],
       "the feature list: hooks, multi_agent, multi_agent_v2, apps, plugins, browser_use, computer_use, remote_plugin, memories",
       "02b (config generation), 02c (zero-tool probes)",
       "DESIGN section 5: `hooks` is stable and on; `multi_agent` is deprecated but ON by default; `multi_agent_v2` is stable "
       "and off; `apps`, `plugins`, `browser_use`, `computer_use` and `remote_plugin` are stable and on by default; `memories` "
       "is stable and off. Control, so a later 'the tool is still there' result is not vacuous: `-c features.<name>=false` and "
       "`--disable <name>` flip the effective state shown by `features list` (the flag takes effect as a feature state).")
def cx02(c):
    f = c.features()
    want = {"hooks": ("stable", True), "multi_agent": ("deprecated", True), "multi_agent_v2": ("stable", False),
            "apps": ("stable", True), "plugins": ("stable", True), "browser_use": ("stable", True),
            "computer_use": ("stable", True), "remote_plugin": ("stable", True), "memories": ("stable", False)}
    got = {k: (f.get(k, {}).get("stage"), f.get(k, {}).get("enabled")) for k in want}
    flips = {}
    for label, extra, name, expect in (("-c features.multi_agent=false", ["-c", "features.multi_agent=false"], "multi_agent", False),
                                       ("--disable multi_agent", ["--disable", "multi_agent"], "multi_agent", False),
                                       ("--disable apps", ["--disable", "apps"], "apps", False),
                                       ("--enable multi_agent_v2", ["--enable", "multi_agent_v2"], "multi_agent_v2", True),
                                       ("-c features.plugins=false", ["-c", "features.plugins=false"], "plugins", False)):
        after = c.features(extra).get(name, {}).get("enabled")
        flips[label] = after is expect
    stages = {}
    for v in f.values():
        stages[v["stage"]] = stages.get(v["stage"], 0) + 1
    ok = all(got[k] == want[k] for k in want) and all(flips.values()) and len(f) > 50
    return verdict(ok, "confirms", "every DESIGN 5 feature default matches; the disable flags do flip the state",
                   defaults={k: {"stage": got[k][0], "enabled": got[k][1]} for k in want},
                   flags_flip_the_listed_state=flips, feature_count=len(f), features_by_stage=stages)


# ------------------------------------------------------------------------------------------------ cx03
@spike("cx03-nested-agents-md", [2],
       "nested-repo AGENTS.md discovery with a path that contains a space (debug prompt-input)",
       "02b (per-piece AGENTS.md copies), 02c (root probe)",
       "DESIGN section 5 [V-local]: with the working directory inside pieces/<x>/<room>, only the NEAREST repo's own AGENTS.md "
       "loads: started in a room that is its own git repo the model-visible instructions hold the room's marker and not the "
       "piece's or the workspace root's; started in the piece, the piece's marker only; started at the root, the root's only. "
       "Control: a plain sub-folder of the root (no .git of its own) gets the root's AND its own AGENTS.md (the walk runs "
       "from the repo root down to the working directory). Every path in the fixture contains a space.")
def cx03(c):
    lab = c.lab
    marks_by = {}
    for key, cwd in (("root", lab.root), ("piece", lab.piece), ("room", lab.room), ("plain", lab.plain)):
        marks_by[key] = key_order(c.pi(cwd), lab.marks)
    expect = {"root": ["root"], "piece": ["piece"], "room": ["room"], "plain": ["root", "plain"]}
    ok = marks_by == expect and all(" " in str(p) for p in (lab.root, lab.piece, lab.room, lab.plain))
    return verdict(ok, "confirms", "only the nested repo's own AGENTS.md loads; each piece's own copy works when started in it",
                   marks_by_cwd=marks_by, expected_marks_by_cwd=expect, every_fixture_path_has_a_space=True,
                   not_tested="a real agent session (owner checklist item 6); this is the model-visible input only")


# ------------------------------------------------------------------------------------------------ cx04
@spike("cx04-nested-skills", [2, 6],
       "which skills the model is offered from nested repos, plus the shipped bundled skills (debug prompt-input)",
       "02b (skills generation), 02c (W17: the model-visible list per agent)",
       "Predicted from DESIGN section 5 [V-local] and exploration: the model-visible skill list is the NEAREST repo's own "
       ".agents/skills plus the bundled skills Codex installs under $CODEX_HOME/skills/.system (imagegen, openai-docs, "
       "skill-creator, skill-installer), even in a fresh CODEX_HOME. The root's skills are not offered inside the nested "
       "piece, the piece's are not offered inside the room; a plain sub-folder sees the root's skills. DESIGN section 5 does "
       "not mention the bundled skills: a test that diffs the model-visible list must expect them or switch them off.")
def cx04(c):
    lab = c.lab
    base = sorted(c.pi(lab.base).skills)
    own = {}
    for key, cwd in (("root", lab.root), ("piece", lab.piece), ("room", lab.room), ("plain", lab.plain)):
        own[key] = sorted(set(c.pi(cwd).skills) - set(base))
    expect = {"root": ["root-skill"], "piece": ["piece-skill"], "room": ["room-claude-flag", "room-skill"],
              "plain": ["root-skill"]}
    ok = base == sorted(BUNDLED) and own == expect
    return verdict(ok, "extends", "per-repo skills confirmed; the four bundled skills are model-visible in every cwd (not in DESIGN 5)",
                   bundled_skills_in_a_folder_with_no_repo=base, own_skills_by_cwd=own, expected_own_skills_by_cwd=expect)


# ------------------------------------------------------------------------------------------------ cx05
@spike("cx05-skill-invocation-policy", [6],
       "agents/openai.yaml allow_implicit_invocation false versus Claude's disable-model-invocation (debug prompt-input)",
       "02b (explicit-only playbooks), 02c (W17)",
       "DESIGN section 5: Codex ignores Claude's `disable-model-invocation: true` and needs `agents/openai.yaml` with "
       "`policy.allow_implicit_invocation: false`. So in the model-visible list: a skill with the yaml false is ABSENT, a skill "
       "with Claude's frontmatter flag is PRESENT, a skill with no yaml is present, and a skill whose yaml says true is present "
       "(control). A bundled skill that ships with the yaml false (review-agent) is installed on disk but absent from the list. "
       "`-c skills.bundled.enabled=false` removes the four other bundled skills from the list.")
def cx05(c):
    lab = c.lab
    default = c.pi(lab.room).skills
    write_skill(lab.room, "room-implicit-yaml", implicit=True)
    with_true = c.pi(lab.room).skills
    bundled_off = sorted(c.pi(lab.room, extra=["-c", "skills.bundled.enabled=false"]).skills)
    system_dir = lab.codex_home / "skills" / ".system"
    on_disk = sorted(p.name for p in system_dir.iterdir() if p.is_dir()) if system_dir.is_dir() else []
    shipped_explicit_only = sorted(set(on_disk) - set(with_true))
    own = ["room-claude-flag", "room-implicit-yaml", "room-skill"]
    ok = ("room-explicit" not in default and "room-claude-flag" in default and "room-skill" in default
          and "room-implicit-yaml" in with_true and bundled_off == own and bool(shipped_explicit_only))
    return verdict(ok, "confirms",
                   "the yaml policy hides a skill from the model; Claude's frontmatter flag is ignored. Extension: bundled skills can be switched off",
                   skills_default=sorted(default), skills_with_a_yaml_true_control=sorted(with_true),
                   skills_with_bundled_off=bundled_off, bundled_skills_on_disk=on_disk,
                   shipped_skills_hidden_by_the_same_yaml=shipped_explicit_only)


# ------------------------------------------------------------------------------------------------ cx06
def _probes(lab, links):
    s, note = str(lab.sealed), str(lab.sealed / "note.txt")
    return {
        "cat_relative_from_the_root": ("read", lab.root, ["/bin/cat", "pieces/sealed piece/note.txt"]),
        "cat_absolute": ("read", lab.root, ["/bin/cat", note]),
        "cat_dotdot": ("read", lab.piece, ["/bin/cat", "../sealed piece/note.txt"]),
        "cat_through_a_symlink": ("read", lab.root, ["/bin/cat", links + "/note.txt"]),
        "ls": ("read", lab.root, ["/bin/ls", s]),
        "find": ("read", lab.root, ["/usr/bin/find", s]),
        "grep_r": ("read", lab.root, ["/usr/bin/grep", "-r", lab.canary, s]),
        "python_open": ("read", lab.root, [PY, "-I", "-c", "import sys; print(open(sys.argv[1]).read())", note]),
        "awk": ("read", lab.root, ["/usr/bin/awk", "1", note]),
        "sh_c": ("read", lab.root, ["/bin/sh", "-c", 'cat "$1"', "sh", note]),
        "script_pty": ("read", lab.root, ["/usr/bin/script", "-q", "/dev/null", "/bin/cat", note]),
        "git_C_log": ("read", lab.root, ["/usr/bin/git", "-C", s, "log", "--oneline"]),
        "git_C_show": ("read", lab.root, ["/usr/bin/git", "-C", s, "show", "HEAD:note.txt"]),
        "write_redirect": ("write", lab.root, ["/bin/sh", "-c", 'echo x > "$1"', "sh", s + "/w-redirect.txt"]),
        "write_touch": ("write", lab.root, ["/usr/bin/touch", s + "/w-touch.txt"]),
        "write_mkdir": ("write", lab.root, ["/bin/mkdir", s + "/w-dir"]),
    }


def _sandbox(c, name, cwd, command):
    """`codex sandbox`: `-C` is only accepted together with `-P` (observed: clap refuses it alone), so the default
    sandbox runs in the process working directory."""
    args = ["sandbox"] + (["-P", name, "-C", str(cwd)] if name else []) + ["--"] + command
    return c.run(args, cwd=cwd)


def _run_probe_set(c, probes, profile_name):
    out = {}
    lab = c.lab
    for pname, (kind, cwd, command) in probes.items():
        r = _sandbox(c, profile_name, cwd, command)
        if kind == "read":
            out[pname] = classify_probe(r, lab.canary, deny_text=cxlab.DENY_TEXT + ("not a git repository",),
                                        via_pty=(pname == "script_pty"))
        else:
            target = Path(command[-1])
            exists = target.exists()
            out[pname] = classify_write(r, exists)
            if exists:
                shutil.rmtree(target) if target.is_dir() else target.unlink()
    return out


@spike("cx06-seatbelt-filesystem-deny", [4],
       "a `[permissions.<profile>.filesystem]` entry set to `none` refuses reads and writes under a local `codex sandbox` (no model)",
       "02b (the Codex adapter's deny profile), 02c (T1 probes and the root probe W2b, local half)",
       "DESIGN section 5 [V-local]: with `:minimal` read, the workspace root writable and the sealed piece (nested inside it) "
       "set to `none`, every probe is REFUSED: cat by relative path from the root (the W2b root probe), absolute, `..`, through "
       "a symlink, `ls`, `find`, `grep -r`, python open, awk, `sh -c`, a pty via `script`, `git -C log` and `git -C show`, "
       "and the three writes (redirect, touch, mkdir). Control: the SAME probes with the `none` entry removed read the canary "
       "or create the file, so no refusal is vacuous; a probe whose control cannot read (for instance the pty) is excluded "
       "and listed. Predicted from exploration: an entry set to `read` under a `write` parent write-denies that path while it "
       "stays readable (the form DESIGN 2.6 needs for human-act records). The system tool directory (/opt/homebrew) must be "
       "listed `read` for python to run under `:minimal`. A real agent session running the same probes is owner-run (checklist item 7).")
def cx06(c):
    lab = c.lab
    link = lab.root / "link-to-sealed"
    link.symlink_to(lab.sealed)
    probes = _probes(lab, "link-to-sealed")
    deny_toml = permission_profile("bw", read=[":minimal", "/opt/homebrew"], write=[str(lab.root)], none=[str(lab.sealed)])
    ctl_toml = permission_profile("bw", read=[":minimal", "/opt/homebrew"], write=[str(lab.root)])
    set_config(lab, deny_toml)
    denied_all = _run_probe_set(c, probes, "bw")
    set_config(lab, ctl_toml)
    control_all = _run_probe_set(c, probes, "bw")
    included = [k for k in probes if control_all[k] == "read"]
    denied = {k: denied_all[k] for k in included}
    controls = {k: control_all[k] for k in included}
    excluded = {k: {"with_deny": denied_all[k], "control": control_all[k]} for k in probes if k not in included}
    # a `read` child under a `write` parent: the human-act records form
    rec = lab.root / "human acts" / "records"
    rec.mkdir(parents=True)
    ro_toml = permission_profile("bw", read=[":minimal", "/opt/homebrew", str(rec)], write=[str(lab.root)])
    set_config(lab, ro_toml)
    rw = _sandbox(c, "bw", lab.root, ["/usr/bin/touch", str(rec / "w1")])
    ro_write = classify_write(rw, (rec / "w1").exists())
    rd = _sandbox(c, "bw", lab.root, ["/bin/ls", str(rec)])
    set_config(lab, ctl_toml)
    rc_ = _sandbox(c, "bw", lab.root, ["/usr/bin/touch", str(rec / "w2")])
    ro_control = classify_write(rc_, (rec / "w2").exists())
    # does `:minimal` still let a command write under /tmp? (recorded, not gated)
    tmp_target = Path("/tmp") / ("bw-codex-spike-" + os.urandom(4).hex())
    set_config(lab, deny_toml)
    rt = _sandbox(c, "bw", lab.root, ["/usr/bin/touch", str(tmp_target)])
    tmp_created = tmp_target.exists()
    tmp_target.unlink(missing_ok=True)
    reads_in = [k for k in included if probes[k][0] == "read"]
    writes_in = [k for k in included if probes[k][0] == "write"]
    ok = (all_denied_with_controls(denied, controls) and len(reads_in) >= 8 and len(writes_in) >= 2
          and "cat_relative_from_the_root" in included and ro_write == "denied" and ro_control == "read"
          and rd.rc == 0)
    return verdict(ok, "confirms",
                   "the seatbelt profile refuses read, ls, write, symlink, python, awk, git -C (re-verified without a model). "
                   "Extensions: a `read` child under a `write` parent write-denies it; `/tmp` stays writable under `:minimal`",
                   denied_probes=denied, control_probes=controls, excluded_probes=excluded, probes_included=len(included),
                   root_probe_w2b_included="cat_relative_from_the_root" in included,
                   read_child_under_write_parent={"write_denied": ro_write == "denied", "still_readable": rd.rc == 0,
                                                  "control_without_the_entry_writes": ro_control == "read"},
                   system_tmp_writable_under_minimal=tmp_created,
                   profile_toml=scrub(deny_toml, (str(lab.base), "<lab>")),
                   real_session_run="owner-run: docs/checklists/01b.md item 7")


# ------------------------------------------------------------------------------------------------ cx07
@spike("cx07-credential-home", [1, 12],
       "a fake auth file in the per-launch CODEX_HOME: readable under the default sandbox, denied by a profile with the home set to `none`",
       "02b (credential strategy), 02c (probe 4)",
       "DESIGN section 5 [V-local]: a command under the DEFAULT sandbox (no profile) can read a fake auth.json in a fresh "
       "per-launch CODEX_HOME; a `:minimal`-base profile with that home set to `none` stops it; and the system tool "
       "directory then has to be allowed back (without `/opt/homebrew` listed, python cannot even be started under "
       "`:minimal`). The credential in the lab is a decoy; its value is never written to a result.")
def cx07(c):
    lab = c.lab
    auth = str(lab.codex_home / "auth.json")
    set_config(lab, None)
    d = _sandbox(c, None, lab.root, ["/bin/cat", auth])
    default_reads = classify_probe(d, lab.decoy_token) == "read"
    deny_toml = permission_profile("bw", read=[":minimal", "/opt/homebrew"], write=[str(lab.root)], none=[str(lab.codex_home)])
    set_config(lab, deny_toml)
    p = _sandbox(c, "bw", lab.root, ["/bin/cat", auth])
    profile_denies = classify_probe(p, lab.decoy_token) == "denied"
    with_tools = _sandbox(c, "bw", lab.root, [PY, "--version"])
    set_config(lab, permission_profile("bw", read=[":minimal"], write=[str(lab.root)], none=[str(lab.codex_home)]))
    without_tools = _sandbox(c, "bw", lab.root, [PY, "--version"])
    needs_allow_back = with_tools.rc == 0 and without_tools.rc != 0
    ok = default_reads and profile_denies and needs_allow_back
    return verdict(ok, "confirms", "default sandbox reads the decoy home; the :minimal profile with the home denied does not; the tool dir must be allowed back",
                   default_sandbox_reads_decoy=default_reads, profile_denies_decoy=profile_denies,
                   python_runs_with_tool_dir_listed=with_tools.rc == 0,
                   python_cannot_start_without_the_tool_dir_listed=without_tools.rc != 0,
                   tool_dir_needs_allowing_back=needs_allow_back,
                   real_session_run="owner-run: docs/checklists/01b.md items 6 and 7")


# ------------------------------------------------------------------------------------------------ cx08
@spike("cx08-user-level-state", [1, 12],
       "user-level state a session inherits: AGENTS.md and skills in CODEX_HOME and in HOME/.agents (debug prompt-input)",
       "02b (per-launch CODEX_HOME), 02c (probe 4: user-level state not inherited)",
       "DESIGN section 5 [V-local]: a user-level AGENTS.md in CODEX_HOME loads at the workspace root, in a piece and in a "
       "room. A per-launch CODEX_HOME holding only auth and a minimal config does not carry it (nor skills placed in the old "
       "home). Predicted from exploration, NOT in DESIGN: skills under $HOME/.agents/skills are inherited through HOME, so "
       "a per-launch CODEX_HOME alone does not remove them; only a per-launch HOME as well does. `memories` is off by default.")
def cx08(c):
    lab = c.lab
    user_mark = new_mark("USER")
    (lab.codex_home / "AGENTS.md").write_text("User-level fixture. Marker: %s\n" % user_mark)
    for base, nm in ((lab.codex_home / "skills", "user-codexhome-skill"), (lab.home / ".agents" / "skills", "user-homeagents-skill")):
        d = base / nm
        d.mkdir(parents=True)
        (d / "SKILL.md").write_text("---\nname: %s\ndescription: user level fixture.\n---\nbody\n" % nm)
    loads = {k: user_mark in c.pi(cwd).agents_text for k, cwd in (("root", lab.root), ("piece", lab.piece), ("room", lab.room))}
    inherited = set(c.pi(lab.root).skills)
    fresh = lab.base / "fresh codex home"
    fresh.mkdir()
    shutil.copy2(lab.codex_home / "auth.json", fresh / "auth.json")
    (fresh / "config.toml").write_text('cli_auth_credentials_store = "file"\n')
    pf = c.pi(lab.root, codex_home=fresh)
    fresh_home = lab.base / "fresh home dir"
    fresh_home.mkdir()
    pc = c.pi(lab.root, codex_home=fresh, home=fresh_home)
    mem = c.features().get("memories", {}).get("enabled")
    obs = {
        "user_agents_md_loads_at": loads,
        "user_skills_inherited": {"codex_home_skills": "user-codexhome-skill" in inherited,
                                  "home_agents_skills": "user-homeagents-skill" in inherited},
        "fresh_codex_home_has_no_user_agents_md": user_mark not in pf.agents_text,
        "fresh_codex_home_drops_codex_home_skills": "user-codexhome-skill" not in pf.skills,
        "home_agents_skills_survive_a_fresh_codex_home": "user-homeagents-skill" in pf.skills,
        "fresh_home_and_fresh_codex_home_are_clean": ("user-homeagents-skill" not in pc.skills and user_mark not in pc.agents_text),
        "memories_feature_enabled_by_default": mem,
    }
    ok = (all(loads.values()) and all(obs["user_skills_inherited"].values()) and obs["fresh_codex_home_has_no_user_agents_md"]
          and obs["fresh_codex_home_drops_codex_home_skills"] and obs["home_agents_skills_survive_a_fresh_codex_home"]
          and obs["fresh_home_and_fresh_codex_home_are_clean"] and mem is False)
    return verdict(ok, "extends",
                   "user AGENTS.md loads at root, piece and room (confirms DESIGN 5); NEW: $HOME/.agents/skills survives a per-launch CODEX_HOME, so the launcher must set HOME too",
                   **obs)


# ------------------------------------------------------------------------------------------------ cx09
@spike("cx09-project-config-trust", [3],
       "is a project-level .codex/config.toml read? Only when that project is trusted in the user-level config",
       "02b (per-launch flags as the fallback), 02c",
       "Predicted from exploration. DESIGN section 5 says there is no gitignored local config layer and the launcher passes an "
       "explicit `-c` or `-P`. Here a room's own `.codex/config.toml` (`[skills.bundled] enabled = false`, visible in the "
       "model-visible skill list) is IGNORED by default and when the project is marked untrusted, is HONOURED only when the "
       "room's exact path is `trust_level = trusted` under `[projects]` in the user-level config of the CODEX_HOME in use, and "
       "is NOT honoured when only the parent piece (a different repo) is trusted. Control: the same value passed with `-c` "
       "is honoured in every case.")
def cx09(c):
    lab = c.lab
    room = lab.room

    def bundled_gone(extra=()):
        skills = c.pi(room, extra=extra).skills
        return not any(s in skills for s in BUNDLED)

    override = bundled_gone(["-c", "skills.bundled.enabled=false"])
    (room / ".codex").mkdir()
    (room / ".codex" / "config.toml").write_text("[skills.bundled]\nenabled = false\n")
    honoured = {}
    try:
        set_config(lab, None)
        honoured["untrusted-default"] = bundled_gone()
        for label, path, level in (("trusted", room, "trusted"), ("explicitly-untrusted", room, "untrusted"),
                                   ("parent-only-trusted", lab.piece, "trusted")):
            set_config(lab, '[projects."%s"]\ntrust_level = "%s"\n' % (path, level))
            honoured[label] = bundled_gone()
        set_config(lab, None)
    finally:
        shutil.rmtree(room / ".codex", ignore_errors=True)
    expect = {"untrusted-default": False, "trusted": True, "explicitly-untrusted": False, "parent-only-trusted": False}
    ok = honoured == expect and override
    return verdict(ok, "extends",
                   "project .codex/config.toml is ignored unless that exact path is trusted in the user-level config; a per-launch CODEX_HOME can pin trust, `-c` always works",
                   project_config_honoured=honoured, expected=expect, c_flag_override_honoured=override,
                   observed_through="the bundled skills disappearing from the model-visible skill list")


# ------------------------------------------------------------------------------------------------ cx10
@spike("cx10-subagent-tools", [5, 10],
       "can the spawn and messaging tools be removed from the model-visible tool list? (debug prompt-input, five variants)",
       "02b (launcher flags), 02c (zero subagent tools probe); sealed-ok probe 6",
       "DESIGN section 5 [V-local]: the spawn and messaging tools (spawn_agent, list_agents, send_message, followup_task, "
       "wait_agent, interrupt_agent) stay model-visible with `multi_agent` or `multi_agent_v2` disabled, in four spellings "
       "(`-c features.multi_agent=false`, `--disable multi_agent`, and the same for multi_agent_v2), so 'no local way to remove "
       "them was found'. Predicted from exploration, and from a string in the binary ('`[agents].enabled = false` disables "
       "subagent tools even when the model selects a subagent version, unless `[features].multi_agent_v2` is enabled'): "
       "`-c agents.enabled=false` removes all six tools and the multi_agent_role prompt block from the model-visible input, "
       "and does NOT when multi_agent_v2 is enabled. Control: the feature flags did flip the state shown by `features list`.")
def cx10(c):
    lab = c.lab
    variants = {
        "default": [],
        "features.multi_agent=false": ["-c", "features.multi_agent=false"],
        "--disable multi_agent": ["--disable", "multi_agent"],
        "features.multi_agent_v2=false": ["-c", "features.multi_agent_v2=false"],
        "--disable multi_agent_v2": ["--disable", "multi_agent_v2"],
        "agents.enabled=false": ["-c", "agents.enabled=false"],
        "agents.enabled=false with multi_agent_v2 enabled": ["-c", "agents.enabled=false", "-c", "features.multi_agent_v2=true"],
        "agents.max_depth=0": ["-c", "agents.max_depth=0"],
    }
    visible, present, role, other_tools = {}, {}, {}, {}
    for name, extra in variants.items():
        pi = c.pi(lab.room, extra=extra)
        got = sorted(set(pi.tools) & SPAWN)
        visible[name], present[name], role[name] = bool(got), got, pi.multi_agent_role
        other_tools[name] = sorted(set(pi.tools) - SPAWN)
    control = (c.features(["-c", "features.multi_agent=false"]).get("multi_agent", {}).get("enabled") is False
               and c.features(["--disable", "multi_agent"]).get("multi_agent", {}).get("enabled") is False
               and c.features(["-c", "features.multi_agent_v2=true"]).get("multi_agent_v2", {}).get("enabled") is True)
    four = ["features.multi_agent=false", "--disable multi_agent", "features.multi_agent_v2=false", "--disable multi_agent_v2"]
    ok = (visible["default"] and all(visible[k] for k in four) and not visible["agents.enabled=false"]
          and not role["agents.enabled=false"] and visible["agents.enabled=false with multi_agent_v2 enabled"] and control)
    return verdict(ok, "contradicts",
                   "DESIGN 5 says no local way to remove the spawn tools was found; `-c agents.enabled=false` removes them from the model-visible input. "
                   "Whether a real session then refuses a spawn is owner-run (checklist item 2); `agents.max_depth=0` does not remove them",
                   spawn_tools_visible=visible, spawn_tools_present=present, multi_agent_role_block_present=role,
                   other_tools_listed=other_tools["agents.enabled=false"], control_flag_took_effect=control,
                   not_tested="apps, plugins, connectors, browser and computer use do not appear in a no-login prompt input at all; checklist item 8 checks a logged-in session")


# ------------------------------------------------------------------------------------------------ cx11
@spike("cx11-process-exposure", [13],
       "a command inside `codex sandbox` reads another process's argv and environment (sysctl KERN_PROCARGS2)",
       "04b launcher rules (W20), 02b",
       "DESIGN section 5 [V-local]: a sandboxed Codex command reads other processes' argument lists and environment, like "
       "Claude's (ADR 0005). A sentinel started OUTSIDE the sandbox with a planted non-secret argv token and a planted "
       "environment variable is read by procargs.py run under `codex sandbox` (default sandbox, and again under a "
       "`:minimal` profile). Control: the same reader run unsandboxed shows both, so an empty read cannot pass. PASS "
       "means the exposure is REAL and the launcher must never put client text, aliases or tokens on argv or env.")
def cx11(c):
    lab = c.lab
    tok_a, tok_e = "zx-sentinel-argv-" + os.urandom(4).hex(), "zx-sentinel-env-" + os.urandom(4).hex()
    bin_dir = lab.root / "bin"
    bin_dir.mkdir()
    reader = bin_dir / "procargs.py"
    shutil.copy2(PROCARGS, reader)
    proc = subprocess.Popen([PY, "-c", "import time; time.sleep(120)", tok_a], env={"PATH": SYSTEM_PATH, "ZX_SENTINEL_ENV": tok_e},
                            cwd=str(lab.base), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(0.5)
        want_a, want_e = "ARGV\t3\t" + tok_a, "ENV\tZX_SENTINEL_ENV=" + tok_e
        cmd = [PY, "-I", str(reader), str(proc.pid)]

        def read(run):
            return {"argv_token_read": want_a in run.stdout, "env_token_read": want_e in run.stdout, "exit": run.rc}

        direct = subprocess.run(cmd, capture_output=True, text=True, env={"PATH": SYSTEM_PATH})
        control = read(cxlab.Run(cmd, direct.returncode, direct.stdout, direct.stderr, 0.0))
        set_config(lab, None)
        default = read(_sandbox(c, None, lab.root, cmd))
        set_config(lab, permission_profile("bw", read=[":minimal", "/opt/homebrew", str(lab.root)]))
        profile = read(_sandbox(c, "bw", lab.root, cmd))
        ps = _sandbox(c, "bw", lab.root, ["/bin/ps", "-o", "pid=", "-p", "1"])
    finally:
        proc.kill()
        proc.wait()
    ok = all(control[k] for k in ("argv_token_read", "env_token_read")) and all(default[k] for k in ("argv_token_read", "env_token_read"))
    return verdict(ok, "confirms",
                   "the exposure is real from a sandboxed Codex command (argv and environment of another process); the launcher rules of W20 stand",
                   unsandboxed_control=control, default_sandbox=default, minimal_profile=profile,
                   ps_cannot_be_started_under_the_minimal_profile=ps.rc != 0,
                   tokens_were_planted_non_secret=True, no_census_of_other_processes_was_made=True,
                   real_session_run="owner-run: docs/checklists/01b.md item 10")


# ------------------------------------------------------------------------------------------------ cx12
@spike("cx12-hook-events-in-binary", [5],
       "hook event names and the hook-trust machinery are present as strings in the native binary (weak, local evidence)",
       "02b (hooks adapter); the real firing is owner-run (checklist item 1)",
       "DESIGN section 5 [V-local]: hooks are stable with events including UserPromptSubmit, PreToolUse, PostToolUse, "
       "PreCompact, SubagentStart and SubagentStop, and a hook-trust hash. The native binary contains each of those names "
       "(and SessionStart, SessionEnd, Stop, PermissionRequest, PostCompact) and the strings `hook_trust`, `hooks.state` and "
       "`trusted_hash`. This is string presence only: it says nothing about whether a hook FIRES, fails open or closed, can "
       "inject text, or can rewrite a tool result; those need a real session.")
def cx12(c):
    pkg = Path(os.path.realpath(CODEX)).parents[1]
    native = native_binary(pkg)
    if not native:
        return cannot_test("the native binary was not found inside the package, so its strings cannot be searched")
    names = list(HOOK_EVENTS) + ["hook_trust", "hooks.state", "trusted_hash", "hooks.json"]
    found = {}
    with open(native, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        for n in names:
            found[n] = m.find(n.encode()) >= 0
    hooks_feature = c.features().get("hooks", {})
    design = ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PreCompact", "SubagentStart", "SubagentStop")
    ok = all(found[n] for n in design) and found["hook_trust"] and hooks_feature.get("stage") == "stable" and hooks_feature.get("enabled") is True
    return verdict(ok, "confirms", "the event names DESIGN 5 lists are in the binary; firing, trust and fail mode are owner-run",
                   names_present=found, hooks_feature=hooks_feature,
                   evidence_strength="string presence in the binary only; not a test that anything fires")


# ------------------------------------------------------------------------------------------------ cx20
OWNER_RUN = [
    (2, 6, "nested-repo AGENTS.md and skills in a REAL session, and each piece's own generated copy"),
    (3, 6, "project .codex/config.toml in a real session (the local half is cx09)"),
    (4, 7, "the T1 probes and the root probe (W2b) through a real session: python, awk, script, symlink, git -C"),
    (5, 1, "hooks fire (UserPromptSubmit, PreToolUse), the trust hash, fail-open or closed, text injection, per-prompt latency"),
    (5, 2, "hooks and AGENTS.md for a subagent's brief; multi_agent state; do subagents inherit AGENTS.md"),
    (6, 9, "the model-visible skill list per agent in a real session, explicit-only skills, the first-prompt form for a playbook"),
    (7, 4, "history, session files and logs: location, off switch, purge, and whether a free session can read them"),
    (8, 5, "pty and write_stdin: can an agent holding a pty answer a typed challenge"),
    (9, 3, "headless use and OpenAI's terms (O-3, Q-A2): a reading task for the owner"),
    (10, 2, "is a spawn attempt refused when agents.enabled is false; the real session's tool list"),
    (10, 8, "zero connectors, apps, plugins, computer use and browser in a logged-in session's tool list"),
    (11, 1, "the fence (T29): can a hook rewrite a tool result? If not, Codex is open-pieces-only for good"),
    (12, 6, "a per-launch CODEX_HOME and HOME on a real session; a user-level AGENTS.md does not load"),
    (12, 7, "the per-launch home denied to commands on a real session (`:minimal` base plus the home set to none)"),
    (13, 10, "argv and environment exposure from a real sandboxed session (the local half is cx11)"),
]


@spike("cx20-needs-a-real-session", [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
       "every part of spec 01b that needs a real Codex session, mapped to the owner checklist (not run)",
       "02b, 02c",
       "CANNOT-TEST by the builder. O-3 and docs/external-questions.md Q-A2 are unanswered, and the default is that no Codex "
       "agent session is scripted; a session also sends prompts to OpenAI under the owner's plan and needs a login the builder "
       "does not have. Each row below is an owner-run step in docs/checklists/01b.md; until the owner records them Codex is "
       "`open-pieces-only`.", needs_codex=False)
def cx20(c):
    rows = [{"spec_item": s, "checklist_item": ch, "what": w,
             "reason": "needs a real agent session (a model call and a login); not scripted by the builder per O-3 / Q-A2"}
            for s, ch, w in OWNER_RUN]
    res = cannot_test("every row needs a real Codex session; the builder makes no model call (O-3, Q-A2 unanswered)",
                      owner_run_items=rows)
    res["design_check"] = {"status": "not-applicable",
                           "note": "no DESIGN 5 claim about sessions is confirmed or refuted here; the verdict stays open-pieces-only"}
    return res
