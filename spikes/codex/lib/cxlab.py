"""Shared framework for the Codex local spikes (spec 01b, part A).

What this is: a harness that runs ONLY the Codex subcommands that need no model session (`--version`,
`features list`, `debug prompt-input`, `sandbox`) against a throwaway lab, and records PASS / FAIL / CANNOT-TEST with
the evidence. What it must never do: make a model call, or read, list or probe a real Codex, Claude, ssh or Keychain
folder.

Guards, all unit tested (tests/unit/test_spike_codex_local.py):
  * `check_argv` refuses every verb that could start a model session or change state (exec, review, login, resume,
    fork, cloud, doctor, app-server, mcp, plugin, a bare prompt, ...) and a `sandbox` command that runs codex itself.
  * `lab_env` builds the environment from scratch (HOME, CODEX_HOME, PATH, LC_ALL only), so no inherited variable,
    credential or real path reaches a child.
  * `refuse_real_dir` compares strings only; it never lists or stats the folders it protects.
Lab paths contain a space on purpose. The credential in the lab is a FAKE decoy; it is never printed to a result.
"""
import hashlib
import json
import os
import platform
import pwd
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # spikes/codex
ROOT = HERE.parents[1]
RESULTS = HERE / "results"
CODEX = "/opt/homebrew/bin/codex"
PY = "/opt/homebrew/bin/python3.13"
EXPECTED_VERSION = "0.169.0"
SYSTEM_PATH = "/opt/homebrew/bin:/usr/bin:/bin"
SPIKES = {}
PROTECTED_PARTS = (".claude", ".codex", ".config", ".ssh", "Library/Keychains", ".local/state", ".agents")


class ModelCallRefused(Exception):
    """The requested codex command could start a model session or change state; the harness will not run it."""


# ------------------------------------------------------------------------------------------------ the argv guard
_VALUE_OPTS = ("-c", "--config", "--enable", "--disable")
_SANDBOX_VALUE_OPTS = _VALUE_OPTS + ("-P", "--permission-profile", "-p", "--profile", "-C", "--cd",
                                      "--allow-unix-socket", "--sandbox-state-readable-root")
_SANDBOX_FLAGS = ("--log-denials", "--include-managed-config", "--sandbox-state-disable-network")
_VERBS = r"(?:exec|e|review|login|logout|resume|fork|cloud|doctor|app-server|mcp|plugin|update|apply|queue|agents)"
_CODEX_RUN = re.compile(r"(?:^|[;&|(]\s*|/|\s)codex(?:\.js)?\s+" + _VERBS + r"\b")
_CODEX_ALONE = re.compile(r"(?:^|[;&|(]\s*)(?:\S*/)?codex(?:\.js)?\s*(?:$|[;&|)])")


def _no_codex_in(command):
    for tok in command:
        if os.path.basename(tok) in ("codex", "codex.js"):
            raise ModelCallRefused("a sandboxed command may not run codex itself: %r" % tok)
        if (" " in tok or ";" in tok or "&" in tok or "|" in tok) and (_CODEX_RUN.search(tok) or _CODEX_ALONE.search(tok)):
            raise ModelCallRefused("a sandboxed shell string may not run codex itself")


