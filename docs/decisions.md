# Decisions log

Single record of owner decisions, defaults applied and overrides. Newest entries at the bottom of each section. Resolved items from `specs/NEXT.md` move here.

## 1. Owner override (2026-11-17)
On **2026-11-17** the owner (account `jstarckey5`, the person running this session) issued an **OWNER OVERRIDE** in the session:
- It replaces PLAN.md rule 3.8's "stop after every spec", PLAN section 5's STOP step, and the stop points in `specs/00-index.md` for the rest of this build.
- The builder builds the **entire framework, specs 00 to 12, in one session** without waiting for the owner's merge or go-ahead between specs or slices.
- Defaults are applied for every day-one question (D1 to D10) and open item (O-1 to O-14) the owner has not answered. Each default used is listed below. The builder does not ask about anything that has a default.
- After each spec: open the PR, run the unit suite and the pre-commit scan, then the **builder merges it** (merge commit, not squash), deletes the branch, sets the index to `done` and continues. A single account cannot approve its own PR, so the builder's merge stands in for the owner's. Self-review and the test run are never skipped.
- At the end of every slice (1a, 1b, 2, 3, 4, 5) and before spec 12 an **independent cold review** with fresh subagents runs (security and mechanics, consistency, buildability); findings and dispositions go in `docs/reviews/`. Blockers and majors are fixed before the next slice.
- Anything needing the owner at a real terminal is **not skipped, faked or simulated**: it goes in `docs/checklists/OWNER-TODO.md`, the spec part is marked "built, awaiting owner verification", and the build continues with everything that does not depend on it.
- State survives compaction in `docs/progress.md`, `docs/decisions.md` and the index.
- **One final report** at the end (or when everything left is blocked on the owner); none between specs.

