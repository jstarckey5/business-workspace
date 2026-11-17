# Spec 08b: Business piece, loop closed
**Depends on:** 08a, 07a. **Slice:** 2.

## Goal
The CRM receives relationship-level notes from clients through door 2 and logs outreach; follow-ups become tasks.

## In scope
- Door 2 from `clients` to `business`: a script produces a relationship-level note (contact, status, next action, our invoices) and a validator rejects anything that looks like engagement content; the other operator approves.
- Log of sent outreach (`eng intake --sent` kind outreach) creating an interaction and a next-action; replies imported fenced.
- Change-impact entries: a client status or price change names the CRM and outreach items to re-check.
- Board additions: follow-ups per person; retention due.

## Tests (write first)
Door 2 rejects a note containing a planted engagement term; accepts a status note; a sent-mail import creates the interaction and next action; a changed client status flags the impact entry; W7 still holds (no engagement content outside the room).

## Done when
A client status change appears in the CRM through the door only, and an outreach send produces a follow-up.

## Status block
(fill at the end)
