# Spec 01: Spikes (settle every unverified item)
**Depends on:** 00. **Slice:** 1. **Nothing below is built on until its ADR says PASS.**

## Goal
Replace every `[?]` in the design with a written pass or fail (an ADR each), for **both** Claude Code and Codex where applicable. A fail stops the dependent specs and is reported to the owner.

## Design references
`design/DESIGN.md` sections 2.3, 5, 6.7, 10; reference blueprint sections 3.1, 3.4, 3.6, 16 (Phase 0a and 0b); reference analysis 10.5, 10.6, 12.1.

## In scope (each is a script plus an ADR)
Claude Code:
1. Launch function and flags on the exact binary (path, version, sha256): `--setting-sources project`, `--settings`, `--strict-mcp-config`, `--tools=`, `--add-dir=`, `--append-system-prompt-file`; per-launch connector count (expect zero `mcp__` tools).
2. Sandbox on both operators' machines; the real-home read profile with both read flags using a probe script (not a model-typed command); the room-only write boundary; precise `denyRead` list incl. `<repo>/.git`.
3. Git denial: the string rule and the OS-level `.git` deny against the 30 spellings in the reference analysis (R9-10).
4. Hooks: missing, crashing, timing-out, allow-then-fail, a second allow-printing hook, `acceptEdits` mode; whether a hook allow overrides the outside-the-room write refusal; decide whether a path guard is needed (default: none).
5. Interactive checks: Shift+Tab out of `dontAsk`; the `/<phase>` first prompt; compaction (does the `AGENTS.md` line make the session re-read STATUS.md); whether the append file reaches an interactive session; folder trust.
6. A planted room `.claude/settings.json` runs its hooks at launch; the pre-launch directory check refuses it before any `claude` process starts.
7. `UserPromptSubmit` can add text (context injection) and is fast; whether it fires for a subagent's brief; subagent behaviour with `AGENTS.md`/`CLAUDE.md`.
8. User-level absolute deny `Read(//<abs>/pieces/clients/**)`: does it block a plain `claude` anywhere while the launcher (project settings only) is unaffected? (Needs the owner's consent to try on their own settings; use a throwaway `CLAUDE_CONFIG_DIR` first.)
Codex (each recorded with version and path; mark every finding `[R]` until you tested it):
9. Reads `AGENTS.md` (root and nested); skill folders at `.agents/skills`; `config.toml` profiles; `sandbox_mode`, `approval_policy`; MCP off; telemetry off.
10. Sandbox isolation: can a Codex session in room A read room B, run git against it, write outside the room? Run the same canary-room probe as for Claude.
11. Hooks: which events exist, feature flag, fail-open or closed; can a hook inject text per prompt; do subagents inherit `AGENTS.md`; headless use and its terms.
12. History and transcript locations, retention settings, how to purge.
Both:
13. The format and branding of the first client document (ask the owner; default branded PDF from a template).
14. Phase 0b (non-blocking): the Anthropic and OpenAI scripted-use terms questions drafted for the owner to send; the counsel list (DESIGN O-4).

## Out of scope
Fixing what fails (propose, do not implement).

## Deliverables
`spikes/NN-*.sh|py` scripts (kept, so results are reproducible), `docs/adr/0002..`, a one-page summary `docs/spikes-summary.md` listing PASS / FAIL / CANNOT-TEST per item, with the binary versions.

## Tests (write first)
Each spike script is its own test with an explicit expected outcome and exits non-zero on the unexpected one; the probe scripts use exact absolute paths and assert on tool-result text or `permission_denials`, never on model prose; model-driven checks repeat at least 3 times.

## Done when
Every item has a recorded result. Fails are escalated to the owner with a proposed design change. Items that cannot be tested (no Codex, no second machine) are marked `CANNOT-TEST` and their dependent specs marked `blocked` or `open-pieces-only`.

## Unknowns and risks
This spec exists because of them. Keep all spike runs inside synthetic fixtures.

## Status block
(fill at the end)
