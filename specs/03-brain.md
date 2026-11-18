# Spec 03: The brain (router, lenses, lessons skeleton, maps, audit)
**Depends on:** 02a, 04a. **Slice:** 1b. Two PRs if large: content (lenses, memory, maps, facts, CONTEXT.md) and tooling (lessons validator, audit).

## Goal
The shared knowledge layer, small, tested and measurable.

## Design references
DESIGN 3 (all), 0, 2.2; analysis 9 (invariants) and 11.5 (traps).

## In scope
- `AGENTS.md` router completed within the numeric budgets (DESIGN 3.1): standing orders, the 12 starred invariants in one line each, a piece map, the shopping rule, a skill index (at most 12 entries; only read-only root skills are model-invocable), output rules, escalation.
- `brain/lenses/*` (question, output field, stop condition each); `brain/facts/` schema (URL, quote, as-of, expiry); `brain/memory/` symptom notes with lookup; `brain/maps/` (piece map, flows, `CHANGE-IMPACT.md` over facts with opaque ids) and a drift check.
- Lessons schema and validator (DESIGN 3.2), the scanner (closed vocabularies; digits only in typed numeric fields; proper nouns only from a public list), the candidate and promote stubs against `eng approve`.
- `CONTEXT.md` generator: deterministic, ≤ 6,000 characters, piece ids and static text only (no client names, counts or status).
- Audit (`machinery/audit/`): contradictions, dangling references, map drift, always-loaded budgets, rules without a cost note, expired lessons, client names in the brain, generated control files; its weekly due date shows in `status`. (The specs-without-tests check, the override-table check and the cold review bundle script were built here and removed again by WP3 of `docs/handoff-lighten-workspace.md`: that the template's Tests section exists in every spec and that every acceptance test has an owner row are now checked by hand in spec 12, and a cold review is assembled by hand, DESIGN 3.4.)

## Tests (write first)
W3, W4 (a planted contradiction, a planted map drift, a rule with no cost note, a lesson missing a field), W13 (budgets per agent per working directory; standing orders equal the canonical file), a lesson with a planted identifier is rejected, a lesson without a cost note, tags or failing case is rejected.

## Done when
All pass; `AGENTS.md` and `CONTEXT.md` are short and clear to the owner.

## Unknowns and risks
Rule accretion: every rule needs a cost note and a prune path.

## Status block
**Status:** built, in review, not merged. Two stacked PRs: PR 1 `spec/03-brain` (#13: content) and PR 2 `spec/03-brain-2` (tooling). "Short and clear to the owner" is the owner's judgment: awaiting the owner's read of `AGENTS.md` (79 lines, 6,127 characters) and `CONTEXT.md` (2,292 characters).

**Built.** PR 1: `AGENTS.md` completed (standing orders byte-equal; twelve starred invariants one line each citing a DESIGN section; piece map; the shopping rule as a marked block equal to `machinery/templates/shopping-rule.txt` with the double-quoted `"<abs path>/ctx"` spelling and the finding that the prompt hook does not reach subagents; skill index; output rules; escalation; working rules), `brain/facts/rules.json` (every rule has a cost note, tags and a prune path), `CONTEXT.md` and its generator `bwlib/contextmd.py`, `bwlib/identifiers.py` (the identifier provider seam, fails closed), seven lenses, the facts schema, nine symptom notes with `eng brain lookup`, maps (`PIECES.md`, `FLOWS.md`, `CHANGE-IMPACT.md`) with a drift check against the registry, `brain/policy` and what is cloned, the `router` and `index` skills, `eng brain context|lookup|check`. PR 2: lessons (schema, validator, scanner, per-agent `tested_on` expiry on a model-id change, candidate and promote stubs), `eng audit` and `machinery/audit/run.py`, `eng audit --budgets` (W13), the weekly reminder in `eng status`. (PR 2 also built a table-of-overrides check, a specs-without-tests check and a cold review bundle script; WP3 of `docs/handoff-lighten-workspace.md` removed all three together with the override table they checked.)

**Tests** (written first; the new test files were run red against `main` and failed on import, then made green). Added: 368 unit and 47 integration. Totals on this branch: unit 1,195 (1 failure), integration 180 (4 failures). **Those 5 failures exist on `main` before this work and are unchanged** (`pending` flipped to false by #11: `test_pieces_registry` and 2 integration tests; the doctor hook-proof in 2 integration tests). W3 and the audit plants (every planted defect, through the audit itself and in depth per check), W13 (budgets per agent per working directory; standing orders equal the canonical file), a lesson with a planted identifier is rejected, a lesson without a cost note, tags or failing case is rejected. Mutation self-check: 56 hand-made breaks of the checks; 6 survived the first tests, 4 were closed with new tests, 2 are equivalent (a second symlink guard behind the first; a second fail-closed path behind the `.git` test).

**Found by the audit on the real tree.** With the three pieces cloned (simulated) the audit gave 0 failures and 3 warnings: Codex in a nested piece would load no `AGENTS.md` (spec 02b generates them).

**Not verified.** (1) No headless model call was made (allowance 0): nothing here was exercised on a model, so whether the shorter `AGENTS.md`, the router and index skills or the lenses change behaviour is untested; W17 (per-agent skill visibility) is 02b and 02c. (2) Codex's loading rules are the documented facts of DESIGN 5 used as data, unverified (`machinery/audit/agent-loading.json`). (3) The per-directory total budget (24,000 characters) is my assumption: DESIGN gives per-file numbers only. (4) The contradiction check is pattern-based: opposite orders for one normalised action, one subject with two values, a wrong stated budget; it cannot find a contradiction in free prose. (5) The lesson scanner is an accident catcher (DESIGN 2.1); its vocabularies (phases, tags, public nouns) are my first list and will grow with the playbooks. (6) `eng audit` reads the sealed registry as the human; in a sandboxed session it fails closed. (7) `CONTEXT.md` regeneration at `eng open` is not wired (spec 04b's launcher). (8) The promote stub writes the lesson file and prints the review branch and approver command; it creates no branch and shows no diff against the candidate (specs 04b and 10). (9) No fact record exists yet (a fact needs a real source) and `brain/lessons` is empty. (10) The reminder state is per machine: each operator sees their own.

**Design assumptions that proved false, and proposals.** (a) DESIGN 0 names no starred invariants; they are in the clients analysis (section 9). Nine cite a DESIGN passage that states them; IV-A4, IV-A11 and IV-N5 are stated in DESIGN only by reference to the blueprint, so they cite the nearest section. (b) DESIGN 6.8 and 3.1 give the shopping rule as 13 lines; the amended rule (quoted path, the subagent finding) is 15; propose updating DESIGN 6.8 in the draft 7 pass (spec 12). (c) DESIGN 3.2's lesson field list has no `tags`, but 3.1, the spec and the tests require them: added. (d) `bwlib/scan.py` still holds only the identifier stub; the real provider is `bwlib/identifiers.py`, to be wired into the scanner by spec 07a.