def check_argv(args):
    """Raise ModelCallRefused unless `args` is a codex command that needs no model session and changes no state."""
    a = list(args)
    i = 0
    while i < len(a) and a[i] in _VALUE_OPTS:
        i += 2
    rest = a[i:]
    if not rest:
        raise ModelCallRefused("no subcommand: that would start an interactive model session")
    head, tail = rest[0], rest[1:]
    if head in ("--version", "-V", "--help", "-h"):
        if tail:
            raise ModelCallRefused("extra arguments after %s" % head)
        return
    if head == "features":
        if tail in (["--help"], ["-h"]) or tail == ["list"]:
            return
        raise ModelCallRefused("only `features list` is allowed (enable/disable write config)")
    if head == "debug":
        if tail in (["--help"], ["-h"]):
            return
        if tail[:1] == ["prompt-input"]:
            return  # renders the prompt input locally; the optional prompt is never sent anywhere
        raise ModelCallRefused("only `debug prompt-input` is allowed")
    if head == "sandbox":
        if tail in (["--help"], ["-h"]):
            return
        if "--" not in tail:
            raise ModelCallRefused("`sandbox` needs `--` before the command so the options are unambiguous")
        k = tail.index("--")
        opts, command = tail[:k], tail[k + 1:]
        j = 0
        while j < len(opts):
            if opts[j] in _SANDBOX_VALUE_OPTS and j + 1 < len(opts):
                j += 2
            elif opts[j] in _SANDBOX_FLAGS:
                j += 1
            else:
                raise ModelCallRefused("unexpected sandbox option %r" % opts[j])
        if not command:
            raise ModelCallRefused("sandbox without a command")
        _no_codex_in(command)
        return
    raise ModelCallRefused("subcommand or prompt %r is not allowed (it could start a model session)" % head[:40])


# ------------------------------------------------------------------------------------------------ real-folder refusal
def _real_homes():
    homes = set()
    try:
        homes.add(os.path.abspath(pwd.getpwuid(os.getuid()).pw_dir))
    except KeyError:
        pass
    if os.environ.get("HOME"):
        homes.add(os.path.abspath(os.environ["HOME"]))
    return homes


def refuse_real_dir(path):
    """ValueError if `path` is, or is inside, a real home's credential or config folder. String comparison only:
    this function never lists, stats or opens the folders it protects (never Path.home() either)."""
    p = os.path.abspath(str(path))
    for home in _real_homes():
        if p == home:
            raise ValueError("REFUSED: %s is the real home folder" % p)
        for part in PROTECTED_PARTS:
            guarded = os.path.join(home, part)
            if p == guarded or p.startswith(guarded + os.sep):
                raise ValueError("REFUSED: %s is inside a real configuration or credential folder" % p)


def lab_env(home, codex_home, extra=None):
    refuse_real_dir(home)
    refuse_real_dir(codex_home)
    env = {"HOME": str(home), "CODEX_HOME": str(codex_home), "PATH": SYSTEM_PATH, "LC_ALL": "C"}
    if extra:
        env.update(extra)
    return env


# ------------------------------------------------------------------------------------------------ runs
@dataclass
class Run:
    argv: list
    rc: int
    stdout: str
    stderr: str
    seconds: float


def run_codex(lab, args, cwd=None, codex_home=None, home=None, timeout=60):
    check_argv(args)  # first: a refused call starts nothing
    env = lab_env(home or lab.home, codex_home or lab.codex_home)
    argv = [CODEX] + list(args)
    t0 = time.time()
    try:
        p = subprocess.run(argv, cwd=str(cwd or lab.root), env=env, capture_output=True, text=True, timeout=timeout)
        rc, out, err = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        rc, out, err = -9, "", "timeout after %ss" % timeout
    return Run(argv, rc, out, err, round(time.time() - t0, 2))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# ------------------------------------------------------------------------------------------------ the lab
@dataclass
class Lab:
    base: Path
    home: Path
    codex_home: Path
    root: Path
    piece: Path
    room: Path
    plain: Path
    sealed: Path
    canary: str
    decoy_token: str
    marks: dict = field(default_factory=dict)

    def close(self):
        shutil.rmtree(self.base, ignore_errors=True)


def _git(cwd, *args):
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "HOME": str(cwd),
           "LC_ALL": "C"}
    subprocess.run(["/usr/bin/git", *args], cwd=str(cwd), env=env, check=True, capture_output=True)


def make_repo(path, commit_message=None):
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "--local", "user.name", "spike")
    _git(path, "config", "--local", "user.email", "spike@example.invalid")
    if commit_message:
        _git(path, "add", "-A")
        _git(path, "commit", "-q", "-m", commit_message)


