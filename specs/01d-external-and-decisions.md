# Spec 01d: Day-one questions, external questions and owner decisions
**Depends on:** 00 (the questions themselves are asked before spec 00's code, PLAN 0). **Slice:** 1a. Items D1 to D10 **block the specs named**; everything else is non-blocking.

## Goal
Ask the owner everything the plan cannot decide itself, in one message, each with its default, and record the answers.

## Day-one questions (ask together; defaults apply if the owner says "use the defaults")
| # | Question | Default | Blocks |
|---|---|---|---|
| D1 | May I proceed (is the `ready-to-build` tag the owner's act)? | wait | everything |
| D2 | Spec 00 goes through a PR like every spec? | yes | 00 |
| D3 | May I create `~/.config/business-workspace` and `~/.local/state/business-workspace` (tests use overrides)? | yes | 00 `setup.sh` |
| D4 | Headless budget for spike 01a: how many scripted `claude -p` calls, and may they use the owner's subscription (O-3)? | at most 150; yes | 01a |
| D5 | Model and effort pin (O-7) | the model in use today, recorded as an id | 01a |
| D6 | Commit email for `jstarckey5` (O-13) | the GitHub no-reply address | 00 |
| D7 | Interpreter and loader: Homebrew Python 3.13; JSON loader in 1a, or name the PyYAML source, version and sha256 | 3.13; JSON | 00 |
| D8 | Sealed repo inside the tree (the owner's picture) or outside, e.g. `~/bw-sealed/clients` (reviewers recommend outside) (O-8) | in the tree until answered; both tested | 02a |
| D9 | Which binary and terminal builds (record path, version, sha) | whatever the owner started | 00 |
| D10 | When can the owner give time for the owner-run steps (01c, 04b, 07a recording-consent note at `eng approve`, 08a consent, 09a send)? | book windows per spec | 01c |

## In scope
- Draft (do not send) the external questions: Anthropic and OpenAI on scripted headless use on subscription plans (O-3), and the counsel list (O-4). Each states what it gates and the default if unanswered. Never call a mail or chat connector.
- Present the other open decisions with recommended defaults (O-1, O-2 (asked here once; 01c does not ask it again), O-5, O-6, O-10, O-11, O-12, O-14, O-9) and record all answers in `docs/decisions.md`.
- The GitHub facts: confirm the verified usernames, the free plan limits (no branch protection) and what stands in for approval during the build.

## Deliverables
`docs/external-questions.md`, `docs/decisions.md`.

## Tests (write first)
Each drafted question states what it gates and its default; the decisions file lists every open DESIGN item (O-1 to O-14) with its default; no question is marked sent.

## Done when
D1 to D10 answered or defaulted by the owner's word; the rest recorded as `awaiting owner` with defaults.

## Status block
**Status: done** (PR merged by the builder under the owner override of 2026-11-17).
- **Delivered:** `docs/decisions.md` (override recorded with date; D1 to D10 and O-1 to O-14 each with the default used; the limits the override does not lift; GitHub facts), `docs/external-questions.md` (10 drafted questions: 2 vendor, 8 counsel; each states what it gates and its default; none marked sent).
- **Tests:** 11 new unit tests (140 unit total) check: override and date present, every D and O item has a value, DESIGN section 13's O-1..O-14 all covered, every question has Gates / Default / Question lines, none marked sent.
- **GitHub facts verified read-only:** active `jstarckey5`, second login `jstarcke5` present and inactive, free plan has no branch protection (HTTP 403), builder's merge stands in for approval.
- **Observation:** the main repo already has a second collaborator (`JakePilly`), not added by the builder; proposed per-repo `expected_collaborators` in `specs/NEXT.md` (N-1).
- **Not verified:** the content of the vendor and counsel questions has had no legal or vendor review; they are drafts for the owner.
