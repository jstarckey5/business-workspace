# Spec 07c: Clients piece, trust (slice C)
**Depends on:** 07b. **Slice:** 3.

## Goal
Attack, package, sign, build-ready: independent review, a derived conflict-of-interest disclosure, send-time checks, "How sure we are", a short proposal that **Jacob and Jake both sign** (CR-12), and a client message at any step that a person sends (CR-17). **There is no recorded client decision** (CR-13).

## Design references
Reference blueprint 4.2 (G6, G7), 5, 6 (agents), 13, 15 (T6b, T10b, T11, T15 to T16, T19, T24), 16 Slice C; analysis 8.10, 8.11, 8.18; DESIGN 4.2, 8.1.

## In scope
- `attack` playbook and `eng open <room> attack` (bundle directory outside the repo; reviewers fidelity and cost realism, the client's advocate, then security and privacy after yield data; headless runner or the interactive bundle-directory fallback; success only with exit 0, `is_error` false and structured output); findings, triage, dispositions; `--continue` resume; run ledger.
- `package` playbook: **a short proposal**; record-id tokens, "Our judgement" blocks, "How sure we are" (IV-N15), derived conflict block, jargon scan; **retainer terms** for the support loop (07g); renderer outside the session; `eng approve --pack` (send-time re-check, sent-file digest) **signed by both developers**: one `sign` approval each, both CURRENT and bound to the same digest (an author may sign; both must; IV-N10, IV-N5). A late input or changed requirement makes the signatures STALE (CR-7).
- Records: recommendation (revisioned), approvals (sign, pack, exception); **the `sent` record for a client `message` draft** (`eng approve --sent`, kind client-message, bound to the draft's digest, no second-person approval, CR-17; every number in a message must come from the cost lines, IV-A4); gates G6, G7 and **G8 (build-ready: both signatures CURRENT, which blocks; the client's approval email present as a plain file filed with `eng intake <file>` kind `client-approval`, which warns)**. No `client-event`, no `--client-decision` (CR-13).
- Away delegation and absence exception; **internal-call** records (positions, `needed_by`) for a disagreement between the developers. Neither an absence exception nor `owner_override` stands in for the second signature (IV-N5); the package waits (default; open question in `specs/NEXT.md` RP-2).

## Out of scope
Learning loop hardening (10).

## Deliverables
As above with tests and fixtures.

## Tests (write first)
T6b (gates G7 and G8 build-ready), T10b (kill at agent 3 of 4, resume, no re-run), T11, T15 (the two-signature and client-message parts), T16, T19, T24, **T31b** (a client message is sent only through `eng approve --sent`; a number in it that is not in the cost lines is refused; no second-person approval is asked), **T32** (a pack with one signature cannot pass; both signatures complete it; an author may sign; a signature goes STALE when a requirement or option changes), **T33** (no `client-event` record type or `--client-decision` form exists; a client approval email filed as a plain file satisfies G8's warning; Implement is refused without both signatures); a session cannot write an approval; relabelling a class-D claim fails; a boilerplate conflict block fails G7.

## Done when
A pack with a mismatched disclosure cannot pass; a pack with one signature cannot pass; the practice client reaches build-ready.

## Unknowns and risks
Reviewer independence in the fallback mode is weaker; shared model-family blind spots (use the other agent as reviewer where available).

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; the scope above is already rewritten for CR-12, CR-13, CR-17 and CR-7. Slice 3 now also holds 07f and 07g.