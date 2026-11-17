# Spec 10: Learning across agents
**Depends on:** 03, 05a, 07b, 02c. **Slice:** 4.

## Goal
One lessons loop that works for Claude and Codex, is measured, and prunes itself.

## Design references
DESIGN 3.2, 5; analysis 8.13, 11.5; blueprint 9.

## In scope
- **Retro and measurement owned here:** the `retro` playbook, G9, `actuals/`, forecasts, `eng status --learning` (the recurrence counter), `eng admin eval` and `eng admin update`, and **door 1** (`promote`, scanner, the approver step).
- Candidate, second-recurrence, one-line write, promote script, other-operator approval; injection by piece, phase and tags with caps (7 plus 3).
- `tested_on` and `applies_to`; a replay harness that runs a lesson's failing case on each agent; verdicts followed, not-followed, already-handled; per-agent pruning on a deliberate model or tool change.
- Planted-defect suites per agent (deterministic gates from slice 2; reviewer-recall once the panel exists); recall per defect type and agent; conformance of structured outputs.
- The three metrics with n; no trend line below about ten resolved cases; recurrence counter (`eng status --learning`).
- Recipe-template feedback from context-shop misses and over-buys.
- Standing audit and cold-reviewer routine documented and scheduled in `status`.

## Tests (write first)
W9, W15a door 1, T9, T6c (G9 planted defects), T21; a lesson that one agent already handles is pruned for that agent only; a lesson naming an agent-specific tool is rejected; a lesson with a planted identifier is rejected; an injected lesson changes behaviour on its failing case without regressing others (per agent); the metrics print n.

## Done when
A lesson written once is used by both agents when it applies and is measured on each.

## Unknowns and risks
Small n: say so in every report. Effects measured on one model do not transfer automatically.

## Status block
(fill at the end)
