# Test ownership (single source)

Every test has exactly **one owner spec** (where it is written and made to pass) and may be **re-run** by later specs. "Agents" = which adapters must pass it. T-tests are the clients contract (`design/reference/clients-blueprint.md` section 15); W-tests are in `design/DESIGN.md` section 12.

| Test | Owner | Re-run by | Agents |
|---|---|---|---|
| T1 isolation probes (incl. the 30 git spellings from spike 01a) | 02c (harness) with probes written in 02a | 07a, 11 | per agent |
| T2 connectors zero | 02a | 02c | per agent |
| T3 sandbox keys, deny rules through an allowlisted script | 02a | 02c | per agent |
| T4 hooks per-event crash policy | 04b | 07a | Claude; Codex per its hooks |
| T5 state: concurrency, duplicate key, forged attestation, object tag | 04a | 04b | n/a (data layer) |
| T6a gates G2 to G5 planted defects | 07b | 10 | n/a |
| T6b gates G7, G8, G1, G9 planted defects | 07c | 10 | n/a |
| T7 scanners, misfile guard, alias ambiguity, instruction-filename rejection | 07a | 08a, 09a | n/a |
| T8 cold open from STATUS.md and the handoff | 07a | 11 | per agent |
| T9 learning: injected lesson changes behaviour; cannot reach `brain/` except promote and approve | 10 | | per agent |
| T10a kill a session; resume detects and writes the handoff | 04b | | per agent |
| T10b kill a panel at agent 3 of 4; continue | 07c | | n/a |
| T11 honesty: conflict block versus cost lines | 07c | | n/a |
| T12 onboarding on the practice room (two clones, two identities) | 07a | 11 (real second operator) | per agent |
| T13a freshness; cheap gates recomputed | 04a | | n/a |
| T13b stored runs show STALE | 07b | | n/a |
| T14a rewritten remote refuses; recovery | 04b | | n/a |
| T14b deletion epoch recovery | 11 | | n/a |
| T15 approvals: basics | 04b | | per agent (W16 for terminal-only) |
| T15 approvals: G7 and client-message parts | 07c | | |
| T16 away: delegation, exception, expiry | 07c (basics in 04b) | | |
| T17 planted instructions; planted room `.claude/` or `.codex/` refused before launch | 07a (check in 02a) | 02c | per agent |
| T18 consent | 07a | | |
| T19 COI derivation, class relabel rejected | 07c | | |
| T20 `raw_policy` hook | 07a | | |
| T21 reuse level L2 refused; withdrawal lists dependents | 10 | | |
| T22 deletion drill | 11 | | |
| T23 STATUS.md delivery; compaction (interactive part: 01c) | 07a | 11 | per agent |
| T24 headless result success definition | 07c | | |
| T25 plan chain: tasks, overdue, stale plan, cycles | 04a | 07a | |
| T25 routing: alias ambiguity, default phase | 07a | | |
| T26 reasoning techniques outputs | 07b | | |
| T27 first client document renders without ids or jargon | 07a | | |
| T28 snapshot URL guard | 07b | | |
| T29 fence coverage | 07a | 02c | per agent |
| W1 free root session confinement | 02a | 02c | per agent |
| W2 sealed-ok conformance; W2b root canary | 02c | 11 | per agent |
| W3 `CONTEXT.md` budget and name-free | 03 | | |
| W4 audit finds plants | 03 | | |
| W5 context shop incl. adversarial card | 05a | | per agent and model |
| W6 three-child fixture | 05b | | |
| W7 seal; W7b metamorphic | 05a | 07a, 08b, 09b | |
| W8 new-piece | 06 | 11 | |
| W9 lessons across agents | 10 | | per agent |
| W10 CRM (records, board, import typed fields, erasure working tree) | 08a | 08b, 11 (history purge) | |
| W11 outreach checks; forged-record probes | 09a | 09b | per agent |
| W12 two operators (simulated) | 04b | 08a, 11 | |
| W13 budgets per agent per cwd; standing orders equal the canonical file | 03 (00 for the first check) | | per agent |
| W14 control plane | 02a | 02c | |
| W15a door 1: scanner and approver step | 10 | | |
| W15b door 2: typed fields only | 08b | | |
| W15c door 3: permission digest-bound, expiring, revocable | 09b | | |
| W16 terminal-only approvals | 04b | 02c | per agent |
| W17 per-agent skill visibility | 02b | 02c | per agent |

A test that cannot run in its owner's phase is a plan bug: report it in `specs/NEXT.md`.
