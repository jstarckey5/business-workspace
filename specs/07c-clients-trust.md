# Spec 07c: Clients piece, trust (slice C)
**Depends on:** 07b. **Slice:** 3.

## Goal
Attack, package, decide: independent review, a derived conflict-of-interest disclosure, send-time checks, "How sure we are", and recorded client decisions.

## Design references
Reference blueprint 4.2 (G6 to G8), 5, 6 (agents), 13, 15 (T6b, T10b, T11, T15 to T16, T19, T24), 16 Slice C; analysis 8.10, 8.11, 8.18.

## In scope
- `attack` playbook and `eng open <room> attack` (bundle directory outside the repo; reviewers fidelity and cost realism, the client's advocate, then security and privacy after yield data; headless runner or the interactive bundle-directory fallback; success only with exit 0, `is_error` false and structured output); findings, triage, dispositions; `--continue` resume; run ledger.
- `package` playbook: record-id tokens, "Our judgement" blocks, "How sure we are", derived conflict block, jargon scan; renderer outside the session; `eng approve --pack` (send-time re-check, sent-file digest).
- Records: recommendation (revisioned), client-event (decision, message), approvals (sign, pack, exception); G6 to G8; `eng approve --sent` (kind client-message; the same verb as outreach's) and `eng intake --client-decision`.
- Away delegation and absence exception; the **internal-call** records (positions, `needed_by`, `owner_override`) with validate enforcement that nothing is built until the outcome says who decided.

## Out of scope
Learning loop hardening (10).

## Deliverables
As above with tests and fixtures.

## Tests (write first)
T6b, T10b (kill at agent 3 of 4, resume, no re-run), T11, T15 (G7 and client-message parts), T16, T19, T24; a session cannot write a client event or approval; relabelling a class-D claim fails; a boilerplate conflict block fails G7; an unrecorded client message fails G8.

## Done when
A pack with a mismatched disclosure cannot pass; an author cannot approve their own; the practice client completes decide.

## Unknowns and risks
Reviewer independence in the fallback mode is weaker; shared model-family blind spots (use the other agent as reviewer where available).

## Status block
(fill at the end)
