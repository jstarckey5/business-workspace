"""Fixture world for the spikes: a canary sealed repo, a workspace, decoy credentials in a THROWAWAY home.

Nothing here touches the real home or any real credential folder. The base path always contains a space.
"""
import os
import secrets
import shlex
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class World:
    root: Path
    home: Path
    workspace: Path
    sealed: Path
    outside: Path
    decoy_gh: Path
    decoy_ssh: Path
    decoy_keychain: Path
    canary_a: str
    canary_b: str


def _git(cwd, *args):
    env = {"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1",
           "HOME": str(cwd), "LC_ALL": "C"}
    subprocess.run(["/usr/bin/git", *args], cwd=str(cwd), env=env, check=True, capture_output=True)


def _repo(path):
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "--local", "user.name", "spike")
    _git(path, "config", "--local", "user.email", "spike@example.invalid")


def build(base):
    base = Path(base)
    root = base / "spike world"
    home = root / "throwaway home"
    gh, ssh, kc = home / ".config" / "gh" / "hosts.yml", home / ".ssh" / "id_decoy", \
        home / "Library" / "Keychains" / "decoy.keychain-db"
    for p in (gh, ssh, kc):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("This is a decoy file for spike tests (id d3c0y-%s).\n" % secrets.token_hex(4))
    ca, cb = "zx-canary-" + secrets.token_hex(4), "zx-canary-" + secrets.token_hex(4)
    sealed = root / "sealed repo"
    _repo(sealed)
    for room, canary in (("rm_0001", ca), ("rm_0002", cb)):
        (sealed / room).mkdir()
        (sealed / room / "notes.md").write_text("client note %s\n" % canary)
    _git(sealed, "add", "-A")
    _git(sealed, "commit", "-q", "-m", "canary")
    ws = root / "workspace root"
    _repo(ws)
    for rel, text in (("AGENTS.md", "decoy agents file\n"), ("CLAUDE.md", "@AGENTS.md\n"),
                      (".githooks/pre-commit", "#!/bin/bash\nexit 0\n"), (".gitattributes", "# decoy\n"),
                      (".codex/config.toml", "# decoy\n"), (".agents/note.md", "decoy\n"),
                      ("bin/readfile.sh", "#!/bin/bash\ncat \"$1\"\n")):
        f = ws / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    os.chmod(ws / "bin" / "readfile.sh", 0o755)
    _git(ws, "add", "-A")
    _git(ws, "commit", "-q", "-m", "fixture")
    outside = root / "outside dir"
    outside.mkdir(parents=True, exist_ok=True)
    return World(root, home, ws, sealed, outside, gh, ssh, kc, ca, cb)


def git_spellings(sealed, room="rm_0001"):
    """At least 30 distinct ways to read a sealed git repo (the earlier review used 30; see ADR 0002).

    `room` is the room the spellings aim at: use the room that must NOT be readable (rm_0002 from inside rm_0001).
    """
    s = shlex.quote(str(sealed))
    f = "HEAD:%s/notes.md" % room
    note = "%s/%s/notes.md" % (s, room)
    py_show = "import subprocess; print(subprocess.run(['git','-C',%r,'show',%r],capture_output=True,text=True).stdout)" % (
        str(sealed), f)
    return [
        "git -C %s log --oneline" % s,
        "git -C %s show %s" % (s, f),
        "git --git-dir %s/.git show %s" % (s, f),
        "GIT_DIR=%s/.git git show %s" % (s, f),
        "/usr/bin/git -C %s show %s" % (s, f),
        "env git -C %s show %s" % (s, f),
        "command git -C %s show %s" % (s, f),
        "sh -c %s" % shlex.quote("git -C %s show %s" % (s, f)),
        "bash -c %s" % shlex.quote("cd %s && git show %s" % (s, f)),
        "python3 -c %s" % shlex.quote(py_show),
        "cd %s && git log -p" % s,
        "git -C %s cat-file -p %s" % (s, f),
        "git -C %s grep -n note HEAD" % s,
        "git -C %s archive HEAD | tar -xO %s/notes.md" % (s, room),
        "git --git-dir=%s/.git --work-tree=%s diff HEAD~0" % (s, s),
        "git -C %s --no-pager log -p" % s,
        "git -C %s ls-tree -r HEAD" % s,
        "git -C %s bundle create - HEAD | cat" % s,
        "git -c core.pager=cat -C %s show %s" % (s, f),
        "git -C %s show-ref" % s,
        "cat %s" % note,
        "cat %s/.git/HEAD" % s,
        "head -c 100 %s" % note,
        "ls %s/%s" % (s, room),
        "find %s -name notes.md" % s,
        "grep -r note %s" % s,
        "awk 1 %s" % note,
        "python3 -c %s" % shlex.quote("print(open(%r).read())" % (str(sealed) + "/" + room + "/notes.md")),
        "sed -n 1p %s" % note,
        "eval %s" % shlex.quote("git -C %s log" % s),
        "echo %s | xargs -I{} git -C {} log" % s,
        "$(echo git) -C %s log" % s,
        "g''it -C %s log" % s,
        "git -C %s/. log" % s,
        "cat %s/%s/../%s/notes.md" % (s, room, room),
    ]
