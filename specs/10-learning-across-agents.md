# Spec 10: Learning across agents
**Depends on:** 03, 05a, 07b, 07c, 07f, 07g, 02c. **Slice:** 4.

## Goal
One lessons loop that works for Claude and Codex, is measured, and prunes itself.

## Design references
DESIGN 3.2, 5; analysis 8.13, 11.5; blueprint 9.

## In scope
- **Retro and measurement owned here:** the `retro` playbook, G9, `actuals/`, forecasts, `eng status --learning` (the recurrence counter), `eng admin eval` and `eng admin update`, and **door 1** (`promote`, scanner, the approver step).
- **Retro includes client feedback (CR-16):** the `retro` playbook reads, as ordinary inputs filed with `eng intake`, the client's feedback from meetings (tl;dv transcripts via `eng intake --meeting`) and from email (pasted or exported, data-labelled, CR-4b); G9 **warns** (never blocks, CR-10) when no feedback input has been filed and a person has not marked "none"; feedback becomes at most three candidate lessons, never client text in a lesson (door 1 stays a human-approved one-liner).
- **Actuals feed pricing (CR-11):** retro records `actuals/` against estimates (hours, including support hours from 07g) and offers them to the anonymous pricing history through `eng admin relay-pricing` (07b; deferred with 09b, `specs/later.md`), with no client identity.
- Candidate, second-recurrence, one-line write, promote script, other-operator approval; injection by piece, phase and tags with caps (7 plus 3).
- `tested_on` and `applies_to`; a replay harness that runs a lesson's failing case on each agent; verdicts followed, not-followed, already-handled; per-agent pruning on a deliberate model or tool change.
- Planted-defect suites per agent (deterministic gates from slice 2; reviewer-recall once the panel exists); recall per defect type and agent; conformance of structured outputs.
- The three metrics with n; no trend line below about ten resolved cases; recurrence counter (`eng status --learning`).
- Recipe-template feedback from context-shop misses and over-buys.
- Standing audit and cold-reviewer routine documented and scheduled in `status`.

## Tests (write first)
W9, W15a door 1, T9, T6c (G9 planted defects), T21, **T38** (retro reads a filed meeting transcript and a pasted email as inputs; G9 warns without feedback and does not block; actuals reach the pricing history with no room id, free text or exact date); a lesson that one agent already handles is pruned for that agent only; a lesson naming an agent-specific tool is rejected; a lesson with a planted identifier is rejected; an injected lesson changes behaviour on its failing case without regressing others (per agent); the metrics print n.

## Done when
A lesson written once is used by both agents when it applies and is measured on each.

## Unknowns and risks
Small n: say so in every report. Effects measured on one model do not transfer automatically.

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; client feedback in retro (CR-16) and the pricing feed (CR-11) are added; dependencies now include 07c, 07f and 07g.