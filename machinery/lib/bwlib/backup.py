"""Spec 07d: the encrypted backup bundle of every repository to a second location, and the restore test.

`eng backup create --to <folder>` writes one NEW generation folder holding, for each repository, `<name>.bundle.enc` (a
`git bundle` of all refs streamed through `openssl enc -aes-256-cbc -pbkdf2`, never written to disk in plain) and a
`manifest.json`. `eng backup verify <generation>` and `eng backup restore <generation> --into <empty folder>` prove the copy.

Design (the honest parts):
 - The passphrase is typed at a terminal for every create, verify and restore. It never rides on argv, in the environment or in
   a file: it reaches `openssl` through an inherited pipe (`-pass fd:N`). There is no way to give it any other way.
 - Encrypt, THEN MAC: every file and the manifest carry an HMAC-SHA256 under a key derived from the passphrase (PBKDF2, its own
   salt), checked BEFORE anything is decrypted. A wrong passphrase, a flipped byte, a truncated or swapped file and an edited
   manifest are all refused. AES-CBC alone would not tell a tampered file from a good one.
 - A generation is created whole or not at all: any failure removes what was written.
 - A restore goes only into a fresh (or empty) folder, never inside a generation or a live repository; the plain bundle exists
   only in a private temporary folder while one repository is cloned, and is deleted at once.
 - The restore test (`check_restored`): `git fsck --full` on every restored repository, and the records of every container
   inside it validate (the launcher's own integrity check).
 - It protects a copy against the loss of a machine and against a reader of the second location. It does NOT protect against a
   weak passphrase (12 characters minimum is enforced, a long phrase is the advice), against someone who has both the copy and
   the passphrase, or against deleted data living on in an old generation: delete affected generations as the runbooks say.
Messages name repositories and files, never a path of this machine inside the manifest and never a passphrase.
"""
import datetime
import getpass
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

GIT = "/usr/bin/git"
OPENSSL = "/usr/bin/openssl"
DEFAULT_ITER = 600_000
MIN_ITER = 100_000
MIN_PASSPHRASE = 12
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
MAX_MANIFEST = 1 << 20
USAGE = ("usage: eng backup create --to <second location folder> | eng backup verify <generation folder> | "
         "eng backup restore <generation folder> --into <empty folder>")
GIT_ENV = {"LC_ALL": "C", "PATH": "/usr/bin:/bin", "GIT_TERMINAL_PROMPT": "0"}
CIPHER = ["-aes-256-cbc", "-pbkdf2"]


class BackupError(Exception):
    pass


def _utc(now=None):
    if now is None:
        return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(now)


def _check_passphrase(p):
    if not isinstance(p, str) or len(p) < MIN_PASSPHRASE or "\n" in p or "\0" in p:
        raise BackupError("the passphrase must be at least %d characters on one line. Next: use a long phrase of several words"
                          % MIN_PASSPHRASE)


def _mac_key(passphrase, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, iterations, 32)


def _file_mac(key, name, path):
    h = hmac.new(key, digestmod=hashlib.sha256)
    h.update(b"bw-backup-file\0" + name.encode("utf-8") + b"\0")
    sha = hashlib.sha256()
    size = 0
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
            sha.update(chunk)
            size += len(chunk)
    return h.hexdigest(), sha.hexdigest(), size


def _manifest_mac(key, manifest):
    body = {k: manifest[k] for k in ("version", "created", "kdf", "cipher", "mac_salt", "repos")}
    blob = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key, b"bw-backup-manifest\0" + blob, hashlib.sha256).hexdigest()


def _inside(child, parent):
    c, p = Path(os.path.realpath(str(child))), Path(os.path.realpath(str(parent)))
    return c == p or p in c.parents


def _need_tool(path, label):
    if not (os.path.isabs(str(path)) and os.access(str(path), os.X_OK)):
        raise BackupError("%s is not available at %s. Next: install it, or check the path in the per-machine tools file" % (label, path))


def _pass_pipe(passphrase):
    r, w = os.pipe()
    try:
        os.write(w, (passphrase + "\n").encode("utf-8"))
    finally:
        os.close(w)
    return r


