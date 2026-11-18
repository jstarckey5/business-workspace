# Handoff: security only for client rooms; the repo is the whole business (DRAFT 1, 2026-11-18)

Written for: the implementer session. Owner decisions below are FINAL (the owner's words, 2026-11-18); do not re-argue them, do not ask Jake for approval, and do not add checks the owner did not ask for.

## 1. The owner's decisions (read first)
- **D-A. Security and checks apply to client rooms only** (`pieces/clients/<room>`, profile `room`). Everything else (free work at the root, the CRM, outreach, research, business work, any later venture) is open working context with no wall, no blocking hook and no permission friction.
- **D-B. The non-client protections are removed**: credential-folder denies (`~/.ssh`, `~/.config/gh`, Keychains, `~/.aws` and the rest of `CREDENTIAL_STORES`) outside rooms, the commit, merge and push secret scan outside the clients repo, and the wrong-GitHub-account refusal. (Assumption to keep unless the owner says otherwise: inside a room these stay as they are; nothing in this handoff weakens a room.)
- **D-C. The only approval either operator is needed for is `eng approve`, which opens the next phase of client work** (the package sign-off, build-ready and the like, plus `--consent` and `--sent`). Nothing else needs Jake or "the other operator": not `AGENTS.md`, policy, skills, machinery, lessons, notes or any merge. The implementer merges its own PRs once tests pass. Keep the `eng approve` verbs and the phase gates they open exactly as they are.
- **D-D. The CRM and outreach drafts are not locked.** They are ordinary folders.
- **D-E. Context shopping is active in every tab and covers every kind of work** (web and other research included), not only client rooms.
- **D-F. The always-loaded rulebook is generic.** Client rules live only in client folders, added on top when a client folder is made.
- **D-G. This repo is the whole business.** Client work is one layer on it.

## 2. What changes (one sentence each)
1. **Unlock the CRM and outreach (CR-21):** stop treating their folders as protected personal data (`b_prime` in `registry/pieces.yaml`, `b_prime_allowed` and the B' denies in `brain/policy/*.yaml` and `policy.py`), so every profile can read and write them.
2. **Security only in client rooms (CR-23):** `free`, `crm`, `drafting`, `research` and `admin` lose the `dontAsk` allowlist, the deny-by-name commands (`cat`, `ls`, `git`, `gh`, `git push` ...) and any blocking hook; only `room` keeps its rules.
3. **Remove the non-client protections (D-B):** delete the credential denies outside rooms, scope the `.githooks` scan to the clients repo only, and stop `bw-push` and the deny rules from refusing a push or `gh`; keep `bw-push` as an optional convenience, do not delete it.
4. **Free tabs can edit the whole repo:** remove the control-plane write denies (`CONTROL_PLANE`, `EXTRA_WRITE_DENY` in `policy.py`) outside rooms, so `brain/` lessons, notes, maps, lenses, skills, `specs/`, `docs/`, `design/` and `machinery/` are writable in a normal tab.
5. **Drop the second-person approval everywhere except `eng approve` (D-C):** remove the `Approved-by` rule from `prepush.py`, the admin-branch and `eng approve <review-branch>` requirement for control-plane changes, `expected_collaborators`, and the IV-N10 and "other operator approves" wording for lessons and platform changes in `AGENTS.md` and `design/DESIGN.md`; keep `eng approve` for phase gates, `--pack`, `--consent` and `--sent`.
6. **A plain tab is a normal tab:** a session not started by `eng open` is no longer "outside every guarantee", and the launcher is needed only to enter a client room.
7. **Context shopping in every tab (CR-22):** make `ctx` installed by `./setup.sh` (today `machinery/bin/ctx` is missing in this checkout), and make the prompt hook work in a plain tab by taking its universe from the working folder instead of the launcher's session record (`ctxhook.resolve_session`); this likely needs a committed or generated project `.claude/settings.json` with the hook, since hooks today exist only in the per-launch settings file.
8. **Index everything open:** the `free` index (`ctxcards.CLASSES`, `ctxindex.py`) must hold the brain, the CRM and outreach cards and the notes, so shopping has something to buy outside client rooms.
9. **More recipes (CR-22):** add everyday recipes beside the 6 in `machinery/templates/recipes/` (research a competitor, plan the week, price a project, write marketing content, research a topic on the web), each with triggers, needs and what to flag when missing.
10. **Slim the root `AGENTS.md` (CR-25):** keep only the generic rules (standing orders, output rules, escalation, a generic shopping rule, the piece map) and delete the 12 client invariants and client rules from it; resolve the "always maximum thoroughness" versus "free work is frictionless" tension in one line; drop the duplicate piece map from `CONTEXT.md` or the root file.
11. **Client rules live in the client folders (CR-25):** move the client invariants and client operating rules into the clients piece template (`machinery/templates/piece-agents.tmpl`) and the room template (`machinery/templates/room/`, nearly empty today), so `eng new <client>` bakes them into each new room on top of the generic files.
12. **Install the skills:** generate `.claude/skills` and `.agents/skills` at the root (`eng brain skills --write`) so the router and index skills actually load, or stop listing skills that are not installed.
13. **Reframe the docs (CR-24):** rewrite the `README.md`, `CONTEXT.md` and `design/DESIGN.md` openings so the repo is the whole business and client rooms are the special, sealed case.
14. **Stop hook:** keep it only inside client rooms; elsewhere there is no Stop hook.

## 3. Open questions for the owner (ask once, then proceed on the default)
- Resolved by the owner: the client package signatures and the other phase approvals stay, because they are `eng approve` (D-C).
- Room credential denies: default keep in rooms (see D-B).

## 4. How to work (repo rules that still apply)
- Tests first, then implement, then the full tiers on the tree: `./machinery/bin/eng test`, then `eng test --slow` (through `docs/build/limit-run.sh`; the Mac stays under 60% CPU). Cover happy path, edge cases, error paths and no-regression (the owner's standing rule).
- One branch and one PR per item group; merge your own PRs; push with `machinery/bin/bw-push` while it exists and only as `jstarckey5`; quote every path.
- Synthetic data only; never probe real credential folders; never touch a real client.
- Update `design/DESIGN.md` (draft 9), `specs/00-index.md`, `docs/hooks.md` and `AGENTS.md` in the same PR as the code; keep `AGENTS.md` within its budget (120 lines, 9,000 characters). Regenerate with `eng brain skills --write` and `eng repin` after changing `AGENTS.md`, policy, skills or `registry/pieces.yaml`.
- Not verified by the writer of this handoff: no test was run, no code was changed, and the effect of removing each guard on the existing tests (about 2,500 unit and 570 integration) was not measured. Grep each removed name across `tests/`, `docs/` and `specs/` before deleting it.
- Proposed order: 2 and 6, then 1, 3, 4, 5, then 10, 11, 12, then 7, 8, 9, then 13, 14.

Next: `./machinery/bin/eng test -k policy`
