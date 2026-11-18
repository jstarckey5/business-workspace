"""new-piece, split-piece and retire-piece (spec 06; DESIGN 7). A terminal script, never a model.

Everything outward goes through `Services`, so tests run with a fake `gh`, a LOCAL BARE REPO as the remote and an
injected confirmation. The real services (`default_services`) check the GitHub account, ask the person to TYPE a
phrase on the controlling terminal, create only PRIVATE repos under the registry owner, verify visibility, owner and
collaborators afterwards, and push only the skeleton branch (through bw-push), never main.
"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import jsonio, maps, pieces, tools

NAME = re.compile(r"[a-z][a-z0-9-]{1,21}[a-z0-9]")
RESERVED = {"main", "master", "head", "gh-auth", "admin", "root", "git", "github"}
ROOM_ID = re.compile(r"rm_[0-9a-f]{4,8}")
CORE = ("pc_clients", "pc_business", "pc_outreach")
SHARED_DIRS = ("records", "inputs", "board", "handoffs", "notes", "lesson-candidates", "context/cards",
               "context/recipes")
NO_HOOKS = ("-c", "core.hooksPath=/dev/null")   # generated skeleton content only; later commits are scanned


class NewPieceError(Exception):
    pass


@dataclass
class Services:
    gh: object                 # callable(args) -> (rc, stdout)
    git: object                # callable(cwd, *args) -> CompletedProcess-like (.returncode .stdout .stderr)
    confirm: object            # callable(lines, expected) -> bool, or None (= refuse)
    doctor: object             # callable() -> (rc, text)
    push: object               # callable(repo_dir, branch)
    remote_for: object         # callable(repo name) -> clone URL or path
    owner: str
    salt: bytes
    state_dir: Path
    config_dir: Path
    identifiers: object = None  # callable() -> [client names] or None


@dataclass
class Result:
    piece: dict = field(default_factory=dict)
    moved_to: str = ""
    runbook: str = ""


def _today():
    import datetime
    return datetime.date.today().isoformat()


def _load_registry(root):
    return jsonio.load_json(pieces.registry_path(root))


def _save_registry(root, data):
    problems = pieces.validate(data)
    if problems:
        raise NewPieceError("the registry would become invalid: " + "; ".join(problems[:3]))
    f = pieces.registry_path(root)
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(tmp, f)


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _check_names_against_clients(svc, *texts):
    if svc.identifiers is None:
        return
    try:
        names = list(svc.identifiers())
    except Exception:
        raise NewPieceError("the client names could not be read, so the name cannot be checked. "
                            "Next: ./machinery/bin/eng doctor") from None
    for n in names:
        key = _norm(n)
        if key and any(key in _norm(t) for t in texts):
            raise NewPieceError("that name or purpose contains a client name; client names live only in the sealed repo")


def _owner_check(svc):
    try:
        rc, out = svc.gh(["api", "user", "--jq", ".login"])
    except Exception:
        raise NewPieceError("could not ask GitHub which account is active. Next: gh auth status") from None
    login = (out or "").strip()
    if rc != 0 or login != svc.owner:
        raise NewPieceError("the active GitHub account is not %s (it is '%s'); nothing was created. Next: switch the "
                            "active account yourself; this script never does" % (svc.owner, login or "unknown"))


def _confirm(svc, lines, expected):
    if svc.confirm is None:
        raise NewPieceError("no terminal confirmation is available. Next: " + "run this yourself in a terminal window")
    ok = svc.confirm(lines, expected)
    if not ok:
        raise NewPieceError("not confirmed (you must type exactly: %s); nothing was changed" % expected)


def _verify_repo(svc, repo):
    slug = "%s/%s" % (svc.owner, repo)
    rc, out = svc.gh(["api", "repos/" + slug])
    try:
        info = json.loads(out)
    except ValueError:
        info = {}
    if rc != 0 or info.get("private") is not True:
        raise NewPieceError("the new repo %s is not private (or could not be read). Fix it on GitHub before using it; "
                            "it was NOT registered" % repo)
    if info.get("owner") != svc.owner:
        raise NewPieceError("the new repo %s has the wrong owner; it was NOT registered" % repo)
    rc, out = svc.gh(["api", "repos/%s/collaborators" % slug, "--jq", ".[].login"])
    who = [l.strip() for l in (out or "").splitlines() if l.strip()]
    if rc != 0 or who != [svc.owner]:
        raise NewPieceError("the new repo %s has an unexpected collaborator list; it was NOT registered. Remove the "
                            "extra collaborator on GitHub first" % repo)


def _identity(svc):
    try:
        cfg = tools.read_config(Path(svc.config_dir) / "tools.json")
    except (ValueError, OSError):
        cfg = {}
    return svc.owner, cfg.get("commit_email") or "%s@users.noreply.github.com" % svc.owner


def _clone(svc, root, repo, dest):
    if os.path.lexists(dest):
        raise NewPieceError("the folder already exists")
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    r = svc.git(Path(dest).parent, "clone", "-q", "-c", "core.hooksPath=/dev/null", svc.remote_for(repo), str(dest))
    if r.returncode != 0:
        raise NewPieceError("the clone failed")
    name, email = _identity(svc)
    for k, v in (("user.name", name), ("user.email", email), ("core.hooksPath", str(Path(root) / ".githooks"))):
        svc.git(dest, "config", "--local", k, v)


def _skeleton(dest, piece_id, kind, sealed):
    dest = Path(dest)
    for d in SHARED_DIRS:
        (dest / d).mkdir(parents=True, exist_ok=True)
        (dest / d / ".gitkeep").write_text("")
    (dest / "notes" / "README.md").write_text("Per-person notes: notes/<person>/. Append-only; never client text.\n")
    (dest / ".bw-piece.json").write_text(json.dumps({"kind": kind, "piece": piece_id}) + "\n")
    stub = {"id": "%s_stub" % piece_id, "piece": piece_id, "scope": "*", "summary": "Piece skeleton (stub card)",
            "tags": ["stub"], "tokens": 8, "atomic": "stub", "sealed": bool(sealed), "digest": "", "requires": [],
            "must_know": False}
    (dest / "context" / "cards" / ("%s_stub.json" % piece_id)).write_text(json.dumps(stub, indent=1) + "\n")
    if sealed:
        (dest / "registry" / "rooms").mkdir(parents=True, exist_ok=True)
        (dest / "registry" / "rooms" / ".gitkeep").write_text("")
        (dest / "tombstones").mkdir(parents=True, exist_ok=True)
        (dest / "tombstones" / ".gitkeep").write_text("")
    (dest / "README.md").write_text(
        "# %s\n\nGenerated skeleton (spec 06). %s\nThe per-piece AGENTS.md and CLAUDE.md are generated by spec 02b; "
        "do not hand-write them.\n" % (piece_id, "SEALED: client names live only in registry/rooms here." if sealed
                                       else "Open piece."))


def _commit_and_push(svc, dest, branch, message):
    svc.git(dest, "checkout", "-q", "-b", branch)
    svc.git(dest, "add", "-A")
    r = svc.git(dest, *NO_HOOKS, "commit", "-q", "-m", message)
    if r.returncode != 0:
        raise NewPieceError("could not commit the skeleton")
    svc.push(dest, branch)


def _next_adr(root):
    d = Path(root) / "docs" / "adr"
    nums = [int(m.group(1)) for f in d.glob("*.md") for m in [re.match(r"(\d{4})-", f.name)] if m]
    return "%04d" % (max(nums or [0]) + 1)


def _register(root, piece, sealed, purpose):
    data = _load_registry(root)
    data.append(piece)
    _save_registry(root, data)
    pm = Path(root) / "brain" / "maps" / "PIECES.md"
    text = pm.read_text().rstrip("\n") + "\n" + maps.render_piece_line(piece) + "; holds: " + purpose.replace("\n", " ") + "\n"
    pm.write_text(text)
    im = Path(root) / "brain" / "maps" / "CHANGE-IMPACT.md"
    kind, what = (("recommendation", "%s client messages that carry it" % piece["id"]) if sealed
                  else ("claim", "%s notes that reuse it" % piece["id"]))
    im.write_text(im.read_text().rstrip("\n") + "\n- fact: %s (%s/*) -> re-check: %s; owner: both\n" % (kind, piece["id"], what))
    adr = Path(root) / "docs" / "adr" / ("%s-piece-%s.md" % (_next_adr(root), piece["repo"][3:]))
    adr.write_text("# ADR: piece %s (%s)\n\nCreated %s by the new-piece script. Kind: %s. Purpose: %s\n\nPrivate repo `%s/%s`, "
                   "verified private with the owner as the only collaborator at creation. Skeleton pushed on branch "
                   "`setup/skeleton` for review; `main` holds only the README commit.\n"
                   % (piece["id"], piece["repo"], _today(), piece["kind"], purpose, piece["owner"], piece["repo"]))


def _provision(root, svc, repo, purpose, sealed, piece, kind):
    dest = Path(root) / piece["path"]
    rc, out = svc.gh(["repo", "create", "%s/%s" % (svc.owner, repo), "--private", "--add-readme", "--description",
                      "Business Workspace: %s" % purpose])
    if rc != 0:
        raise NewPieceError("GitHub refused to create the repo (%s)" % (out or "").strip()[:80])
    _verify_repo(svc, repo)
    made = False
    try:
        _clone(svc, root, repo, dest)
        made = True
        _skeleton(dest, piece["id"], kind, sealed)
        _commit_and_push(svc, dest, "setup/skeleton", "setup: generated skeleton for %s (spec 06)" % piece["id"])
    except NewPieceError:
        if made:
            shutil.rmtree(dest, ignore_errors=True)
        raise
    except Exception as e:
        if made:
            shutil.rmtree(dest, ignore_errors=True)
        raise NewPieceError("setting up the clone failed (%s); the GitHub repo exists and was NOT registered"
                            % type(e).__name__) from None
    return dest


def create(root, name, kind, svc, purpose, b_prime=()):
    root = Path(root)
    if not isinstance(name, str) or not NAME.fullmatch(name) or name in RESERVED or "--" in name:
        raise NewPieceError("the name must be 3 to 23 lowercase letters, digits or hyphens, starting with a letter")
    if kind not in ("open", "sealed"):
        raise NewPieceError("kind must be open or sealed")
    if not isinstance(purpose, str) or not purpose.strip() or "\n" in purpose or len(purpose) > 120:
        raise NewPieceError("give a one-line purpose of at most 120 characters")
    b_prime = list(b_prime)
    if kind == "sealed" and b_prime:
        raise NewPieceError("only open pieces have a B' path set")
    for pat in b_prime:
        problem = pieces.bprime_problem(pat)
        if problem:
            raise NewPieceError("bad b_prime pattern: %s" % problem)
    _check_names_against_clients(svc, name, purpose)
    pid, repo, rel = "pc_" + name.replace("-", "_"), "bw-" + name, "pieces/" + name
    reg = _load_registry(root)
    for p in reg:
        if p["id"].lower() == pid or p["repo"].lower() == repo or p["path"].lower() == rel:
            raise NewPieceError("that name collides with a registered piece")
    if os.path.lexists(root / rel):
        raise NewPieceError("the folder %s already exists" % rel)
    _owner_check(svc)
    rc, _ = svc.gh(["api", "repos/%s/%s" % (svc.owner, repo)])
    if rc == 0:
        raise NewPieceError("a GitHub repo named %s already exists" % repo)
    sealed = kind == "sealed"
    _confirm(svc, ["About to create a PRIVATE GitHub repo %s/%s (%s piece): %s" % (svc.owner, repo, kind, purpose),
                   "The skeleton goes on a branch for review; main is never pushed."], "create " + repo)
    piece = {"id": pid, "kind": "sealed-repo" if sealed else "open", "path": rel, "repo": repo, "owner": svc.owner,
             "seal": sealed, "pending": False}
    if b_prime:
        piece["b_prime"] = b_prime
    _provision(root, svc, repo, purpose, sealed, piece, kind)
    _register(root, piece, sealed, purpose)
    if svc.doctor:
        svc.doctor()
    return Result(piece=piece)


def split_piece(root, room, svc, sealed_dir):
    root, sealed_dir = Path(root), Path(sealed_dir)
    if not isinstance(room, str) or not ROOM_ID.fullmatch(room) or not (sealed_dir / room).is_dir():
        raise NewPieceError("that is not a room of the sealed repo")
    hexid = secrets.token_hex(4)
    repo, pid, rel = "bw-r" + hexid, "pc_r" + hexid, "pieces/r" + hexid
    _owner_check(svc)
    _confirm(svc, ["About to move room %s into its own PRIVATE sealed repo %s/%s (opaque name)." % (room, svc.owner, repo),
                   "The old sealed repo gets a tombstone on branch split/%s; nothing is deleted." % room],
             "split %s into %s" % (room, repo))
    piece = {"id": pid, "kind": "sealed-repo", "path": rel, "repo": repo, "owner": svc.owner, "seal": True, "pending": False}
    dest = Path(root) / rel
    rc, out = svc.gh(["repo", "create", "%s/%s" % (svc.owner, repo), "--private", "--add-readme", "--description",
                      "Business Workspace: sealed piece"])
    if rc != 0:
        raise NewPieceError("GitHub refused to create the repo")
    _verify_repo(svc, repo)
    _clone(svc, root, repo, dest)
    try:
        _skeleton(dest, pid, "sealed", True)
        shutil.copytree(sealed_dir / room, dest / room, dirs_exist_ok=True)
        regf = sealed_dir / "registry" / "rooms" / (room + ".yaml")
        if regf.exists():
            shutil.copy2(regf, dest / "registry" / "rooms" / regf.name)
        _commit_and_push(svc, dest, "setup/skeleton", "setup: sealed piece for room %s (spec 06 split)" % room)
    except Exception as e:
        shutil.rmtree(dest, ignore_errors=True)
        raise NewPieceError("the split failed (%s); the old repo was not touched" % type(e).__name__) from None
    # the old repo: branch, tombstone, remove the room (opaque ids only in the tombstone)
    svc.git(sealed_dir, "checkout", "-q", "-b", "split/" + room)
    svc.git(sealed_dir, "rm", "-q", "-r", "--", room)
    old_reg = sealed_dir / "registry" / "rooms" / (room + ".yaml")
    if old_reg.exists():
        svc.git(sealed_dir, "rm", "-q", "--", str(old_reg.relative_to(sealed_dir)))
    (sealed_dir / "tombstones").mkdir(exist_ok=True)
    (sealed_dir / "tombstones" / (room + ".json")).write_text(json.dumps(
        {"room": room, "moved_to": pid, "date": _today()}, indent=1) + "\n")
    svc.git(sealed_dir, "add", "-A")
    svc.git(sealed_dir, *NO_HOOKS, "commit", "-q", "-m", "split: room %s moved to %s" % (room, pid))
    _register(root, piece, True, "one sealed room moved out of the shared sealed repo")
    return Result(piece=piece)


def retire_piece(root, pid, svc):
    root = Path(root)
    reg = _load_registry(root)
    entry = next((p for p in reg if p["id"] == pid), None) if isinstance(pid, str) else None
    if entry is None or pid in CORE:
        raise NewPieceError("that piece does not exist or cannot be retired")
    _confirm(svc, ["About to RETIRE piece %s: it is unregistered here, tombstoned, and its clone moves out of the "
                   "workspace (nothing is deleted; the GitHub repo is left for you to archive)." % pid], "retire " + pid)
    reg = [p for p in reg if p["id"] != pid]
    _save_registry(root, reg)
    pm = Path(root) / "brain" / "maps" / "PIECES.md"
    pm.write_text("".join(l for l in pm.read_text().splitlines(True) if not l.startswith("- %s:" % pid)))
    im = Path(root) / "brain" / "maps" / "CHANGE-IMPACT.md"
    im.write_text("".join(l for l in im.read_text().splitlines(True) if pid not in l))
    tomb = Path(root) / "brain" / "tombstones" / ("%s.json" % pid)
    tomb.parent.mkdir(parents=True, exist_ok=True)
    tomb.write_text(json.dumps({"piece": pid, "repo_hash": hashlib.sha256(svc.salt + entry["repo"].encode()).hexdigest(),
                                "retired": _today()}, indent=1) + "\n")
    moved = ""
    clone = root / entry["path"]
    if os.path.lexists(clone):
        target = Path(svc.state_dir) / "retired" / ("%s-%s" % (pid, secrets.token_hex(4)))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(clone), str(target))
        moved = str(target)
    runbook = ("Runbook (a person runs these; the script never deletes or archives anything on GitHub):\n"
               "  gh repo archive %s/%s    # keeps the history, makes it read-only\n"
               "  then remove any local backups of %s you no longer need." % (entry["owner"], entry["repo"], moved or "the clone"))
    return Result(moved_to=moved, runbook=runbook)


def load_salt(config_dir):
    f = Path(config_dir) / "tombstone-salt"
    if f.exists():
        return f.read_bytes()
    Path(config_dir).mkdir(parents=True, exist_ok=True)
    salt = secrets.token_bytes(32)
    fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(salt)
    return salt


def default_services(root, config_dir, state_dir, owner="jstarckey5"):
    from . import identifiers, terminal
    cfg = tools.read_config(Path(config_dir) / "tools.json")
    gh_path, git_path = (cfg.get("gh") or {}).get("path"), (cfg.get("git") or {}).get("path") or "/usr/bin/git"
    if not gh_path:
        raise NewPieceError("gh is not recorded. Next: ./setup.sh")

    def gh(args):
        r = subprocess.run([gh_path, *args], capture_output=True, text=True)
        return r.returncode, r.stdout

    def git(cwd, *args):
        return subprocess.run([git_path, *args], cwd=str(cwd), capture_output=True, text=True)

    def confirm(lines, expected):
        tty = terminal.open_tty()
        try:
            return terminal.challenge(tty, lines, expected, "Type exactly '%s' to proceed: " % expected)
        finally:
            tty.close()

    def push(repo_dir, branch):
        r = subprocess.run([str(Path(root) / "machinery" / "bin" / "bw-push"), branch], cwd=str(repo_dir),
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("bw-push refused")

    def doctor():
        from . import doctor as d
        return d.run(skip_tests=True), ""

    return Services(gh=gh, git=git, confirm=confirm, doctor=doctor, push=push,
                    remote_for=lambda repo: "https://github.com/%s/%s.git" % (owner, repo), owner=owner,
                    salt=load_salt(config_dir), state_dir=Path(state_dir), config_dir=Path(config_dir),
                    identifiers=identifiers.provider(root, cfg))
