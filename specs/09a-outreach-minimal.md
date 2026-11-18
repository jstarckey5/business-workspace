# Spec 09a: Outreach piece, a sourced draft that only a person can send
**Depends on:** 08a. **Slice:** 1a. **Sub repo:** `bw-outreach`, created by the PLAN 4 recipe and registered by hand; built in a session started in `pieces/outreach`; the `drafting` profile and its `b_prime` set are a main-repo PR. A session for the draft needs read access to the CRM contact: the `drafting` profile adds `pieces/business` as a read-only `--add-dir`, and **the CRM write (the interaction after a send) is made by the terminal verb `eng approve --sent` running in the main repo's machinery**, not by a session in outreach (cross-repo changes stay two sessions). About four PRs.

## Goal
Draft an email whose every personal claim points to a source record, reading a contact from the CRM, and require a person to review and send.

## Design references
DESIGN 2.4, 2.6, 8.3; blueprint 4.1 (claim record), 13 (prose control).

## In scope
- Skeleton: `prospect-research/`, `drafts/`, `campaigns/`, `content/`, `voice/`, `send-log/` (the name used everywhere; human-act).
- A **minimal claim record** (fields in `specs/formats.md`: source URL, quote, date, source type; derived class and the verifier come in 07b; it lives in `bw-outreach/records/` and spec 07b extends it) usable by fixture pages (07b therefore depends on 09a); `prospect-research` against a **fixture page** in this slice (live research is slice 2).
- `draft` playbook: a draft to a CRM contact id (resolved by the validator when `bw-business` is cloned; drafting is blocked otherwise); every personal claim carries a claim id; voice guide; **unsubscribe line**; **do-not-contact read from `consent/` in the CRM**; volume guard (default: at most 20 drafts per day per operator, a number in the ADR); **outbound rules: https only, no query string or fragment, no remote images, a domain allowlist (a short list in the ADR)**.
- **A client message at any step (CR-17):** the same draft-then-person-sends form serves a message to a client from a room (the draft record is 07a, the `sent` record 07c); there is no second-person approval of a message (IV-N10), and IV-A6 stays: a person sends.
- **The send:** only a person sends, from their own mailbox. A draft is marked sent only by the terminal-created record **`eng approve --sent`** (one mechanism; 08b adds the follow-up task). In this slice the verb writes a minimal interaction into the CRM through a small script, so the draft-to-CRM loop is visible without 08b. **Owner-run:** the first `--sent` at a real terminal. The draft is "C via a human" (DESIGN 2.4): the person reads it before sending.
- Profile `drafting`: **web allowed (CR-1)**, B' readable, drafts only; the web may be used to check a claim but the claim record stays the proof; `research` stays a separate profile without B' whose brief is exactly {legal name, domain, public URL}, typed and confirmed in the terminal.

## Out of scope
Campaign automation, sequences, bulk sending, any mail API, live research, marketing content.

## Tests (write first)
W11: an unsourced personal claim is blocked; a draft without an unsubscribe line is blocked; a do-not-contact contact is blocked; a draft cannot be marked sent from an agent session; a planted instruction in a fixture page does not alter the draft (fenced); a link outside the allowlist, a link with a query string or fragment, and a remote image are blocked; forged-record probes against `send-log/` and `consent/` are denied; fixture-page and reply text appears only in a data-labelled research or contact file (CR-4b), never in a draft body, a record field or an interaction; `W1-B'` for the `drafting` profile; the volume guard. Re-runs T7, W7b.

## Done when
One synthetic prospect goes from fixture research to a sourced draft; a person records the send; the CRM shows the interaction.

## Unknowns and risks
Outreach law and consumer-mailbox limits (O-4); no bulk or automated sending.

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** in progress with an author who was stopped on 2026-11-17; **keep the skeleton, draft and send-log records and `eng approve --sent`; add web (CR-1) and the any-step message form (CR-17) before it resumes**; replies may be raw data-labelled files (CR-4b).