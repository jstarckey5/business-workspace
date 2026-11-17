# PLAN: how to build Business Workspace, spec by spec

**You are the building session.** Read this file, then `design/DESIGN.md`, then `specs/00-index.md`. Build one spec at a time. `design/reference/` is the detailed specification and review log for the *clients* sub repo; the specs point into it by section and id. Where the design and the reference disagree, `design/DESIGN.md` section 14 decides.

## 1. What you are building (one paragraph)
A private main repo (`business-workspace`) holding a shared brain (skills, lenses, one lessons loop, memory notes, maps and an impact matrix, a neutral policy) and shared machinery (`eng`, record format, checks, audit, the context shop), plus three private sub repos under `pieces/`: `clients` (a sealed room per client), `business` (an in-house CRM) and `outreach` (prospect research, email drafts, marketing). It must work for Claude Code and OpenAI Codex, with **earned** guarantees: an agent may open a sealed room only after it passes the isolation tests on the exact build. Free work (a random research question) must be frictionless: safety is silent, workflow is optional.

## 2. Accounts, paths and the one rule about pushing
- **GitHub account: `jstarckey5` and only that account** (the owner's decision). Commit identity (repo-local, never global): name `jstarckey5`, email `jstarcke5@gmail.com` (the owner typed the email without the `5`; if an author looks wrong, ask before rewriting history). The machine has a second login, `jstarcke5`: **never push, create repos or share as `jstarcke5`.**
- **Method:** before any `git push` or `gh` call run `gh api user --jq .login` and stop unless it prints `jstarckey5`. Use plain commands (that account is already the active one); **never run `gh auth switch` or `gh auth setup-git`** and never edit global git config. Use a per-command `GH_TOKEN` only if you must.
- Repos (private): `business-workspace` (exists), `bw-clients`, `bw-business`, `bw-outreach`.
- **Working folder:** `~/Downloads/Business Workspace` (the main repo's clone; **the path contains a space**). Quote every path in every script, generated command, hook command, hooks path and sandbox list; an unquoted hook command silently never ran in testing. `eng doctor` proves each hook fires by writing a marker.
- **Where you work:** the root wall (once built) denies a *root* session `pieces/clients`. So build each repo from a session **started in that repo's own folder** (`pieces/clients`, `pieces/business`, `pieces/outreach`), and work on the main repo from the root. Cross-repo changes are two sessions. Do not weaken the wall to make your life easier.

## 3. Rules (binding)
1. **Specs in order.** Do not start a spec before its dependencies in `specs/00-index.md` are `done`. Do not build what is in no spec; write it in `specs/NEXT.md` and ask.
2. **Tests first**, from `specs/TESTS.md` (the single owner table). Write the failing test, watch it fail for the right reason, implement, run the whole suite. Cover happy path, edge cases, error paths, no-regression, planted defects.
3. **Test tiers.** Unit tests run on every commit. Integration tests run at the end of a spec. **Agent-driven tests** (they launch a real agent) run at the end of a spec and before a milestone, never on every commit, and use the **minimum number of headless calls**; count them and report the count. Interactive checks are done by the owner from `specs/01c`. If the owner objects to scripted headless use (O-3), switch those tests to the manual checklist.
4. **Settle unknowns by spike**, in writing (an ADR each). Anything tagged `[?]` **and every `[V]` your spec depends on** is verified on the pinned binary first (spec 01a, 01b). If a spike fails, stop and report; do not work around silently.
5. **Adversarial self-review before declaring done:** try to falsify your own claims; record what you did not verify, in the spec's status block.
6. **No real data, ever, in slices 1a and 1b**: no client data, contacts or credentials. Everything is synthetic. **Real client data is allowed only after the real-data gate (spec 07d) is `done`.**
7. **Ask before any outward or hard-to-reverse action** (see 4).
8. **Branches.** One branch per spec: `spec/NN-short-name`. Commit small, with clear messages. Run the unit suite and the pre-commit scan before every commit. Push the branch and open a PR into `main`, assigned to the owner. Never push to `main` directly after spec 00. The owner's merge is the approval during the build (a single account cannot approve its own PR, and the free plan has no branch protection, so this is a convention you keep); once the second operator is a collaborator, control-plane changes need a non-author `Approved-by`.
9. **Always-loaded text stays within budget:** `AGENTS.md` at most 120 lines and 9,000 characters; `CONTEXT.md` at most 6,000 characters (DESIGN 3.1). Measure with the budget script, not by eye.
10. **Agent neutrality:** nothing may depend on a Claude-only or Codex-only feature without a neutral fallback. Per-agent differences live in `brain/policy` adapters.
11. **Report honestly.** Every spec ends with its status block: done, tests passed (counts), what was not verified, surprises, design changes you propose. Never say "verified" for what you did not test.

## 4. What needs asking, and how
**Pre-authorised (no need to ask):** creating the three sub repos `bw-clients`, `bw-business`, `bw-outreach` under `jstarckey5` (private), `git push` of `spec/*` branches and opening PRs on the four repos, and writing inside `~/Downloads/Business Workspace`.
**Always ask first:** adding any collaborator or sharing, pushing to `main`, creating any other repo, installing software globally, editing the owner's own settings or `~/.claude`, `~/.codex`, `~/.config`, running anything that sends mail or messages, deleting anything outside the working folder, and any change that touches the second GitHub login.
**How to ask:** stop, state the one decision needed with your recommendation, and wait for the owner's reply in the session. Do not proceed on silence. Record the question in `specs/NEXT.md`.

## 5. The loop
```
read the spec -> list its tests (TESTS.md) -> write failing tests -> implement -> all tests pass
  -> adversarial self-review -> fill the status block + update specs/00-index.md -> commit
  -> push the branch -> open the PR -> STOP (do not start the next spec until the owner merges or says continue)
Report in detail only at the stop points listed in specs/00-index.md.
```

## 6. Prerequisites to check at the start of spec 00
macOS; Claude Code (record version, absolute path, sha256); OpenAI Codex CLI (record the same; if absent, ask the owner and mark the Codex specs `blocked`); `git`; `gh` logged in with the active account `jstarckey5`; one Python interpreter chosen in spec 00's decision list (the loader and schema validator are vendored; do not depend on `~/Library/Python`); `jq`. Record absolute paths and sha256 in the per-machine tool-versions file outside the repo.

## 7. Milestones
- **Slice 1a (thin spine, Claude-only):** specs 00, 01a, 01c, 01d, 02a, 04a, 04b, 07a, 08a, 09a. A practice client's notes become a `what-we-heard` document; a CRM board works for two operators (simulated with two clones and two identities); one sourced outreach draft that only a person can send. No real data. **Stop and report.**
- **Slice 1b:** 01b, 02b, 02c, 03, 05a, 06, 07d, plus the PDF renderer. **Stop and report.**
- **Slice 2:** 05b, 07b, 08b, 09b (stop rule: no slice 3 before one real client pack). **Slice 3:** 07c. **Slice 4:** 10. **Slice 5:** 11, 12.
If the owner wants a different first cut, only they change it (DESIGN O-9).

## 8. Done means
All specs `done`; `specs/TESTS.md` shows every test passing for each agent adapter not marked `open-pieces-only`; the audit script runs clean; status blocks honest; `design/DESIGN.md` updated to what was built (draft 6) with every `[?]` resolved or still listed as unverified; the final review (spec 12) dispositioned.
