"""CRM imports: `eng intake --eml | --ics | --mark-client` (spec 08a; DESIGN 2.2, 4.1, 8.2; W10).

TYPED FIELDS ONLY. A `.eml` becomes `{sender, date, thread_pointer}` (the mail provider's message id), a `.ics` becomes
`{date, attendees_count, title_hash}`, parsed with the standard library from the HEADERS only: the body is cut off before
parsing and never read, and neither it, the subject, a display name, a recipient nor any other header is stored in any
repository or printed. The person reads replies in their own mailbox. The raw file stays in the staging directory
(outside every repository); nothing here copies it.

CLIENT DOMAINS (an accident catcher, not a boundary): the client domains come from the sealed registry, read here AS THE
HUMAN (a `crm` session never reads it: the sealed repo is denied to its profile). A message that mentions any registered
client domain anywhere in its headers is refused and routed to the clients intake, because the CRM never holds a client.
Personal addresses, forwards and mixed CC lists slip through, so there is a correction: `--mark-client <interaction id>`
removes that interaction from the CRM working tree and remembers the thread by salted hash so it cannot be imported again.
Fail closed: a registry that cannot be read refuses every import.

Every refusal happens before anything is written, names the rule, never a value from the message, and ends with `Next:`.
"""
import datetime as dt
import hashlib
import email.parser
import email.policy
import email.utils
import os
import re
import stat
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import jsonload

from . import approve, clock, container, crm, intake, paths, people, pieces, records, tombstone, tools

MAX_HEADER_BYTES = 64 * 1024
MAX_MAIL_BYTES = 25 * 1024 * 1024
MAX_ICS_BYTES = 2 * 1024 * 1024
MAX_ATTENDEES = 10000
EARLIEST = dt.date(2000, 1, 1)
MAIL_FUTURE_DAYS = 2
EVENT_FUTURE_DAYS = 1100
DIRECTIONS = ("in", "out")
REPLY_KINDS = ("positive", "negative", "question", "out-of-office", "unsubscribe", "other")
CONTACT = re.compile(r"ct_[0-9a-f]{8}")
INTERACTION = re.compile(r"ix_[0-9a-f]{8}")
# an author chooses the sender's address, so it is bounded: 40 characters of local part, 120 in all (an address is kept in the
# clear because the tombstone digests and a person reading the record need it; what it can carry is limited, not eliminated)
ADDR = re.compile(r"[a-z0-9._%+\-]{1,40}@(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}")
MAX_ADDR = 120
MSG_ID = re.compile(r"<(?:(?![<>])[\x21-\x7e]){3,296}>")
POINTER_KINDS = ("mid", "uid")
ROOM_ID = re.compile(r"rm_[0-9a-f]{4,8}")
USAGE = ("usage: eng intake --eml <staged file> --contact <ct id> [--direction in|out] [--reply-kind <kind>] [--to <crm folder>]\n"
         "       eng intake --ics <staged file> --contact <ct id> [--direction in|out] [--to <crm folder>]\n"
         "       eng intake --mark-client <interaction id> [--to <crm folder>]")


class ImportRefused(ValueError):
    """A refusal that ends with `Next:` and never echoes a value from the file."""


def _refuse(msg, nxt):
    return ImportRefused("%s. Next: %s" % (msg, nxt))


def pointer_of(raw_id, kind):
    """The thread pointer that is STORED for a provider's message id (`mid`) or a calendar event UID (`uid`): a type prefix and
    32 hex characters of the id's plain SHA-256. The id is chosen by whoever wrote the mail, so it is never stored as text (a
    sentence in an id would reach every session that reads the record); an id is not a low-entropy secret, so a PLAIN hash does
    (the same on both operators' machines, so one message imported twice is one interaction), and the person finds the mail by
    its sender and date. The same function maps an id to its pointer wherever a pointer is compared (the reply import, 09a)."""
    if kind not in POINTER_KINDS:
        raise ValueError("kind is mid or uid")
    return "%s:%s" % (kind, hashlib.sha256(str(raw_id).strip().encode("utf-8", "replace")).hexdigest()[:32])

@dataclass
class Parsed:
    kind: str                       # eml | ics
    date: str                       # YYYY-MM-DD
    pointer: str                    # the provider's message id (eml) or event UID (ics)
    sender: Optional[str] = None
    attendees_count: Optional[int] = None
    title_hash: Optional[str] = None
    scan_text: str = ""             # lower-cased header text, used ONLY for the client-domain check and never stored


