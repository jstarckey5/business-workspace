"""`eng approve` and `eng admin`: the verbs that create human-act records (spec 04b; DESIGN 2.6; ADR 0005).

TERMINAL-ONLY by ACCIDENT PROTECTION PLUS TWO-DEVELOPER REVIEW, not an unforgeable seal (owner decision CR-20, 2026-11-17).
In order of strength (DESIGN 2.6): (1) deny rules (`Edit` and `Bash`) on the record paths for every model profile
(`policy.human_act_dirs`); under the opt-in `enforce: os` the same paths are also sandbox write-denies and then the OS is the
control that stops a sandboxed descendant (W16, opt-in); (2) every verb here first runs the sandbox sentinel (`sentinel.py`),
which is meaningful only under `enforce: os`; (3) it refuses when an ancestor process is named like an agent (`procs.py`, an
injected table in tests) and asks a typed challenge on /dev/tty (`terminal.py`, two handles); (4) the record schema, the
provenance stamp and the author-identity check, and the second developer's review. A session that builds its own pty defeats
2 and 3 (ADR 0005), and under `rules` it can also write the record directly: a forged record is something the other developer
is expected to see in `eng status` and in the shared history.

Order, always: sentinel, ancestry, parse and validate, show what will be recorded with its digest, the typed
challenge (the first 8 hex characters of the digest shown), then the record through `records.create_human_act`
(which stamps the provenance). Every refusal happens before the record and leaves nothing behind. Messages name the
rule and end with `Next:`, never a value from a record.

All the outside world arrives through `Deps` (sentinel, process table, terminal, fetch, streams): tests pass fakes;
there is no environment flag and no option that skips a check.
"""
import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, TextIO

from . import approvals, clock, container, gates, paths, people, pieces, pin, procs, records, roomkit, rooms, sentinel, signoff, status, terminal
from . import outreach, outreachsend, snapurl, tools

EXIT_OK, EXIT_FAIL, EXIT_USAGE, EXIT_AGENT, EXIT_NO_TTY, EXIT_NOT_CONFIRMED = 0, 1, 2, 3, 4, 5
GIT_FALLBACK = "/usr/bin/git"
CONTACT = re.compile(r"ct_[0-9a-f]{8}")
DRAFT = re.compile(r"dr_[0-9a-f]{8}")
MESSAGE = re.compile(r"ms_[0-9a-f]{8}")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
THREAD_POINTER = re.compile(r"[A-Za-z0-9<>@._+=$%~-]{1,120}")
CONSENT_KINDS = ("basis", "unsubscribe", "do-not-contact")
BASES = ("consent", "legitimate-interest", "existing-relationship")
MAX_TEXT, MAX_REASON = 1000, 500
CODE_LEN = 8
MAX_CONTROL_LISTED = approvals.MAX_CONTROL_LISTED

USAGE = """usage: eng approve [--to <folder>] [<review/person/id>]
       eng approve [--to <room>] --attest <gate> "<statement>"
       eng approve [--to <room>] --pack <slug>
       eng approve [--to <room>] --exception "<reason>" --for <absent person>
       eng approve [--to <room>] --domains "<domain,domain>"
       eng approve [--to <crm>] --consent <contact id> <basis|unsubscribe|do-not-contact> [--basis <b>] [--date YYYY-MM-DD]
       eng approve [--to <outreach>] --sent <draft id> [--date YYYY-MM-DD] [--thread <message id>] [--crm <bw-business folder>]
       eng approve [--to <room>] --sent <message id> [--date YYYY-MM-DD]        (a client message you sent yourself)
       eng admin repin"""

UNBUILT_ADMIN = {"convert-prospect": "08b", "new-piece": "06", "split-piece": "06", "retire-piece": "06",
                 "archive": "11", "migrate": "11", "adopt": "11", "promote": "10",
                 "relay-note": "08b", "relay-story": "09b", "relay-pricing": "09b (deferred: the pricing history is filled by hand)",
                 "eval": "10", "update": "10", "check": "10"}


# verbs taken out on purpose (owner decision D1, WP5; spec 07d for rooms): erasure and room deletion are manual runbooks until
# a real failure cites a script. {task: (what to say, the runbook)}
REMOVED_ADMIN = {"erase-contact": ("Contact erasure is a manual runbook now: a script cannot purge history or sweep other "
                                   "pieces, and removing files is not erasure.", "docs/runbooks/contact-erasure.md"),
                 "delete-room": ("Room deletion is a manual runbook (spec 07d): a script cannot purge history, reach the other "
                                 "operator's clone or the agent histories, and removing files is not deletion.",
                                 "docs/runbooks/delete-room.md")}


class UsageError(Exception):
    pass


class Refusal(Exception):
    def __init__(self, msg, code=EXIT_FAIL):
        super().__init__(msg)
        self.code = code


def _default_sentinel():
    return sentinel.check()


@dataclass
class Deps:
    root: Path
    sentinel: Callable = _default_sentinel
    table: Callable = procs.table
    idents: Callable = procs.identities    # (pids) -> {pid: [names]}: executable path, argv[0], resolved path, script
    pid: int = field(default_factory=os.getpid)
    open_tty: Callable = terminal.open_tty
    fetch: Optional[Callable] = status.bounded_fetch
    out: TextIO = field(default_factory=lambda: sys.stdout)
    err: TextIO = field(default_factory=lambda: sys.stderr)
    config_dir: Optional[Path] = None
    git: Optional[str] = None    # None: the git recorded in the per-machine tools file, read AFTER the guard has passed
    env: Optional[dict] = None   # environment for git children (None: the process's own, minus GIT_DIR and friends)
    verify_invoke: Optional[Callable] = None   # `eng admin verify-claims`: (text, schema) -> structured output; None: the real claude call
    attack_invoke: Optional[Callable] = None   # `eng admin attack`: (text, schema) -> (structured output, token counts); None: the real call

    def cfg_dir(self):
        return Path(self.config_dir) if self.config_dir else paths.config_dir()

    def git_path(self):
        if self.git is None:
            try:
                cfg = tools.read_config(self.cfg_dir() / "tools.json")
                self.git = (cfg.get("git") or {}).get("path") or GIT_FALLBACK
            except (ValueError, OSError):
                self.git = GIT_FALLBACK
        return self.git


