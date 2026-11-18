"""`engctl snapshot <url>` and `eng intake --snapshot <url> <file>` (spec 07b; blueprint 6): a research page filed as evidence.

A snapshot is the RAW page as fetched, hashed and stored in `inputs/` with a provenance record (kind `snapshot`, its URL, the date,
who captured it). Claims quote it; a script string-matches each quote against its visible text (`optionsmodel`); a toolless model
call judges only whether the quote supports the claim (`verifier`). It is evidence, never a client input: it does not count as a
"new input since the frame".

The fetch (`fetch`) applies every URL rule of `snapurl`, against the newest domain list a person confirmed (`eng approve --domains`),
and logs every attempt that reached the network. A page that needs JavaScript (one of eight tested price pages returned 55 KB of
HTML and 34 characters of visible text) is captured by a person and filed with `file_human`, the same record with `captured: human`;
G3 shows how many claims rest on such copies.

No model, no shell: curl is run as an argument list, with `subprocess` injected so every test passes a fake.
"""
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile

from . import clock, container, intake, pagetext, records, snapurl

CURL = "/usr/bin/curl"
MAX_BYTES = 2_000_000
MAX_SECONDS = 30
MAX_HOPS = 3
MAX_FETCHES_PER_DAY = 60   # per room: each fetch is a few bits a session holding room secrets could leak, so the number is capped
LOG_REL = os.path.join("records", "fetch-log.jsonl")
THIN_PAGE = 200            # fewer visible characters than this: probably built by JavaScript


class SnapshotError(ValueError):
    pass


def _refuse(msg, nxt):
    return SnapshotError("%s. Next: %s" % (msg, nxt))


def current_allowlist(room):
    """The domains of the NEWEST valid allowlist a person confirmed, [] when there is none. A record with a forged stamp (not the
    terminal verb) or one that fails validation is never used."""
    loaded = records.load_all(room, "room")
    problems = records.validate(room, "room", loaded=loaded)
    bad = {p.path for p in problems if p.level == "error" and p.blocks}
    rows = [r for i, r in loaded[0]["fetch-allowlist"].items()
            if os.path.join(records.TYPES["fetch-allowlist"]["dir"], i + ".json") not in bad]
    if not rows:
        return []
    newest = max(rows, key=lambda r: (r["provenance"]["at"], r["id"]))
    return list(newest["domains"])