# ------------------------------------------------------------------------------------------------------------ mail

def _header_part(data):
    if not data:
        raise _refuse("the file is empty", "stage the .eml file and try again")
    m = re.search(rb"\r?\n\r?\n", data)
    head = data[:m.start()] if m else data
    if len(head) > MAX_HEADER_BYTES:
        raise _refuse("the header block is too large to be a mail header", "stage the real .eml file")
    if b"\x00" in head:
        raise _refuse("the header block holds a NUL byte, so it is not a mail header", "stage the real .eml file")
    return head


def _plausible(day, today, future_days, what):
    if day < EARLIEST or day > today + dt.timedelta(days=future_days):
        raise _refuse("the %s is not a plausible date" % what, "check the file, or record the interaction by hand")
    return day


def parse_eml(data, today=None):
    """{sender, date, thread_pointer} from the HEADERS of one message. Reads nothing after the first blank line. Anything
    the standard library raises on a hostile header becomes a refusal that names no value."""
    try:
        return _parse_eml(data, today or clock.today())
    except ImportRefused:
        raise
    except Exception:
        raise _refuse("the headers could not be parsed", "stage the real .eml file, or record the interaction by hand") from None


def _parse_eml(data, today):
    head = _header_part(bytes(data))
    msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(head, headersonly=True)
    nxt = "stage a single message as a .eml file, or record the interaction by hand"
    froms = msg.get_all("From", [])
    if len(froms) != 1:
        raise _refuse("the message needs exactly one From header", nxt)
    addrs = getattr(froms[0], "addresses", ())
    if len(addrs) != 1:
        raise _refuse("the From header must hold exactly one address", nxt)
    try:
        sender = str(addrs[0].addr_spec).strip().lower()
    except Exception:
        raise _refuse("the sender is not a plain address", nxt) from None
    if not ADDR.fullmatch(sender) or len(sender) > MAX_ADDR:
        raise _refuse("the sender is not a plain ASCII address of ordinary length (only an address is stored, never a name; "
                      "the part before the @ is at most 40 characters)", nxt)
    dates = msg.get_all("Date", [])
    if len(dates) != 1:
        raise _refuse("the message needs exactly one Date header", nxt)
    try:
        when = email.utils.parsedate_to_datetime(str(dates[0]))
    except (TypeError, ValueError, IndexError):
        raise _refuse("the Date header cannot be read", nxt) from None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    day = _plausible(when.astimezone(dt.timezone.utc).date(), today, MAIL_FUTURE_DAYS, "message date")
    ids = msg.get_all("Message-ID", [])
    if len(ids) != 1:
        raise _refuse("the message needs exactly one Message-ID header (the thread pointer)", nxt)
    pointer = str(ids[0]).strip()
    if not MSG_ID.fullmatch(pointer) or "@" not in pointer:
        raise _refuse("the Message-ID is not in the <id@host> form the mail provider uses", nxt)
    scan = re.sub(r"\r?\n[ \t]+", " ", head.decode("utf-8", "replace")).lower()
    return Parsed(kind="eml", date=day.isoformat(), pointer=pointer_of(pointer, "mid"), sender=sender, scan_text=scan)


# ------------------------------------------------------------------------------------------------------- calendar

def _unfold(text):
    return re.sub(r"\r?\n[ \t]", "", text)


def parse_ics(data, salt, today=None):
    """{date, attendees_count, title_hash} (plus the event UID as the pointer) from the first VEVENT only."""
    try:
        return _parse_ics(data, salt, today or clock.today())
    except (ImportRefused, tombstone.TombstoneError):
        raise
    except Exception:
        raise _refuse("the calendar file could not be parsed", "stage the real .ics file, or record the meeting by hand") from None