def default_deps():
    return Deps(root=paths.tool_root())


# ---------------------------------------------------------------------------------------------------------- guard

def _guard(deps):
    """Sentinel, then ancestry. Returns None to go on, or the exit code (after printing the refusal)."""
    ok, code, msg = deps.sentinel()
    if not ok:
        print(msg, file=deps.err)
        return code
    try:
        tbl = deps.table()
    except OSError:
        print("note: the process table could not be read, so the agent-ancestry check was skipped (accident "
              "protection only; the other developer's review of the record is what stands behind it).", file=deps.err)
        return None
    name = procs.agent_ancestor(tbl, deps.pid)
    if name is None:
        # p_comm is the RESOLVED file's name (a symlink `claude -> x` reads as `x`), so when no name matched the ancestors'
        # executable identities are read too (cold review, minor 12)
        # (a verb with its own Deps and no `idents` field reads them only with the REAL table: an injected table's pids
        # may be real pids on this machine)
        idents_fn = getattr(deps, "idents", None)
        if idents_fn is None:
            idents_fn = procs.identities if getattr(deps, "table", None) is procs.table else (lambda pids: {})
        try:
            idents = idents_fn([p for p, _n in procs.ancestors(tbl, deps.pid)])
        except OSError:
            print("note: the executable names of the ancestor processes could not be read, so the agent-ancestry check "
                  "used process names only (accident protection only; the sandbox sentinel and the OS write-deny are the "
                  "controls).", file=deps.err)
            idents = None
        name = procs.agent_ancestor(tbl, deps.pid, idents)
    if name is not None:
        print("REFUSED: this verb was started under an agent session, and only a person at a terminal creates "
              "these records. Next: open your own terminal window and run it there.", file=deps.err)
        return EXIT_AGENT
    return None


# --------------------------------------------------------------------------------------------------------- parsing

@dataclass
class Form:
    name: str
    args: list = field(default_factory=list)
    to: Optional[str] = None
    opts: dict = field(default_factory=dict)


FORM_ARITY = {"--attest": 2, "--pack": 1, "--exception": 1, "--consent": 2, "--sent": 1, "--domains": 1}
FORM_OPTS = {"--exception": ("--for",), "--consent": ("--basis", "--date"),
             "--sent": ("--date", "--thread", "--crm")}


def parse(argv):
    form, pos, opts, to, i = None, [], {}, None, 0
    argv = list(argv)
    while i < len(argv):
        a = argv[i]
        if a in FORM_ARITY:
            if form is not None:
                raise UsageError("give one form at a time")
            n = FORM_ARITY[a]
            if len(argv) - i - 1 < n:
                raise UsageError("%s needs %d argument(s)" % (a, n))
            form = Form(a[2:], argv[i + 1:i + 1 + n])
            i += 1 + n
        elif a == "--to":
            if to is not None or i + 1 >= len(argv):
                raise UsageError("--to needs one folder")
            to = argv[i + 1]
            i += 2
        elif a in ("--for", "--basis", "--date", "--thread", "--crm"):
            if a in opts or i + 1 >= len(argv):
                raise UsageError("%s needs one value" % a)
            opts[a] = argv[i + 1]
            i += 2
        elif a.startswith("-") and a != "-":
            raise UsageError("unknown option")
        else:
            pos.append(a)
            i += 1
    if form is None:
        if len(pos) > 1:
            raise UsageError("one review branch at a time")
        form = Form("review" if pos else "list", pos)
        pos = []
    if pos:
        raise UsageError("too many arguments")
    allowed = FORM_OPTS.get("--" + form.name, ())
    if any(k not in allowed for k in opts):
        raise UsageError("that option does not belong to this form")
    form.to, form.opts = to, opts
    return form


# ------------------------------------------------------------------------------------------------------- helpers

def _clean_text(text, limit, what):
    t = text.strip() if isinstance(text, str) else ""
    if not t:
        raise UsageError("the %s is empty" % what)
    if len(t) > limit:
        raise UsageError("the %s is longer than %d characters" % (what, limit))
    if any(ord(c) < 32 or ord(c) == 127 for c in t):
        raise UsageError("the %s must be one line of plain text" % what)
    return t


def _target(form):
    return Path(form.to) if form.to else Path(os.getcwd())


def _container(target, want):
    try:
        info = container.read(target)
    except container.ContainerError as e:
        raise UsageError("%s. Next: run it with --to <the %s folder>" % (e, want)) from None
    if info.kind != want:
        raise UsageError("this form records into a %s container, and %s is a %s. Next: use --to <a %s folder>"
                         % (want, target.name, info.kind, want))
    return info


def _person(deps, target):
    try:
        return people.identify(deps.root, target, git=deps.git_path())
    except people.PeopleError as e:
        raise Refusal(str(e)) from None


