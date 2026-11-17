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
| D10 | When can the owner give time for the owner-run steps (01c, 04b, 07a G1, 08a consent, 09a send)? | book windows per spec | 01c |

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
(fill at the end)