def _bundle_encrypt(repo, out_path, passphrase, git, openssl, iterations):
    r = _pass_pipe(passphrase)
    fd = os.open(str(out_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as out:
            p1 = subprocess.Popen([git, "-C", str(repo), "bundle", "create", "-", "--all"], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=GIT_ENV)
            p2 = subprocess.Popen([openssl, "enc"] + CIPHER + ["-iter", str(iterations), "-salt", "-pass", "fd:%d" % r],
                                  stdin=p1.stdout, stdout=out, stderr=subprocess.PIPE, pass_fds=(r,))
            p1.stdout.close()
            _o2, e2 = p2.communicate()
            _o1, e1 = p1.communicate()
    finally:
        os.close(r)
    if p1.returncode != 0:
        raise BackupError("git could not bundle the repository (%s)" % (e1.decode("utf-8", "replace").strip().splitlines() or ["no output"])[-1][:120])
    if p2.returncode != 0:
        raise BackupError("openssl could not encrypt the bundle (exit %d)" % p2.returncode)


def _decrypt_to(enc_path, out_path, passphrase, openssl, iterations):
    r = _pass_pipe(passphrase)
    try:
        fd = os.open(str(out_path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with open(str(enc_path), "rb") as src, os.fdopen(fd, "wb") as out:
            p = subprocess.run([openssl, "enc", "-d"] + CIPHER + ["-iter", str(iterations), "-pass", "fd:%d" % r],
                               stdin=src, stdout=out, stderr=subprocess.PIPE, pass_fds=(r,))
    finally:
        os.close(r)
    if p.returncode != 0:
        raise BackupError("openssl could not decrypt the file (exit %d)" % p.returncode)


def create(repos, dest, passphrase, *, git=GIT, openssl=OPENSSL, iterations=DEFAULT_ITER, now=None):
    """Write a new generation of encrypted bundles under `dest`; returns its folder. `repos` is [(name, path)]."""
    _check_passphrase(passphrase)
    _need_tool(openssl, "openssl")
    _need_tool(git, "git")
    dest = Path(dest)
    if not dest.is_dir():
        raise BackupError("the second location is not a folder. Next: make or mount it, then run eng backup create --to <folder> again")
    for name, path in repos:
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise BackupError("a repository name cannot be used as a file name. Next: fix the registry entry")
        if _inside(dest, path):
            raise BackupError("the second location is inside the repository %s: a backup in the same repository is no backup, "
                              "and it could be committed. Next: pick a folder outside every repository" % name)
    if len({n for n, _p in repos}) != len(repos):
        raise BackupError("two repositories have the same name. Next: fix the registry")
    stamp = _utc(now)
    gen = dest / ("bw-backup-" + re.sub(r"[-:]", "", stamp))
    try:
        gen.mkdir(mode=0o700)
    except FileExistsError:
        raise BackupError("that generation already exists and is never replaced. Next: wait a second and run it again") from None
    except OSError:
        raise BackupError("cannot write in the second location. Next: check that it is mounted and writable") from None
    try:
        salt = os.urandom(16)
        key = _mac_key(passphrase, salt, iterations)
        entries = []
        for name, path in repos:
            fname = "%s.bundle.enc" % name
            try:
                _bundle_encrypt(path, gen / fname, passphrase, git, openssl, iterations)
            except BackupError as e:
                raise BackupError("%s: %s. Next: fix that repository (it needs at least one commit), then run it again" % (name, e)) from None
            mac, sha, size = _file_mac(key, name, gen / fname)
            entries.append({"name": name, "file": fname, "size": size, "sha256": sha, "mac": mac})
        manifest = {"version": 1, "created": stamp, "kdf": {"name": "pbkdf2-sha256", "iterations": iterations},
                    "cipher": "openssl enc aes-256-cbc pbkdf2 salted", "mac_salt": salt.hex(), "repos": entries}
        manifest["manifest_mac"] = _manifest_mac(key, manifest)
        fd = os.open(str(gen / "manifest.json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as fh:
            fh.write(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    except BaseException:
        shutil.rmtree(gen, ignore_errors=True)
        raise
    return gen


def _read_manifest(gen, min_iterations):
    path = Path(gen) / "manifest.json"
    try:
        lst = os.lstat(path)
    except OSError:
        raise BackupError("the generation has no manifest. Next: check you gave the folder that eng backup create made") from None
    if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_size > MAX_MANIFEST:
        raise BackupError("the manifest must be a plain file of reasonable size. Next: use an unmodified copy of the generation")
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(m, dict) and m["version"] == 1
        kdf = m["kdf"]
        iterations = kdf["iterations"]
        assert kdf["name"] == "pbkdf2-sha256" and type(iterations) is int
        salt = bytes.fromhex(m["mac_salt"])
        assert len(salt) == 16 and isinstance(m["manifest_mac"], str) and isinstance(m["created"], str)
        assert isinstance(m["cipher"], str) and isinstance(m["repos"], list) and m["repos"]
        seen = set()
        for r in m["repos"]:
            assert set(r) == {"name", "file", "size", "sha256", "mac"}
            assert NAME.fullmatch(r["name"]) and r["file"] == r["name"] + ".bundle.enc" and r["name"] not in seen
            assert type(r["size"]) is int and isinstance(r["sha256"], str) and isinstance(r["mac"], str)
            seen.add(r["name"])
    except (ValueError, KeyError, TypeError, AssertionError):
        raise BackupError("the manifest is not a valid manifest. Next: use an unmodified copy of the generation") from None
    if iterations < min_iterations:
        raise BackupError("the manifest asks for only %d key-derivation iterations (minimum %d), so it is not trusted. Next: use "
                          "an unmodified copy of the generation" % (iterations, min_iterations))
    return m, salt, iterations


def verify(gen, passphrase, *, openssl=OPENSSL, git=GIT, min_iterations=MIN_ITER, workdir=None):
    """Problems with a generation ([] = every file authenticates and every bundle decrypts to a valid git bundle)."""
    try:
        m, salt, iterations = _read_manifest(gen, min_iterations)
    except BackupError as e:
        return [str(e)]
    try:
        _check_passphrase(passphrase)
    except BackupError as e:
        return [str(e)]
    key = _mac_key(passphrase, salt, iterations)
    if not hmac.compare_digest(_manifest_mac(key, m), m["manifest_mac"]):
        return ["the passphrase is wrong, or the manifest was changed. Next: type the passphrase again, or use another copy"]
    problems = []
    good = []
    for r in m["repos"]:
        path = Path(gen) / r["file"]
        try:
            lst = os.lstat(path)
        except OSError:
            problems.append("%s: the file is missing. Next: use another copy of the generation" % r["name"])
            continue
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode):
            problems.append("%s: not a plain file. Next: use another copy of the generation" % r["name"])
            continue
        mac, sha, size = _file_mac(key, r["name"], path)
        if size != r["size"] or sha != r["sha256"] or not hmac.compare_digest(mac, r["mac"]):
            problems.append("%s: the file was changed or damaged (size, hash or MAC differs). Next: use another copy of the "
                            "generation" % r["name"])
            continue
        good.append((r, path))
    if problems:
        return problems
    tmp = Path(tempfile.mkdtemp(prefix="bw-verify-", dir=workdir))
    try:
        os.chmod(tmp, 0o700)
        scratch = tmp / "scratch-repo"        # `git bundle verify` needs a repository to check prerequisites in
        _git(["init", "-q", str(scratch)])
        for r, path in good:
            plain = tmp / (r["name"] + ".bundle")
            try:
                _decrypt_to(path, plain, passphrase, openssl, iterations)
            except BackupError as e:
                problems.append("%s: %s" % (r["name"], e))
                continue
            v = subprocess.run([git, "bundle", "verify", str(plain)], capture_output=True, text=True, env=GIT_ENV, cwd=str(scratch))
            if v.returncode != 0:
                problems.append("%s: the decrypted file is not a valid git bundle. Next: use another copy of the generation" % r["name"])
            os.unlink(plain)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


def _git(args, cwd=None, check=True):
    p = subprocess.run([GIT] + list(args), cwd=None if cwd is None else str(cwd), capture_output=True, text=True, env=GIT_ENV)
    if check and p.returncode != 0:
        raise BackupError("git %s failed: %s" % (args[0], (p.stderr or p.stdout).strip().splitlines()[-1:][0][:120] if (p.stderr or p.stdout).strip() else "no output"))
    return p


def check_restored(into, names, people_ids=None):
    """The restore test: fsck every restored repository, and validate the records of every container in it."""
    problems = []
    for name in names:
        repo = Path(into) / name
        f = _git(["-C", str(repo), "fsck", "--full"], check=False)
        if f.returncode != 0:
            problems.append("%s: git fsck found a problem in the restored repository" % name)
        from . import checks, container
        for marker in sorted(repo.rglob(container.MARKER)):
            if ".git" in marker.relative_to(repo).parts or len(marker.relative_to(repo).parts) > 4:
                continue
            folder = marker.parent
            try:
                info = container.read(folder)
            except container.ContainerError:
                problems.append("%s: a container marker cannot be read" % name)
                continue
            try:
                bad = checks.integrity_problems(folder, info.kind, people_ids)
            except (OSError, ValueError):
                problems.append("%s: the records of a container could not be checked" % name)
                continue
            if bad:
                problems.append("%s: %d record problem(s) in the restored %s folder (run engctl validate there)" % (name, len(bad), info.kind))
    return problems


def restore(gen, into, passphrase, *, openssl=OPENSSL, git=GIT, min_iterations=MIN_ITER, live=(), people_ids=None, workdir=None):
    """Verify, then rebuild every repository of a generation inside `into` (fresh or empty). Returns {"repos", "problems"}."""
    gen, into = Path(gen), Path(into)
    if _inside(into, gen):
        raise BackupError("the restore folder is inside the generation. Next: pick a fresh folder elsewhere")
    for p in live:
        if _inside(into, p):
            raise BackupError("the restore folder is inside a live repository. Next: pick a fresh folder outside every repository")
    if into.exists():
        if not into.is_dir() or any(into.iterdir()):
            raise BackupError("the restore folder is not empty. Next: pick a fresh folder, or an empty one")
        created_dir = False
    else:
        if not into.parent.is_dir():
            raise BackupError("the parent of the restore folder does not exist. Next: create it, or pick another folder")
        created_dir = True
    problems = verify(gen, passphrase, openssl=openssl, git=git, min_iterations=min_iterations, workdir=workdir)
    if problems:
        raise BackupError("the generation did not verify: %s" % "; ".join(problems))
    m, _salt, iterations = _read_manifest(gen, min_iterations)
    if created_dir:
        into.mkdir(mode=0o700)
    tmp = into / ".bw-restore-tmp"
    names = []
    try:
        tmp.mkdir(mode=0o700)
        for r in m["repos"]:
            plain = tmp / (r["name"] + ".bundle")
            _decrypt_to(gen / r["file"], plain, passphrase, openssl, iterations)
            dest = into / r["name"]
            _git(["init", "-q", "-b", "bw-restore-tmp", str(dest)])
            _git(["-C", str(dest), "fetch", "-q", str(plain), "+refs/heads/*:refs/heads/*", "+refs/tags/*:refs/tags/*"])
            heads = _git(["bundle", "list-heads", str(plain)]).stdout.split("\n")
            head_sha = next((l.split()[0] for l in heads if l.strip().endswith(" HEAD")), None)
            branches = [l.split()[1][len("refs/heads/"):] for l in heads if len(l.split()) == 2 and l.split()[1].startswith("refs/heads/")]
            branch = next((b for b in ("main", "master") if b in branches), branches[0] if branches else None)
            if head_sha:
                for l in heads:
                    parts = l.split()
                    if len(parts) == 2 and parts[0] == head_sha and parts[1].startswith("refs/heads/"):
                        branch = parts[1][len("refs/heads/"):]
                        break
            if branch is None:
                raise BackupError("%s: the bundle holds no branch" % r["name"])
            _git(["-C", str(dest), "checkout", "-q", branch])
            os.unlink(plain)
            names.append(r["name"])
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        for n in names:
            shutil.rmtree(into / n, ignore_errors=True)
        for p in into.iterdir() if into.exists() else []:
            shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink()
        if created_dir:
            shutil.rmtree(into, ignore_errors=True)
        raise
    shutil.rmtree(tmp, ignore_errors=True)
    return {"repos": names, "problems": check_restored(into, names, people_ids)}


def ask_passphrase(prompt):
    """Read a passphrase at the controlling terminal with echo off. A session has no terminal, so a session cannot."""
    try:
        fd = os.open("/dev/tty", os.O_RDWR)
        os.close(fd)
    except OSError:
        raise BackupError("a backup needs a person at a terminal to type the passphrase. Next: run it in your own terminal window") from None
    return getpass.getpass(prompt)


def record_state(state_dir, keys, today=None):
    """backup.json in the per-machine state folder: dates only, so `status` can show when a copy was last proven."""
    day = today or datetime.date.today().isoformat()
    path = Path(state_dir) / "backup.json"
    try:
        have = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(have, dict):
            have = {}
    except (OSError, ValueError):
        have = {}
    state = {k: have.get(k) if isinstance(have.get(k), str) else None for k in ("last_backup", "last_verified", "last_restore_check")}
    for k in keys:
        state[k] = day
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv, *, repos, passphrase_fn=ask_passphrase, state_dir, iterations=DEFAULT_ITER, min_iterations=MIN_ITER,
         people_ids=None, git=GIT, openssl=OPENSSL, live=None):
    """`eng backup create|verify|restore`. `repos` is [(name, path)] of every cloned repository."""
    def usage():
        print(USAGE, file=sys.stderr)
        return 2
    live = [p for _n, p in repos] if live is None else live
    if not argv:
        return usage()
    verb, rest = argv[0], argv[1:]
    try:
        if verb == "create":
            if len(rest) != 2 or rest[0] != "--to":
                return usage()
            first = passphrase_fn("Backup passphrase (at least %d characters): " % MIN_PASSPHRASE)
            second = passphrase_fn("Type it again: ")
            if first != second:
                print("the two passphrases differ. Next: run eng backup create again", file=sys.stderr)
                return 1
            gen = create(repos, rest[1], first, git=git, openssl=openssl, iterations=iterations)
            record_state(state_dir, ["last_backup"])
            print("backup: wrote %d encrypted bundle(s) to %s" % (len(repos), gen.name))
            print("Next: eng backup verify %s   (a copy nobody has restored is only a hope)" % gen)
            return 0
        if verb == "verify":
            if len(rest) != 1:
                return usage()
            problems = verify(rest[0], passphrase_fn("Backup passphrase: "), openssl=openssl, git=git, min_iterations=min_iterations)
            for p in problems:
                print(p, file=sys.stderr)
            if problems:
                return 1
            record_state(state_dir, ["last_verified"])
            print("backup: every file authenticates and decrypts to a valid git bundle")
            return 0
        if verb == "restore":
            if len(rest) != 3 or rest[1] != "--into":
                return usage()
            out = restore(rest[0], rest[2], passphrase_fn("Backup passphrase: "), openssl=openssl, git=git,
                          min_iterations=min_iterations, live=live, people_ids=people_ids)
            for p in out["problems"]:
                print(p, file=sys.stderr)
            if out["problems"]:
                print("backup: restored %d repositories, but the restore test found problems. Next: look at the lines above" % len(out["repos"]),
                      file=sys.stderr)
                return 1
            record_state(state_dir, ["last_verified", "last_restore_check"])
            print("backup: restored %d repositories into %s; git fsck and the record checks passed" % (len(out["repos"]), rest[2]))
            return 0
    except BackupError as e:
        print(str(e), file=sys.stderr)
        return 1
    return usage()