def _confirm(deps, lines, digest, what):
    """The typed challenge. Returns when confirmed; raises Refusal(code) otherwise."""
    code = digest.split(":", 1)[1][:CODE_LEN]
    try:
        tty = deps.open_tty()
    except terminal.TerminalError as e:
        raise Refusal("REFUSED: %s" % e, EXIT_NO_TTY) from None
    try:
        ok = terminal.challenge(tty, list(lines) + ["Digest: %s" % digest], code,
                                "Type the first %d characters of the digest to %s (anything else cancels): " % (CODE_LEN, what))
    except terminal.TerminalError as e:
        raise Refusal("REFUSED: %s" % e, EXIT_NO_TTY) from None
    finally:
        try:
            tty.close()
        except Exception:
            pass
    if not ok:
        raise Refusal("not confirmed; nothing was recorded.", EXIT_NOT_CONFIRMED)


def _write(deps, target, typ, fields, verb, person):
    try:
        path = records.create_human_act(target, typ, fields, verb=verb, person=person)
    except records.RecordError as e:
        raise Refusal("the record was not written: %s" % e) from None
    except OSError as e:
        raise Refusal("the record could not be written (%s). If this is a sandboxed session it is meant to fail; "
                      "otherwise Next: check the folder's permissions" % (e.strerror or "error")) from None
    return path


def _today():
    return clock.today_iso()


def _date_opt(form):
    d = form.opts.get("--date", _today())
    if not ISO_DATE.fullmatch(d):
        raise UsageError("--date must look like 2026-12-31")
    try:
        dt.date.fromisoformat(d)
    except ValueError:
        raise UsageError("--date is not a real calendar date") from None
    return d


# --------------------------------------------------------------------------------------------------------- forms

def do_attest(form, deps):
    gate, text = form.args
    if not gates.GATE_ID.fullmatch(gate):
        raise UsageError("the gate id looks like G3 (a capital letter first, then letters, digits or hyphens)")
    text = _clean_text(text, MAX_TEXT, "statement")
    target = _target(form)
    info = _container(target, "room")
    person = _person(deps, target)
    try:
        digest = approvals.gate_inputs_digest(target, gate)
    except (records.RecordError, OSError, ValueError):
        raise Refusal("the gate's inputs could not be read. Next: run engctl validate in the room") from None
    _confirm(deps, ["Attest gate %s in room %s" % (gate, info.scope), "Statement: %s" % text,
                    "Attested by: %s" % person], digest, "record this attestation")
    p = _write(deps, target, "approval", {"kind": "attest", "subject": gate, "text": text, "inputs_digest": digest},
               "eng approve --attest", person)
    print("recorded %s (attest %s, bound to %s)" % (p.stem, gate, digest), file=deps.out)


def _signature_lines(deps, target, slug, person):
    """What a signer reads about the two-signature rule (CR-12): who must sign the package, who already has, and that this adds one
    signature of their own. Raises Refusal when the package's signers cannot be told or the signer is not one of them."""
    try:
        entry = rooms.entry_for_room(target)
    except rooms.RoomError:
        entry = None
    try:
        known = people.ids(deps.root)
    except people.PeopleError as e:
        raise Refusal(str(e)) from None
    required, why = signoff.required_signers(entry, known)
    if required is None:
        raise Refusal("%s. Next: fix the room's registry entry in the sealed repo (an admin session edits it), then run it again" % why)
    if person not in required:
        raise Refusal("only the room's owner and partner (%s) sign the package, and you are neither. Next: ask them to run "
                      "eng approve --pack %s" % (" and ".join(required), slug))
    have = signoff.package_signers(target, approvals.evaluate(target), slug)["current"]
    others = [p for p in required if p != person]
    return ["The package needs BOTH developers (%s) to sign the same files; one signature never passes." % " and ".join(required),
            "Already signed (current): %s" % (", ".join(sorted(have)) or "nobody"),
            "Still to sign after you: %s" % (", ".join(p for p in others if p not in have) or "nobody")]


def do_pack(form, deps):
    """A PERSON signs a pack (spec 07c; CR-12): one `sign` approval each, bound to the digest of the sent files and, for the package,
    to the requirements, options, cost lines and client inputs it stands on, so a late input makes it STALE. An author may sign;
    for the package BOTH the owner and the partner must (`signoff`, gate G8)."""
    (slug,) = form.args
    target = _target(form)
    info = _container(target, "room")
    try:
        digest = signoff.bind_digest(target, slug)
        sent = approvals.pack_digest(target, slug)
    except approvals.ApprovalError as e:
        raise UsageError("%s. Next: eng approve --pack <a folder name under deliverables/>" % e) from None
    except (OSError, records.RecordError):
        raise Refusal("the pack could not be read. Next: check deliverables/%s" % slug) from None
    # every send-time pack check by pack kind (`packchecks`, built on demand, never an import side effect): the options pack and, for the
    # package, the gate G7 (the rendered bytes against the records), the panel (G6) and the price age
    problems = [p for chk in approvals.pack_checks() for p in chk(target, slug)]
    if problems:
        raise Refusal("send-time check failed: %s. Next: fix it and run the approval again" % "; ".join(problems))
    person = _person(deps, target)
    extra = _signature_lines(deps, target, slug, person) if slug == signoff.PACKAGE_SLUG else []
    _confirm(deps, ["Sign pack %s in room %s as %s" % (slug, info.scope, person), "Sent-file digest: %s" % sent] + extra
             + ["Signed by: %s" % person], digest, "sign this pack")
    p = _write(deps, target, "approval", {"kind": "sign", "subject": slug, "text": "signed the pack for sending",
                                           "inputs_digest": digest}, "eng approve --pack", person)
    print("recorded %s (signature on pack %s). Sent-file digest: %s. Bound to: %s" % (p.stem, slug, sent, digest), file=deps.out)
    if slug == signoff.PACKAGE_SLUG:
        print("Next: the other developer runs eng approve --pack package until both have signed (eng status shows G8)", file=deps.out)


