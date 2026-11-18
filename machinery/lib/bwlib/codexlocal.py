"""The only way the framework runs the Codex binary without a model (spec 02c, replaced by the WP6 probes).

A local probe may run exactly these Codex verbs: `--version`, `features list`, `debug prompt-input` (renders the prompt input
and prints it; the optional prompt is never sent) and `sandbox -- <command>` (runs a command under the permission profile's
seatbelt; the command may not run codex itself). Every other verb could start a model session, write config or contact the
provider, and `check_argv` refuses it by name (`exec`, `review`, `login`, `resume`, `fork`, `cloud`, `doctor`, `app-server`,
`mcp`, `plugin`, a bare prompt and the rest). The child's environment is built from scratch (HOME, CODEX_HOME, PATH, LC_ALL):
no inherited variable, credential or real path reaches it, and a probe home inside a real credential or config folder is
refused by string comparison alone (nothing here lists or stats the folders it protects).

This is the production twin of the test-side harness `spikes/codex/lib/cxlab.py` (the spikes keep their own copy so they run
without the framework); `tests/unit/test_codexlocal.py` runs the same refusal table against both.
"""
import json
import os
import pwd
import re
import subprocess
from dataclasses import dataclass

CODEX = "/opt/homebrew/bin/codex"
SYSTEM_PATH = "/opt/homebrew/bin:/usr/bin:/bin"
PROTECTED_PARTS = (".claude", ".codex", ".config", ".ssh", "Library/Keychains", ".local/state", ".agents")
TIMEOUT = 90


class LocalRunError(Exception):
    """The requested codex command could start a model session, change state, or reach a real credential folder."""


_VALUE_OPTS = ("-c", "--config", "--enable", "--disable")
_SANDBOX_VALUE_OPTS = _VALUE_OPTS + ("-P", "--permission-profile", "-p", "--profile", "-C", "--cd", "--allow-unix-socket",
                                      "--sandbox-state-readable-root")
_SANDBOX_FLAGS = ("--log-denials", "--include-managed-config", "--sandbox-state-disable-network")
_VERBS = r"(?:exec|e|review|login|logout|resume|fork|cloud|doctor|app-server|mcp|plugin|update|apply|queue|agents)"
_CODEX_RUN = re.compile(r"(?:^|[;&|(]\s*|/|\s)codex(?:\.js)?\s+" + _VERBS + r"\b")
_CODEX_ALONE = re.compile(r"(?:^|[;&|(]\s*)(?:\S*/)?codex(?:\.js)?\s*(?:$|[;&|)])")


def _no_codex_in(command):
    for tok in command:
        if os.path.basename(tok) in ("codex", "codex.js"):
            raise LocalRunError("a sandboxed command may not run codex itself: %r" % tok)
        if (" " in tok or ";" in tok or "&" in tok or "|" in tok) and (_CODEX_RUN.search(tok) or _CODEX_ALONE.search(tok)):
            raise LocalRunError("a sandboxed shell string may not run codex itself")


def check_argv(args):
    """Raise LocalRunError unless `args` is a codex command that needs no model session and changes no state."""
    a = list(args)
    i = 0
    while i < len(a) and a[i] in _VALUE_OPTS:
        i += 2
    rest = a[i:]
    if not rest:
        raise LocalRunError("no subcommand: that would start an interactive model session")
    head, tail = rest[0], rest[1:]
    if head in ("--version", "-V", "--help", "-h"):
        if tail:
            raise LocalRunError("extra arguments after %s" % head)
        return
    if head == "features":
        if tail in (["--help"], ["-h"]) or tail == ["list"]:
            return
        raise LocalRunError("only `features list` is allowed (enable and disable write config)")
    if head == "debug":
        if tail in (["--help"], ["-h"]) or tail[:1] == ["prompt-input"]:
            return
        raise LocalRunError("only `debug prompt-input` is allowed")
    if head == "sandbox":
        if tail in (["--help"], ["-h"]):
            return
        if "--" not in tail:
            raise LocalRunError("`sandbox` needs `--` before the command so the options are unambiguous")
        k = tail.index("--")
        opts, command = tail[:k], tail[k + 1:]
        j = 0
        while j < len(opts):
            if opts[j] in _SANDBOX_VALUE_OPTS and j + 1 < len(opts):
                j += 2
            elif opts[j] in _SANDBOX_FLAGS:
                j += 1
            else:
                raise LocalRunError("unexpected sandbox option %r" % opts[j])
        if not command:
            raise LocalRunError("sandbox without a command")
        _no_codex_in(command)
        return
    raise LocalRunError("subcommand or prompt %r is not allowed (it could start a model session)" % head[:40])


