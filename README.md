# Business Workspace

This repo is the whole business of Jacob and Jake, usable with Claude Code and OpenAI Codex interchangeably: free work at the root, marketing, outreach, an in-house CRM, research, client delivery and any venture added later. One main repo (the shared brain and machinery) plus private sub repos for each kind of work. Everything is open working context with no wall, except client rooms: a client room (`pieces/clients/<room>`) is the one special, sealed case, and the security and checks apply there. Context shopping is for every tab and every kind of work; the always-loaded rules are generic, and client rules live in the client folders. This is the intended design: some rules and walls built earlier for work outside client rooms are still being removed, so `specs/00-index.md` and `docs/progress.md` hold the current state.

**Status: BUILDING (started 2026-11-17).** The plan went through three independent review rounds. "Go" was the git tag `ready-to-build` plus the owner's word; a later owner override (see `docs/decisions.md`) lets the builder build specs 00 to 12 in one session. Live state: `docs/progress.md` and `specs/00-index.md`.

## Read in this order
1. `PLAN.md`: how the building session works (rules, loop, what needs asking).
2. `design/DESIGN.md`: the design (draft 8, one current text).
3. `specs/00-index.md`: the specs, order, status and capability ownership; `specs/TESTS.md` (test ownership) and `specs/formats.md` (worked examples).
4. `design/reference/`: background only: the blueprint and analysis for the clients sub repo (with a mapping README). `specs/later.md` lists what is deferred.

## Starting the building session (when the owner says go)
Open Claude Code (or Codex) in this folder and paste:

> Read README.md, PLAN.md (section 0 first: run the go check and stop if the tag is absent), design/DESIGN.md, then specs/00-index.md. You are the building session. After the day-one questions in specs/01d are answered, start with specs/00-foundations.md and follow PLAN.md exactly: tests first, one branch and pull request per spec (several PRs per spec when it says so), ask before any outward action, use only the GitHub account jstarckey5 (verify with gh api user --jq .login before every push; push through machinery/bw-push), quote every path (the folder name has a space), never probe real credential folders, report honestly, and stop at each stop point.

## Everyday commands
```
./setup.sh --yes            # once per clone/machine (checks gh account, writes per-machine config, hooks, identity)
./machinery/bin/eng doctor  # health check; proves the pre-commit hook fires; runs the unit tests
./machinery/bin/eng test --all   # unit + integration
machinery/bin/bw-push       # the only way to push (checks the GitHub account first)
```

## Layout
```
PLAN.md        how to build            design/        DESIGN.md + reference/
specs/         one file per spec       (the build creates brain/, machinery/, registry/, docs/, pieces/ ...)
```