def do_exception(form, deps):
    (reason,) = form.args
    reason = _clean_text(reason, MAX_REASON, "reason")
    absent = form.opts.get("--for")
    if not absent:
        raise UsageError("--for <the absent person> is required")
    target = _target(form)
    info = _container(target, "room")
    person = _person(deps, target)
    try:
        registered = people.ids(deps.root)
    except people.PeopleError as e:
        raise Refusal(str(e)) from None
    if absent not in registered or absent == person:
        raise UsageError("--for must name a registered person other than you")
    digest = approvals.text_digest("exception", absent, reason, _today())
    _confirm(deps, ["Record an absence exception in room %s for %s (expires in %d days)" % (info.scope, absent,
                                                                                         approvals.EXCEPTION_DAYS),
                    "Reason: %s" % reason, "Acted by: %s" % person], digest, "record this exception")
    p = _write(deps, target, "approval", {"kind": "exception", "subject": absent, "text": reason,
                                           "inputs_digest": digest}, "eng approve --exception", person)
    print("recorded %s (exception for %s, expires in %d days; %s must acknowledge it)"
          % (p.stem, absent, approvals.EXCEPTION_DAYS, absent), file=deps.out)


def do_domains(form, deps):
    """A PERSON confirms the domains a research fetch in this room may reach (spec 07b, blueprint 6): the operator-confirmed
    allowlist. A human-act record; the newest one is the list in force. Each domain covers its subdomains."""
    (text,) = form.args
    try:
        domains = snapurl.parse_domains(text)
    except snapurl.UrlRefused as e:
        raise UsageError("%s. Next: eng approve --domains \"vendor.example,docs.example\"" % e) from None
    target = _target(form)
    info = _container(target, "room")
    person = _person(deps, target)
    digest = approvals.text_digest("domains", _today(), *domains)
    _confirm(deps, ["Allow research fetches in room %s from these domains and their subdomains:" % info.scope]
             + ["  " + d for d in domains] + ["Confirmed by: %s" % person], digest, "confirm this domain list")
    p = _write(deps, target, "fetch-allowlist", {"domains": domains}, "eng approve --domains", person)
    print("recorded %s (%d domain(s); this list replaces any earlier one)" % (p.stem, len(domains)), file=deps.out)


def do_consent(form, deps):
    contact, kind = form.args
    if not CONTACT.fullmatch(contact):
        raise UsageError("the contact id looks like ct_0123abcd")
    if kind not in CONSENT_KINDS:
        raise UsageError("the kind is one of %s" % ", ".join(CONSENT_KINDS))
    basis = form.opts.get("--basis")
    if kind == "basis" and basis not in BASES:
        raise UsageError("a basis record needs --basis <%s>" % "|".join(BASES))
    if kind != "basis" and basis is not None:
        raise UsageError("only a basis record takes --basis")
    date = _date_opt(form)
    target = _target(form)
    info = _container(target, "crm")
    person = _person(deps, target)
    try:
        known = records.load_all(target, "crm")[0]["contact"]
    except (OSError, ValueError):
        raise Refusal("the contacts could not be read. Next: run engctl validate in the CRM folder") from None
    if contact not in known:
        raise UsageError("no such contact in this CRM. Next: check the contact id")
    fields = {"contact": contact, "kind": kind, "date": date}
    if basis:
        fields["basis"] = basis
    digest = approvals.text_digest("consent", contact, kind, basis or "", date)
    _confirm(deps, ["Record a consent entry for %s: %s%s, dated %s" % (contact, kind, " (%s)" % basis if basis else "", date),
                    "Recorded by: %s" % person], digest,
             "record this consent entry")
    p = _write(deps, target, "consent", fields, "eng approve --consent", person)
    print("recorded %s (%s for %s)" % (p.stem, kind, contact), file=deps.out)


def do_sent(form, deps):
    """A PERSON records that they sent a draft from their own mailbox. Nothing is sent from here (DESIGN 8.3). Before it asks
    anything it runs the draft gate again (`outreachsend.gate`); then, bound to the body's digest, it writes the outgoing
    interaction into the CRM working tree and the send record (taken back if the second write fails)."""
    (draft_id,) = form.args
    if MESSAGE.fullmatch(draft_id):
        return do_sent_message(form, deps)
    if not DRAFT.fullmatch(draft_id):
        raise UsageError("the draft id looks like dr_0123abcd (a draft email) or ms_0123abcd (a client message)")
    date = _date_opt(form)
    thread = form.opts.get("--thread")
    if thread is not None:
        thread = _clean_text(thread, 200, "thread pointer")
        if not THREAD_POINTER.fullmatch(thread):
            raise UsageError("the thread pointer is the mail provider's message id: letters, digits and . _ - + = @ < > $ % ~ only, "
                             "no spaces (it is stored in a record a session reads)")
    target = _target(form)
    _container(target, "outreach")
    person = _person(deps, target)
    try:
        crm_root = outreachsend.crm_folder(form.opts.get("--crm"), target, deps.root)
    except outreachsend.SendError as e:
        raise UsageError(str(e)) from None
    try:
        recs = records.load_all(target, "outreach")[0]
        registered = set(people.ids(deps.root))
    except (OSError, ValueError):
        raise Refusal("the drafts could not be read. Next: run engctl validate in the outreach folder") from None
    if draft_id not in recs["draft"]:
        raise UsageError("no such draft in this outreach folder. Next: check the draft id")
    if any(s["draft"] == draft_id for s in recs["send-log"].values()):
        raise Refusal("a send record for this draft already exists, so this looks like a mistake. Next: write a new "
                      "draft for another message")
    blockers, digest = outreachsend.gate(target, draft_id, recs, people=registered, person=person, date=date, crm_root=crm_root)
    if blockers or not digest:
        raise Refusal(outreachsend.refusal(blockers or [("body-missing", "the body file could not be read")]))
    draft = recs["draft"][draft_id]
    _confirm(deps, ["Record that %s sent draft %s to %s on %s" % (person, draft_id, draft["contact"], date),
                    "Checks passed: every claim sourced, unsubscribe line present, links allowed, consent basis, no suppression.",
                    "This also adds an outgoing email interaction for that contact to the CRM working tree.",
                    "(this only records it: nothing is sent from here)"], digest, "record this send")
    ix, recorded = None, False
    try:
        if outreach.body_digest(target, draft) != digest:
            raise Refusal("the draft body changed while you were confirming, so nothing was recorded. Next: read it again, "
                          "then run eng approve --sent again")
        ix = outreachsend.interaction(crm_root, draft, person, date, thread)
        p = _write(deps, target, "send-log", {"draft": draft_id, "date": date, "inputs_digest": digest},
                   "eng approve --sent", person)
        recorded = True
    except outreach.BodyError:
        raise Refusal("the draft body could not be read again, so nothing was recorded. Next: check drafts/") from None
    except (records.RecordError, OSError) as e:
        if ix is None:
            raise Refusal("the CRM interaction could not be written (%s), so nothing was recorded. Next: check the CRM folder"
                          % (e.strerror if isinstance(e, OSError) and e.strerror else "see engctl validate in the CRM folder")) from None
        raise
    finally:
        if ix is not None and not recorded:     # all or nothing, whatever stopped it (an interrupt included)
            try:
                os.unlink(ix)
            except OSError:
                pass
    print("recorded %s (draft %s sent on %s); interaction %s added to the CRM working tree. Nothing was sent from here. "
          "Next: eng close in the CRM folder and in this folder to commit both" % (p.stem, draft_id, date, ix.stem), file=deps.out)