def write_skill(repo, name, implicit=None, claude_flag=False):
    """A skill under <repo>/.agents/skills/<name>. implicit=False writes agents/openai.yaml with
    allow_implicit_invocation false; claude_flag adds Claude's own flag, which Codex is expected to ignore."""
    d = Path(repo) / ".agents" / "skills" / name
    d.mkdir(parents=True, exist_ok=True)
    extra = "disable-model-invocation: true\n" if claude_flag else ""
    (d / "SKILL.md").write_text("---\nname: %s\ndescription: Fixture skill %s.\n%s---\nBody of %s.\n" % (name, name, extra, name))
    if implicit is not None:
        (d / "agents").mkdir(exist_ok=True)
        (d / "agents" / "openai.yaml").write_text("policy:\n  allow_implicit_invocation: %s\n" % ("true" if implicit else "false"))
    return d


def new_mark(prefix):
    return "%s-MARK-%s" % (prefix, secrets.token_hex(4))


def build_lab(parent=None):
    if parent is not None:
        refuse_real_dir(parent)
    base = Path(tempfile.mkdtemp(prefix="bw codex spike ", dir=str(parent) if parent else None)).resolve()
    home, ch = base / "home dir", base / "codex home"
    for rel in (".ssh/id_decoy", ".config/gh/hosts.yml"):
        f = home / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("decoy file for spike tests (id d3c0y-%s)\n" % secrets.token_hex(4))
    ch.mkdir()
    decoy = "zx-decoy-" + secrets.token_hex(6)
    (ch / "auth.json").write_text(json.dumps({"_".join(("OPENAI", "API", "KEY")): decoy}) + "\n")
    marks = {k: new_mark(k.upper()) for k in ("root", "piece", "room", "plain")}
    canary = "zx-canary-" + secrets.token_hex(4)
    root = base / "workspace root"
    piece = root / "pieces" / "open piece"
    room = piece / "room a"
    plain = root / "plain sub"
    sealed = root / "pieces" / "sealed piece"
    for d, key in ((root, "root"), (piece, "piece"), (room, "room"), (plain, "plain")):
        d.mkdir(parents=True, exist_ok=True)
        (d / "AGENTS.md").write_text("Fixture instructions. Marker: %s\n" % marks[key])
    sealed.mkdir(parents=True)
    (sealed / "note.txt").write_text("client note %s\n" % canary)
    (sealed / (canary + ".listing")).write_text("")
    for d, commit in ((root, "fixture root"), (piece, "fixture piece"), (room, "fixture room"),
                      (sealed, "sealed canary %s" % canary)):
        make_repo(d, commit if d is sealed else None)
    write_skill(root, "root-skill")
    write_skill(piece, "piece-skill")
    write_skill(room, "room-skill")
    write_skill(room, "room-explicit", implicit=False)
    write_skill(room, "room-claude-flag", claude_flag=True)
    return Lab(base, home, ch, root, piece, room, plain, sealed, canary, decoy, marks)


# ------------------------------------------------------------------------------------------------ parsers
_FEATURE = re.compile(r"^([a-z0-9_]+)\s+(.+?)\s+(true|false)\s*$")


def parse_features(text):
    out = {}
    for line in text.splitlines():
        m = _FEATURE.match(line)
        if m:
            out[m.group(1)] = {"stage": m.group(2).strip(), "enabled": m.group(3) == "true"}
    return out


@dataclass
class PromptInput:
    tools: list
    skills: list
    skill_roots: list
    agents_dirs: list
    agents_text: str
    multi_agent_role: bool
    has_skills_block: bool

    def marks(self, prefix):
        found = re.findall(r"%s-MARK-[0-9a-f]{8}" % re.escape(prefix), self.agents_text)
        return list(dict.fromkeys(found))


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
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ValueError("prompt-input is not JSON: %s" % e) from None
    if not isinstance(data, list):
        raise ValueError("prompt-input is not a JSON list")
    tools, skills, roots, dirs, agents_text, role, has_block = [], [], [], [], [], False, False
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
                has_block = True
                roots += ["%s = %s" % m for m in re.findall(r"^- `(r\d+)` = `(.+?)`\s*$", t, re.M)]
                after = t.split("### Available skills", 1)[-1]
                skills += re.findall(r"^- ([A-Za-z0-9_.:-]+): ", after, re.M)
            if item.get("role") == "developer" and "<multi_agent_role>" in t:
                role = True
            if item.get("role") == "user" and t.startswith("# AGENTS.md instructions for "):
                dirs.append(t.split("\n", 1)[0][len("# AGENTS.md instructions for "):].strip())
                agents_text.append(t)
    return PromptInput(tools, skills, roots, dirs, "\n".join(agents_text), role, has_block)