### Limits the override does NOT lift
No real client data, contacts, credentials or mailbox content anywhere (07d is built on fixtures; `eng doctor --install-wall` is the owner's command). No collaborator, no sharing, nothing on Jake's account; no repo other than `bw-clients`, `bw-business`, `bw-outreach` (private, PLAN 4 recipe). Never send mail or messages; no mail or chat connector calls; nothing outward except git pushes and PRs on the owner's four repos. No `~/.config` or `~/.local/state` directories beyond D3; no global installs; no edits to `~/.claude`, `~/.codex` or the owner's settings; never probe real credential folders (decoys under a throwaway `HOME`). Scripted headless agent calls stay within the D4 budget (150, raised to 200 and then 225 by the owner on 2026-11-17) and are counted in `docs/progress.md`; ask before exceeding. The "no slice 3 before one real client pack" rule cannot be met without real data: slices 3 to 5 are built on synthetic packs and everything depending on real-world validation is marked **unvalidated**. If a spike FAILS on something a spec depends on, or a design assumption proves false: record it, propose the design change in `specs/NEXT.md`, build what does not depend on it.

## 2. Day-one questions (specs/01d): answers or defaults used
The owner answered "begin building" without individual answers; the override of 2026-11-17 says to apply the defaults. **Every row below is a default applied, not an owner-stated choice, unless marked otherwise.**

| # | Decision | Value used | Source |
|---|---|---|---|
| D1 | Proceed (the `ready-to-build` tag is the owner's act) | Yes. Tag present at `b7be5ad` on `origin`; owner said "begin building" | owner |
| D2 | Spec 00 through a PR | Yes, three PRs | default |
| D3 | Create `~/.config/business-workspace` and `~/.local/state/business-workspace` | Yes (by `setup.sh`, mode 700); tests use `BW_CONFIG_DIR` and `BW_STATE_DIR` overrides in temp directories | default |
| D4 | Headless budget for spike 01a, use of the owner's subscription | At most 150 scripted `claude -p` calls, yes (counted in `docs/progress.md`). **Raised to 200, then 225, by the owner on 2026-11-17** (130 used at that point) | default, then owner |
| D5 | Model and effort pin | `claude-sonnet-5-5` (the model in use at build start, recorded as an id); effort left at the agent default and recorded by spike 01a | default |
| D6 | Commit email for `jstarckey5` | `301910805+jstarckey5@users.noreply.github.com` (id from `gh api user --jq .id`) | default |
| D7 | Interpreter and loader | Homebrew Python 3.13 (`/opt/homebrew/bin/python3.13`, 3.13.13 at build start); JSON loader in slice 1a, no YAML | default |
| D8 | Sealed repo location (O-8) | **In the tree** (`pieces/clients`) until answered; both locations tested in 02a and 07a | default |
| D9 | Binary and terminal that builds | Claude Code 2.1.287 at `/opt/homebrew/bin/claude` (VS Code extension session; fine for building, unsupported for sealed rooms); Codex 0.169.0 at `/opt/homebrew/bin/codex`; sha256 recorded by `setup.sh` in the per-machine tools file | default |
| D10 | Owner time for owner-run steps | Not available during the build: every owner-run step goes to `docs/checklists/OWNER-TODO.md` and the spec part is "built, awaiting owner verification" | override |

## 3. Open design items (DESIGN section 13): defaults used
| # | Item | Default used |
|---|---|---|
| O-1 | Engagement-content versus business-fact line | Stricter: a client's existence and status are door-2 data, not open context. `awaiting owner` |
| O-2 | Format and branding of the first client document | HTML or Markdown in slice 1a; branded PDF from a template in 07e. `awaiting owner` (branding choices) |
| O-3 | Anthropic and OpenAI answers on scripted use on subscription plans | Not answered. Headless tests are minimal, counted, and replaced by a manual checklist if the owner objects. Questions drafted in `docs/external-questions.md`, **never sent** |
| O-4 | Counsel list | Drafted in `docs/external-questions.md`, never sent. `awaiting owner` |
| O-5 | `eng doctor --fix` may add the user-level absolute deny | **Off.** Not built beyond the offer until tested and consented |
| O-6 | Optional solo platform fix | **Off** |
| O-7 | Per-agent model and effort pins | Model in use at build start as an id (see D5) |
| O-8 | Sealed repo inside or outside the tree | Inside (the owner's picture) until answered; both tested. Reviewers recommend outside. `awaiting owner` |
| O-9 | Is slice 1a the right first cut | Yes (as PLAN 7) |
| O-10 | The CRM never holds a client; conversion is a terminal move | Yes |
| O-11 | Sealed sessions as a separate macOS user | Spike only; until decided a **documented residual risk**; decision needed before real data. `awaiting owner` |
| O-12 | Human-presence factor (Touch ID or second device) | Default: sandbox write-deny plus sentinel only. Spike is an owner-run step (OWNER-TODO) |
| O-13 | Commit email | The account's GitHub no-reply address (see D6) |
| O-14 | Headless-call budget for spike 01a | At most 150 |

## 4. Other decisions made while building
(Appended by the builder as they arise; each cites the spec.)

## 5. GitHub facts (verified read-only on 2026-11-17)
- Accounts logged in on this machine (from `gh auth status`, tokens never printed): `jstarckey5` (active, the owner's account for this project) and `jstarcke5` (inactive; **never push, create repos or share as `jstarcke5`**). This project only ever acts as `jstarckey5`; `bw-push` and `setup.sh` re-check the active account before every write or push and never run `gh auth switch`.
- `business-workspace` is private, owned by `jstarckey5`. **Free-plan limits:** branch protection is unavailable on a private repo on the free plan (`GET .../branches/main/protection` answers 403 "Upgrade to GitHub Pro or make this repository public"), so "no pushes to main" is a convention the builder keeps, not a server rule. A single account cannot approve its own pull request, so during the build **the builder's merge (owner override of 2026-11-17) stands in for approval**; once a second operator is a collaborator, control-plane changes need a non-author `Approved-by` (DESIGN 2.5).
- **Observed, not caused by the builder:** the main repo already lists a second collaborator (`JakePilly`) besides `jstarckey5`. The builder added no collaborator and will not. Consequence: the single per-machine `expected_collaborators` value (default 1) cannot describe this; proposed in `specs/NEXT.md` to make it per repo (main repo 2, new sub repos 1 until the owner shares them).

## 6. Environment change during the build (2026-11-17)
The builder's Bash tool (and the parallel authors') became sandboxed mid-session: `gh` TLS verification fails, writes to `~/.local/state/business-workspace`, `~/.config/business-workspace` and `.claude/settings.json` are refused, `/bin/ps` is not executable. Decisions taken: (1) **no workaround**: no direct `git push` (it would skip `bw-push`'s account check), no hand-edited counter, no unsandboxed shell; (2) work continues **locally** on `build/queued-*` branches, merged with merge commits (built with `git commit-tree` so the working tree never touches the write-denied `.claude/settings.json`); (3) the process table moved from `ps` to `sysctl` (one format everywhere; ps was not needed); (4) everything that needs the network, the state dir or the counter is queued in `docs/checklists/OWNER-TODO.md` section 0.

### 6.1 Resolved (2026-11-17, on the owner's "go")
The cause of section 6 was the builder's own mistake: spec 02a PR2 added a committed `.claude/settings.json` (the generic wall template: sandbox on, `dontAsk`) to the builder's OWN folder, and the editor session applied it to the build shell and the subagents. That contradicts PLAN 2a (the wall is not installed on the builder's folder during the build). The file was removed (after the owner confirmed it is project-level, not global, and affects only this repo), the template stays in `machinery/templates/claude-project-settings.json`, `.claude/settings.json` is gitignored here, and `eng doctor --install-wall` installs it after the real-data gate. Queued local work is pushed through `bw-push` as one PR.

## 7. Changes made while building (after the owner's return, 2026-11-17)
- **Parallel authors:** the cap of 4 subagents was raised to 6 by the owner. Reason: speed. Merge conflicts rise with more authors, so authors get separate files per round.
- **Headless cap:** 150 raised to 200 and then 225 by the owner (see D4). 130 used at that point.
- **Expected collaborators (N-1 answered by the owner):** the main repo has two collaborators (expected, may grow). The per-machine tools file now holds `expected_collaborators = {"business-workspace": 2, "*": 1}`. Consequence to know: with 2 expected on the main repo the pre-push hook requires an `Approved-by: <registered person other than the author>` on any commit pushed to main that changes the control plane (DESIGN 2.5). Builder merges happen on GitHub (feature branches pushed through `bw-push`), so they are not affected; the owner's direct pushes to main of control-plane files are.
- **Merge procedure:** each PR is tested on its own tree (`eng.py` of that worktree, unit and integration as two parallel processes) and again after merging main into it; stacked PRs are merged as one tested tree through the top PR (retargeted to main), and the lower PRs are closed as contained in it.
- **Process slip, recorded:** a merged branch (`spec/08a-2-import-erasure`) was deleted on the remote with a plain `git push --delete`, not through `bw-push` (account verified as jstarckey5 first). No content was pushed. Deletion of merged branches goes through `gh pr merge --delete-branch` from now on.

