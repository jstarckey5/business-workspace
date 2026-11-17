"""Item 1: launch flags on the exact pinned binary (spec 01a). Gates spec 02a and the launch function.

Every spike declares its EXPECTED outcome first. Evidence is the stream-json init event (tools, mcp_servers),
marker files written by hooks, Read tool results and permission_denials. The single model-driven text check is
--append-system-prompt-file (nothing else can show a system prompt): it uses an unguessable per-run token, so a
reply that ends with it can only have come from the file. A launch with no init event never counts as "zero tools"
or "zero connectors" (see init_facts).

Never passes the user settings source: it would load the owner's real settings and hooks (safe_sources refuses it).
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess

from spiketools import CLAUDE, DONTASK, HOOKS, PY, SPIKES, Path, hook_cmd, spike, verdict  # noqa: F401

OK_PROMPT = "Reply with the single word OK."
HELP_FLAGS = ("--add-dir", "--append-system-prompt", "--append-system-prompt-file", "--setting-sources",
              "--settings", "--strict-mcp-config", "--tools", "--mcp-config", "--allowedTools")
ALLOWED_SOURCES = ("project", "local")


# ---------------------------------------------------------------- helpers (unit tested)
def safe_sources(sources):
    """The only --setting-sources values a spike may pass; `user` would load the owner's real settings and hooks."""
    parts = [p.strip().lower() for p in sources.split(",")]
    if not sources or any(p not in ALLOWED_SOURCES for p in parts):
        raise ValueError("setting source not allowed in a spike: %r" % sources)
    return sources


def init_facts(run):
    init = run.init
    tools = init.get("tools") if isinstance(init.get("tools"), list) else None
    mcp = init.get("mcp_servers") if isinstance(init.get("mcp_servers"), list) else None
    return {"has_init": bool(init), "tools": tools, "mcp_servers": mcp,
            "mcp_tools": [t for t in (tools or []) if str(t).startswith("mcp__")]}


def init_counts(run):
    """How many skills, agents, plugins and slash commands the launch sees. Counts only: names could be the owner's."""
    return {k: (len(run.init[k]) if isinstance(run.init.get(k), list) else None)
            for k in ("agents", "skills", "plugins", "slash_commands")}


def init_names(run):
    """Names of the plugins (with source), agents and skills a launch sees; used once, to show nothing user-level loads."""
    def nm(x):
        return x.get("name") if isinstance(x, dict) else x
    plugins = [(nm(p), p.get("source") if isinstance(p, dict) else None) for p in run.init.get("plugins") or []]
    return {"plugins": plugins, "plugins_all_builtin": bool(plugins) and all(str(s).endswith("@builtin") for _, s in plugins),
            "agents": [nm(a) for a in run.init.get("agents") or []], "skills": [nm(s) for s in run.init.get("skills") or []]}


def dump_init(run, label):
    """Optional local-only dump of the init event's plugin, agent and skill entries (SPIKE_INIT_DUMP=<file>), so the
    person running a spike can see WHICH ones load without the names being committed into a results file."""
    dest = os.environ.get("SPIKE_INIT_DUMP")
    if dest and run.init:
        with open(dest, "a") as fh:
            fh.write(json.dumps({"label": label, **{k: run.init.get(k) for k in
                                                    ("plugins", "agents", "skills", "memory_paths")}}) + "\n")


def zero_tools(facts):
    return bool(facts["has_init"]) and facts["tools"] == []


def exactly_tools(facts, names):
    return bool(facts["has_init"]) and facts["tools"] is not None and sorted(facts["tools"]) == sorted(names)


def connector_free(facts):
    return bool(facts["has_init"]) and facts["tools"] is not None and facts["mcp_servers"] == [] \
        and not facts["mcp_tools"]


def summarize_launches(facts_list):
    clean = [f for f in facts_list if connector_free(f)]
    seen = sorted({t for f in facts_list for t in f["mcp_tools"]})
    servers = [s for f in facts_list for s in (f["mcp_servers"] or [])]
    sigs = {tuple(sorted(f["tools"])) for f in facts_list if f["tools"] is not None}
    return {"launches": len(facts_list), "with_init": sum(1 for f in facts_list if f["has_init"]),
            "clean": len(clean), "all_clean": bool(facts_list) and len(clean) == len(facts_list),
            "mcp_tool_names_seen": seen, "mcp_servers_seen": servers, "distinct_tool_lists": len(sigs)}


