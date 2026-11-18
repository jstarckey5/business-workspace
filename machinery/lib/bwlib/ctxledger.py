"""The ledger and the metrics of the context shop (spec 05a; DESIGN 6.6, 6.7).

WRITTEN BY THE HOOK (unsandboxed), NEVER BY A SESSION: the state directory is in every profile's `denyRead` and `denyWrite`
(`bw-state` in the generated wall), so a sandboxed `ctx` can neither read nor forge a ledger. One directory per session under
`<state>/ctx-ledger/`, mode 700, files mode 600; IDS ONLY (an id is `<type prefix>_<8 hex>`; no summary, no text, no path).

Dedupe is per CONTEXT EPOCH, not per ledger: the epoch starts at 1 and the `SessionStart` hook bumps it after a compaction
(or a clear), because the text the hook delivered earlier is no longer in the model's context. Items held in an earlier
epoch are therefore delivered again. `must_know`, do-not-contact and lesson items are never dedupable: the shop never
asks the ledger about them (bwlib/ctxshop.py `take`).

The metrics line is the record of one basket (time, budget, coverage, waste), typed fields only; the 05b metrics read it.
Nothing here raises into a hook: a ledger that cannot be written means the next prompt re-sends what was held (more text,
never less).
"""
import json
import os
import re
import stat
from pathlib import Path

from . import ctxcards

LEDGER_DIR = "ctx-ledger"
METRICS_DIR = "ctx"
METRICS_FILE = "metrics.jsonl"
SESSION = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAX_HELD = 5000
_INT_KEYS = ("needs", "items", "held", "unfilled", "pointers", "tokens", "cap_items", "cap_tokens", "ms", "epoch")


class LedgerError(ValueError):
    pass


def _private(path):
    old = os.umask(0o077)
    try:
        path.mkdir(parents=True, exist_ok=True)
    finally:
        os.umask(old)
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise LedgerError("a ledger folder must be a real folder of this user")
    os.chmod(path, 0o700)


def session_dir(state_dir, sid):
    if not (isinstance(sid, str) and SESSION.fullmatch(sid)):
        raise LedgerError("a session id is letters, digits, - and _")
    base = Path(state_dir) / LEDGER_DIR
    base.parent.mkdir(parents=True, exist_ok=True)
    _private(base)
    d = base / sid
    _private(d)
    return d


def _open(d, name, flags):
    try:
        return os.open(str(d / name), flags | os.O_NOFOLLOW, 0o600)
    except OSError as e:
        raise LedgerError("a ledger file cannot be opened") from e


def _read(d, name):
    try:
        fd = os.open(str(d / name), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > 1_000_000:
            return None
        return os.read(fd, 1_000_000).decode("utf-8", "replace")
    except OSError:
        return None
    finally:
        os.close(fd)


def epoch(state_dir, sid):
    """The current epoch of a session (1 when there is none or the file is unreadable)."""
    if not (isinstance(sid, str) and SESSION.fullmatch(sid)):
        raise LedgerError("a session id is letters, digits, - and _")
    text = _read(Path(state_dir) / LEDGER_DIR / sid, "epoch")
    try:
        n = int((text or "").strip())
    except ValueError:
        return 1
    return n if 1 <= n <= 10 ** 9 else 1


def bump_epoch(state_dir, sid):
    """Start the next epoch (after a compaction): everything held before is no longer held. Returns the new epoch."""
    d = session_dir(state_dir, sid)
    n = epoch(state_dir, sid) + 1
    tmp = d / ("epoch.%s.tmp" % os.urandom(4).hex())
    fd = _open(d, tmp.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
    try:
        os.write(fd, ("%d\n" % n).encode())
    finally:
        os.close(fd)
    os.replace(tmp, d / "epoch")
    for old in d.glob("held-*.jsonl"):             # what was held before the compaction is no longer in context
        try:
            if old.name != _held_name(n):
                old.unlink()
        except OSError:
            pass
    return n


def _held_name(ep):
    return "held-%d.jsonl" % ep


def held(state_dir, sid, ep):
    """The ids already delivered in this epoch (a hostile or garbled line is ignored)."""
    if not (isinstance(sid, str) and SESSION.fullmatch(sid)):
        raise LedgerError("a session id is letters, digits, - and _")
    out = set()
    for line in (_read(Path(state_dir) / LEDGER_DIR / sid, _held_name(ep)) or "").splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        if (isinstance(rec, dict) and set(rec) == {"epoch", "id"} and rec["epoch"] == ep and type(rec["epoch"]) is int
                and isinstance(rec["id"], str) and ctxcards.ID.fullmatch(rec["id"])):
            out.add(rec["id"])
    return out


def record(state_dir, sid, ep, ids):
    """Append the delivered ids to the session's ledger for this epoch. Ids only; anything else is refused."""
    if not (isinstance(ids, (list, tuple, set)) and all(isinstance(i, str) and ctxcards.ID.fullmatch(i) for i in ids)):
        raise LedgerError("the ledger holds ids only")
    if type(ep) is not int or ep < 1:
        raise LedgerError("an epoch is a whole number of at least 1")
    d = session_dir(state_dir, sid)
    have = held(state_dir, sid, ep)
    fresh = [i for i in dict.fromkeys(ids) if i not in have][:max(0, MAX_HELD - len(have))]
    if not fresh:
        return
    fd = _open(d, _held_name(ep), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    try:
        os.write(fd, "".join(json.dumps({"epoch": ep, "id": i}) + "\n" for i in fresh).encode())
    finally:
        os.close(fd)


def metric(state_dir, rec):
    """Append one typed metrics line (time, budget, coverage, waste of one basket). Unknown keys and values of the wrong type
    or shape are dropped. Never raises."""
    try:
        out = {}
        for k in _INT_KEYS:
            v = rec.get(k)
            if type(v) is int and 0 <= v <= 10 ** 9:
                out[k] = v
        if isinstance(rec.get("event"), str) and re.fullmatch(r"[A-Za-z]{1,40}", rec["event"]):
            out["event"] = rec["event"]
        if rec.get("class") in ctxcards.CLASSES:
            out["class"] = rec["class"]
        if isinstance(rec.get("recipe"), str) and ctxcards.SLUG.fullmatch(rec["recipe"]):
            out["recipe"] = rec["recipe"]
        if not out:
            return
        base = Path(state_dir)
        base.mkdir(parents=True, exist_ok=True)
        d = base / METRICS_DIR
        _private(d)
        fd = _open(d, METRICS_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        try:
            os.write(fd, (json.dumps(out, sort_keys=True) + "\n").encode())
        finally:
            os.close(fd)
    except Exception:
        pass
