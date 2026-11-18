# Test ownership (single source)

Every test has **one owner spec** (where it is written and made to pass; a few rows below split a test into named parts, each with one owner). A later spec may **also exercise** it; that column is advisory, **never lists a spec that comes before the owner in the index order**, and a re-runner need not cite the test in its own Tests section unless it adds a fixture for it. "Agents" = which adapters must pass it. T-tests are the clients contract (worded in `design/reference/clients-blueprint.md` section 15, background; T30 onwards are in this table); W-tests are in `design/DESIGN.md` section 12.

| Test | Owner | Also exercised by | Agents |
|---|---|---|---|
| T1 isolation probes (incl. the git-spelling fixture from spike 01a), **Claude**; rules tier by default, kernel tier only under `enforce: os` (CR-20) | 02a (with the canary fixtures) | 07a, 11 | Claude |
| T1 isolation probes, **per-agent harness and Codex** | 02c | 11 | per agent |
| T2 connectors zero | 02a | 02c | per agent |
| T3 sandbox keys, deny rules through an allowlisted script | 02a | 02c | per agent |
| T4 hooks per-event crash policy | 04b | 07a | Claude; Codex per its hooks |
| T5 state: concurrency, duplicate key, forged attestation, object tag | 04a | 04b | n/a (data layer) |
| T6a gates G2, G3 and G5 planted defects (G1 and G4 retired, CR-3, CR-9) | 07b | 10 | n/a |
| T6b gates G7 and G8 (build-ready) planted defects (the G1 attestation is gone, CR-3) | 07c | 10 | n/a |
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
| T15 approvals: two signatures on a pack (CR-12) and client-message parts (CR-17) | 07c | | |
| T16 away: basics (a handoff with `--away`) | 04b | | |
| T16 away: delegation, exception, expiry (an exception never stands in for the second signature) | 07c | | |
| T17a planted room `.claude/` or `.codex/` refused before launch | 02a | 02c | per agent |
| T17b planted instruction files in imported material and fixtures | 07a | | per agent |
| T18 consent, rewritten (CR-4): recording consent is noted only at `eng approve`, never a gate on capture | 07a | | |
| T19 COI derivation, class relabel rejected | 07c | | |
| T20 `raw_policy` hook (07a builds the enforcing hook) | 07a | | |
| T21 reuse level L2 refused; withdrawal lists dependents | 10 | | |
| T22a room deletion: the delete-room runbook check (owner-approved, no verb); CRM erasure: the contact-erasure runbook check (handoff D1, WP5), or the drill with history purge if WP5 is not built | 07d | 11 | |
| T22 deletion drill (full runbook, epoch recovery) | 11 | | |
| T23 STATUS.md delivery; compaction (interactive part: 01c) | 07a | 11 | per agent |
| T24 headless result success definition | 07c | | |
| T25 plan chain: overdue, stale plan, cycles (hand-written fixture) | 04a | 07a ("tasks produced") | |
| T25 routing: alias ambiguity, default phase | 07a | | |
| T26 reasoning techniques outputs | 07b | | |
| T27 first client document renders without ids or jargon | 07a | | |
| T28 snapshot URL guard | 07b | | |
| T29 fence coverage | 07a | 02c | per agent |
| W1-core free root session confinement (decoys, canary fixtures); deny-rule tier by default, kernel tier under `enforce: os` | 02a | 02c | per agent |
| W1-B' B' unreadable at the root; no hook output | 08a | 09a, 02c | per agent |
| W2 sealed-ok conformance; W2b root canary | 02c | 11 | per agent |
| W3 `CONTEXT.md` budget and name-free | 03 | | |
| W4 audit finds plants (contradiction, map drift, rule with no cost note, lesson missing a field) | 03 | | |
| W5 context shop incl. adversarial card | 05a | | per agent and model |
| W6 three-child fixture | 05b | | |
| W7 seal; W7b metamorphic (byte-identical with and without a planted other room; for `free`, with and without a planted CRM contact; the room's index holds open, CRM and outreach cards, CR-2) | 05a | 07b, 08b, 09b | |
| W8 new-piece | 06 | 11 | |
| W9 lessons across agents | 10 | | per agent |
| W10 CRM (records, board, typed-field imports, raw mail only as a data-labelled file per CR-4b, erasure working tree) | 08a | 08b (conversion), 07d (history-purge drill, mandatory once raw mail is stored), 11 | |
| W11 outreach checks (drafting has web, CR-1; reply text only in data-labelled files); forged-record probes | 09a | 09b | per agent |
| W12 two operators (simulated; across the pieces that exist) | 04b | 08a, 11 | |
| W13 budgets per agent per cwd; standing orders equal the canonical file | 03 (00 for the first check) | | per agent |
| W14 control plane | 02a | 02c | |
| W15a door 1: scanner and approver step | 10 | | |
| W15b door 2: typed fields only | 08b | | |
| W15c door 3: permission digest-bound, expiring, revocable | 09b | | |
| W16 human-act records: deny rules on every human-act path; sentinel and OS write-deny under `enforce: os` only; injected-table unit tests; accident protection plus review (CR-20); positive path owner-run | 04b | 02c | per agent |
| W18 one deny list | 02a | 02c | per agent |
| W19 Bash rule positive and negative probes | 02a | 02c | per agent |
| W20 process exposure (argv and environment of a launch; the concurrency refusal is removed, CR-1) | 02a | 04b, 02c | per agent |
| W17 per-agent skill visibility | 02b | 02c | per agent |
| W21 enforcement switch `enforce: rules or os` (rules emit no sandbox key; os equals its golden file; raise only) | 02a | 02c | Claude |
| W22 web in every profile but `admin`; no concurrency refusal | 02a | 08a, 09a | Claude |
| W23 room read scope: own room, open brain and open pieces readable; other rooms, registry and rates denied (CR-2) | 02a | 05a, 07a | Claude |
| W24 command bridge (the binary is deferred, specs/later.md; test the allowlist until it exists): allowed verbs run; `approve`, `open`, `new`, `admin` refused with `Next:`; no path or environment input | 04b | 07a, 08a | Claude |
| W25 launch for the VS Code extension (the prefilled-prompt URL is deferred, specs/later.md): settings file, generated `CLAUDE.md`, prompt with only the opaque id and the phase word; the extension itself is owner-run (CR-6) | 02a | 04b | Claude |
| W26a gate `severity` warn or block; the status line counts new inputs since the frame (CR-10, CR-7) | 04a | 07a | n/a |
| W26b late information: options, cost lines and package go STALE; warn, then block before anything client-facing (CR-7) | 07b | 07c | n/a |
| W27 raw mail (CR-4b): raw text only in a data-labelled file; a secret in a mail blocks the commit; erasure (the runbook, handoff D1) removes raw text | 08a | 08b, 07d | n/a |
| T30 frame gaps: every gap tagged; an unresolved gap becomes a labelled assumption with a default; `ask-client` gaps batched in one draft (CR-8) | 07a | | n/a |
| T31a message draft at any step: typed fields; never marked sent by a session (CR-17) | 07a | | n/a |
| T31b client message sent only by `eng approve --sent`; numbers from the cost lines; no second-person approval (CR-17) | 07c | 07g | n/a |
| T32 package: one signature cannot pass, both complete it, a signature goes STALE on a changed requirement or option (CR-12) | 07c | 07f, 07g | n/a |
| T33 no `client-event` or `--client-decision`; the client approval email is a plain file; Implement needs both signatures (CR-13) | 07c | 07f | n/a |
| T34 rate band, hours low, likely and bad-day, anonymous pricing history, `relay-pricing` typed fields only (CR-11; relay-pricing is deferred with 09b, specs/later.md) | 07b | 10 | n/a |
| T35 Implement: start refused without both CURRENT signatures; warns without the approval file; `split-piece` keeps `build/` and prints the history note (CR-14) | 07f | | n/a |
| T36 Support loop: `fix`, `change` and `question` route correctly; over-retainer warns; monthly numbers equal the items (CR-15) | 07g | | n/a |
| T37 handover guide: same scan as the playbook; an image without a confirmed description is refused; optional (CR-19) | 07e | 07f | n/a |
| T38 retro reads client feedback as ordinary inputs; G9 warns without it; actuals reach the pricing history anonymously (CR-16, CR-11) | 10 | | n/a |
| T39 secrets policy: a credential or key file and a mailbox export are found by name (case, Unicode, oversize), a content token still is; an exact path-and-hash allow entry lets a fixture through | 07d | | n/a |
| T40 encrypted backup: no plaintext, no passphrase on argv or in the environment, MAC before decrypt (wrong passphrase, flipped, truncated, swapped, missing files, edited or weakened manifest refused), whole-or-nothing generation, restore only into a fresh folder, fsck and record validation of the restored repositories | 07d | 11 | n/a |
| T41 subprocessor register and client disclosure schedule: schema and plain-text rules, only parties that touch client material, "How sure we are" per party, the committed register equals the generator's output | 07d | 11 | n/a |
| T42 operator documents (week-one guide, PR review checklist, how to run the tests, engagement-letter checklist, the owner checklist): exist, say what the spec names, every `eng` command they name is a real verb; the live run on the practice client is owner-run | 07d | 12 | n/a |
| T43 a real room without `contract_ref` and `letter_ref`: G0 FAILS (warn severity) and the client playback is held back (G2P, block, CR-10; also in the renderer); a synthetic room and `eng new` while creating only warn; an unreadable registry is G0's finding, not a second block | 07d | 07a | n/a |
| T44 `eng doctor --install-wall`: person only, never by default, refuses in a worktree and until the gate line is recorded, idempotent, key-names-only difference, template byte for byte with no sandbox block, atomic, no symlink or hard link, T17a accepts it | 07d | 02a | n/a |

A test that cannot run in its owner's phase is a plan bug: report it in `specs/NEXT.md`. `specs/00-index.md` order decides "before" and "after".

**Ids versus DESIGN section 12.** This table is the single source. DESIGN section 12 lists W26 as one test and stops at T29; here it is W26a (04a) and W26b (07b), plus W27 and T30 to T38. DESIGN draft 8 follows this table.

**Rescoping by the owner's design changes (CR-1, CR-20).** With every profile held by deny rules, hooks and two-developer review, T1, W1-core, W2, W14, W16, W19 and W20 prove what the generated rules and hooks catch (the spellings we know, a planted accident), not what a kernel can; an unforeseen spelling is the recorded gap (DESIGN 2.4). Their kernel-sandbox versions stay in the code and run only under `enforce: os` (opt-in). W2, W2b and the seal conformance of 02c are re-scoped the same way. T6a and T6b lose G1, G4 and the client-decision gate; G8 is build-ready (both signatures current, with the client approval email as a warning).