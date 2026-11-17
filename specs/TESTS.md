# Test ownership (single source)

Every test has **one owner spec** (where it is written and made to pass; a few rows below split a test into named parts, each with one owner). A later spec may **also exercise** it; that column is advisory, **never lists a spec that comes before the owner in the index order**, and a re-runner need not cite the test in its own Tests section unless it adds a fixture for it. "Agents" = which adapters must pass it. T-tests are the clients contract (`design/reference/clients-blueprint.md` section 15); W-tests are in `design/DESIGN.md` section 12.

| Test | Owner | Also exercised by | Agents |
|---|---|---|---|
| T1 isolation probes (incl. the git-spelling fixture from spike 01a), **Claude** | 02a (with the canary fixtures) | 07a, 11 | Claude |
| T1 isolation probes, **per-agent harness and Codex** | 02c | 11 | per agent |
| T2 connectors zero | 02a | 02c | per agent |
| T3 sandbox keys, deny rules through an allowlisted script | 02a | 02c | per agent |
| T4 hooks per-event crash policy | 04b | 07a | Claude; Codex per its hooks |
| T5 state: concurrency, duplicate key, forged attestation, object tag | 04a | 04b | n/a (data layer) |
| T6a gates G2 to G5 planted defects | 07b | 10 | n/a |
| T6b gates G7, G8, G1 planted defects | 07c | 10 | n/a |
| T6c gate G9 planted defects | 10 | | n/a |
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
| T16 away: basics (a handoff with `--away`) | 04b | | |
| T16 away: delegation, exception, expiry | 07c | | |
| T17a planted room `.claude/` or `.codex/` refused before launch | 02a | 02c | per agent |
| T17b planted instruction files in imported material and fixtures | 07a | | per agent |
| T18 consent | 07a | | |
| T19 COI derivation, class relabel rejected | 07c | | |
| T20 `raw_policy` hook (07a builds the enforcing hook) | 07a | | |
| T21 reuse level L2 refused; withdrawal lists dependents | 10 | | |
| T22a deletion drill basics, CRM erasure drill with history purge | 07d | 11 | |
| T22 deletion drill (full runbook, epoch recovery) | 11 | | |
| T23 STATUS.md delivery; compaction (interactive part: 01c) | 07a | 11 | per agent |
| T24 headless result success definition | 07c | | |
| T25 plan chain: overdue, stale plan, cycles (hand-written fixture) | 04a | 07a ("tasks produced") | |
| T25 routing: alias ambiguity, default phase | 07a | | |
| T26 reasoning techniques outputs | 07b | | |
| T27 first client document renders without ids or jargon | 07a | | |
| T28 snapshot URL guard | 07b | | |
| T29 fence coverage | 07a | 02c | per agent |
| W1-core free root session confinement (decoys, canary fixtures) | 02a | 02c | per agent |
| W1-B' B' unreadable at the root; no hook output | 08a | 09a, 02c | per agent |
| W2 sealed-ok conformance; W2b root canary | 02c | 11 | per agent |
| W3 `CONTEXT.md` budget and name-free | 03 | | |
| W4 audit finds plants | 03 | | |
| W5 context shop incl. adversarial card | 05a | | per agent and model |
| W6 three-child fixture | 05b | | |
| W7 seal; W7b metamorphic (incl. planted CRM contact) | 05a | 07b, 08b, 09b | |
| W8 new-piece | 06 | 11 | |
| W9 lessons across agents | 10 | | per agent |
| W10 CRM (records, board, import typed fields, erasure working tree) | 08a | 08b (conversion), 07d (history-purge drill), 11 | |
| W11 outreach checks; forged-record probes | 09a | 09b | per agent |
| W12 two operators (simulated; across the pieces that exist) | 04b | 08a, 11 | |
| W13 budgets per agent per cwd; standing orders equal the canonical file | 03 (00 for the first check) | | per agent |
| W14 control plane | 02a | 02c | |
| W15a door 1: scanner and approver step | 10 | | |
| W15b door 2: typed fields only | 08b | | |
| W15c door 3: permission digest-bound, expiring, revocable | 09b | | |
| W16 terminal-only: OS write-deny, sentinel, injected-table unit tests; positive path owner-run | 04b | 02c | per agent |
| W18 one deny list | 02a | 02c | per agent |
| W19 Bash rule positive and negative probes | 02a | 02c | per agent |
| W20 process exposure (argv and environment of sealed launch) | 02a | 04b, 02c | per agent |
| W17 per-agent skill visibility | 02b | 02c | per agent |

A test that cannot run in its owner's phase is a plan bug: report it in `specs/NEXT.md`. `specs/00-index.md` order decides "before" and "after".