def _parse_ics(data, salt, today):
    nxt = "stage a single calendar event as a .ics file, or record the meeting by hand"
    if not data:
        raise _refuse("the file is empty", nxt)
    if len(data) > MAX_ICS_BYTES:
        raise _refuse("the calendar file is too large", nxt)
    try:
        text = bytes(data).decode("utf-8")
    except UnicodeDecodeError:
        raise _refuse("the calendar file is not UTF-8 text", nxt) from None
    if "\x00" in text:
        raise _refuse("the calendar file holds a NUL byte, so it is not a calendar", nxt)
    lines = _unfold(text).splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if l.strip().upper() == "BEGIN:VEVENT")
    except StopIteration:
        raise _refuse("the file holds no calendar event", nxt) from None
    event = []
    for l in lines[start + 1:]:
        if l.strip().upper() == "END:VEVENT":
            break
        event.append(l)
    uid = dtstart = summary = None
    attendees, scan = 0, []
    for l in event:
        name, _, rest = l.partition(":")
        prop = name.split(";", 1)[0].strip().upper()
        if prop == "UID" and uid is None:
            uid = rest.strip()
        elif prop == "DTSTART" and dtstart is None:
            dtstart = rest.strip()
        elif prop == "SUMMARY" and summary is None:
            summary = rest.strip()
        elif prop in ("ATTENDEE", "ORGANIZER"):
            scan.append(l.lower())
            attendees += prop == "ATTENDEE"
    if not uid or len(uid) > 300 or any(ord(c) < 32 for c in uid):
        raise _refuse("the event has no usable UID (the thread pointer)", nxt)
    m = re.match(r"(\d{4})(\d{2})(\d{2})(?:T\d{6}Z?)?$", dtstart or "")
    if not m:
        raise _refuse("the event has no readable DTSTART", nxt)
    try:
        day = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        raise _refuse("the event date is not a real date", nxt) from None
    _plausible(day, today, EVENT_FUTURE_DAYS, "event date")
    if not summary:
        raise _refuse("the event has no title to fingerprint", nxt)
    if attendees > MAX_ATTENDEES:
        raise _refuse("the event lists an implausible number of attendees", nxt)
    return Parsed(kind="ics", date=day.isoformat(), pointer=pointer_of(uid, "uid"), attendees_count=attendees,
                  title_hash=tombstone.digest(salt, "title", summary), scan_text="\n".join(scan + [uid.lower()]))


# ------------------------------------------------------------------------------------------- the client-domain check

def _read_registry(provider):
    """{room: [domains]} from the provider; ANY failure or odd shape refuses (fail closed)."""
    nxt = "run ./machinery/bin/eng doctor (the sealed clients registry must be readable here, as you)"
    try:
        reg = provider()
    except ImportRefused:
        raise
    except Exception:
        raise _refuse("the client domain list could not be read, so the client check cannot run", nxt) from None
    if not isinstance(reg, dict) or not all(isinstance(k, str) and ROOM_ID.fullmatch(k) and isinstance(v, list)
                                            and all(isinstance(d, str) for d in v) for k, v in reg.items()):
        raise _refuse("the client domain list is malformed, so the client check cannot run", nxt)
    return reg


def client_hit(scan_text, registry):
    """The opaque room id whose registered domain appears anywhere in the header text (subdomains included), else None.
    Deliberately broad: it is an accident catcher, and a false hit is corrected by a person."""
    for room in sorted(registry):
        for dom in registry[room]:
            d = unicodedata.normalize("NFKC", dom).strip().strip(".").lower()
            if not d:
                continue
            forms = {d}
            try:
                forms.add(d.encode("idna").decode("ascii"))
            except UnicodeError:
                pass
            for f in forms:
                if re.search(r"(?<![a-z0-9\-])" + re.escape(f) + r"(?![a-z0-9\-])", scan_text):
                    return room
    return None


def client_domains(root, cfg):
    """The sealed registry's `domains`, per room, read as the human. Fails closed: a sealed repo that is expected (registered
    and not pending) but is not cloned or not readable refuses. A cloned sealed repo with no rooms yet has no clients."""
    nxt = "run ./machinery/bin/eng doctor (the sealed clients repo must be cloned and readable here, as you)"
    try:
        pcs = {p["id"]: p for p in pieces.load(root)}
        dests = {pid: dest for pid, _repo, dest in pieces.destinations(root, cfg)}
    except (ValueError, OSError):
        raise _refuse("the pieces registry could not be read, so the client check cannot run", nxt) from None
    piece = pcs.get("pc_clients")
    if piece is None or piece.get("pending", True):
        return {}
    dest = Path(dests["pc_clients"])
    if not os.path.lexists(dest / ".git"):
        raise _refuse("the sealed clients repo is expected but is not cloned here, so the client check cannot run", nxt)
    try:
        rooms = dest / "registry" / "rooms"
        if not rooms.is_dir():
            return {}
        out = {}
        for f in sorted(rooms.iterdir(), key=lambda p: p.name):
            if f.name.startswith("."):
                continue
            m = re.fullmatch(r"(rm_[0-9a-f]{4,8})\.yaml", f.name)
            lst = os.lstat(f)
            if not m or stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
                raise _refuse("an entry in the sealed room registry is not a plain rm_<id>.yaml file", nxt)
            data = jsonload.load(f)
            doms = data.get("domains", []) if isinstance(data, dict) else None
            if data.get("room") != m.group(1) or not isinstance(doms, list) or not all(isinstance(d, str) for d in doms):
                raise _refuse("a sealed room registry file is malformed", nxt)
            out[m.group(1)] = doms
        return out
    except ImportRefused:
        raise
    except (OSError, ValueError, AttributeError):
        raise _refuse("the sealed room registry could not be read, so the client check cannot run", nxt) from None


