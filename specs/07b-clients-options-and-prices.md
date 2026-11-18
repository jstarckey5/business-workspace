# Spec 07b: Clients piece, options and prices (slice B)
**Depends on:** 07a, 05a, 09a (extends 09a's minimal claim record). **Slice:** 2.

## Goal
From requirements to a sourced options pack with honest prices (a rate band, hours shown low, likely and bad-day), the dial box, and the computed payee table, in **one iterative research-and-options step** (CR-9), with late information carried forward (CR-7).

## Design references
Reference blueprint 4 (claim, criteria, cost-line records), 5 (techniques table), 6 (runner, snapshot, verifier), 9.6; analysis 8.7 to 8.9; DESIGN 3.5, 4.2, 6.5, 8.1.

## In scope
- **Research and options as one loop (CR-9):** the `research` and `options` playbooks are driven together (`eng open <room> options` opens the combined step; `research` stays a name for the sub-step); research may run in the room's own session (web is allowed, CR-1) or in a `research` session with a typed brief you confirm; `eng intake --findings`. One gate **G3** (the old G3 and G4 merged; G4 retired). **Gates warn** except before anything client-facing (CR-10).
- `engctl snapshot` with every URL rule in blueprint section 6 and the operator-confirmed per-run domain allowlist (the URL rules protect the fetch, they do not depend on the session having no web); human-captured pages via `eng intake --snapshot`; one verifier call per source page (a toolless model call plus a script).
- Records: claim (derived class; extends the minimal claim from 09a), criteria (revision 0 before any cost line), cost line (payee, rate source, claim or estimate, **hours low, likely and bad-day**, the **option digest** it was priced against), recommendation stub; **each option records the digest of the requirements it was built from** (CR-7); `rates.yaml` in the sealed repo with the **rate band of about 40 to 60 an hour** (CR-11; IV-A4: every client-facing number comes from the cost lines, which cite the rate source).
- **Late information (CR-7):** a new input or a changed requirement makes the dependent options and cost lines STALE (a warning at every step, a block before the options pack is rendered for the client); `eng status` lists "N new inputs since the frame"; `eng open` offers the frame step first.
- **Pricing history (CR-11):** an anonymous record of estimates (task class from a closed enum, hours low, likely, bad-day) and, from the retro (10), actuals; **no client identity** (no room id, no free text, no exact date; a quarter at most). It leaves a room only through `eng admin relay-pricing` (deferred with 09b, `specs/later.md`: until then the pricing history is filled by hand from the retro, no client identity; terminal script, typed fields, the other operator sees it before approving) into `bw-business/pricing/`, where the price playbook reads it as a reference class. Where it lives is an open question (`specs/NEXT.md` RP-2); this is the default.
- `options` playbook and `options/dialbox.yaml` (dimensions, settings, pairwise consistency, kept combinations, per-setting context needs used by the context shop); `price` playbook; gates G3 and G5 (cheap gates recomputed, expensive runs stored with a digest and STALE).
- The options pack renderer with the derived payee table; seeded-defect suite for the deterministic gates.

## Out of scope
Attack, package, decide (07c).

## Deliverables
Playbooks, snapshot and verifier, records, gates, renderer, planted-defect fixtures, tests.

## Tests (write first)
Blueprint T6a (gates G2, G3 and G5; G4 retired), T13b, T26, T28 (fan-out is tested in 05b), **W26b** (a new input after the frame makes options, cost lines and package STALE; the status line counts it; a client-facing render is blocked while STALE; before that it only warns), **T34** (the rate band; hours low, likely and bad-day; pricing history carries no room id, free text or exact date; `relay-pricing` refuses any other field); sixteen loopback spellings, a CGNAT address, a NAT64 address, a rebinding name, a curl glob, a query string and a userinfo host are refused; a record containing an object tag is rejected; brand-only options, missing baselines, a stale price, an asymmetric cost line and an unlabelled estimate each fail the right gate.

## Done when
The practice client reaches a priced options pack with sourced claims; stop rule: **the next slice does not start until this has produced one real client pack.**

## Unknowns and risks
Scripted headless terms (O-3); JavaScript-rendered price pages need the human capture path.

## Status block
(fill at the end)
- **Owner design changes (2026-11-17):** not started; the scope above is already rewritten for CR-7, CR-9, CR-10, CR-11 and CR-1.