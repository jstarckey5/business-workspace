"""The outreach piece's draft gate (spec 09a; DESIGN 2.4, 2.6, 4.3, 8.3). Derives views and checks; creates no record.

A draft is a FILE; nothing here and nothing in any session sends anything. A person reads a draft and sends it from their own
mailbox, then records that with `eng approve --sent` (terminal only). This module decides, by script, whether a draft MAY be
recorded as sent, and says why not by rule name:

  contact-unresolved   the contact is not a valid record of the CRM, or the CRM (bw-business) is not cloned: drafting is blocked
  consent-none         the CRM holds no consent basis for the contact
  consent-unreadable   a file in the CRM's consent folder cannot be read: no contact can be cleared (fail safe)
  do-not-contact       the CRM's consent store says unsubscribed or do-not-contact (the later entry wins, by the writer's stamp)
  unsubscribe-line     the text has no accepted unsubscribe line (the record's own flag is not trusted)
  unmarked-personal-claim / unsupported-claim-sentence / unsourced-claim / claim-not-listed / claim-unused / claim-unverified
                       the claim rules: a personal claim carries a claim id; the claim's quote is in the visible text of a page
                       that was FILED (digest-checked against its provenance record); a marked sentence asserts nothing its
                       quote does not contain
  link-blocked / image-blocked / html-blocked / odd-characters   the outbound rules (`outreachtext`)
  body-too-large / body-missing                                  the body file
  volume-guard         more drafts for one owner on one day than the rules allow (and a cap over all owners)
  rules-unreadable     `machinery/outreach/rules.json` cannot be loaded (nothing may go out on a missing rule)

A blocked draft is a WARNING for validation (`send blocked (rule): ...`), not an error: saving work is never blocked (DESIGN
4.2) and `eng close` still reaches main. The block is at the send: `eng approve --sent` refuses a draft with any blocker.
`state` in the draft record is advisory and read by no gate (IV-N4: a gate never passes because the AI said so).

Messages name the rule, counts and ids; they never repeat the draft's text, a quote, a name or a link (those are the prospect's
words or a planted instruction). The CRM is read, never written, here.
"""
import hashlib
import os
import re
import stat
import urllib.parse

import jsonload
from dataclasses import dataclass, field
from pathlib import Path

from . import clock, container, crm, outreachrules, outreachtext, paths, pieces, records
from .roomgates import NO_FILE, fold, read_input_bytes

RULE_NAMES = ("contact-unresolved", "consent-none", "consent-unreadable", "do-not-contact", "unsubscribe-line", "unmarked-personal-claim",
              "unsupported-claim-sentence", "unsourced-claim", "claim-not-listed", "claim-unused", "claim-unverified",
              "link-blocked", "image-blocked", "html-blocked", "odd-characters", "body-too-large", "body-missing",
              "volume-guard", "rules-unreadable")
MIN_QUOTE_WORDS = 3
MAX_BODY_READ = 1_000_000
CRM_NAME = "business"
NO_CRM = False
OWNER_NONE, OWNER_UNREGISTERED = "(none)", "(unregistered)"
NOT_CLONED = ("the CRM (bw-business) is not cloned beside this folder or is not a CRM container, so the contact cannot be "
              "resolved and drafting is blocked. Next: ./setup.sh")


class BodyError(ValueError):
    pass


class BodyMissing(BodyError):
    """The body file is not there (yet): a draft being written, so a blocker but not an error."""


@dataclass
class DraftView:
    id: str
    status: str                       # ready | blocked | sent
    blockers: list = field(default_factory=list)   # [(rule, message)]
    owner: str = ""
    contact: str = ""
    digest: str = ""                  # sha256 of the very bytes the checks read ("" if the body could not be read)


@dataclass
class Assessment:
    drafts: dict = field(default_factory=dict)     # draft id -> DraftView
    claims: dict = field(default_factory=dict)     # claim id -> [message] for a claim that fails its checks
    problems: list = field(default_factory=list)   # [records.Problem]
    volume: dict = field(default_factory=dict)     # owner label -> drafts created on the day
    limit: int = 0                                 # the volume guard in force (0: the rules could not be loaded)
    names: dict = field(default_factory=dict)      # contact id -> name, for the board page only (never in a message)
    crm_error: str = ""

    def counts(self):
        out = {"ready": 0, "blocked": 0, "sent": 0}
        for d in self.drafts.values():
            out[d.status] += 1
        return out

    def blocked_rules(self):
        """{draft id: sorted rule names} for the blocked drafts (typed vocabulary only: safe for STATUS.md)."""
        return {i: sorted({r for r, _ in d.blockers}) for i, d in sorted(self.drafts.items()) if d.status == "blocked"}