# ------------------------------------------------------------------------------------------------------- the import

def _crm(root):
    try:
        info = container.read(root)
    except container.ContainerError as e:
        raise _refuse(str(e), "run it from a CRM folder (one with .bw-container.json) or pass --to <folder>") from None
    if info.kind != "crm":
        raise _refuse("this import goes into a CRM container, and this folder is a %s container" % info.kind,
                      "use --to <a CRM folder>")
    return info


def _route(room):
    return _refuse("this thread mentions a domain registered to a client room (%s), and the CRM never holds a client. "
                   "Nothing was imported. This is an accident catcher (forwards, personal addresses and CC lists can slip "
                   "past it): if it is a client thread, file it with the clients intake: eng intake --to <that room's "
                   "folder> <file>; if one already slipped in, eng intake --mark-client <interaction id> removes it" % room,
                   "eng intake --to <the room folder> <the staged file>")


def _load(root):
    try:
        return records.load_all(root, "crm")[0]
    except (OSError, ValueError):
        raise _refuse("the CRM records could not be read", "run engctl validate in the CRM folder") from None


def _common(crm_root, p, contact, person, direction, registry, tomb_root, salt):
    if not (isinstance(contact, str) and CONTACT.fullmatch(contact)):
        raise _refuse("the contact id looks like ct_0123abcd", "check --contact")
    if not (isinstance(person, str) and re.fullmatch(r"[a-z][a-z0-9-]{1,31}", person)):
        raise _refuse("the person is not a person id", "run from a clone with a registered identity")
    if direction not in DIRECTIONS:
        raise _refuse("the direction is in or out", "use --direction in or --direction out")
    recs = _load(crm_root)
    if contact not in recs["contact"]:
        raise _refuse("no such contact in this CRM", "check the contact id (a prospect is added to the CRM first)")
    room = client_hit(p.scan_text, _read_registry(registry))
    if room is not None:
        raise _route(room)
    if any(i["contact"] == contact and i["thread_pointer"] == p.pointer for i in recs["interaction"].values()):
        raise _refuse("this message or event was already imported for this contact", "nothing to do")
    warnings = []
    view = tombstone.view_from(tomb_root, salt) if tomb_root is not None else None
    if view is not None and view.hits("thread", p.pointer):
        raise _refuse("this thread was marked as a client earlier, so it is not imported again",
                      "file it with the clients intake instead")
    if view is not None and view.total:
        note = view.note()
        if note:                      # a lost, regenerated or foreign salt is never silent (cold review M4)
            warnings.append("WARNING: " + note)
        sender = p.sender if (p.kind == "eml" and direction == "in") else None
        rep = crm.report_for(crm_root, people=None, tomb=view, extra_addresses={contact: [sender]} if sender else None)
        st = rep["states"].get(contact)
        if st and st["source"] == "tombstone" and st["state"] in crm.SUPPRESSED_STATES:
            raise _refuse("this contact matches an erased contact that was %s when it was erased (found by its name or by "
                          "the address of its mail), so nothing is imported for it" % st["state"],
                          "a person decides: if they asked to be contacted again, record a fresh basis on a later day with "
                          "eng approve --consent %s basis --basis <consent|legitimate-interest|existing-relationship>, then "
                          "import again" % contact)
        if contact in rep["overview"]["readded"]:
            warnings.append("note: this contact matches an erased contact (it was not suppressed); it is flagged as re-added "
                            "after an erasure on the board")
    return warnings