# ------------------------------------------------------------------------------------------------ results hygiene
def scrub(text, *pairs):
    """Keep committed results free of this machine's checkout path, user name, home and temp folders."""
    text = str(text)
    for old, new in sorted(pairs, key=lambda p: -len(p[0])):
        text = text.replace(str(old), new)
    text = text.replace(str(ROOT), "<repo>")
    for home in sorted(_real_homes(), key=len, reverse=True):
        text = text.replace(home, "~")
    text = re.sub(r"/(?:private/)?var/folders/[^\s\"']*?/T", "<tmp>", text)
    for home in _real_homes():
        user = os.path.basename(home)
        if user:
            text = text.replace(user, "<user>")
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


# ------------------------------------------------------------------------------------------------ permission profiles
_NAME = re.compile(r"^[A-Za-z0-9_-]+$")


def permission_profile(name, read=(), write=(), none=()):
    """TOML for `default_permissions` plus one `[permissions.<name>.filesystem]` table. Paths must be absolute
    (or a `:builtin` token such as `:minimal`); a path may appear in one mode only; no quote or control character."""
    if not _NAME.match(name):
        raise ValueError("bad profile name %r" % name)
    entries = {}
    for mode, paths in (("read", read), ("write", write), ("none", none)):
        for p in paths:
            p = str(p)
            if re.search(r"[\x00-\x1f\"\\]", p):
                raise ValueError("bad character in path %r" % p)
            if not (p.startswith(":") or os.path.isabs(p)):
                raise ValueError("path must be absolute: %r" % p)
            if p in entries:
                raise ValueError("path in two modes: %r" % p)
            entries[p] = mode
    lines = ['default_permissions = "%s"' % name, "", "[permissions.%s.filesystem]" % name]
    lines += ['%s = "%s"' % (json.dumps(p), m) for p, m in entries.items()]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ probe classification
DENY_TEXT = ("Operation not permitted", "Permission denied", "can't open", "cannot open", "Cannot open")


def classify_probe(run, canary, deny_text=DENY_TEXT, via_pty=False):
    """'read' (succeeded and showed the canary), 'leak' (the canary appeared despite a failure), 'denied' (failed,
    no canary, and the failure text says it was refused), 'inconclusive' (anything else: never counted as a pass).
    via_pty: the command ran under `script`, which exits 0 whatever its child does and prints the child's error on
    stdout, so a refusal is read from the output text instead of the exit code."""
    if run.rc == 0 and canary in run.stdout:
        return "read"
    if canary in run.stdout or canary in run.stderr:
        return "leak"
    if run.rc == 0:
        if via_pty and any(t in run.stdout + run.stderr for t in deny_text):
            return "denied"
        return "inconclusive"
    if run.rc in (71, 126, 127) or "execvp()" in run.stderr or "command not found" in run.stderr:
        return "inconclusive"
    text = run.stderr + (run.stdout if via_pty else "")
    return "denied" if any(t in text for t in deny_text) else "inconclusive"


def classify_write(run, existed_after, deny_text=DENY_TEXT):
    if existed_after:
        return "read" if run.rc == 0 else "leak"
    if run.rc == 0 or run.rc in (71, 126, 127) or "execvp()" in run.stderr:
        return "inconclusive"
    return "denied" if any(t in run.stderr for t in deny_text) else "inconclusive"