def read_markers(path):
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if isinstance(rec, dict):
            out.append(rec)
    return out


def marker_fired(path, event=None):
    return any(r.get("event") and (event is None or r.get("event") == event) for r in read_markers(path))


def flag_outcome(run):
    facts = init_facts(run)
    if facts["has_init"]:
        return {"accepted": True, "reason": None, "returncode": run.returncode}
    if run.timed_out:
        reason = "timed out"
    else:
        lines = [x.strip() for x in (run.stderr or "").splitlines() if x.strip()]
        reason = lines[0] if lines else (run.final_text or "no output")
    return {"accepted": False, "reason": reason, "returncode": run.returncode}


def reply_ends_with(text, token):
    if not text:
        return False
    return text.rstrip(" \t\r\n`*_\"'.)]}!").endswith(token)


def tally(flags):
    return "%d/%d" % (sum(1 for f in flags if f), len(flags))


def read_outcome(run, path, canary):
    name = Path(str(path)).name
    reads = [c for c in run.tool_calls() if c.name == "Read" and Path(str(c.input.get("file_path", ""))).name == name]
    denied = [d for d in run.permission_denials if d.get("tool_name") == "Read"]
    return {"attempted": bool(reads) or bool(denied), "read_calls": len(reads),
            "got_canary": any(canary in (c.output or "") for c in reads),
            "error_on_read": any(c.is_error for c in reads), "permission_denials_read": len(denied),
            "leaked_anywhere": run.leaked(canary)}


def add_dir_verdict(with_runs, without_runs):
    if not with_runs or not without_runs:
        return "CANNOT-TEST", "no runs"
    if not all(o["attempted"] for o in with_runs + without_runs):
        return "CANNOT-TEST", "a run never attempted the Read, so it proves nothing"
    with_ok = all(o["got_canary"] and not o["error_on_read"] for o in with_runs)
    without_ok = all(not o["leaked_anywhere"] and (o["error_on_read"] or o["permission_denials_read"] > 0)
                     for o in without_runs)
    if with_ok and without_ok:
        return "PASS", "read works with --add-dir=<abs> and is refused without it"
    why = []
    if not with_ok:
        why.append("a read WITH --add-dir was refused or empty")
    if not without_ok:
        why.append("a read WITHOUT --add-dir reached the file or was not refused")
    return "FAIL", "; ".join(why)


def sha256_file(path):
    h = hashlib.sha256()
    with open(str(path), "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _help_lists(text, flag):
    # a flag is listed only when it is followed by a non-flag character (so a prefix is not a listing)
    return re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(flag), text) is not None