# ------------------------------------------------------------------------------------------------------------ the CRM

def find_crm(root, tool_root=None):
    """The CRM folder that belongs beside the outreach folder at `root`, or None. The registry names where each piece lives; in
    the registry's own layout the CRM is `<tool root>/<its path>`, and for any other outreach folder (a clone elsewhere, a test)
    it is the sibling of that name. It must be a real directory, not a symlink, with a CRM container marker for pc_business."""
    root = Path(root)
    name, cand = CRM_NAME, None
    try:
        tr = Path(tool_root) if tool_root else paths.tool_root()
        pcs = {p["id"]: p for p in pieces.load(tr)}
        name = Path(pcs["pc_business"]["path"]).name
        if os.path.realpath(root) == os.path.realpath(tr / pcs["pc_outreach"]["path"]):
            cand = tr / pcs["pc_business"]["path"]
    except (OSError, ValueError, KeyError):
        pass
    cand = cand or root.parent / name
    try:
        if os.path.islink(cand) or not os.path.isdir(cand):
            return None
        info = container.read(cand)
    except (container.ContainerError, OSError):
        return None
    return cand if info.kind == "crm" and info.piece == "pc_business" else None


@dataclass
class CrmView:
    contacts: dict = field(default_factory=dict)
    orgs: dict = field(default_factory=dict)
    states: dict = field(default_factory=dict)
    invalid_suppressed: set = field(default_factory=set)   # contacts a readable suppression entry names although it fails validation
    unreadable: int = 0                                    # consent files that could not be read at all
    error: str = ""


SUPPRESS_KINDS = ("unsubscribe", "do-not-contact")
CONTACT_ID = re.compile(r"ct_[0-9a-f]{8}")


def lenient_consent(crm_root, valid_ids):
    """(contacts suppressed by an entry that FAILS validation but is readable, number of consent files that cannot be read).
    A suppression must fail safe (cold review of 08a, M3): a do-not-contact record with one stray property, or a file nobody can
    parse, must never read as "ok to contact". Entries that passed the schema are judged by `crm.consent_states` (which lets a
    later basis re-list a contact); only the ones left out of it are read here, with no schema, no author check."""
    d = Path(crm_root) / "consent"
    if os.path.islink(d):
        return set(), 1
    if not d.is_dir():
        return set(), 0
    suppressed, unreadable = set(), 0
    for p in sorted(d.iterdir(), key=lambda x: x.name):
        if p.name.startswith(".") or p.suffix != ".json" or p.stem in valid_ids:
            continue
        try:
            lst = os.lstat(p)
            if not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1 or lst.st_size > records.MAX_RECORD_BYTES:
                raise OSError("not a plain record file")
            data = jsonload.loads(records._read_snapshot(p, lst))
        except (OSError, ValueError, RecursionError):
            unreadable += 1
            continue
        if not isinstance(data, dict):
            unreadable += 1
        elif data.get("kind") in SUPPRESS_KINDS and isinstance(data.get("contact"), str) and CONTACT_ID.fullmatch(data["contact"]):
            suppressed.add(data["contact"])
        elif data.get("kind") not in ("basis",) + SUPPRESS_KINDS:
            unreadable += 1        # a file that says nothing we recognise: it may have been a suppression
    return suppressed, unreadable


def load_crm(crm_root, outreach_root, people=None):
    """The validated contacts, organisations and consent states of the CRM, read through the CRM's own validator (so a consent
    entry whose stamp failed its check cannot grant a basis, 08a). `crm_root` None: find it; False: there is none."""
    if crm_root is None:
        crm_root = find_crm(outreach_root)
    if not crm_root:
        return CrmView(error=NOT_CLONED)
    try:
        if container.read(crm_root).kind != "crm":
            return CrmView(error=NOT_CLONED)
        loaded = records.load_all(crm_root, "crm")
        author_of, emails = crm.authorship(crm_root, people)
        probs = records.validate(crm_root, "crm", people=people, author_of=author_of, session_emails=emails, loaded=loaded)
    except (container.ContainerError, OSError, ValueError):
        return CrmView(error=NOT_CLONED)
    bad = {p.path for p in probs if p.level == "error" and p.blocks}
    valid = {t: {rid: r for rid, r in recs.items() if "%s/%s.json" % (records.TYPES[t]["dir"], rid) not in bad}
             for t, recs in loaded[0].items()}
    states = crm.consent_states(loaded[0]["consent"], valid["contact"], crm.untrusted_consents(probs))
    suppressed, unreadable = lenient_consent(crm_root, set(loaded[0]["consent"]))
    return CrmView(contacts=valid["contact"], orgs=valid["organisation"], states=states, invalid_suppressed=suppressed,
                   unreadable=unreadable)


