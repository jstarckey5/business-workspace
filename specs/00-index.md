# Spec index and status

Update this table at the end of every spec. Status values: `not started`, `in progress`, `blocked` (say why), `done` (tests pass, status block filled, PR merged).

| Spec | Title | Depends on | Slice | Status |
|---|---|---|---|---|
| 00 | Foundations and conventions | none | 1 | not started |
| 01 | Spikes: settle every unverified item (incl. Codex) | 00 | 1 | not started |
| 02 | Neutral policy and the Claude and Codex adapters | 01 | 1 | not started |
| 03 | The brain: router, lenses, lessons skeleton, maps, audit | 02 | 1 | not started |
| 04 | The machinery: `eng`, records, approvals, status | 02 | 1 | not started |
| 05 | The context shop (`eng ctx`), including subagents | 03, 04 | 1 | not started |
| 06 | The new-piece skill | 04 | 1 | not started |
| 07a | Clients piece: first branded document (slice A) | 04, 05, 06 | 1 | not started |
| 08a | Business piece: minimal CRM | 04, 06 | 1 | not started |
| 09a | Outreach piece: sourced draft, person sends | 08a, 05 | 1 | not started |
| 07b | Clients: options and prices (slice B) | 07a | 2 | not started |
| 08b | Business: loop closed (door 2, follow-ups, erasure) | 08a, 07a | 2 | not started |
| 09b | Outreach: log, follow-ups, marketing content, door 3 | 09a, 08b | 2 | not started |
| 07c | Clients: trust (slice C) | 07b | 3 | not started |
| 10 | Learning across agents | 03, 05, 07b | 4 | not started |
| 11 | Hardening and operations | all of slice 1 to 4 | 5 | not started |
| 12 | Final review and finalisation | all | 5 | not started |

**Stop points:** after spec 09a (end of slice 1), after 09b (slice 2), after 07c, after 10, after 11. Report to the owner at each; proceed only on their go.

**Spec template** (every spec file has these headings): Depends on; Goal; Design references; In scope; Out of scope; Deliverables; Tests (write first); Done when; Unknowns and risks; Status block (filled at the end).
