# Final report for the owner (2026-11-18)

Written for the owner, in plain language. Everything here comes from the merged tree (`origin/main` at `3334fa0`, PRs #14 to #80) and the documents named. All data was synthetic; no real client, contact, mailbox or credential folder was touched; nothing was sent; no collaborator was added.

## What was built
- **The workspace itself:** one main repo (brain, machinery, registry, docs) plus three private sub repos (`bw-clients` sealed, `bw-business` CRM, `bw-outreach`), set up by `./setup.sh`. The `eng` command runs everything: `open`, `new`, `status`, `close`, `approve`, `intake`, `doctor`, `repin`, `backup`, `brain`, `admin`.
- **The client path, step by step:** a client room (`eng new`), capture and frame in one step (07a), research and options with a price band and pricing history (07b), the attack panel, the package that both developers sign, and client messages that a person sends (07c). Implement and Support are deferred.
- **Safety where it matters:** every client room runs under deny rules, hooks and two-developer review. The `eng approve` family, page snapshots and repin no longer need a terminal (owner decision, 2026-11-18): an agent runs them on the owner's say-so and each verb prints what it records with its digest, so you read the record before you send anything (specs/NEXT.md N-NOTERM-1). Every client-facing number comes from the cost lines (IV-A4); every claim carries its class, range and "How sure we are" (IV-N15).
- **The rest of the business:** a minimal CRM (08a), outreach drafting that a person sends (09a), the context shop `ctx` and its everyday recipes, Codex support with local probes (WP6), the real-data gate documents, an encrypted backup with a restore drill, quarterly drills (11), and a brain with lessons, lenses and maps.

## What changed in the design
- **The lighten handoff (2026-11-18):** you approved D1 to D4 and Jake's approval for the work packages. Result: erasure and mail import are a runbook, not tooling; the plan-checking scripts and the context ledger are gone; every Claude profile became rules-only (the OS sandbox is opt-in, `enforce: os`); web is allowed in every profile but admin; a long list of specs is deferred (`specs/later.md`).
- **The client-only-security handoff:** security and checks apply to client rooms only. Free, CRM, outreach, research and admin tabs have no wall. Credential denies, control-plane write denies, the secret scan outside the clients repo and the wrong-account refusal are removed. Only `eng approve` needs a second person; the `Approved-by` rule and `expected_collaborators` are gone. `ctx` works in every tab; the root `AGENTS.md` is generic and the client rules live in the client folders; the root skills are committed.

## Test results
- Test functions on the tree: about 4,580 (unit 3,927; integration 623; agent 28). Each PR was run on its own tree before merge and was green; slow tier 60 at the last recorded run.
- COMBINED RUN (2026-11-18 night, one clean tree of main at 5bf4f63, after the no-terminal change; the three tiers in parallel through the CPU limiter): unit 3960 tests, 0 failures; integration 544 tests, 0 failures (52 skipped, the slow ones listed in tests/slow-tests.json); slow tier 74 tests, 0 failures. Not part of this run: the kernel and live-sandbox tests (BW_KERNEL_TESTS=1), the agent tier (it spends model calls), and any real Claude or Codex session. An earlier run of the same kind at 3334fa0 (before the no-terminal change) was unit 3952, integration 549, slow 74, all green.
- Not run by anyone: any real client, a real Codex session, a VS Code extension session, a real `claude -p` verifier or attack-panel call, a real push of a client room, a live plain-tab hook.
- Known test gaps: `T7` (client-name scan is a stub), `T20` (`raw_policy` not enforced), `W24` (bridge allowlist untested).

## Biggest risks and honest limits (full list: `docs/honest-limits.md`)
1. **No wall outside client rooms, by your decision.** A web page or email that tricks an open tab can read credential folders or edit `machinery/`. In a room the rules are accident protection, not a boundary (an unnamed recursive `grep` and run-time paths were not stopped in live checks).
2. **Nothing client-facing has been used for real.** The checklists are blank. The first real client pack (checklist 07b item 9) is the stop rule and the real test of the whole path.
3. **The verifier and the attack panel are untested with a real model call** (O-3, scripted use on a subscription plan, is unanswered). A page that says "answer true" can still fool the class-A verifier.
4. **The name scan is a stub:** a client name committed into the clients repo is not found by a real scan; the room naming rules and the other developer's review are the control.
5. **Approvals are accident protection, not a boundary:** an agent session can record an approval on the owner's say-so (no terminal lock any more). The second developer's reading of the record is the control. No push needs a second person.
6. **Context shopping in a plain tab** works only when the tab starts at the root or in a cloned open piece, and the hook was never seen live. The generated project `.claude/settings.json` shares a path with `eng doctor --install-wall`; merge them by hand when you install the wall.
7. **Codex:** usable for phases that need no `engctl`; room phases `options` and `price` need Claude. The room wall is OS-enforced and stronger than Claude's.
8. **The build is larger than estimated:** 84,924 lines (machinery 28,619, tests 56,305) against an estimate of about 29,500 for the machinery.
9. **Spec 12 is prepared, not done:** no fresh cold review on the merged tree, no release tag. (`design/DESIGN.md` was reconciled with the merged tree as draft 9; the lane 1 and lane 2 parts of it are to be verified after those PRs merge.)

## Your to-do list, in order
1. Delete `__pycache__` folders, then `eng repin`. 2. `eng brain skills --write` in the main checkout and each piece; commit. 3. `eng admin room-baseline` per room; commit; `eng close`. 4. `./setup.sh --no-clone`, then `eng doctor`. 5. Write `rates.yaml` in the sealed repo. 6. Work the checklists in `docs/checklists/`: 01c, 01b, 04b, 05a, 07a, 07b, 07c, 08a, 09a, 11, 12, WP6, 07d, CR-6 last. 7. First real `eng approve` flows (consent, domains, package signed by both of you, sent). 8. Decide O-3, then run the verifier and the panel on the practice client. 9. Send the vendor questions (`docs/external-questions.md`); get counsel to read the runbooks. 10. Write the real-data gate line in `docs/decisions.md`; only then `eng doctor --install-wall` and the first real client. (Details: `docs/progress.md`.)

## Open questions, with the defaults the build used
- Does the command bridge run `eng close` for a session? Default: no (an allowlist stands in).
- Consent note shape for a transcript (N-CR4-1, N-07a-R2); G2P blocking; late input holds back the playback; `meeting-prep` as an ordinary note (N-07a-R1 to R4). Defaults in `specs/NEXT.md`.
- 07b: the six cost lines and task classes, the 30-day price age limit, the default route after the frame. 07c: the twelve-month horizon, the three-reviewer roster, only class A backing a sentence, whole-file comparison of the proposal, the first-year wording.
- Should `free` and `admin` keep `Bash(*)`? Now moot outside rooms; the default is no friction.
- Raw-mail intake into the CRM: not built; paste or export into the room. Decide after first real use.
- Make the Codex gate stricter (require checklist items 1 and 4 recorded)? Default: local probes only.
- Phrase triggers and per-trigger weights for recipe routing (`specs/NEXT.md`, item 9 notes)? Default: single words, ties by id.
- Start plain tabs at the root or in a piece (group C)? Proposed; the hook reads only the launch folder's `.claude`.
