# Spec 08b: Business piece, door 2, follow-ups, erasure
**Depends on:** 08a, 07a, 07d. **Slice:** 2.

## Goal
The CRM receives relationship notes from clients through a typed door and logs outreach; follow-ups become tasks; erasure is real.

## Design references
DESIGN 2.1, 8.2, 2.6; blueprint 14.1.

## In scope
- **Door 2** (`eng admin relay-note`, terminal script, no model): a **typed-field allowlist**: `room` (opaque id), `status` (closed enum: prospect, active, paused, closed), `date`, `next_action {kind (closed enum), due}`. No free text, no name, no money, no invoice number crosses. The other operator sees the rendered note (room id only) before approving. Scanner policy: the CRM holds **no client name at all**.
- **`eng admin convert-prospect`** (terminal script, typed confirmation): removes the prospect's CRM records and any outreach research and drafts with a tombstone, runs the reference sweep, and opens the room-creation step; no name is copied automatically. A client is never a CRM contact.
- Logging of sent outreach: the `eng approve --sent` record (09a) creates an interaction and a next-action through this spec's importer; replies imported as typed fields (`sender`, `date`, `thread_pointer`, `reply_kind`); a reply's raw text may also be filed as a data-labelled file attached to the contact (CR-4b), never as a record field.
- Impact entries: a client status change names CRM and outreach items to re-check, the flag living in the sealed repo and surfacing only to the human in `status`.
- **Erasure:** cross-piece derived-data inventory (cards, ledgers, the static board, drafts, research, **raw mail files**, interaction summaries, impact entries, backups) and a reference sweep; the history purge itself is exercised in spec 11; `consent/` unsubscribe and do-not-contact entries survive erasure.

## Tests (write first)
W15b door 2 (a planted extra field, name, money or free-text string fails; a valid note passes), W10 conversion (a prospect converted leaves no CRM or outreach trace and a tombstone; a client name is refused anywhere in the CRM), a sent-mail import creates the interaction and next action, a status change flags the impact entry only in the sealed repo, W7 holds, the derived-data inventory finds a planted contact in a card, a board and a raw mail file.

## Done when
A client status change appears in the CRM through the door only, and an outreach send produces a follow-up.

## Unknowns and risks
Whether suppression-by-hash is lawful after erasure (O-4).

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; scope reworded for CR-4b (raw mail files in the inventory). `eng admin relay-pricing` (CR-11) is owned by 07b; it follows door 2's pattern.