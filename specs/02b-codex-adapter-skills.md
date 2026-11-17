# Spec 02b: Codex adapter, skills generation, per-piece `AGENTS.md`
**Depends on:** 01b, 02a. **Slice:** 1b. `blocked` if Codex is absent.

## Goal
A Codex adapter that gives the same behaviours or declares which it cannot, per-agent skills, and a generated per-piece `AGENTS.md` and `CLAUDE.md`.

## In scope
- Codex adapter from the neutral policy: config profile with the filesystem deny, `sandbox_mode`, `approval_policy`, hooks where 01b passed, a per-launch config home with the credential strategy chosen in 01b.
- **Skills generated per agent** into `.claude/skills/` and `.agents/skills/` (copies, with the fields each agent needs, including `agents/openai.yaml` `allow_implicit_invocation: false` for explicit-only skills); playbooks and `new-piece` are explicit-only.
- **Each piece carries its own generated, hash-checked `AGENTS.md` and `CLAUDE.md`** (standing orders, the profile-correct router and shopping rule); a check regenerates and compares.
- The Codex first-prompt form for a playbook (from 01b).

## Tests (write first)
W17 (the model-visible skill list per agent equals the expected one; playbooks and `new-piece` are not model-invocable on either agent); a Codex session inside `pieces/clients/<room>` loads the room's own `AGENTS.md` with the standing orders and the shopping rule; the generated files equal their templates.

## Done when
Both adapters launch with their expected visible skills and always-loaded text, or the Codex gaps are recorded as `open-pieces-only` reasons.

## Status block
(fill at the end)