def do_sent_message(form, deps):
    """A PERSON records that they sent a CLIENT MESSAGE from their own mailbox (spec 07c; CR-17, IV-A6). Nothing is sent from here and no
    second person approves it. The draft is checked first (`messages.check`: plain body, no internal id, every figure from a current
    cost line, not recorded before); then, bound to the digest of the body, the `sent` record is written."""
    from . import messages      # imported here: it reads the options gates, which `eng approve` must not load at start (07b review)
    (mid,) = form.args
    if "--crm" in form.opts or "--thread" in form.opts:
        raise UsageError("--crm and --thread belong to a draft email; a client message takes only --date")
    date = _date_opt(form)
    target = _target(form)
    info = _container(target, "room")
    person = _person(deps, target)
    try:
        loaded = records.load_all(target, "room")
        problems = records.validate(target, "room", loaded=loaded)
        bad = {p.path for p in problems if p.level == "error" and p.blocks}
        valid = {t: {i: r for i, r in recs.items() if os.path.join(records.TYPES[t]["dir"], i + ".json") not in bad}
                 for t, recs in loaded[0].items()}
        digest_rq = records.digest_requirements(loaded[0]["requirement"])
    except (OSError, ValueError):
        raise Refusal("the room's records could not be read. Next: run engctl validate in the room folder") from None
    if mid not in valid["message"]:
        raise UsageError("no such message in this room. Next: check the message id (a draft is written under messages/)")
    blockers, digest = messages.check(target, mid, valid, digest_rq)
    if blockers or not digest:
        raise Refusal("the message cannot be recorded as sent: %s. Next: fix the draft (messages/%s.md), then run eng approve --sent again"
                      % ("; ".join(blockers), mid))
    _confirm(deps, ["Record that %s sent client message %s on %s" % (person, mid, date),
                    "Checks passed: a plain text body, no internal id, every figure from a current cost line.",
                    "(this only records it: nothing is sent from here, and no second person approves a message)"],
             digest, "record this send")
    try:
        again = messages.body_digest(messages.read_body(target, valid["message"][mid]["body_file"]))
    except messages.MessageError:
        again = None
    if again != digest:
        raise Refusal("the draft changed while you were confirming, so nothing was recorded. Next: read it again, then run "
                      "eng approve --sent again")
    p = _write(deps, target, "sent", {"kind": "client-message", "message": mid, "date": date, "inputs_digest": digest},
               "eng approve --sent", person)
    print("recorded %s (client message %s sent on %s). Nothing was sent from here. Next: eng close commits it" % (p.stem, mid, date),
          file=deps.out)


# ------------------------------------------------------------------------------------------------ review branch

def _git(deps, repo, *args):
    env = status._git_env(deps.env)
    return subprocess.run([deps.git_path(), *args], cwd=str(repo), env=env, capture_output=True, text=True)


def _git_bytes(deps, repo, *args):
    """stdout bytes of a git command (NUL-separated output must not go through text decoding), or None on failure."""
    r = subprocess.run([deps.git_path(), *args], cwd=str(repo), env=status._git_env(deps.env), capture_output=True)
    return r.stdout if r.returncode == 0 else None


def _resolve_branch(deps, repo, branch):
    for ref in ("refs/heads/%s" % branch, "refs/remotes/origin/%s" % branch):
        r = _git(deps, repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
        sha = r.stdout.strip()
        if r.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha):
            return sha
    return None


