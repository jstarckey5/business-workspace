# Spec 08a: Business piece, minimal CRM
**Depends on:** 04, 06. **Slice:** 1. **Sub repo:** `bw-business`.

## Goal
A small in-house CRM as files plus a generated board, usable by both operators, open context to the other pieces.

## Design references
DESIGN 4.3, 8.2, 2.1 (door 2), 2.4; analysis 8.14.

## In scope
- Records: contact, organisation, interaction, next-action, permission (basis, date, source, unsubscribe state); ids and schemas; per-person files where two could write.
- Derived board: pipeline by stage, overdue next actions per person, follow-ups due; also a generated static HTML view for a non-technical reader.
- Import through `eng intake` from exported mail and calendar (no live connector); misfile guard; fenced.
- Erasure script (remove a contact or organisation, write a tombstone) and a retention schedule field.
- Validation rejects engagement content in notes (door-2 groundwork; the clients-to-CRM flow is built in 08b).

## Out of scope
Opportunities, sequences, automation, any live integration.

## Deliverables
Sub repo skeleton, schemas, board generators, import forms, erasure script, fixtures, tests.

## Tests (write first)
W10 (records validate; board derived; erasure removes a contact and leaves a tombstone), W12 for this piece, a contact without a permission basis is flagged, an overdue action appears on the owner's board, an import of a planted instruction-bearing file is rejected.

## Done when
Both operators can add, update and see the board on two clones; erasure works on a fixture.

## Unknowns and risks
Do not add features without a failure; resist a UI. Lawful-use questions are for counsel (O-4).

## Status block
(fill at the end)