def _create(crm_root, p, contact, direction, person, reply_kind):
    fields = {"contact": contact, "direction": direction, "channel": "email" if p.kind == "eml" else "meeting",
              "sender": p.sender if (p.kind == "eml" and direction == "in") else person, "date": p.date,
              "thread_pointer": p.pointer}
    if p.kind == "eml":
        fields["reply_kind"] = reply_kind
    else:
        fields["attendees_count"] = p.attendees_count
        fields["title_hash"] = p.title_hash
    try:
        path = records.create_record(crm_root, "interaction", fields)
    except (records.RecordError, OSError) as e:
        raise _refuse("the interaction could not be written (%s)" % type(e).__name__, "run engctl validate") from None
    nxt = ("Next: eng approve --consent %s unsubscribe (a person records it; the import only noted the reply)"
           % contact) if reply_kind == "unsubscribe" else ""
    return {"id": path.stem, "path": path, "next": nxt}


def import_eml(crm_root, data, *, contact, person, registry, direction="in", reply_kind="", tomb_root=None, salt=None,
               today=None):
    """File one message's typed fields as an interaction. Returns {id, path, next}. Writes nothing on a refusal."""
    _crm(crm_root)
    if reply_kind not in ("",) + REPLY_KINDS:
        raise _refuse("the reply kind is not one of %s" % ", ".join(REPLY_KINDS), "use --reply-kind <one of them>")
    if reply_kind and direction != "in":
        raise _refuse("a reply kind describes an incoming message", "drop --reply-kind or use --direction in")
    p = parse_eml(data, today)
    warnings = _common(crm_root, p, contact, person, direction, registry, tomb_root, salt)
    return dict(_create(crm_root, p, contact, direction, person, reply_kind), warnings=warnings)


def import_ics(crm_root, data, *, contact, person, registry, salt, direction="out", tomb_root=None, today=None):
    """File one calendar event's typed fields (date, attendee count, keyed title hash) as a meeting interaction."""
    _crm(crm_root)
    p = parse_ics(data, salt, today)
    warnings = _common(crm_root, p, contact, person, direction, registry, tomb_root, salt)
    return dict(_create(crm_root, p, contact, direction, person, ""), warnings=warnings)


def mark_client(crm_root, ix_id, *, person, tomb_root, salt):
    """The correction path: remove one interaction from the CRM working tree and remember its thread by salted hash.
    The tombstone is written FIRST, so a failure part-way loses nothing. History keeps the interaction (spec 07d)."""
    _crm(crm_root)
    if not (isinstance(ix_id, str) and INTERACTION.fullmatch(ix_id)):
        raise _refuse("the interaction id looks like ix_0123abcd", "check the id")
    rec = _load(crm_root)["interaction"].get(ix_id)
    if rec is None:
        raise _refuse("no such interaction in this CRM", "check the interaction id")
    try:
        tombstone.write(tomb_root, "thread", ix_id, [tombstone.digest(salt, "thread", rec["thread_pointer"])], salt, person)
    except tombstone.TombstoneError as e:
        raise ImportRefused(str(e)) from None
    path = Path(crm_root) / records.TYPES["interaction"]["dir"] / (ix_id + ".json")
    try:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            raise OSError("not a plain file")
        os.unlink(path)
    except OSError:
        raise _refuse("the interaction file could not be removed", "check the folder, then run it again") from None
    return {"id": ix_id,
            "next": "Next: file the thread with the clients intake (eng intake --to <the room folder> <the staged file>); "
                    "the CRM working tree no longer holds it. Git history, clones and backups still do (spec 07d purges history)."}


# --------------------------------------------------------------------------------------------------------- the verb

@dataclass
class ImportDeps(approve.Deps):
    cfg: dict = field(default_factory=dict)
    staging: Optional[Path] = None
    registry: Optional[Callable] = None           # () -> {room: [domains]}; None: the sealed registry as the human
    tomb_root: Optional[Path] = None              # the main repo (brain/tombstones); None: deps.root


def default_deps():
    try:
        cfg = tools.read_config(paths.config_dir() / "tools.json")
    except (ValueError, OSError):
        cfg = {}
    return ImportDeps(root=paths.tool_root(), cfg=cfg)


class _Usage(Exception):
    pass