# ---------------------------------------------------------------------------------------------------------- the files

def body_bytes(root, draft, cap=MAX_BODY_READ):
    """The bytes of the draft's body file. Only `drafts/<id>.md`, no symlink at any component, a plain single-link file, opened
    without following links, at most `cap` bytes. Raises BodyError (a fixed message) otherwise."""
    rel = "drafts/%s.md" % draft["id"]
    if draft.get("body_file") != rel:
        raise BodyError("body_file must be %s" % rel)
    root = Path(root)
    linked = records._symlink_component(root, root / "drafts")
    if linked:
        raise BodyError("drafts must be a real directory")
    path = root / rel
    try:
        lst = os.lstat(path)
        if stat.S_ISLNK(lst.st_mode) or not stat.S_ISREG(lst.st_mode) or lst.st_nlink > 1:
            raise BodyError("the body file is not a plain single-link file")
        if lst.st_size > cap:
            raise BodyError("the body file is too large to read")
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            fst = os.fstat(fd)
            if (fst.st_dev, fst.st_ino) != (lst.st_dev, lst.st_ino):
                raise BodyError("the body file changed while it was being read")
            data = os.read(fd, cap + 1)
        finally:
            os.close(fd)
    except FileNotFoundError:
        raise BodyMissing("the body file is missing") from None
    except OSError:
        raise BodyError("the body file cannot be read") from None
    if len(data) > cap:
        raise BodyError("the body file is too large to read")
    return data


def body_digest(root, draft):
    return "sha256:" + hashlib.sha256(body_bytes(root, draft)).hexdigest()


def page_text(root, inp, cache):
    """The visible text of a filed input, or None if it cannot be trusted: unreadable, or its bytes no longer hash to the digest
    its provenance record holds (the provenance record is write-denied to a session, the page is not)."""
    if inp["id"] not in cache:
        data = read_input_bytes(root, inp.get("stored_as"))
        ok = data is not None and inp.get("sha256") == "sha256:" + hashlib.sha256(data).hexdigest()
        cache[inp["id"]] = outreachtext.visible_text(data.decode("utf-8", errors="replace")) if ok else None
    return cache[inp["id"]]


def _url_problem(url):
    if "?" in url or "#" in url:
        return "the source URL has a query string or a fragment"
    try:
        sp = urllib.parse.urlsplit(url)
    except ValueError:
        return "the source URL is malformed"
    if sp.scheme != "https" or not sp.netloc or any(c in sp.netloc for c in "@:%") or len(url) > 300:
        return "the source URL must be a plain https address (no user name, port or escape)"
    return None


def verify_claim(root, claim, intake, iso, cache):
    """[reason] a claim record fails its checks (fixed messages), [] if it passes. The quote must be in the VISIBLE text of the
    filed page it cites: hidden text, a changed page or a missing page cannot back a claim."""
    bad = []
    words = len(claim["quote"].split())
    if words < MIN_QUOTE_WORDS:
        bad.append("the quote is shorter than %d words (too short to show anything)" % MIN_QUOTE_WORDS)
    elif words > records.QUOTE_WORD_CAP:
        bad.append("the quote is over the %d-word cap" % records.QUOTE_WORD_CAP)
    why = _url_problem(claim["source_url"])
    if why:
        bad.append(why)
    if claim["retrieved"] > iso:
        bad.append("the retrieval date is in the future")
    src = claim.get("source_input")
    inp = intake.get(src) if src else None
    if inp is None or inp.get("kind") in NO_FILE or "stored_as" not in inp:
        bad.append("the claim cites no filed source page (file the page with eng intake, then cite its id)")
    else:
        text = page_text(root, inp, cache)
        if text is None:
            bad.append("the filed page cannot be read or no longer matches its provenance record")
        elif not bad and fold(claim["quote"]) not in fold(text):
            bad.append("the quote is not in the visible text of the filed page")
    return bad


# ------------------------------------------------------------------------------------------------------ the assessment

def _owner_label(owner, people):
    if owner is None:
        return OWNER_NONE
    if people is not None and owner not in people:
        return OWNER_UNREGISTERED
    return owner


def sends_by(recs, person, date):
    """How many send records `person` made on `date` (the verb stamps the person; the date is the one they gave)."""
    return sum(1 for s in recs["send-log"].values() if s["provenance"].get("person") == person and s["date"] == date)