def do_review(form, deps):
    (branch,) = form.args
    m = status.REVIEW_BRANCH.fullmatch(branch)
    if not m or any(part in (".", "..") for part in branch.split("/")) or branch.endswith(".lock"):
        raise UsageError("a review branch is named review/<person>/<id>")
    repo = _target(form)
    top = _git(deps, repo, "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        raise UsageError("that folder is not inside a git repository")
    repo = Path(top.stdout.strip())
    me = _person(deps, Path(form.to) if form.to else Path(os.getcwd()))
    if m.group(1) == me:
        raise Refusal("you are the author of this review branch (its name says so), and a different person must "
                      "approve it. Next: ask the other operator to run eng approve")
    if _git(deps, repo, "status", "--porcelain").stdout.strip():
        raise Refusal("the working tree has uncommitted changes. Next: commit or stash them first")
    cur = _git(deps, repo, "symbolic-ref", "--short", "-q", "HEAD").stdout.strip()
    if cur != "main":
        raise Refusal("you are on '%s'; approvals merge into main. Next: git checkout main" % cur)
    if deps.fetch is not None:
        try:
            deps.fetch(repo)
        except Exception:
            pass
    sha = _resolve_branch(deps, repo, branch)
    if sha is None:
        raise Refusal("no such review branch here. Next: git fetch origin, then try again")
    if _git(deps, repo, "merge-base", "--is-ancestor", sha, "HEAD").returncode == 0:
        raise Refusal("that branch is already merged into main")
    try:
        registry = people.load(deps.root)
    except people.PeopleError as e:
        raise Refusal(str(e)) from None
    emails = _git(deps, repo, "log", "--format=%ae", "HEAD..%s" % sha).stdout.split()
    if any(people.person_for_email(registry, e) == me for e in emails):
        raise Refusal("you authored commits on this branch, and a different person must approve it. Next: ask the "
                      "other operator to run eng approve")
    base = _git(deps, repo, "merge-base", "HEAD", sha).stdout.strip()
    digest = approvals.text_digest("review-branch", sha, base)
    diff = _git_bytes(deps, repo, "diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", "%s...%s" % ("HEAD", sha))
    if diff is None:
        raise Refusal("the changed paths of the branch could not be read. Next: eng doctor")
    try:
        listing = approvals.review_listing(diff)           # EVERY control-plane path; only the benign ones are capped
    except approvals.ApprovalError as e:
        raise Refusal("%s. Next: ask %s to split the branch (control-plane changes in their own review branches)"
                      % (e, m.group(1))) from None
    _confirm(deps, ["Approve and merge %s (commit %s) into main as %s" % (branch, sha[:12], me),
                    "%d commit(s)" % len(emails)] + listing, digest, "approve this merge")
    # the merge is of the commit that was shown, never of the branch name (it may have moved since)
    r = _git(deps, repo, "merge", "--no-ff", "--no-commit", sha)
    if r.returncode != 0:
        _git(deps, repo, "merge", "--abort")
        raise Refusal("the merge has conflicts, so nothing was merged. Next: ask %s to rebase the branch onto main, "
                      "then run eng approve again" % m.group(1))
    try:
        container.read(Path(form.to) if form.to else repo)
        is_container = True
    except container.ContainerError:
        is_container = False
    if is_container:
        cdir = Path(form.to) if form.to else repo
        if container.read(cdir).kind == "room":
            try:
                p = records.create_human_act(cdir, "approval", {"kind": "sign", "subject": branch,
                                                                  "text": "reviewed commit %s" % sha[:12],
                                                                  "inputs_digest": digest},
                                             verb="eng approve", person=me)
            except (records.RecordError, OSError) as e:
                _git(deps, repo, "merge", "--abort")
                raise Refusal("the approval record could not be written (%s); nothing was merged" % e) from None
            _git(deps, repo, "add", "--", str(p))
    c = _git(deps, repo, "commit", "-q", "-m", "Merge review branch %s\n\nApproved-by: %s\n" % (branch, me))
    if c.returncode != 0:
        _git(deps, repo, "merge", "--abort")
        raise Refusal("the merge commit was refused (a commit hook, usually). Next: read the message above, fix the "
                      "cause on the branch, and run eng approve again")
    print("merged %s (%s) into main. Approved-by: %s. Nothing was pushed. Next: push main when you are ready"
          % (branch, sha[:12], me), file=deps.out)


def do_list(form, deps):
    target = _target(form)
    me = _person(deps, target)
    lines = []
    top = _git(deps, target, "rev-parse", "--show-toplevel")
    if top.returncode == 0:
        theirs = [b for b in status.review_branches(Path(top.stdout.strip()), git=deps.git_path(), env=deps.env)
                  if status.REVIEW_BRANCH.fullmatch(b).group(1) != me]
        if theirs:
            lines.append("review branches waiting for you: " + " ".join(theirs[:20]))
    try:
        info = container.read(target)
    except container.ContainerError:
        info = None
    if info is not None and info.kind == "room":
        for e in approvals.evaluate(target):
            if e["state"] in ("STALE", "EXPIRED"):
                lines.append("%s %s %s %s" % (e["id"], e["kind"], e["subject"], e["state"]))
    print("Awaiting you (%s):" % me, file=deps.out)
    for line in lines or ["nothing"]:
        print("  " + line, file=deps.out)


HANDLERS = {"review": do_review, "attest": do_attest, "pack": do_pack, "exception": do_exception,
            "consent": do_consent, "sent": do_sent, "list": do_list, "domains": do_domains}


def _run(handler, deps):
    try:
        handler()
        return EXIT_OK
    except UsageError as e:
        print("eng approve: %s\n%s" % (e, USAGE) if "Next:" not in str(e) else "eng approve: %s" % e, file=deps.err)
        return EXIT_USAGE
    except Refusal as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else "eng approve: " + msg, file=deps.err)
        return e.code
    except (records.RecordError, container.ContainerError, approvals.ApprovalError) as e:
        print("eng approve: %s" % e, file=deps.err)
        return EXIT_FAIL
    except OSError as e:
        print("eng approve: %s. Next: run eng doctor" % (e.strerror or "an operating-system error"), file=deps.err)
        return EXIT_FAIL


def run(argv, deps):
    """`eng approve ...`. Returns the exit code."""
    code = _guard(deps)
    if code is not None:
        return code
    try:
        form = parse(argv)
    except UsageError as e:
        print("eng approve: %s\n%s" % (e, USAGE), file=deps.err)
        return EXIT_USAGE
    return _run(lambda: HANDLERS[form.name](form, deps), deps)


