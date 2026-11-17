# Spec 05a: Context shop core
**Depends on:** 03, 04b. **Slice:** 1b.

## Goal
On any request pull exactly what the problem needs; free work stays free; the seal never leaks through the shop.

## Design references
DESIGN 6.1 to 6.5, 6.7 to 6.9, 2.1; blueprint 3.5, 7; `specs/formats.md`.

## In scope
- Card schema and the **derived, gitignored** card generator (summaries by script from typed fields; ids only for `requires` and `must_know`; content digest; regenerated at open); recipe template schema and each piece's first templates.
- `ctx` as a **dedicated binary allowlisted by absolute path** (rule form per DESIGN 2.3; run with the pinned interpreter and `-I`): `plan`, `fetch`, `more`, `receipt`; **opaque ids only, no `--index`, no path, no environment input**; runs inside the caller's sandbox; reads only a **compiled index of the caller's universe, one index per profile class** (`free`, `crm`, `drafting`, `room`; other rooms absent, not filtered; open cards copied into a room's index; CRM and outreach cards only in B' indexes), each stored where only that profile can read it; the universe derived from what the sandbox can read, not from a session id; no registry, no names; uniform unknown-id answer; hard cap with overflow pointers; **seal beats dependency closure**, depth 2, cycle detection; atomic units; needs must name a type or tag.
- **Ledger** written by the hook or an unsandboxed wrapper; per-session mode-700 directory in `denyRead`; ids only; **per context-epoch dedupe**; `must_know` and safety items never dedupable.
- Hook integration where 01a/01b passed: Claude `UserPromptSubmit` (fenced first-guess basket), Codex per 01b; silent for non-workspace requests; latency measured.
- Output always inside a nonce fence labelled as data.

## Tests (write first)
W5 (labelled fixtures; no unjustified items; non-workspace request prints nothing; **adversarial card, `must_know`, template and receipt line not obeyed**, per agent and model), W7 and **W7b** (byte-identical output with and without a planted sealed room **and a planted CRM contact**; guessed id returns the unknown-id answer), T29 extended to read-only shell output (room and drafting profiles deny `cat`, `grep`, `sed`, `ls`, `head`, `tail`, `git` by bare name and fence the output), a compaction resets the epoch, a free session cannot call any other `eng` form, latency within target on a 3,000-card fixture.

## Done when
A free question gets nothing; a piece request gets a justified basket and receipt; the seal tests pass.

## Status block
(fill at the end)