def _log(room, entry):
    """Append one JSON line to the room's fetch log (best effort: a log that cannot be written never hides a refusal)."""
    try:
        d = records.ensure_plain_dir(room, "records")
        fd = os.open(str(d / "fetch-log.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "a") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
    except (OSError, records.RecordError):
        pass


def _fetches_today(room):
    """How many fetches that reached the network the room's log holds for today (UTC). A log that cannot be read counts as none:
    the cap is an accident catcher, and the log itself is what a person reads."""
    n, today = 0, clock.now_iso()[:10]
    try:
        with open(os.path.join(str(room), LOG_REL), encoding="utf-8") as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and "url" in e and str(e.get("at", "")).startswith(today):
                    n += 1
    except OSError:
        return 0
    return n


def _real_run(argv):
    r = subprocess.run(argv, capture_output=True, text=True, timeout=MAX_SECONDS + 10, env={"PATH": "/usr/bin:/bin"})
    return r.returncode, r.stdout


def _read_body(path):
    try:
        lst = os.lstat(path)
        if not stat.S_ISREG(lst.st_mode) or lst.st_size > MAX_BYTES:
            return None
        with open(path, "rb") as fh:
            data = fh.read(MAX_BYTES + 1)
    except OSError:
        return None
    return data if len(data) <= MAX_BYTES else None


def fetch(room, url, *, person, names, resolver=None, run=None, curl=CURL):
    """Fetch one page, file it as a snapshot and return `{id, stored_as, sha256, size, url, visible}`. Raises SnapshotError."""
    nxt = "give a page on a domain a person confirmed (eng approve --domains), or capture it by hand (eng intake --snapshot)"
    info = container.read(room)
    if info.kind != "room":
        raise _refuse("snapshots belong in a client room", "run it inside a room")
    allow = current_allowlist(room)
    if not allow:
        raise _refuse("no domain list has been confirmed for this room", "a person runs: eng approve --domains <domain,domain>")
    if _fetches_today(room) >= MAX_FETCHES_PER_DAY:
        raise _refuse("this room has reached its fetch limit for today (%d)" % MAX_FETCHES_PER_DAY,
                      "capture the pages you still need by hand (eng intake --snapshot), or try again tomorrow")
    run = run or _real_run
    hop_url, hops = url, 0
    while True:
        try:
            parsed = snapurl.check(hop_url, allow)
            snapurl.scan_identifiers(hop_url, names)
            addr = snapurl.resolve(parsed.host, resolver)
        except snapurl.UrlRefused as e:
            _log(room, {"at": clock.now_iso(), "person": person, "outcome": "refused: %s" % e, "hop": hops})
            raise _refuse(str(e), nxt) from None
        work = tempfile.mkdtemp(prefix="bw-snap-")
        out = os.path.join(work, "page")
        try:
            code, stdout = run(snapurl.curl_argv(curl, parsed.host, addr, hop_url, out, MAX_BYTES, MAX_SECONDS))
            body = _read_body(out) if code == 0 else None
        except (OSError, subprocess.SubprocessError):
            code, stdout, body = 1, "", None
        finally:
            try:
                os.unlink(out)
            except OSError:
                pass
            try:
                os.rmdir(work)
            except OSError:
                pass
        status, _, location = (stdout or "").strip().partition(" ")
        _log(room, {"at": clock.now_iso(), "person": person, "url": hop_url, "hop": hops,
                    "outcome": "curl exit %s" % code if code != 0 else "http %s" % status})
        if code != 0:
            raise _refuse("the fetch failed (curl exit %s)" % code, nxt)
        if status.startswith("3") and location:
            hops += 1
            if hops > MAX_HOPS:
                raise _refuse("too many redirects", nxt)
            try:
                snapurl.check_redirect(hop_url, location.strip(), allow)
            except snapurl.UrlRefused as e:
                _log(room, {"at": clock.now_iso(), "person": person, "outcome": "refused redirect: %s" % e, "hop": hops})
                raise _refuse(str(e), nxt) from None
            hop_url = location.strip()
            continue
        if status != "200":
            raise _refuse("the page answered %s, not 200" % (status or "nothing"), nxt)
        break
    if body is None:
        raise _refuse("the page is too large or could not be read", "capture the part you need by hand (eng intake --snapshot)")
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = None
    if not body or text is None or "\x00" in text:
        raise _refuse("the page is not UTF-8 text (a PDF or an image cannot be snapshotted)",
                      "save the text and file it by hand (eng intake --snapshot <url> <file>)")
    res = _store(room, body, url=hop_url, person=person, captured="script", name=parsed.host + parsed.path)
    res["visible"] = len(pagetext.visible_text(text).strip())
    _log(room, {"at": clock.now_iso(), "person": person, "url": hop_url, "outcome": "filed %s" % res["id"]})
    return res


def _store(room, data, *, url, person, captured, name):
    info = container.read(room)
    extra = {"source_url": url, "retrieved": clock.today_iso(), "captured": captured}
    try:
        res = intake._file(os.path.realpath(room), info, data, name, "snapshot", person, "html", extra=extra)
    except records.RecordError as e:
        raise _refuse(str(e), "remove the symlink and try again") from None
    res["url"] = url
    return res


def file_human(room, url, src, *, person, aliases_provider, max_bytes=intake.DEFAULT_MAX_BYTES, expect_sha256=None):
    """File a page a PERSON saved (`eng intake --snapshot <url> <file>`), for a page that needs JavaScript or a login. The URL
    must still be a plain https page address (no query, no userinfo; no allowlist, because the person chose it); the file goes through
    light intake's guards (a real text file, no instruction-bearing name, the misfile guard for other rooms' identifiers)."""
    nxt = "eng intake --snapshot <https URL> <saved page file>"
    if not isinstance(url, str) or not re.fullmatch(r"https://[a-z0-9.-]+(?::443)?(?:/[A-Za-z0-9._~+/-]*)?", url, re.I) \
            or len(url) > snapurl.MAX_URL:
        raise _refuse("the URL must be a plain https page address with no query string, fragment or userinfo", nxt)
    info = intake._prepare(room, person)
    if info.kind != "room":
        raise _refuse("snapshots belong in a client room", nxt)
    data, name = intake._read_file(src, room, max_bytes)
    if expect_sha256 is not None and "sha256:" + hashlib.sha256(data).hexdigest() != expect_sha256:
        raise _refuse("the file changed after you confirmed it", nxt)
    text = intake._text_of(data)
    other = intake._misfiled_room(info, name + "\n" + text, aliases_provider)
    if other:
        raise _refuse("the page mentions an alias of another room (%s)" % other, "file it from that room instead")
    return _store(room, data, url=url, person=person, captured="human", name=name)
