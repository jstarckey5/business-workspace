# Spec 07b: Clients piece, options and prices (slice B)
**Depends on:** 07a, 05a, 09a (extends 09a's minimal claim record). **Slice:** 2.

## Goal
From requirements to a sourced options pack with honest prices, the dial box, and the computed payee table.

## Design references
Reference blueprint 4 (claim, criteria, cost-line records; G3 to G5), 5 (techniques table), 6 (runner, snapshot, verifier), 9.6; analysis 8.7 to 8.9; DESIGN 3.5, 6.5.

## In scope
- `research` playbook and `eng open <room> research` (typed brief you confirm; an interactive web-only session in an empty directory, or the headless runner only if the terms answer allows); `eng intake --findings`.
- `engctl snapshot` with every URL rule in blueprint section 6 and the operator-confirmed per-run domain allowlist; human-captured pages via `eng intake --snapshot`; one verifier call per source page (a toolless model call plus a script).
- Records: claim (derived class; extends the minimal claim from 09a), criteria (revision 0 before any cost line), cost line (payee, rate source, claim or estimate), recommendation stub; `rates.yaml` in the sealed repo.
- `options` playbook and `options/dialbox.yaml` (dimensions, settings, pairwise consistency, kept combinations, per-setting context needs used by the context shop); `price` playbook; G3 to G5 (cheap gates recomputed, expensive runs stored with a digest and STALE).
- The options pack renderer with the derived payee table; seeded-defect suite for the deterministic gates.

## Out of scope
Attack, package, decide (07c).

## Deliverables
Playbooks, snapshot and verifier, records, gates, renderer, planted-defect fixtures, tests.

## Tests (write first)
Blueprint T6a, T13b, T26, T28 (fan-out is tested in 05b); sixteen loopback spellings, a CGNAT address, a NAT64 address, a rebinding name, a curl glob, a query string and a userinfo host are refused; a record containing an object tag is rejected; brand-only options, missing baselines, a stale price, an asymmetric cost line and an unlabelled estimate each fail the right gate.

## Done when
The practice client reaches a priced options pack with sourced claims; stop rule: **the next slice does not start until this has produced one real client pack.**

## Unknowns and risks
Scripted headless terms (O-3); JavaScript-rendered price pages need the human capture path.

## Status block
(fill at the end)