# ------------------------------------------------------------------------------------------------------ admin

def _repin(deps):
    cfg_dir = deps.cfg_dir()
    try:
        cfg = tools.read_config(cfg_dir / "tools.json")
        pcs = pieces.load(deps.root)
    except (ValueError, OSError) as e:
        raise Refusal("the pieces or the per-machine tools file cannot be read (%s). Next: ./setup.sh" % type(e).__name__)

    def confirm(digest_hex, summary):
        try:
            tty = deps.open_tty()
        except terminal.TerminalError as e:
            raise Refusal("REFUSED: %s" % e, EXIT_NO_TTY) from None
        try:
            return tty.say("Control-plane changes since the last pin:\n%s\n" % summary) or tty.ask(
                "Type the first %d characters of %s to approve: " % (pin.CONFIRM_LEN, digest_hex))
        except terminal.TerminalError as e:
            raise Refusal("REFUSED: %s" % e, EXIT_NO_TTY) from None
        finally:
            tty.close()
    try:
        ok = pin.repin(deps.root, pcs, cfg_dir, pin.interpreter_sha(cfg), confirm)
    except pin.PinError as e:
        raise Refusal("repin: %s" % e) from None
    if not ok:
        raise Refusal("not confirmed; nothing was changed.", EXIT_NOT_CONFIRMED)
    print("pinned.", file=deps.out)


def _install_wall(rest, deps):
    """`eng admin install-wall [--replace]` (= `eng doctor --install-wall`): the owner's project wall, after the real-data gate."""
    from . import wallinstall
    try:
        lines = wallinstall.install(rest, deps)
    except wallinstall.WallError as e:
        raise Refusal(str(e), e.code) from None
    for line in lines:
        print(line, file=deps.out)


def _room_baseline(rest, deps):
    """`eng admin room-baseline [--to <room folder>]`: make the room's `.claude/` equal the committed baseline (settings
    template plus the clients playbooks) and give it its own AGENTS.md and CLAUDE.md (the client rules, CR-25). The pre-launch
    check refuses any other content; this is the refresh (spec 07a)."""
    if rest not in ([], ) and not (len(rest) == 2 and rest[0] == "--to"):
        raise UsageError("usage: eng admin room-baseline [--to <room folder>]")
    folder = Path(rest[1]) if rest else Path(os.getcwd())
    try:
        info = container.read(folder)
    except container.ContainerError as e:
        raise UsageError("%s. Next: run it with --to <a room folder>" % e) from None
    if info.kind != "room":
        raise UsageError("this task refreshes a client room's baseline, and that folder is not a room. Next: use --to <a room folder>")
    try:
        roomkit.place_baseline(deps.root, folder)
        roomkit.place_instruction_files(deps.root, folder)
    except (roomkit.KitError, OSError) as e:
        raise Refusal("the baseline could not be placed (%s). Next: eng doctor" % (e if isinstance(e, roomkit.KitError)
                                                                                   else (e.strerror or "an error"))) from None
    print("baseline placed in %s. Next: eng close commits it" % info.scope, file=deps.out)


def confirm_snapshot(deps, url, src, room):
    """The typed challenge of `eng intake --snapshot` (cold review, minor 8): a page a PERSON saved is evidence for class A, so it is
    filed only after the person at /dev/tty has seen the address and the file's size and typed the first characters of the file's own
    digest. Returns `(None, digest)` to go on, or `(exit code, None)` after printing why not. The digest then binds the filing: the
    file is refused if it changed between the challenge and the filing."""
    import hashlib
    from . import intake
    try:
        data, name = intake._read_file(src, room, intake.DEFAULT_MAX_BYTES)
        info = container.read(room)
    except (intake.IntakeError, container.ContainerError, OSError, ValueError) as e:
        print("eng intake --snapshot: %s" % e, file=deps.err)
        return EXIT_FAIL, None
    digest = "sha256:" + hashlib.sha256(data).hexdigest()
    try:
        _confirm(deps, ["File a saved page as a research snapshot in room %s" % info.scope, "Page address: %s" % url,
                        "File: %d bytes (%d lines)" % (len(data), data.count(b"\n") + 1),
                        "It will count as a page a person captured; read it before you type the code."], digest,
                 "file this page")
    except Refusal as e:
        msg = str(e)
        print(msg if msg.startswith("REFUSED") else "eng intake --snapshot: " + msg, file=deps.err)
        return e.code, None
    return None, digest


def _verify_claims(rest, deps):
    """`eng admin verify-claims [--to <room folder>]` (spec 07b): the verifier. One toolless model call per source page whose
    stored verdict is missing or STALE, a script for the quote match, a `run` record per page. A person starts it: a headless call
    on a subscription plan is the owner's decision (O-3), so nothing else ever runs one."""
    from . import verifier
    if rest not in ([], ) and not (len(rest) == 2 and rest[0] == "--to"):
        raise UsageError("usage: eng admin verify-claims [--to <room folder>]")
    folder = Path(rest[1]) if rest else Path(os.getcwd())
    info = _container(folder, "room")
    person = _person(deps, folder)
    invoke = deps.verify_invoke
    if invoke is None:
        try:
            cfg = tools.read_config(deps.cfg_dir() / "tools.json")
            invoke = verifier.claude_invoke(cfg["claude"]["path"])
        except (ValueError, OSError, KeyError, TypeError):
            raise Refusal("the claude executable is not recorded in the per-machine tools file. Next: eng doctor") from None
    rows = verifier.run_pages(folder, person=person, invoke=invoke)
    for r in rows:
        print("page %s: %s (%d claim(s)%s)%s" % (r["snapshot"], r["state"], r["claims"], ", model called" if r["called"] else "",
                                                 " - %s" % r["why"] if r.get("why") else ""), file=deps.out)
    if not rows:
        print("no claim in room %s rests on a filed page, so there is nothing to verify" % info.scope, file=deps.out)
    if any(r["state"] == "blocked" for r in rows):
        raise Refusal("at least one page is blocked, so G3 still says its claims are not checked. Next: file the page again "
                      "(engctl snapshot), or run eng admin verify-claims again")


