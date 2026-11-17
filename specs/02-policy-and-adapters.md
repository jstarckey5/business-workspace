# Spec 02: Neutral policy and the Claude and Codex adapters
**Depends on:** 01. **Slice:** 1.

## Goal
One neutral policy file per profile; adapters that turn it into Claude settings and flags or a Codex `config.toml` profile; the launch function; the skills exposure; conformance tests that decide what each agent is allowed to open.

## Design references
DESIGN sections 2, 5; blueprint 3.1 to 3.6 (launch function, profiles, flows, preflight), 7 (hooks).

## In scope
- `brain/policy/` schema and three profiles: `room` (sealed piece), `research` (web, typed brief only), `open` (open pieces and root free work), plus `admin`. Each profile lists reads, writes, tools, web, allowed commands (individually listed; no `bash -c`, no `-c` interpreters), env switches, deny rules (absolute `//` paths, generated per launch), sandbox keys, `.git` denyRead, per-launch connector check.
- Adapter `claude`: generates `--settings` JSON and the launch argv per the spike results (use the `=` form for variadic flags). Adapter `codex`: generates the `config.toml` profile and flags. Both produce the same *behavioural* guarantees or declare which they cannot give.
- Skills exposure: one source `brain/skills/`, exposed to `.claude/skills/` and `.agents/skills/` (symlink or generated copy; verify each agent loads them).
- `AGENTS.md` canonical, `CLAUDE.md` pointer (already from 00): verify both agents load the same text.
- Pre-launch checks: the room's whole `.claude/` (and `.codex/`) directory matches the template before any agent process starts; merged settings contain no `excludedCommands`, `network.allowedDomains`, `allowUnsandboxedCommands`; no extra PreToolUse hook can emit `allow`.
- Conformance harness: runs the isolation probes (blueprint T1 to T5, T7, T17 equivalents) against a **canary room** with synthetic content through an allowlisted probe script, per adapter; writes `agents.json` (per agent: `sealed-ok` or `open-pieces-only`, with versions).

## Out of scope
`eng` verbs (04), piece content.

## Deliverables
`brain/policy/*`, `machinery/bin/launch` (the one launch function), adapters, harness, `agents.json` (generated, gitignored), tests.

## Tests (write first)
Isolation probes per adapter: sibling-room read refused; all 30 git spellings fail; writes to protected paths refused through an allowlisted script given the path as an argument; planted `.claude/settings.json` refused before launch; zero connector tools on 20 launches; deny rules are absolute and cover other rooms, `library`-style read-only folders, `registry/`; a missing agent binary produces a clear error; the harness marks an adapter `open-pieces-only` when a probe fails (test with a deliberately weakened policy).

## Done when
Claude adapter passes the harness or the failures are reported; Codex adapter either passes or is recorded `open-pieces-only` with the exact failing probes; skills load in both.

## Unknowns and risks
Codex hook and sandbox behaviour (spike 01 items 9 to 12). Do not assume parity.

## Status block
(fill at the end)
