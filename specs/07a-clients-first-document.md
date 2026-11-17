# Spec 07a: Clients piece, first document (lite)
**Depends on:** 04b. **Slice:** 1a. **Sub repo:** `bw-clients`, created by hand once in this slice (the new-piece machinery arrives in 06). Four PRs if large: (1) room, records, status, G0 to G2; (2) intake and consent; (3) `frame` playbook and renderer; (4) seal checks and conformance runs.

## Goal
A practice client's notes become a client-readable `what-we-heard` document; the other operator can open the room cold; the seal and silent rules hold. **HTML or Markdown first** (a branded PDF is slice 1b, after the owner's format and branding inputs).

## Design references
Reference blueprint 0 to 5, 7, 12, 13, 15, 16 Slice A; analysis 8.1 to 8.6, 8.15 to 8.19, 9; DESIGN 2, 8.1.

## In scope
- Repo skeleton with the **client registry inside it** (aliases, canaries, owners, `rm_` ids, `referenceable`), `eng new <room>` and gate G0 (sensitivity, reuse ceiling, `raw_policy`, `storage`, `contract_ref` and `letter_ref` as warnings until the first letter exists, owner, partner, tags, canaries).
- `eng intake`: file, `--paste`, `--meeting ... --capture notes|transcript|none|failed`, `--diagram`; consent before capture (`meeting-prep`; notes: a one-field consent line); quarantine without consent; misfile guard; instruction-bearing filename rejection (imported material only); PDFs and images to confirmed text; parsers sandboxed, network denied; alias resolution for `eng open` as the human.
- Records: requirement, task, handoff, meeting-prep, approval; STATUS.md; G0 to G2; **G1 attestation via `eng approve --attest`**.
- `frame` playbook (requirements with quotes, stakeholders, dimensions with a stopping rule, assumptions, tasks with person-confirmed due dates, falsification list, lens answers, the draft).
- The `what-we-heard` renderer (no ids or jargon; jargon scan with an exception line), run by `eng close` offline.
- The seal: launch profile, `.git` denyRead, absolute denies, human-act denies, the pre-launch `.claude/` check (committed room baseline allowed), the **read fence on every Read** (text only; PDFs and images unavailable), scanners reading the sealed registry as the human, and the canary-room self-test.
- A **practice client** fixture (synthetic notes, diagram transcript, consent line) and a two-clone, two-identity simulation.

## Out of scope
Research, options, price, attack, package; real data; the PDF renderer.

## Tests (write first)
T7, T8, T12, T17, T18, T20, T23, T25 routing, T27, T29; T1 to T4 re-run on the real room; a requirement without an existing quote fails G2; a transcript with no consent record is quarantined; a client name appears in no main-repo file, map, remote name or card; the other operator's fresh session states the next action from STATUS.md and the handoff alone.

## Done when
The tests pass for the Claude adapter; the owner can open the practice room as Jacob, close, then open as the simulated second operator and continue; the document looks client-readable.

## Unknowns and risks
Spike items 01a/01c. No real client data in this spec; the real-data gate is 07d.

## Status block
(fill at the end)
