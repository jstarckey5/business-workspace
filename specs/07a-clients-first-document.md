# Spec 07a: Clients piece, first branded document (slice A)
**Depends on:** 04, 05, 06. **Slice:** 1. **Sub repo:** `bw-clients` (created with the new-piece machinery).

## Goal
A practice client's meeting notes become a branded, client-readable "what we heard" document; the other operator can open the room cold and continue; the seal and the silent safety rules hold.

## Design references
Reference blueprint sections 0 to 5, 7, 12, 13 (consent), 15, 16 Slice A; analysis 8.1 to 8.6, 8.15 to 8.19, 9; DESIGN 2, 8.1.

## In scope
- Room skeleton and `eng new <room>` with gate G0 (sensitivity, reuse ceiling, `raw_policy`, `storage`, `contract_ref`/`letter_ref` as warnings until the first engagement letter exists, owner, partner, aliases, canaries, tags).
- `eng intake` for the clients piece: file, `--paste`, `--meeting ... --capture notes|transcript|none|failed`, `--diagram`; consent record before capture (`meeting-prep`); quarantine without consent; typed-notes path with a one-field consent line; misfile guard; instruction-bearing filename rejection; PDFs and images converted to confirmed text; parsers sandboxed with network denied.
- Records: requirement, task, handoff, meeting-prep, approval (the five needed first); STATUS.md; G0 to G2; tasks with person-confirmed due dates and `requirements_digest`.
- The `frame` playbook (capture and frame): requirements with quotes that exist, stakeholders, dimensions with a stopping rule, assumptions, tasks for the next phase, the falsification list, lens answers; the `what-we-heard` draft.
- The renderer for `what-we-heard` (no ids, no jargon; format and branding per spike 01 item 13), run by `eng close` offline; the jargon scan with an exception line.
- The seal for the sealed piece: launch profile, `.git` denyRead, absolute denies, `Edit` denies on human-act paths, pre-launch `.claude/`/`.codex/` check, canary-room self-test, the read fence on every Read (text only), the scanners reading `registry/`.
- A **practice client** fixture with synthetic notes, a synthetic diagram transcript and a synthetic consent line.

## Out of scope
Research, options, price, attack, package (07b, 07c); real client data.

## Deliverables
Sub repo skeleton, intake forms, records and schemas, `frame` playbook, renderer, fixtures, tests.

## Tests (write first)
Reference blueprint T1 to T5, T7, T8, T10a, T12, T13a, T14a, T15 (approve basics), T17, T18, T20, T23, T25, T27, T29 and the W2, W7 checks for this piece; plus: practice notes become a document that passes the jargon scan; a transcript with no meeting-prep record is quarantined; a requirement without an existing quote fails G2; the other operator's fresh session states the next action from STATUS.md and the handoff alone.

## Done when
The tests pass for each adapter not marked `open-pieces-only`; the owner can open the practice room as Jacob, close, then open as Jake and continue; the generated document looks like something a client could read.

## Unknowns and risks
Spike items 2 to 7 and the Codex items. Do not put real client data in this piece until the deletion runbook text and the consent flow exist (they do after this spec); the first real room is the next real engagement.

## Status block
(fill at the end)
