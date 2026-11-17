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

## Out of scope
Implementation.

## Deliverables / Tests / Done when
As spec 01a: scripts, ADRs, a PASS or FAIL per item, and a **verdict**: Codex `sealed-ok` (with the exact conditions) or `open-pieces-only` (the likely outcome; say what that means for Jake).

## Status block
(fill at the end)
