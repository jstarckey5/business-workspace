# Spec 07a: Clients piece, first document (lite)
**Depends on:** 04b. **Slice:** 1a. **Sub repo:** `bw-clients`, created by the PLAN 4 recipe (the new-piece script arrives in 06; creation here is the recipe, then registered by hand in `registry/pieces.yaml`, maps and an ADR). Work on `bw-clients` is done in a session started in `pieces/clients` (a plain session, synthetic data); the `machinery/` parts are main-repo PRs. About eight PRs across both repos: (1) room, records, status, G0 to G2; (2) intake and consent; (3) minimal lenses and the `frame` playbook; (4) renderer; (5) seal checks and conformance runs; plus their main-repo twins.

## Goal
A practice client's notes become a client-readable `what-we-heard` document; the other operator can open the room cold; the seal and silent rules hold. **HTML or Markdown first** (a branded PDF is slice 1b, after the owner's format and branding inputs).

## Design references
Reference blueprint 0 to 5, 7, 12, 13, 15, 16 Slice A; analysis 8.1 to 8.6, 8.15 to 8.19, 9; DESIGN 2, 8.1.

## In scope
- Repo skeleton with the **client registry inside it, one file per room** (`registry/rooms/<rm_id>.yaml`: aliases, **domains**, canaries, owners, `rm_` ids, `referenceable`, `synthetic`), `eng new <room>` and gate G0 (sensitivity, reuse ceiling, `raw_policy`, `storage`, `contract_ref` and `letter_ref` as warnings until the first letter exists, owner, partner, tags, canaries).
- `eng intake`: file, `--paste`, `--meeting ... --capture notes|transcript|none|failed`, `--diagram`; consent before capture (`meeting-prep`; notes: a one-field consent line); quarantine without consent; misfile guard; instruction-bearing filename rejection (imported material only); PDFs and images to confirmed text; parsers sandboxed, network denied; alias resolution for `eng open` as the human.
- Records: requirement, task, handoff, meeting-prep, approval; STATUS.md; G0 to G2; **G1 attestation via `eng approve --attest`**.
- **Minimal lenses** (`brain/lenses/`: the few the `frame` playbook declares, each with an answer field; the full set and audit arrive in 03) and a **manual skill placement** into `.claude/skills/` (the generator arrives in 02b).
- `frame` playbook (requirements with quotes, stakeholders, dimensions with a stopping rule, assumptions, tasks with person-confirmed due dates, falsification list, lens answers, the draft).
- The `what-we-heard` renderer (no ids or jargon; jargon scan with an exception line), run by `eng close` offline.
- The seal: launch profile, `.git` denyRead, absolute denies, human-act denies, the pre-launch `.claude/` check (committed room baseline allowed), the **read fence on every Read** (text only; PDFs and images unavailable), scanners reading the sealed registry as the human, and the canary-room self-test.
- A **practice client** fixture **generated at test time into a temp directory** (alias, canary and `rm_` id come from `specs/formats.md` defaults and never appear in a main-repo file): three notes, one transcript with and one without a consent record, one diagram transcript, one planted instruction-bearing file, and a golden `what-we-heard`; plus a two-clone, two-identity simulation.
- **Owner-run steps** (`docs/checklists/07a.md`): the G1 attestation via `eng approve --attest`, and the cold open as the simulated second operator; `blocked: owner` until done.
- The generated per-room `.claude/` baseline (hand-templated here; the generator is 02b) so the pre-launch check has a template.

## Out of scope
Research, options, price, attack, package; real data; the PDF renderer.

## Tests (write first)
T7, T8, T12, T17, T18, T20 (with its enforcing hook), T23, T25 routing and "tasks produced", T27, T29 (extended to read-only shell output); T1 to T4 and W7 are **re-run only if their owners are done** (T1 and T17 by 02a, W7 first runs in 05a) and listed here as the practice-room checks; a requirement without an existing quote fails G2; a transcript with no consent record is quarantined; a client name appears in no main-repo file, map, remote name or card; the other operator's fresh session states the next action from STATUS.md and the handoff alone.

## Done when
The tests pass for the Claude adapter; the owner can open the practice room as Jacob, close, then open as the simulated second operator and continue; the document looks client-readable.

## Unknowns and risks
Spike items 01a/01c. No real client data in this spec; the real-data gate is 07d.

## Status block
(fill at the end)
