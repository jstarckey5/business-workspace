# Spec 08a: Business piece, minimal CRM
**Depends on:** 04b. **Slice:** 1a. **Sub repo:** `bw-business`, created by hand once in this slice.

## Goal
A small in-house CRM as files plus a generated board, usable by both operators; personal data (B') stays out of web-capable sessions.

## Design references
DESIGN 2.4, 2.6, 4.3, 8.2; analysis 8.14.

## In scope
- Records: contact, organisation (each with an explicit `stage`), interaction (typed fields plus an optional pointer to a fenced raw file), next-action, **permission (human-act, append-only; the authoritative unsubscribe and do-not-contact store)**; ids and schemas; per-person files.
- Derived board (pipeline by stage, overdue next actions per person, follow-ups due) and a static HTML view.
- `eng intake` imports: `.eml` and `.ics` into **typed fields only**; a thread from a registered client domain is routed to the clients intake and refused here.
- Working-tree erasure script and tombstone (**salted hash only**), with the explicit statement that this is **not** erasure: history purge and the derived-data inventory are spec 11.
- Profile: no web; B' readable only by CRM and outreach-drafting sessions.

## Out of scope
Opportunities, sequences, automation, live integrations, door 2 (08b).

## Tests (write first)
W10 (records validate; board derived; erasure removes the contact from the working tree; a contact without a permission basis is flagged; typed-field import only; a client-domain thread is refused and routed), a session cannot write `permission`, W12 for this piece, an overdue action appears on the owner's board.

## Done when
Both operators can add, update and see the board on two clones; the CRM profile has no web.

## Status block
(fill at the end)
