# Spec 01b: Spikes, Codex (exact build, real sessions)
**Depends on:** 00. **Slice:** 1b. If Codex is not installed, ask the owner and mark 01b, 02b, 02c-Codex `blocked`.

## Goal
Replace the local-primitive findings (`[V-local]`, Codex 0.169.0) with real agent-session results on the exact installed build; decide `sealed-ok` or `open-pieces-only`.

## In scope
1. Version, path, sha256; where config, skills, `AGENTS.md` and history live; **per-launch config home** and a credential strategy (so a sealed session does not inherit `~/.codex` `AGENTS.md`, skills, plugins or memories).
2. **Nested-repo discovery:** with the working directory inside `pieces/<x>/<room>`, which `AGENTS.md` and skills load? (`[V-local]`: only the nested repos' own.) Confirm with a real session; confirm each piece's own generated copy works.
3. Project-level `.codex/config.toml`: read or ignored? Per-launch flags as the fallback.
4. Filesystem deny: a profile marking the sealed path `none`; run the **T1 probes** and the **root probe (W2b)** through a real `codex exec` session, plus python, awk, script, symlink, `git -C`.
5. Hooks: events that exist and fire, trust hash, fail-open or closed, `UserPromptSubmit` text injection, per-prompt latency, whether hooks fire for a subagent's brief; `multi_agent` state; do subagents inherit `AGENTS.md`?
6. Skills: discovery path, model-visible list (`debug prompt-input`), `agents/openai.yaml` `allow_implicit_invocation: false`, the first-prompt form for a playbook.
7. History, session files and logs: location, off switch, purge; whether a free session can read them (the `denyRead` list).
8. pty and `write_stdin`: can an agent holding a pty answer a typed challenge from the terminal-only verbs? (feeds W16)
9. Headless use and the terms (OpenAI's wording; O-3).
10. **Zero tools:** the real session's tool list with `features.*=false`: are `spawn_agent`, `list_agents`, `send_message`, apps, plugins, computer use and browser gone? (`debug prompt-input` still shows them with the flags, locally.)
11. **Fence:** can a hook rewrite a tool result (T29 equivalent)? If not, Codex is `open-pieces-only` for good.
12. **Credential strategy:** a per-launch `CODEX_HOME` holding only auth and a minimal config, with that path denied to commands (`:minimal` base plus the home set to none) on the real session; a user-level `AGENTS.md` does not load.
13. Whether a sandboxed Codex command can read other processes' argument lists and environment (local test: yes) and what the launcher must therefore never put there (W20).

## Out of scope
Implementation.

## Deliverables / Tests / Done when
As spec 01a: scripts, ADRs, a PASS or FAIL per item, and a **verdict**: Codex `sealed-ok` (with the exact conditions) or `open-pieces-only` (the likely outcome; say what that means for Jake).

## Status block
**built, awaiting owner verification** (2026-11-17). Verdict for Codex: **`open-pieces-only`** (the default). Nothing here is `sealed-ok`, and nothing needing a real session was run.

- **Part A, local primitives, done with no model call** (O-3 and `docs/external-questions.md` Q-A2 are unanswered, so no Codex agent session is scripted): `spikes/codex/` (`run.py`, `spikes_local.py`, `lib/cxlab.py` with an argv guard that refuses every model-capable verb), results in `spikes/codex/results/`, summary in `docs/spikes-summary-codex.md`, ADR `docs/adr/0007-spike-codex-local.md` (ADR 0007). On Codex 0.169.0: 12 spikes PASS (their declared expectations held), 1 CANNOT-TEST (`cx20`, the 15 session-dependent rows). Against DESIGN section 5: eight confirm it, three extend it, and one contradicts it: `-c agents.enabled=false` removes the six spawn and messaging tools from the model-visible input (DESIGN says no local way was found); also new: four bundled skills are always model-visible, `$HOME/.agents/skills` survives a per-launch `CODEX_HOME`, project `.codex/config.toml` is read only when that exact path is trusted, and `:minimal` leaves `/tmp` writable.
- **Part B, owner-run, not run:** `docs/checklists/01b.md` (ten items, each `owner-run`, with exact commands, a prediction written before the recording table, the consequence for specs 02b and 02c, and owner time), the throwaway world builder `spikes/codex/make_world.py`, the inert hook `spikes/codex/hooks/hook_marker.py`, and `docs/checklists/OWNER-TODO-01b.md` (to be merged into `OWNER-TODO.md` by the lead). Item results decide the eight sealed-ok probes; any deferred item keeps Codex `open-pieces-only`.
- **Spec items:** 1, 2, 3, 4, 5, 6, 10, 12 and 13 have a local half (ADR 0007); every item of 2 to 13 that needs a session is in the checklist (item 9, the terms, is a reading task for the owner). Item 11 (the fence) is checklist item 1 only; if no hook can rewrite a tool result, Codex is `open-pieces-only` for good.
- **Tests:** `tests/unit/test_spike_codex_local.py` (guard, parsers, classification, committed results, hygiene), `tests/unit/test_checklist_01b.py` (checklist structure, world builder, hook script, spec status, ADR, owner TODO), `tests/integration/test_codex_local_live.py` (the spikes against the installed binary; skipped when it is absent).