def _attack(rest, deps):
    """`eng admin attack [--to <room folder>] [--continue] [--bundle-only]` (spec 07c): the independent review of the package. A person
    starts it: a headless call on a subscription plan is the owner's decision (O-3), so nothing else ever runs one. It builds the bundle
    outside the repository, runs the agents that have no run on the current inputs (one toolless call each) and files their findings
    and one run record per agent. `--continue` runs only the missing agents; `--bundle-only` leaves the bundle for an interactive
    session in that folder (the weaker fallback) and `eng intake --review-findings` imports what the reviewer wrote."""
    from . import attack
    folder, cont, only, i = None, False, False, 0
    while i < len(rest):
        a = rest[i]
        if a == "--to" and i + 1 < len(rest) and folder is None:
            folder = rest[i + 1]
            i += 2
        elif a == "--continue" and not cont:
            cont = True
            i += 1
        elif a == "--bundle-only" and not only:
            only = True
            i += 1
        else:
            raise UsageError("usage: eng admin attack [--to <room folder>] [--continue] [--bundle-only]")
    if only and cont:
        raise UsageError("--bundle-only builds a bundle and runs nothing, so it takes no --continue")
    folder = Path(folder) if folder else Path(os.getcwd())
    info = _container(folder, "room")
    person = _person(deps, folder)
    if only:
        try:
            loaded = records.load_all(folder, "room")
            valid = loaded[0]
            if not valid["package"]:
                raise attack.AttackError("there is no package to attack yet (the package step comes first)")
            digest = attack.attack_digest(folder, valid)
            b = attack.build_bundle(folder, valid, digest)
        except (attack.AttackError, OSError, ValueError) as e:
            raise Refusal("%s. Next: eng open <alias> package" % e) from None
        print("bundle for room %s at %s (attack digest %s). Open an interactive Claude session IN THAT FOLDER, one reviewer at a time "
              "(a plain start there is outside the launch guarantees: it holds only the copies in the bundle). Each reviewer writes "
              "findings/<role>.json; Next: eng intake --review-findings <that file> --to <the room folder>" % (info.scope, b, digest),
              file=deps.out)
        return
    invoke = deps.attack_invoke
    if invoke is None:
        try:
            cfg = tools.read_config(deps.cfg_dir() / "tools.json")
            invoke = attack.claude_invoke(cfg["claude"]["path"])
        except (ValueError, OSError, KeyError, TypeError):
            raise Refusal("the claude executable is not recorded in the per-machine tools file. Next: eng doctor") from None
    try:
        res = attack.run_panel(folder, person=person, invoke=invoke, continue_=cont)
    except attack.AttackError as e:
        raise Refusal(str(e) if "Next:" in str(e) else "%s. Next: eng open <alias> package" % e) from None
    for role in res["skipped"]:
        print("reviewer %s: already has a current run (skipped)" % role, file=deps.out)
    for role in res["ran"]:
        print("reviewer %s: done" % role, file=deps.out)
    print("%d finding(s) filed in room %s for attack digest %s" % (res["findings"], info.scope, res["digest"][:19]), file=deps.out)
    if res["blocked"]:
        role, why = res["blocked"]
        raise Refusal("reviewer %s is BLOCKED (%s). Not run: %s. The panel is paused, not finished (G6 stays failing). Next: eng admin "
                      "attack --continue" % (role, why, ", ".join(res["missing"])))
    print("Next: eng open <alias> attack to triage the findings, then eng status (G6)", file=deps.out)


def run_admin(argv, deps):
    """`eng admin <task>`: terminal-only platform tasks. `repin` (02a), `room-baseline` (07a) and `install-wall` (07d) are built; `erase-contact` was removed on purpose (WP5, D1); the rest name their spec."""
    code = _guard(deps)
    if code is not None:
        return code
    task, rest = (argv[0], argv[1:]) if argv else (None, [])
    if task == "repin":
        if rest:
            print("eng admin repin: it takes no arguments (it asks on the terminal)", file=deps.err)
            return EXIT_USAGE
        return _run(lambda: _repin(deps), deps)
    if task == "room-baseline":
        return _run(lambda: _room_baseline(rest, deps), deps)
    if task == "verify-claims":
        return _run(lambda: _verify_claims(rest, deps), deps)
    if task == "attack":
        return _run(lambda: _attack(rest, deps), deps)
    if task == "install-wall":
        return _run(lambda: _install_wall(rest, deps), deps)
    if task in REMOVED_ADMIN:
        why, runbook = REMOVED_ADMIN[task]
        print("eng admin %s: removed. %s Next: read %s" % (task, why, runbook), file=deps.err)
        return EXIT_USAGE
    if task in UNBUILT_ADMIN:
        print("eng admin %s: not built yet (spec %s). Next: eng admin repin" % (task, UNBUILT_ADMIN[task]), file=deps.err)
        return EXIT_USAGE
    print("usage: eng admin repin | eng admin room-baseline [--to <room folder>] | eng admin install-wall [--replace] | "
          "eng admin verify-claims [--to <room folder>] | eng admin attack [--to <room folder>] [--continue] [--bundle-only]   (other tasks arrive with their specs)",
          file=deps.err)
    return EXIT_USAGE
