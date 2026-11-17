# Spike summary: Codex local primitives (spec 01b, part A)

Binary: `/opt/homebrew/bin/codex`, `codex-cli 0.169.0`. Fixtures only (temp paths with a space, a throwaway HOME and CODEX_HOME, a FAKE auth decoy, a canary sealed repo). Assertions read `codex features list`, `codex debug prompt-input` and `codex sandbox` output; no agent session was started.
Model calls: 0 (the harness refuses every Codex verb that could start one; unit tested). Everything that needs a real session is owner-run: `docs/checklists/01b.md`, and listed in `cx20-needs-a-real-session`.

| Spike | Spec items | Verdict | Against DESIGN 5 | What |
|---|---|---|---|---|
| cx01-binary-facts | 1 | **PASS** | confirms | version, path, sha256 of the shim and of the native binary; what a fresh CODEX_HOME holds after local commands (no model call) |
| cx02-features | 5,10 | **PASS** | confirms | the feature list: hooks, multi_agent, multi_agent_v2, apps, plugins, browser_use, computer_use, remote_plugin, memories |
| cx03-nested-agents-md | 2 | **PASS** | confirms | nested-repo AGENTS.md discovery with a path that contains a space (debug prompt-input) |
| cx04-nested-skills | 2,6 | **PASS** | extends | which skills the model is offered from nested repos, plus the shipped bundled skills (debug prompt-input) |
| cx05-skill-invocation-policy | 6 | **PASS** | confirms | agents/openai.yaml allow_implicit_invocation false versus Claude's disable-model-invocation (debug prompt-input) |
| cx06-seatbelt-filesystem-deny | 4 | **PASS** | confirms | a `[permissions.<profile>.filesystem]` entry set to `none` refuses reads and writes under a local `codex sandbox` (no model) |
| cx07-credential-home | 1,12 | **PASS** | confirms | a fake auth file in the per-launch CODEX_HOME: readable under the default sandbox, denied by a profile with the home set to `none` |
| cx08-user-level-state | 1,12 | **PASS** | extends | user-level state a session inherits: AGENTS.md and skills in CODEX_HOME and in HOME/.agents (debug prompt-input) |
| cx09-project-config-trust | 3 | **PASS** | extends | is a project-level .codex/config.toml read? Only when that project is trusted in the user-level config |
| cx10-subagent-tools | 5,10 | **PASS** | contradicts | can the spawn and messaging tools be removed from the model-visible tool list? (debug prompt-input, five variants) |
| cx11-process-exposure | 13 | **PASS** | confirms | a command inside `codex sandbox` reads another process's argv and environment (sysctl KERN_PROCARGS2) |
| cx12-hook-events-in-binary | 5 | **PASS** | confirms | hook event names and the hook-trust machinery are present as strings in the native binary (weak, local evidence) |
| cx20-needs-a-real-session | 2,3,4,5,6,7,8,9,10,11,12,13 | **CANNOT-TEST** | not-applicable | every part of spec 01b that needs a real Codex session, mapped to the owner checklist (not run) |

Re-run: `python3.13 -I spikes/codex/run.py run all` then `python3.13 -I spikes/codex/run.py summary --write`. Re-run on any Codex binary change. Details and consequences: `docs/adr/0007-spike-codex-local.md`.
