# Spec 01a: Spikes, Claude Code (agent-run)
**Depends on:** 00. **Slice:** 1a. Nothing below is built on until its ADR says PASS.

## Goal
Re-verify, on the pinned Claude Code binary, every `[V]` the build depends on, and settle every `[?]`, each as a script plus an ADR.

## Design references
DESIGN 2, 5, 6.9, 10; reference blueprint 3.1 to 3.6, 16 (Phase 0a); analysis 10.5, 10.6, 12.1.

## In scope
1. Launch flags on the exact binary (version, path, sha256): `--setting-sources project`, `--settings`, `--strict-mcp-config`, `--tools=`, `--add-dir=` (the `=` form), `--append-system-prompt-file`; per-launch connector count (zero `mcp__` tools) over 20 launches.
2. Sandbox: the real-home read profile with both read flags using a probe script; the room-only **write** boundary; precise `denyRead` including `<repo>/.git`, `~/.claude`, `~/.codex`, `~/.config/gh`, `~/.ssh`; whether `denyRead` of the sealed repo defeats `python3`, `awk`, an allowlisted script, a symlink and `git -C`.
3. **Author and commit the list of the 30 git spellings** (19 stopped by the string rule, 9 that ran git, plus others) as a fixture; both layers against it.
4. Hooks: missing, crashing, timeout, allow-then-fail, a second allow-printing hook, `acceptEdits`; whether a hook allow overrides the outside-the-room write refusal; a hook with a **path containing a space**; decide whether a path guard is needed (default none).
5. A planted `.claude/settings.json` runs at launch; the pre-launch directory check refuses it before any `claude` process starts.
6. `UserPromptSubmit` text injection works, its latency, whether it fires for a subagent's brief; subagent behaviour with `AGENTS.md`/`CLAUDE.md`; text injected by the hook: obeyed unlabelled, not obeyed when nonce-fenced (re-measure on the pinned model).
7. Where history and transcripts live and how to purge; `CLAUDE_CODE_SKIP_PROMPT_HISTORY`; `CLAUDE_CODE_TMPDIR`; `cleanupPeriodDays` scope; auto-memory off; the sandbox write allowance for in-session scripts (expected: none).
8. The fence: `updatedToolOutput` for text; PDF, image, notebook and `Grep` shapes unfenced.
9. Read-only child agent for sealed fan-out: no Bash, no write, no web, ids-only brief: do T1 to T4 hold for a child?
10. A single timing and token baseline for `ctx`-style hook injection.

## Out of scope
Fixing what fails (propose, do not implement); interactive items (01c).

## Deliverables
`spikes/claude/*` scripts kept and rerunnable, ADRs, `docs/spikes-summary.md` with PASS, FAIL or CANNOT-TEST per item and the versions.

## Tests (write first)
Each spike script is its own test with an explicit expected outcome; probe scripts use exact absolute paths and assert on tool-result text or `permission_denials`, never model prose; model-driven checks repeat at least 3 times; headless calls are counted and reported (PLAN rule 3).

## Done when
Every item has a recorded result; fails are escalated with a proposed design change; the consequences of a FAIL (blocked or reduced scope) are written next to it.

## Unknowns and risks
This spec exists because of them. Synthetic fixtures only.

## Status block
(fill at the end)