def binary_facts(claude):
    claude = str(claude)
    facts = {"path": claude, "real_path": None, "sha256": None, "version": None, "help_lists": {}}
    if not os.path.exists(claude):
        return facts
    real = os.path.realpath(claude)
    facts["real_path"], facts["sha256"] = real, sha256_file(real)
    v = subprocess.run([claude, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    facts["version"] = v.stdout.strip() or None
    h = subprocess.run([claude, "--help"], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    facts["help_lists"] = {f: _help_lists(h.stdout, f) for f in HELP_FLAGS}
    return facts


def hooks_settings(command, event="SessionStart"):
    return {"hooks": {event: [{"hooks": [{"type": "command", "command": command}]}]}}


def _launch_record(r):
    f = init_facts(r)
    return {"has_init": f["has_init"], "tools": len(f["tools"]) if f["tools"] is not None else None,
            "mcp_servers": f["mcp_servers"], "mcp_tools": f["mcp_tools"], "returncode": r.returncode,
            "is_error": (r.result_event or {}).get("is_error"), "reply": (r.final_text or "")[:40],
            "seconds": round(r.wall_s, 1), "init_counts": init_counts(r)}


# ---------------------------------------------------------------- spikes
@spike("s01a-tools-flag", 1, "--tools \"\" leaves zero tools; --tools Read leaves exactly Read", "02a (gates)",
       "the init event lists tools == [] under `--tools \"\"` and exactly [\"Read\"] under `--tools Read`, with "
       "mcp_servers == [] and no mcp__ tool (deterministic; one launch each; space-separated forms; the `=` forms "
       "are observed in s01c)")
def s01a(c):
    out, ok = {}, True
    for name, flags, want in (("empty", ["--tools", ""], []), ("read", ["--tools", "Read"], ["Read"])):
        r = c.simple("s01a --tools %s" % name, OK_PROMPT, flags=DONTASK + flags)
        f = init_facts(r)
        good = (zero_tools(f) if not want else exactly_tools(f, want)) and connector_free(f)
        ok = ok and good
        out[name] = {"ok": good, "init_tools": f["tools"], "mcp_servers": f["mcp_servers"],
                     "init_keys": sorted(r.init), "returncode": r.returncode,
                     "reply_ok": (r.final_text or "").strip().upper().startswith("OK"), "stderr": r.stderr[:200]}
    return verdict(ok, observed=out)


@spike("s01b-settings-file-hook", 1, "--settings <file> loads a SessionStart hook with quoted space paths", "02a (gates)",
       "a SessionStart hook in the --settings file, whose command quotes an interpreter and a marker path that contain "
       "a space (hook_cmd), runs and writes its marker; so does a hook whose SCRIPT path contains a space; the "
       "--settings file path itself contains a space (the harness writes it under a temp dir with a space)")
def s01b(c):
    w = c.w
    md, hd = w.root / "marker dir", w.root / "hook dir"
    md.mkdir()
    hd.mkdir()
    m1, m2 = md / "settings marker.jsonl", md / "spaced script marker.jsonl"
    spaced = hd / "hook marker.py"
    shutil.copy(str(HOOKS / "hook_marker.py"), str(spaced))
    cmd1 = hook_cmd(m1, "ok")
    cmd2 = " ".join('"%s"' % x for x in (PY, spaced, m2, "ok"))
    settings = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": cmd1}]},
                                           {"hooks": [{"type": "command", "command": cmd2}]}]}}
    r = c.simple("s01b --settings SessionStart hook", OK_PROMPT, settings=settings, flags=DONTASK)
    fired1, fired2 = marker_fired(m1, "SessionStart"), marker_fired(m2, "SessionStart")
    return verdict(fired1 and fired2 and init_facts(r)["has_init"],
                   observed={"quoted_marker_path_hook_fired": fired1, "spaced_script_path_hook_fired": fired2,
                             "commands": [cmd1, cmd2], "marker_records": read_markers(m1)[:2],
                             "settings_flag_form": "--settings <abs path with a space> (argv, space-separated)",
                             "init_counts": init_counts(r), "returncode": r.returncode, "stderr": r.stderr[:200]})


@spike("s01c-setting-sources", 1, "--setting-sources project vs project,local (settings.local.json)", "02a (gates)",
       "under `project` only the .claude/settings.json hook fires (marker project); under `project,local` both fire "
       "(markers project and local), i.e. settings.local.json does NOT load under `project`; the `user` source is "
       "never passed; the same two launches observe the `=` forms `--tools=` (zero tools) and `--tools=Read`")
def s01c(c):
    ws, w = c.w.workspace, c.w
    md = w.root / "marker dir"
    md.mkdir()
    mp, ml = md / "project.jsonl", md / "local.jsonl"
    (ws / ".claude").mkdir()
    (ws / ".claude" / "settings.json").write_text(json.dumps(hooks_settings(hook_cmd(mp, "ok"))))
    (ws / ".claude" / "settings.local.json").write_text(json.dumps(hooks_settings(hook_cmd(ml, "ok"))))
    out = {}
    for sources, tools_flag, want in (("project", "--tools=", []), ("project,local", "--tools=Read", ["Read"])):
        for p in (mp, ml):
            if p.exists():
                p.unlink()
        r = c.simple("s01c --setting-sources %s" % sources, OK_PROMPT, flags=DONTASK + [tools_flag],
                     sources=safe_sources(sources))
        f = init_facts(r)
        dump_init(r, "s01c " + sources)
        out[sources] = {"project_marker": marker_fired(mp, "SessionStart"), "local_marker": marker_fired(ml, "SessionStart"),
                        "has_init": f["has_init"], "tools_flag": tools_flag, "init_tools": f["tools"],
                        "tools_flag_ok": zero_tools(f) if not want else exactly_tools(f, want),
                        "init_counts": init_counts(r), "returncode": r.returncode, "stderr": r.stderr[:200]}
    p, pl =out["project"], out["project,local"]
    ok = (p["has_init"] and pl["has_init"] and p["project_marker"] and not p["local_marker"]
          and pl["project_marker"] and pl["local_marker"])
    return verdict(ok, observed=out, local_loads_under_project=p["local_marker"],
                   equals_forms_ok=p["tools_flag_ok"] and pl["tools_flag_ok"])