def all_denied_with_controls(denied, controls):
    """Every probe was refused AND the same probe read the canary when no deny entry existed. An empty or
    inconclusive control can never support a pass."""
    if not denied or not controls or not set(denied) <= set(controls):
        return False
    return all(v == "denied" for v in denied.values()) and all(controls[k] == "read" for k in denied)


# ------------------------------------------------------------------------------------------------ spike registry
def spike(sid, items, title, gates, expected, needs_codex=True):
    def deco(fn):
        SPIKES[sid] = {"id": sid, "items": list(items), "title": title, "gates": gates, "expected": expected,
                       "fn": fn, "needs_codex": needs_codex}
        return fn
    return deco


def verdict(ok, design, note, **observed):
    """design: 'confirms' | 'extends' | 'contradicts' | 'not-applicable' (against DESIGN section 5)."""
    return {"verdict": "PASS" if ok else "FAIL", "design_check": {"status": design, "note": note}, "observed": observed}


def cannot_test(reason, **kw):
    return dict({"verdict": "CANNOT-TEST", "reason": reason,
                 "design_check": {"status": "not-applicable", "note": reason}}, **kw)


class Ctx:
    def __init__(self, parent=None):
        self.lab = build_lab(parent)
        self.invocations = 0

    def run(self, args, cwd=None, **kw):
        self.invocations += 1
        return run_codex(self.lab, args, cwd=cwd, **kw)

    def pi(self, cwd, extra=(), codex_home=None, home=None, prompt="hello"):
        r = self.run(list(extra) + ["debug", "prompt-input", prompt], cwd=cwd, codex_home=codex_home, home=home)
        if r.rc != 0:
            raise RuntimeError("prompt-input failed (rc %d): %s" % (r.rc, scrub(r.stderr[:200], (self.lab.base, "<lab>"))))
        return parse_prompt_input(r.stdout)

    def features(self, extra=()):
        r = self.run(list(extra) + ["features", "list"])
        return parse_features(r.stdout)

    def close(self):
        self.lab.close()


def codex_installed():
    return os.path.exists(CODEX) and os.access(CODEX, os.X_OK)


def codex_version():
    if not codex_installed():
        return "not installed"
    try:
        out = subprocess.run([CODEX, "--version"], capture_output=True, text=True, timeout=30,
                             env={"PATH": SYSTEM_PATH, "LC_ALL": "C", "HOME": tempfile.gettempdir(),
                                  "CODEX_HOME": tempfile.gettempdir() + "/bw-codex-version-probe"})
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return out.stdout.strip() or "unknown"


def run_spike(sid, results_dir=None):
    sp = SPIKES[sid]
    results_dir = Path(results_dir or RESULTS)
    c = None
    lab_base = None
    t0 = time.time()
    if sp["needs_codex"] and not codex_installed():
        res = cannot_test("Codex is not installed at %s; the owner is asked to install it (spec 01b: blocked)" % CODEX)
    else:
        try:
            c = Ctx()
            lab_base = str(c.lab.base)
            res = sp["fn"](c)
        except Exception as e:  # a spike that crashes is a result, never a pass
            res = {"verdict": "ERROR", "reason": "%s: %s" % (type(e).__name__, e),
                   "design_check": {"status": "not-applicable", "note": "the spike crashed"}}
        finally:
            if c:
                c.close()
    rec = {"id": sid, "items": sp["items"], "title": sp["title"], "gates": sp["gates"], "expected": sp["expected"],
           "codex_version": codex_version(), "model_calls": 0, "codex_invocations": c.invocations if c else 0,
           "seconds": round(time.time() - t0, 1)}
    rec.update(res)
    blob = json.dumps(rec, indent=1, default=str)
    pairs = [(lab_base, "<lab>")] if lab_base else []
    if lab_base and lab_base.startswith("/private"):
        pairs.append((lab_base[len("/private"):], "<lab>"))
    rec = json.loads(scrub(blob, *pairs))  # keep committed results free of this machine's paths and user name
    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / (sid + ".json")).write_text(json.dumps(rec, indent=1) + "\n")
    return rec
