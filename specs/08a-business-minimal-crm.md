# Spec 08a: Business piece, minimal CRM
**Depends on:** 04b. **Slice:** 1a. **Sub repo:** `bw-business`, created by the PLAN 4 recipe and registered by hand (as 07a); built in a session started in `pieces/business`; the `crm` profile (policy file, B' path set in `pieces/` registry) is a **main-repo PR** with the other operator's approval simulated by the owner's merge. About four PRs.

## Goal
A small in-house CRM as files plus a generated board, usable by both operators; personal data (B') stays out of web-capable sessions.

## Design references
DESIGN 2.4, 2.6, 4.3, 8.2; analysis 8.14.

## In scope
- Records (field lists in `specs/formats.md`): contact, organisation (each with `stage` from the one closed enum), interaction (typed fields only; **no raw mail or reply in any repo**), next-action, **consent (human-act, append-only, kinds basis, unsubscribe, do-not-contact; the authoritative store, created with `eng approve --consent`)**; per-person files; the **tombstone salt is a per-machine secret outside every repo**.
- Derived board (pipeline by stage, overdue next actions per person, follow-ups due) and a static HTML view.
- `eng intake` imports: `.eml` and `.ics` into **typed fields only** (the thread pointer is the mail provider's message id); a thread from a registered client domain is refused here and routed to the clients intake (the domain list is read **by the intake script as the human** from the sealed registry; a `crm` session never reads it); this is an accident catcher.
- Working-tree erasure script and tombstone (**salted hash only**), with the explicit statement that this is **not** erasure: history purge and the derived-data inventory are spec 11.
- Profile `crm` (DESIGN 2.4): no web; B' readable only by `crm` and `drafting` sessions; the W1-B' check re-runs here on a planted contact.

## Out of scope
Opportunities, sequences, automation, live integrations, door 2 (08b).

## Tests (write first)
W10 (records validate; board derived; erasure removes the contact from the working tree; a contact without a consent basis is flagged; typed-field import only; a client-domain thread is refused and routed), **W1-B'**, W7b for the `crm` profile (byte-identical with and without a planted contact), a session cannot write `consent/` (a forged-record probe), W12 for this piece (simulated), an overdue action appears on the owner's board, the `crm` profile has no web. **Owner-run:** the first `eng approve --consent` at a real terminal.

## Done when
Both operators (simulated: two clones, two identities) can add, update and see the board; the `crm` profile has no web; the owner-run consent step is recorded.

## Status block
(fill at the end)
