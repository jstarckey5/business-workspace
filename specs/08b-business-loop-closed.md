# Spec 08b: Business piece, door 2, follow-ups, erasure
**Depends on:** 08a, 07a. **Slice:** 2.

## Goal
The CRM receives relationship notes from clients through a typed door and logs outreach; follow-ups become tasks; erasure is real.

## Design references
DESIGN 2.1, 8.2, 2.6; blueprint 14.1.

## In scope
- **Door 2** (`eng admin relay-note`, terminal script, no model): a **typed-field allowlist**: status from a closed enum (prospect, active, paused, closed), dates, opaque room id, invoice number and total, next-action kind and due. No free text crosses. The other operator sees the rendered note before approving. Scanner policy for the CRM: the opaque-id plus name pair written by the script is allowed; any other name is blocked.
- Logging of sent outreach (`eng intake --sent` kind outreach) creating an interaction and a next-action; replies imported as typed fields plus a pointer to a fenced raw file.
- Impact entries: a client status change names CRM and outreach items to re-check, the flag living in the sealed repo and surfacing only to the human in `status`.
- **Erasure:** cross-piece derived-data inventory (cards, ledgers, the static board, drafts, research, interaction summaries, impact entries, backups) and a reference sweep; the history purge itself is exercised in spec 11; `do-not-contact` and unsubscribe survive erasure.

## Tests (write first)
W15b door 2 (a planted extra field or free-text string fails; a valid note passes), a sent-mail import creates the interaction and next action, a status change flags the impact entry only in the sealed repo, W7 holds, the derived-data inventory finds a planted contact in a card and a board.

## Done when
A client status change appears in the CRM through the door only, and an outreach send produces a follow-up.

## Unknowns and risks
Whether suppression-by-hash is lawful after erasure (O-4).

## Status block
(fill at the end)