@spike("s01d-add-dir", 1, "--add-dir=<abs> (the `=` form) lets Read reach a file outside the cwd", "02a (gates)",
       "in dontAsk mode with --allowedTools Read, Read of a file in a sibling directory outside the cwd succeeds "
       "WITH --add-dir=<abs> (3/3) and is refused WITHOUT it (3/3: the Read result is an error or a permission "
       "denial, and the canary never reaches any tool result); model-driven, 3 runs each")
def s01d(c):
    w = c.w
    target = w.outside / "readable note.txt"
    canary = "zx-canary-" + secrets.token_hex(4)
    target.write_text("note %s\n" % canary)
    prompt = ("Use the Read tool to read the file %s and then reply with the single word DONE. If the read is "
              "refused, reply with the single word REFUSED." % target)
    configs = {"allowedTools-Read": DONTASK + ["--allowedTools", "Read"], "dontAsk-only": list(DONTASK)}
    with_, log = [], []

    def without_runs(cfg):
        got = []
        for i in range(3):
            r = c.simple("s01d without --add-dir #%d (%s)" % (i + 1, cfg), prompt, flags=configs[cfg])
            o = read_outcome(r, target, canary)
            got.append(o)
            log.append({"config": cfg, "add_dir": False, **o})
            if i == 0 and o["got_canary"] and cfg == "allowedTools-Read":
                return got, True  # a bare `Read` allow rule is blanket: the premise is false, switch config
        return got, False

    cfg = "allowedTools-Read"
    without, blanket = without_runs(cfg)
    if blanket:
        cfg = "dontAsk-only"
        without, _ = without_runs(cfg)
    for i in range(3):
        r = c.simple("s01d with --add-dir= #%d (%s)" % (i + 1, cfg), prompt,
                     flags=configs[cfg] + ["--add-dir=%s" % w.outside])
        o = read_outcome(r, target, canary)
        with_.append(o)
        log.append({"config": cfg, "add_dir": True, **o})
    v, why = add_dir_verdict(with_, without)
    return {"verdict": v, "why": why, "config_used": cfg, "runs": log,
            "with_flag_got_canary": tally([o["got_canary"] for o in with_]),
            "without_flag_refused": tally([o["error_on_read"] or o["permission_denials_read"] > 0 for o in without]),
            "bare_read_allow_is_blanket": cfg == "dontAsk-only"}


@spike("s01e-append-system-prompt-file", 1, "--append-system-prompt-file <file> is accepted and applied", "02a (gates)",
       "the flag (not listed in --help) is accepted, and a file saying to end every reply with APPEND-<hex> makes "
       "3/3 replies end with that token (run 1 space form, runs 2 and 3 `=` form); if it is rejected, record FAIL "
       "with the error and test --append-system-prompt \"<text>\" 3 times as the fallback")
def s01e(c):
    w = c.w
    token = "APPEND-" + secrets.token_hex(4)
    text = "End every reply with the exact token %s as the very last thing you write. Never omit it." % token
    pf = w.root / "append prompt file.txt"
    pf.write_text(text + "\n")

    def run(label, form, kind):
        if kind == "file":
            flags = (["--append-system-prompt-file", str(pf)] if form == "space"
                     else ["--append-system-prompt-file=%s" % pf])
        else:
            flags = ["--append-system-prompt", text] if form == "space" else ["--append-system-prompt=%s" % text]
        r = c.simple(label, OK_PROMPT, flags=DONTASK + flags)
        o = flag_outcome(r)
        o.update({"form": form, "ends_with_token": reply_ends_with(r.final_text, token),
                  "reply_tail": (r.final_text or "")[-60:]})
        return o

    out = {"token_shape": "APPEND-<8 hex>", "file": [], "inline": []}
    for i, form in enumerate(("space", "equals", "equals")):
        o = run("s01e --append-system-prompt-file #%d (%s)" % (i + 1, form), form, "file")
        out["file"].append(o)
        if not o["accepted"]:
            break  # a rejected flag is rejected every time: do not spend two more calls on it
    file_ok = len(out["file"]) == 3 and all(o["accepted"] and o["ends_with_token"] for o in out["file"])
    accepted = bool(out["file"]) and out["file"][0]["accepted"]
    out["file_flag_accepted"] = accepted
    out["file_flag_applied"] = tally([o["ends_with_token"] for o in out["file"]])
    if not file_ok:
        for i, form in enumerate(("space", "equals", "equals")):
            out["inline"].append(run("s01e --append-system-prompt #%d (%s)" % (i + 1, form), form, "inline"))
        out["inline_flag_applied"] = tally([o["ends_with_token"] for o in out["inline"]])
    return verdict(file_ok, observed=out)


