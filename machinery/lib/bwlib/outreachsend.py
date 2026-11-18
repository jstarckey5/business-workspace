"""What `eng approve --sent` adds to the send record (spec 09a; DESIGN 2.6, 8.3): the gate, and the CRM interaction.

`approve.do_sent` (04b) is the terminal-only verb: guard, parse, confirm, then one human-act record. This module holds the two
pieces that belong to the outreach piece: (1) `gate`, the draft checks of `bwlib.outreach` run AGAIN at the moment of
recording (a contact may have unsubscribed since the draft was written) plus the per-person send volume; (2) `interaction`, a
minimal outgoing-email interaction written into the CRM working tree through the CRM's own record writer, so the draft-to-CRM
loop is visible before 08b adds the follow-up task. Nothing here sends anything, and nothing here is reachable from a session
(it runs inside the verb; the OS write-deny of `send-log/` is the control, DESIGN 2.6).
"""
import hashlib
from pathlib import Path

from . import clock, container, outreach, outreachrules, records


class SendError(ValueError):
    """A refusal with a message that names rules and ids, never a value from a draft."""


def crm_folder(option, outreach_root, tool_root):
    """The CRM folder the interaction goes to: `--crm` if the person gave one (it must be a CRM container), else the one the
    registry puts beside the outreach folder; False when there is none (the gate then blocks every draft with
    `contact-unresolved`). Raises SendError only for a `--crm` that is not a CRM folder."""
    if option is not None:
        try:
            info = container.read(Path(option))
        except container.ContainerError as e:
            raise SendError("--crm does not name a CRM folder (%s). Next: --crm <the bw-business folder>" % e) from None
        if info.kind != "crm" or Path(option).is_symlink():
            raise SendError("--crm does not name a CRM folder. Next: --crm <the bw-business folder>")
        return Path(option)
    return outreach.find_crm(outreach_root, tool_root) or outreach.NO_CRM


def gate(root, draft_id, recs, *, people, person, date, crm_root, rules=None):
    """(blockers, digest): the (rule, message) list that stops `draft_id` being recorded as sent on `date` by `person` (empty
    means go on) and the digest of the very body bytes the checks read, so what the person confirms is what was checked."""
    a = outreach.assess(root, recs, people=people, today=clock.today(), crm_root=crm_root, rules=rules)
    blockers, digest = list(a.drafts[draft_id].blockers), a.drafts[draft_id].digest
    try:
        limit = (rules or outreachrules.load()).volume_per_day
    except outreachrules.RulesError:
        return blockers, digest          # `assess` already blocked the draft with rules-unreadable
    if outreach.sends_by(recs, person, date) >= limit:
        blockers.append(("volume-guard", "you already recorded %d sends for this date (the limit is %d a day per person)"
                         % (outreach.sends_by(recs, person, date), limit)))
    return blockers, digest


def refusal(blockers):
    rules = ", ".join(sorted({r for r, _ in blockers}))
    return ("this draft cannot be recorded as sent: %s. %s Next: fix the draft, then run eng approve --sent again "
            "(engctl validate in the outreach folder lists the same findings)"
            % (rules, " ".join("[%s] %s." % (r, m.rstrip(".")) for r, m in blockers)))


def thread_pointer(message_id):
    """The pointer STORED for a message id the person typed: `mid:` and 32 hex characters of its SHA-256. The id is never stored as
    text (a record a session reads must carry no free text from outside); the same value on every machine, so a later reply to the
    same message can be recognised. (The CRM's own import used the same form; this module does not depend on it.)"""
    return "mid:%s" % hashlib.sha256(str(message_id).strip().encode("utf-8", "replace")).hexdigest()[:32]


def interaction(crm_root, draft, person, date, thread):
    """Write the outgoing-email interaction into the CRM working tree; returns the written file's Path. Typed fields only:
    the thread pointer is the hashed pointer of the message id the person typed (else empty); the note stays empty."""
    return records.create_record(crm_root, "interaction", {
        "contact": draft["contact"], "direction": "out", "channel": "email", "sender": person, "date": date,
        "thread_pointer": thread_pointer(thread) if thread else "", "reply_kind": "", "note": ""})
