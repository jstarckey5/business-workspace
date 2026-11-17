# Business Workspace

The main frame for Jacob and Jake's work: client delivery, marketing, outreach, an in-house CRM, research and any venture added later, usable with Claude Code and OpenAI Codex interchangeably. One main repo (the shared brain and machinery) plus private sub repos for each kind of work. Everything is open working context except client information, which is sealed.

**Status: PLAN ONLY. Nothing is built yet.** The plan has been through three independent review rounds (88, then 96 findings) and been revised; **do not start building until the owner says "go"**. "Go" is the git tag `ready-to-build` on `main` (check with `git ls-remote --tags origin ready-to-build`; empty means stop) plus the owner telling you in the session. Then ask the day-one questions in `specs/01d` before any code.

## Read in this order
1. `PLAN.md`: how the building session works (rules, loop, what needs asking).
2. `design/DESIGN.md`: the design (draft 6, revised after three plan reviews).
3. `specs/00-index.md`: the specs, order, status and capability ownership; `specs/TESTS.md` (test ownership) and `specs/formats.md` (worked examples).
4. `design/reference/`: the detailed blueprint and analysis for the clients sub repo (with a mapping README).

## Starting the building session (when the owner says go)
Open Claude Code (or Codex) in this folder and paste:

> Read README.md, PLAN.md (section 0 first: run the go check and stop if the tag is absent), design/DESIGN.md, then specs/00-index.md. You are the building session. After the day-one questions in specs/01d are answered, start with specs/00-foundations.md and follow PLAN.md exactly: tests first, one branch and pull request per spec (several PRs per spec when it says so), ask before any outward action, use only the GitHub account jstarckey5 (verify with gh api user --jq .login before every push; push through machinery/bw-push), quote every path (the folder name has a space), never probe real credential folders, report honestly, and stop at each stop point.

## Layout
```
PLAN.md        how to build            design/        DESIGN.md + reference/
specs/         one file per spec       (the build creates brain/, machinery/, registry/, docs/, pieces/ ...)
```