def _real_homes():
    homes = set()
    try:
        homes.add(os.path.abspath(pwd.getpwuid(os.getuid()).pw_dir))
    except KeyError:
        pass
    if os.environ.get("HOME"):
        homes.add(os.path.abspath(os.environ["HOME"]))
    return homes


def _fold(p):
    """Absolute, symlinks resolved (so a link into a credential folder is seen) and case-folded (APFS ignores case by default, so
    `.Codex` is `.codex`). Over-refusing on a case-sensitive volume is harmless."""
    return os.path.realpath(os.path.abspath(str(p))).casefold()


def refuse_real_dir(path):
    """LocalRunError if `path` is, or is inside, a real home's credential or config folder (or is the home itself), whatever its
    spelling: a symlink, a case variant. Resolving a path stats the path itself and its parents only; nothing is listed."""
    p = _fold(path)
    for home in _real_homes():
        h = _fold(home)
        if p == h:
            raise LocalRunError("REFUSED: %s is the real home folder" % path)
        for part in PROTECTED_PARTS:
            guarded = os.path.join(h, part.casefold())
            if p == guarded or p.startswith(guarded + os.sep):
                raise LocalRunError("REFUSED: %s is inside a real configuration or credential folder" % path)


def lab_env(home, codex_home):
    refuse_real_dir(home)
    refuse_real_dir(codex_home)
    return {"HOME": str(home), "CODEX_HOME": str(codex_home), "PATH": SYSTEM_PATH, "LC_ALL": "C"}


@dataclass
class Result:
    code: int
    out: str
    err: str


def run(args, cwd, home, codex_home, codex=CODEX, timeout=TIMEOUT):
    """Run one allowed codex command in `cwd` with a scratch HOME and CODEX_HOME. Never raises on a non-zero exit."""
    check_argv(args)
    env = lab_env(home, codex_home)
    try:
        r = subprocess.run([codex] + list(args), cwd=str(cwd), env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return Result(124, "", "timed out")
    except OSError as e:
        return Result(127, "", "cannot start codex: %s" % (e.strerror or type(e).__name__))
    return Result(r.returncode, r.stdout, r.stderr)


def sandbox(command, cwd, home, codex_home, profile="bw", codex=CODEX):
    """`codex sandbox`. profile=None is the CONTROL: pass an empty `codex_home` so no default profile applies; the default
    sandbox reads everything."""
    args = ["sandbox"] + (["-P", profile, "-C", str(cwd)] if profile else []) + ["--"] + list(command)
    return run(args, cwd, home, codex_home, codex=codex)


def version(home, codex_home, codex=CODEX):
    r = run(["--version"], "/", home, codex_home, codex=codex)
    return r.out.strip() if r.code == 0 else None


# ------------------------------------------------------------------------------------------------ parsing the renderings

_FEATURE = re.compile(r"^(\S+)\s+(\S.*?)\s+(true|false)\s*$")


@dataclass
class PromptInput:
    tools: list
    skills: list
    agents_dirs: list
    agents_text: str
    multi_agent_role: bool
    has_skills_block: bool


def _collect_tools(node, out):
    if isinstance(node, dict):
        if node.get("type") in ("function", "custom") and isinstance(node.get("name"), str):
            out.append(node["name"])
        for v in node.values():
            _collect_tools(v, out)
    elif isinstance(node, list):
        for v in node:
            _collect_tools(v, out)


def parse_prompt_input(text):
    """The tool names, the skill names, the AGENTS.md blocks and the multi-agent flag of a `debug prompt-input` rendering."""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ValueError("prompt-input is not JSON: %s" % e) from None
    if not isinstance(data, list):
        raise ValueError("prompt-input is not a JSON list")
    tools, skills, dirs, texts, role, block = [], [], [], [], False, False
    for item in data:
        if not isinstance(item, dict):
            continue
        if item.get("type") == "additional_tools":
            _collect_tools(item, tools)
        content = item.get("content")
        if item.get("type") != "message" or not isinstance(content, list):
            continue
        for c in content:
            t = c.get("text", "") if isinstance(c, dict) else ""
            if item.get("role") == "developer" and "<skills_instructions>" in t:
                block = True
                after = t.split("### Available skills", 1)[-1]
                skills += re.findall(r"^- ([A-Za-z0-9_.:-]+): ", after, re.M)
            if item.get("role") == "developer" and "<multi_agent_role>" in t:
                role = True
            if item.get("role") == "user" and t.startswith("# AGENTS.md instructions for "):
                dirs.append(t.split("\n", 1)[0][len("# AGENTS.md instructions for "):].strip())
                texts.append(t)
    return PromptInput(tools, skills, dirs, "\n".join(texts), role, block)


def parse_features(text):
    out = {}
    for line in text.splitlines():
        m = _FEATURE.match(line)
        if m:
            out[m.group(1)] = {"stage": m.group(2).strip(), "enabled": m.group(3) == "true"}
    return out
