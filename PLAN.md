# PLAN: how to build Business Workspace, spec by spec

**You are the building session.** Read this file first, then `design/DESIGN.md`, then `specs/00-index.md`. Build one spec at a time. The reference documents `design/reference/clients-blueprint.md` and `design/reference/clients-analysis.md` are the detailed specification and review log for the *clients* sub repo; the specs point into them by section and by behaviour id.

## 1. What you are building (one paragraph)
A private main repo (`business-workspace`) holding a shared brain (skills, lenses, one lessons loop, memory notes, maps and an impact matrix, a neutral policy) and shared machinery (`eng`, record format, checks, audit, the context shop), plus three private sub repos under `pieces/`: `clients` (a sealed room per client), `business` (an in-house CRM) and `outreach` (prospect research, email drafts, marketing). It must work identically for Claude Code and OpenAI Codex, and it must make free work (a random research question) frictionless: safety is silent, workflow is optional.

## 2. Who and what
- Operators: Jacob and Jake. Owner account for the repos: the GitHub account **`jstarckey5` and only that account** (the owner's decision; commit identity name `jstarckey5`, email `jstarcke5@gmail.com`, the identity already used on that account's earlier commits; the owner wrote the email without the `5`, so if a commit author looks wrong, ask before rewriting history). The machine also has a second login, `jstarcke5`: **never push, create repos or share anything as `jstarcke5`.** Before every push run `gh auth status` and confirm the active account is `jstarckey5`; set the repo-local git identity (never the global work identity). Share with Jake's account only when the owner says so.
- Repo names (private): `business-workspace`, `bw-clients`, `bw-business`, `bw-outreach`.
- The working folder is `~/Downloads/Business Workspace` (the main repo's clone). Sub repos are cloned into `pieces/` there and are gitignored by the main repo.

## 3. Rules for the building session (binding)
1. **Specs, in order.** Do not start a spec before its dependencies are `done` in `specs/00-index.md`. Do not build anything not in a spec. If you think something is missing, write it in `specs/NEXT.md` and ask; do not improvise scope.
2. **Tests first.** For every spec: write the failing tests from its acceptance list, watch them fail for the right reason, implement, watch them pass, then run the whole suite. No test, no done. Cover the happy path, edge cases, error paths, and no-regression. Planted-defect cases are part of the tests.
3. **Settle unknowns by spike, in writing.** Anything tagged `[?]` in the design is verified by a spike (spec 01) that ends in a written pass or fail recorded as an ADR in `docs/adr/`. Do not build on a `[?]` until its ADR says pass; if it says fail, stop and report, do not work around silently.
4. **Adversarial self-review before declaring done** (the owner's standing orders, quoted in `design/DESIGN.md` section 0): for each spec, try to falsify your own claims, name what you did not verify, and record both in the spec's `status` block.
5. **Never use real client data, real contacts or real credentials.** Everything is synthetic fixtures. No secrets in any repo. A pre-commit secret and identifier scan is installed by spec 00 and must pass.
6. **Ask before any outward or hard-to-reverse action:** creating a GitHub repo, pushing to a remote, adding a collaborator, installing software globally, editing the user's own settings or `~/.claude` / `~/.codex`, sending any message or email, deleting anything outside the working folder. The main repo `business-workspace` already exists (the owner's planner created it). The owner has pre-authorised exactly one more thing in advance: creating and pushing the three private sub repos named above (`bw-clients`, `bw-business`, `bw-outreach`) under the same account, once the new-piece machinery in spec 06 is ready to do it. Everything else: ask.
7. **Branches and commits.** One branch per spec: `spec/NN-short-name`. Commit small and often with clear messages. Run the full suite and the pre-commit scan before every commit. Push the branch and open a pull request into `main` (assign it to the owner) at the end of each spec; the owner reviews and merges. Never push to `main` directly after spec 00.
8. **Keep always-loaded text small.** `AGENTS.md` must stay near 120 lines. Any rule you add carries a cost note and tags, per the lessons schema. Measure with the agent's own context report; fail the spec if the budget is exceeded.
9. **Agent neutrality.** Nothing you build may depend on a Claude-only or Codex-only feature without a neutral fallback. Tools, flags and file locations that differ go in `brain/policy/` adapters, never in shared logic.
10. **Report honestly.** Each spec ends with a status block: what is done, what tests pass (with counts), what was not verified, what surprised you, what you would change in the design. Do not claim "verified" for anything you did not test.

## 4. The spec-by-spec loop
```
 read the spec  ->  list its tests  ->  write failing tests  ->  implement  ->  all tests pass
   ->  adversarial self-review (what could still be wrong?)  ->  update the spec's status block and
   specs/00-index.md  ->  commit  ->  push branch  ->  open PR  ->  stop and report; do not start the next spec
        until the owner has merged (or said go)
```

## 5. Prerequisites to check at the start of spec 00
macOS with Claude Code (record version and path), OpenAI Codex CLI installed (record version and path; if absent, ask the owner whether to proceed Claude-only and mark Codex specs `blocked`), `git`, `gh` logged in as the owner account, a pinned Python (choose one; vendor the loader, do not depend on `~/Library/Python`), `jq`. Record absolute paths and sha256 in the per-machine tool-versions file (outside the repo).

## 6. Order and dependencies (see `specs/00-index.md` for status)
```
00 foundations -> 01 spikes -> 02 policy and adapters -> 03 brain -> 04 machinery -> 05 context shop
                                                              \-> 06 new-piece skill
 04 -> 07 clients (7a..7e) ; 04 -> 08 business ; 04+08 -> 09 outreach
 03+05+07..09 -> 10 learning across agents -> 11 hardening and ops -> 12 final review and finalisation
```
**The first milestone ("slice 1, the spine")** is specs 00 to 06 plus 07a, 08a and 09a: the smallest version of every piece, ending with a branded "what we heard" document from a practice client, a CRM board, and one sourced outreach draft that only a person can send. **Stop after slice 1 and report to the owner.** Slices 2 to 5 proceed only on the owner's go.

## 7. Done means
All specs `done`; the W-series and the clients tests (T1 to T29) pass for each agent adapter that is not marked `open-pieces-only`; the audit script runs clean; the status blocks are honest; `design/DESIGN.md` is updated to what was actually built (draft 5), with every `[?]` resolved or still listed as unverified; a final cold review (spec 12) has been run and its findings dispositioned.