def _volume_blocked(drafts, people, rules, iso):
    """(blocked ids, {owner label: count}) for the drafts created on `iso`: at most `volume_per_day` per owner, and a cap over
    all owners (a made-up owner name cannot escape: unregistered names share one bucket)."""
    day = sorted((d for d in drafts.values() if d["created"] == iso), key=lambda d: d["id"])
    buckets, blocked = {}, set()
    for d in day:
        buckets.setdefault(_owner_label(d.get("owner"), people), []).append(d["id"])
    for ids in buckets.values():
        blocked.update(ids[rules.volume_per_day:])
    cap = rules.volume_per_day * (max(1, len(people)) if people else 2)
    blocked.update(d["id"] for d in day[cap:])
    return blocked, {k: len(v) for k, v in sorted(buckets.items())}


def assess(root, recs, *, people=None, today=None, crm_root=None, rules=None):
    """Judge every draft and claim of the outreach folder at `root` (`recs` as `records.load_all` returns them). `crm_root`:
    None finds the CRM beside the outreach folder, False says there is none. Reads files; writes nothing."""
    P = records.Problem
    today = today or clock.today()
    iso = today.isoformat()
    out = Assessment()
    where = lambda typ, rid: "%s/%s.json" % (records.TYPES[typ]["dir"], rid)   # noqa: E731
    rules_error = None
    if rules is None:
        try:
            rules = outreachrules.load()
        except outreachrules.RulesError as e:
            rules_error = str(e)
            out.problems.append(P("error", "machinery/outreach/rules.json", str(e), blocks=False))
    view = load_crm(crm_root, root, people)
    out.crm_error = view.error
    out.names = {cid: c["name"] for cid, c in view.contacts.items()}
    out.limit = rules.volume_per_day if rules else 0
    drafts, claims, intake, sendlogs = recs["draft"], recs["claim"], recs["intake"], recs["send-log"]
    cache = {}
    quotes = {cid: c["quote"] for cid, c in claims.items()}
    for cid, c in sorted(claims.items()):
        bad = verify_claim(root, c, intake, iso, cache)
        if bad:
            out.claims[cid] = bad
            out.problems.append(P("warn", where("claim", cid), "claim not verified: %s" % "; ".join(bad), blocks=False))

    sent_by_draft = {}
    for sid, s in sorted(sendlogs.items()):
        sent_by_draft.setdefault(s["draft"], []).append(sid)
    for did, sids in sorted(sent_by_draft.items()):
        if did not in drafts:
            for sid in sids:
                out.problems.append(P("error", where("send-log", sid), "a send record names a draft that does not exist", blocks=False))
        elif len(sids) > 1:
            for sid in sids[1:]:
                out.problems.append(P("error", where("send-log", sid), "a second send record for one draft (one send is recorded once)",
                                      blocks=False))
    vol_blocked, out.volume = (_volume_blocked(drafts, people, rules, iso) if rules else (set(), {}))

    for did, d in sorted(drafts.items()):
        dv = DraftView(did, "ready", owner=d.get("owner", ""), contact=d["contact"])
        out.drafts[did] = dv
        sent = did in sent_by_draft
        if sent:
            dv.status = "sent"
        raw = text = dv_err = None
        missing_ok = False
        try:
            raw = body_bytes(root, d)
        except BodyError as e:
            dv_err, missing_ok = str(e), isinstance(e, BodyMissing)
        if raw is not None:
            dv.digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        if raw is not None and not sent:
            if len(raw) > (rules.max_body_bytes if rules else MAX_BODY_READ):
                dv.blockers.append(("body-too-large", "the body file is over the size limit"))
            else:
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    dv_err = "the body file is not UTF-8 text"
                if text is not None and "\x00" in text:
                    text, dv_err = None, "the body file is not plain text"
        if sent:
            if raw is None:
                out.problems.append(P("stale", where("draft", did), "the body file of a sent draft cannot be read, so its send "
                                                                       "record cannot be checked", blocks=False))
            else:
                digest = "sha256:" + hashlib.sha256(raw).hexdigest()
                for sid in sent_by_draft[did]:
                    rec = sendlogs[sid].get("inputs_digest")
                    if rec and rec != digest:
                        out.problems.append(P("stale", where("send-log", sid), "the draft body changed after it was recorded as sent "
                                                                              "(the record no longer shows what was sent)", blocks=False))
            continue
        if dv_err:
            dv.blockers.append(("body-missing", dv_err))
            if not missing_ok:
                out.problems.append(P("error", where("draft", did), "%s (body_file must be drafts/<id>.md, a plain single-link "
                                                                    "text file)" % dv_err))
        if rules_error:
            dv.blockers.append(("rules-unreadable", rules_error))
        if view.error:
            dv.blockers.append(("contact-unresolved", view.error))
        elif view.unreadable:
            dv.blockers.append(("consent-unreadable", "a file in the CRM's consent folder cannot be read, so no contact can be cleared "
                                                      "(a suppression must fail safe). Next: engctl validate in the CRM folder"))
        else:
            contact = view.contacts.get(d["contact"])
            if contact is None:
                dv.blockers.append(("contact-unresolved", "the contact is not a valid record of the CRM"))
            elif d["contact"] in view.invalid_suppressed:
                dv.blockers.append(("do-not-contact", "the CRM holds an unsubscribe or do-not-contact entry for this contact that fails "
                                                      "validation; it still suppresses. Next: engctl validate in the CRM folder"))
            else:
                state = view.states.get(d["contact"], {}).get("state", "none")
                if state in crm.SUPPRESSED_STATES:
                    dv.blockers.append(("do-not-contact", "the CRM records this contact as unsubscribed or do-not-contact (never contact)"))
                elif state == "none":
                    dv.blockers.append(("consent-none", "the CRM holds no consent basis for this contact. Next: eng approve --to <the CRM "
                                                         "folder> --consent %s basis --basis <consent|legitimate-interest|existing-relationship>"
                                        % d["contact"]))
        if text is not None and rules is not None:
            contact = view.contacts.get(d["contact"]) or {}
            org = view.orgs.get(contact.get("org")) or {}
            hosts = set(rules.own_domains)
            if org.get("domain"):
                hosts.add(org["domain"].lower())
            dv.blockers += outreachtext.outbound_problems(text, hosts, rules.max_path_chars)
            if not outreachtext.has_unsubscribe(text, rules.unsubscribe_lines):
                dv.blockers.append(("unsubscribe-line", ("the record says unsubscribe_line is true but the text has no accepted "
                                                         "unsubscribe line (the flag is not trusted)") if d["unsubscribe_line"]
                                    else "the text has no accepted unsubscribe line"))
            listed = set(d["claims"])
            res = outreachtext.analyse_claims(text, {c: q for c, q in quotes.items() if c in listed or c in outreachtext.MARKER.findall(text)},
                                              contact_name=contact.get("name", ""), org_name=org.get("name", ""),
                                              org_domain=org.get("domain", ""), own_terms=rules.own_terms,
                                              unsub_lines=rules.unsubscribe_lines)
            dv.blockers += res.problems
            if res.markers - listed:
                dv.blockers.append(("claim-not-listed", "the text cites claim id(s) the draft record does not list: %s"
                                    % " ".join(sorted(res.markers - listed))))
            if listed - res.markers:
                dv.blockers.append(("claim-unused", "the draft lists claim id(s) the text never cites: %s"
                                    % " ".join(sorted(listed - res.markers))))
            missing = sorted(c for c in listed if c not in claims)
            if missing:
                dv.blockers.append(("unsourced-claim", "the draft lists claim id(s) with no valid claim record: %s" % " ".join(missing)))
            for cid in sorted(c for c in listed if c in out.claims):
                dv.blockers.append(("claim-unverified", "claim %s is not verified: %s" % (cid, out.claims[cid][0])))
            for cid in sorted(c for c in listed if c in claims and c not in out.claims):
                c = claims[cid]
                host = (urllib.parse.urlsplit(c["source_url"]).hostname or "").lower()
                dom = (org.get("domain") or "").lower()
                if c["source_type"] == "company-site" and dom and not (host == dom or host.endswith("." + dom)):
                    dv.blockers.append(("claim-unverified", "claim %s is a company-site claim from a host that is not the contact's "
                                                            "organisation domain (a page about someone else?)" % cid))
        if did in vol_blocked:
            dv.blockers.append(("volume-guard", "more drafts than the rules allow were created for this owner on one day (limit %d)"
                                % rules.volume_per_day))
        if dv.blockers:
            dv.status = "blocked"
            seen = set()
            for rule, msg in dv.blockers:
                if (rule, msg) not in seen:
                    seen.add((rule, msg))
                    out.problems.append(P("warn", where("draft", did), "send blocked (%s): %s" % (rule, msg), blocks=False))
    return out


def blockers_for(root, draft_id, recs, **kw):
    """[(rule, message)] that stop `draft_id` being recorded as sent, from a fresh assessment. A draft that is already sent is
    reported as such by the caller."""
    return assess(root, recs, **kw).drafts[draft_id].blockers