def parse(argv):
    forms, opts, i = {}, {}, 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        if a in ("--eml", "--ics", "--mark-client"):
            if i + 1 >= len(argv) or forms:
                raise _Usage("give exactly one form, with its value")
            forms[a[2:]] = argv[i + 1]
        elif a in ("--contact", "--direction", "--reply-kind", "--to"):
            if a in opts or i + 1 >= len(argv):
                raise _Usage("%s needs exactly one value" % a)
            opts[a] = argv[i + 1]
        else:
            raise _Usage("unknown or misplaced argument")
        i += 2
    if len(forms) != 1:
        raise _Usage("give one of --eml, --ics or --mark-client")
    (form, value), = forms.items()
    if form == "mark-client":
        if set(opts) - {"--to"}:
            raise _Usage("--mark-client takes only --to")
        if not INTERACTION.fullmatch(value):
            raise _Usage("the interaction id looks like ix_0123abcd")
        return form, value, opts
    if "--contact" not in opts or not CONTACT.fullmatch(opts["--contact"]):
        raise _Usage("--contact <ct_0123abcd> is required")
    if form == "ics" and "--reply-kind" in opts:
        raise _Usage("a calendar import takes no --reply-kind")
    if opts.get("--direction", "in" if form == "eml" else "out") not in DIRECTIONS:
        raise _Usage("--direction is in or out")
    return form, value, opts


def run(argv, deps):
    """`eng intake --eml|--ics|--mark-client ...`. Returns the exit code. A person runs it; it never touches the network."""
    try:
        form, value, opts = parse(argv)
    except _Usage as e:
        print("eng intake: %s\n%s" % (e, USAGE), file=deps.err)
        return approve.EXIT_USAGE
    if form == "mark-client":
        code = approve._guard(deps)          # it removes a record: the same terminal-only guard as the approve verbs
        if code is not None:
            return code
    target = Path(opts["--to"]) if "--to" in opts else Path(os.getcwd())
    try:
        _crm(target)
        person = people.identify(deps.root, target, git=deps.git_path())
        tomb = Path(deps.tomb_root) if deps.tomb_root else Path(deps.root)
        cfg_dir = deps.cfg_dir()
        if form == "mark-client":
            salt, salt_note = tombstone.ensure_salt_noting(cfg_dir, tomb)
            res = mark_client(target, value, person=person, tomb_root=tomb, salt=salt)
            print("removed %s from the CRM working tree and recorded the thread by salted hash. %s" % (res["id"], res["next"]),
                  file=deps.out)
            if salt_note:
                print(salt_note, file=deps.err)
            return approve.EXIT_OK
        registry = deps.registry or (lambda: client_domains(deps.root, deps.cfg))
        staging = deps.staging or Path(deps.cfg.get("staging_dir") or paths.state_dir() / "staging")
        staging_real, parts = intake._locate(value, staging)
        data, _name = intake._read_staged(staging_real, parts, MAX_MAIL_BYTES if form == "eml" else MAX_ICS_BYTES)
        direction = opts.get("--direction", "in" if form == "eml" else "out")
        if form == "eml":
            res = import_eml(target, data, contact=opts["--contact"], person=person, registry=registry,
                             direction=direction, reply_kind=opts.get("--reply-kind", ""), tomb_root=tomb,
                             salt=tombstone.read_salt(cfg_dir))
        else:
            salt, salt_note = tombstone.ensure_salt_noting(cfg_dir, tomb)
            if salt_note:
                print(salt_note, file=deps.err)
            res = import_ics(target, data, contact=opts["--contact"], person=person, registry=registry,
                             salt=salt, direction=direction, tomb_root=tomb)
    except (ImportRefused, intake.IntakeError, tombstone.TombstoneError, people.PeopleError) as e:
        msg = str(e)
        print("eng intake: %s" % (msg if "Next:" in msg else msg + ". Next: eng intake --help"), file=deps.err)
        return approve.EXIT_FAIL
    print("imported %s (%s, %s). Only typed fields were stored: nothing else from the %s is kept anywhere. The staged "
          "file is still in the staging directory (outside every repository): delete it when you are done."
          % (res["id"], "email" if form == "eml" else "meeting", direction, "message" if form == "eml" else "event"),
          file=deps.out)
    for w in res.get("warnings", ()):
        print(w, file=deps.err)
    if res["next"]:
        print(res["next"], file=deps.out)
    return approve.EXIT_OK
