# Deferred: not building now (owner decision of 2026-11-18, `docs/handoff-lighten-workspace.md` WP0)
Principle (DESIGN 0.9 and 11): nothing is added back until a real failure cites it. These specs keep their files and their status blocks; their index rows read "deferred". Nothing below is deleted from the design history.

| Item | Why deferred | What replaces it for now |
|---|---|---|
| 05b context shop: subagents and metrics | the first-prompt basket and `ctx` are enough until a failure shows otherwise | none |
| 07e branded PDF renderer | HTML or Markdown first | the HTML and Markdown playback of 07a |
| 07f Implement and 07g Support loop | no real client has been through the process yet | markdown playbooks, written after one real client |
| 08b door 2, prospect conversion, follow-ups | not needed before the first real contact | manual steps |
| 09b door 3, pricing relay, outreach loop and marketing | same | manual steps |
| 10 learning metrics, ablation, `tested_on` expiry | measuring needs real use first | the lessons skeleton of spec 03 and the prompt-time injection of lessons |
| VS Code prefilled-prompt URL (CR-6) | keep `code <folder>`, the generated per-room settings and CLAUDE.md only | `code <folder>` |
| Command-bridge binary (CR-18) | a permission allowlist for `eng status`, `close` and `intake` by absolute path does the job | allowlist |
| Handover guide (CR-19), O-11 (separate macOS user), O-12 (Touch ID) | not needed before the first real client | none |

Not deferred: everything in the handoff's work packages WP1 to WP8 (rules-only Claude generator, removal of the concurrency refusal, removal of the plan-checking scripts, the context-shop ledger, the CRM erasure and mail-import tooling, Codex parity).

## Baseline (WP0)
The handoff asked for `eng test` and `eng audit` counts in the PR. Each merged PR was tested on its own tree before merge: the last full runs were unit 2,414 to 2,535 and integration 534 to 573 (5 skipped), 0 failures after each fix; `eng audit` has 0 fail. A single clean baseline of `main` is taken once the open PRs (#45 and the rooms-and-profiles rework) have merged, because the test queue is shared (CPU limit 60%).