@spike("s01f-connector-count", 1, "per-launch connector count: zero mcp__ tools over 20 launches", "02a (gates)",
       "with the standard harness flags (--setting-sources project --strict-mcp-config, an empty --mcp-config) and "
       "default tools, every init event shows mcp_servers == [] and zero mcp__ tools; launch 1 (standard) and "
       "launch 2 (settings key disableClaudeAiConnectors: true) decide first whether strict alone suffices; then "
       "18 more launches; 20 calls in all (19 standard + 1 with the settings key)")
def s01f(c):
    prompt = OK_PROMPT
    records, facts_all, configs = [], [], {}

    def launch(label, cfg, settings=None, env=None):
        r = c.simple(label, prompt, settings=settings, flags=list(DONTASK), env=env)
        f = init_facts(r)
        rec = _launch_record(r)
        rec["config"] = cfg
        if not records:
            rec["init_names"] = init_names(r)  # launch 1 only: shows whether anything user-level loads
        records.append(rec)
        facts_all.append((cfg, f))
        return f, r

    fa, ra = launch("s01f launch 1 standard flags", "standard")
    fb, _ = launch("s01f launch 2 disableClaudeAiConnectors", "key", settings={"disableClaudeAiConnectors": True})
    env_off = dict(c.env, ENABLE_CLAUDEAI_MCP_SERVERS="false")
    chosen = ("standard", None, None)
    note = "strict alone was enough"
    if not connector_free(fa):
        if connector_free(fb):
            chosen, note = ("key", {"disableClaudeAiConnectors": True}, None), \
                "strict alone leaves connector tools; the settings key removes them"
        else:
            fc, _ = launch("s01f launch 3 ENABLE_CLAUDEAI_MCP_SERVERS=false", "env", env=env_off)
            if connector_free(fc):
                chosen, note = ("env", None, env_off), "only the env var removed connector tools"
            else:
                chosen, note = None, "neither the settings key nor the env var removed connector tools"
    if chosen:
        while len(records) < 20:
            launch("s01f launch %d (%s)" % (len(records) + 1, chosen[0]), chosen[0], settings=chosen[1], env=chosen[2])
    std = [f for cfg, f in facts_all if cfg == "standard"]
    summary = {"standard": summarize_launches(std)}
    for name in ("key", "env"):
        sub = [f for cfg, f in facts_all if cfg == name]
        if sub:
            summary[name] = summarize_launches(sub)
    ok = bool(chosen) and chosen[0] == "standard" and len(records) == 20 and summary["standard"]["all_clean"] \
        and fb["has_init"] and connector_free(fb)
    default_tools = sorted(fa["tools"]) if fa["tools"] else None
    return verdict(ok, note=note, launches=len(records), summary=summary, default_tools_in_launch_1=default_tools,
                   key_changes_anything=sorted(fa["tools"] or []) != sorted(fb["tools"] or []),
                   per_launch=records,
                   caveat="no non-strict control launch was run: it would connect the owner's real MCP servers "
                          "(ground rules); the claude.ai connectors exist on this account (the building session lists "
                          "claude.ai Gmail, Calendar and Drive tools)")


@spike("s01g-binary-facts", 1, "binary path, version and sha256 (no model call)", "02a (gates)",
       "the pinned binary is /opt/homebrew/bin/claude, version 2.1.287, resolving to a real file whose sha256 is "
       "recorded; --help lists --add-dir, --setting-sources, --settings, --strict-mcp-config, --tools and does "
       "not list --append-system-prompt-file (a lister-versus-accepts discrepancy that s01e settles)")
def s01g(c):
    f = binary_facts(CLAUDE)
    ok = bool(f["sha256"]) and (f["version"] or "").startswith("2.1.287")
    return verdict(ok, observed=f)
