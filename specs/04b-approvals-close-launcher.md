# Spec 04b: Approvals (terminal-only), close, launcher, hooks, doctor
**Depends on:** 04a, 01c (item 5 result). **Slice:** 1a. PRs: (1) approve and the sentinel; (2) close and open; (3) hooks and doctor.

## Goal
The remaining verbs, and human-act records only a person at a terminal can create.

## Design references
DESIGN 2.6, 4.1; blueprint 2, 3.4, 7, 8, 14.1; analysis 8.14, 8.15.

## In scope
- `eng approve` forms (`<review-branch>`, `--attest`, `--pack`, `--exception`, **`--consent`**, **`--sent`**): the control is the OS write-deny of the record paths (02a); each verb also **refuses when it cannot read a path every model profile denies** (the sandbox sentinel) and, as accident protection only, when an ancestor process name is an agent binary (matched by process name, not by pinned path) and binds a challenge to `/dev/tty`; the human-presence factor per 01c item 5 / O-12 if adopted; the human-act verbs live behind a separate wrapper no model profile allows; `inputs_digest`; stale on input change. `--consent` and `--sent` write to `bw-business/consent/` and `bw-outreach/send-log/` (the pieces arrive in 08a and 09a; here they are tested against fixture repos). `eng admin repin` wraps 02a's script.
- `eng close` (`--checkpoint`, `--for-review`, `--trap`, `--away [--delegate]`): validates; factual handoff by script plus three human lines; commits; pushes to main if integrity checks pass else to `wip/<person>/<slug>`; unclosed-session detection; `--for-review` produces `review/<person>/<id>`.
- `eng open` launcher steps (blueprint 3.4): alias resolution **by script from the sealed registry as the human**, root behaviour (`--free`), bounded fetch, ancestry check, merge-pull, validate, preflight, drift warnings, `Next:` on every block; `eng doctor` (onboarding, weekly check, maintenance due, backup status, marker-per-hook proof, `gh` usernames).
- The **four** hooks built here per the blueprint with per-event crash policy (UserPromptSubmit warn-only; Stop exit 0 and a BLOCKED record; pre-commit; pre-push; the PostToolUse fence is built in 07a); pre-commit and pre-push (leak failures block even on wip; integrity failures block only main). Expected collaborator count is a per-machine setting.
- **Hook inventory** (`docs/hooks.md`): a table of event, agent, owning spec, crash policy and the marker `doctor` checks.

## Tests (write first)
T4, T10a (kill **only a recorded child pid**, never `pkill claude`), T14a (a **local bare remote** only), T15 basics, T16 basics, W12 (two clones, two identities, a local bare origin, separate `BW_*` dirs; the pre-push collaborator check skips GitHub-only calls for file remotes), **W16** (a sandboxed session, including one building its own pty, cannot write a record; the verb run inside a sandbox refuses; the ancestry check is unit-tested with an injected process table and not relied on), a failing check still pushes to `wip/`, a leak failure blocks even wip, **W20** re-run. **Owner-run** (`docs/checklists/04b.md`): the positive path of `eng approve` at a real terminal; `blocked: owner` until then. Room fixtures come from the 02a canary fixtures.

## Done when
A person can approve, an agent cannot; two simulated operators complete a close-and-open cycle.

## Unknowns and risks
Terminal-versus-agent detection is cosmetic (01a item 10); the OS write-deny carries it.

## Status block
(The overall block is written with PR 3. PR 1 and PR 2 add their own sections below; stacked branches `spec/04b-approvals-1` -> `-2` -> `-3`.)

### PR 1 status: approve and the sentinel (branch `spec/04b-approvals-1`)

**Done**
- `bwlib/sentinel.py` (hard-coded `sentinel` file in the per-machine config dir; exit 0 / 6 sandboxed / 7 cannot tell; fail closed; created once, 0600, by `eng setup-record`, so by `setup.sh`), `bwlib/procs.py` (process table with parent and name through `sysctl`, own-entry self-check, ancestry by process NAME, injected table in every test), `bwlib/terminal.py` (/dev/tty through TWO handles, exact typed challenge, one try), `bwlib/approvals.py` (gate/pack/exception/sign digests and CURRENT / STALE / ACTIVE / EXPIRED / RECORDED, recomputed on every read, `PACK_CHECKS` seam for 07b/07c), `bwlib/approve.py` (`eng approve` forms `<review-branch>`, `--attest`, `--pack`, `--exception --for`, `--consent`, `--sent`, and the no-argument listing; `eng admin repin`; order: sentinel, ancestry, validate, show digest, typed first-8-hex challenge, record), `records.create_human_act` (the one writer of human-act records: stamps id, created and provenance, validates before creating anything, refuses linked directories, atomic).
- `eng admin repin` wraps 02a's `pin.repin`; `eng repin` is the same guarded code path (no unguarded door). `pin.tty_confirm` fixed for Python 3.13 (it used `open('/dev/tty','r+')`, which raises `io.UnsupportedOperation` even with a terminal; `repin` therefore always reported "no terminal" to a person who had one).
- `eng setup-record` also writes the sentinel and the separate human-act wrapper `machinery/bin/eng-approve` (untracked; no profile allowlists it). STATUS.md shows an APPROVALS section (id, kind, typed subject, state; never the free text) and the board line shows `approvals stale N`.
- **Found and fixed (W16 caught it): the OS write-deny did not cover the real record directories.** 04a writes human-act records under `<room>/records/approvals` and `<room>/records/runs`; 02a's deny list named `<room>/approvals`, `client-events` and `runs`, so a room session could have forged `records/approvals/ap_xxxxxxxx.json`. `policy.human_act_dirs()` now derives the deny from `records.TYPES` (plus `records/client-events`, plus the legacy top-level names), with a test that every human-act record type's directory is write-denied for every profile that can reach it.
- `docs/checklists/04b.md` (owner-run: positive path of every form at a real terminal, a refusal under an agent, repin) and `spikes/owner/make_approve_world.py` (a throwaway world with its own config dir, practice room, CRM, outreach and a local bare origin).
- send-log gains an optional `inputs_digest` (the draft body at send time; `specs/formats.md` updated).

**Tests passed** (`python3.13 -I machinery/lib/bwlib/runner.py --all`): unit 939 (827 before), integration 172 (133 before); the five pre-existing failures on `main` remain (see Surprises), none new. Written first and watched fail for the right reason (import errors for the new modules; the policy test failed on the missing `records/approvals` deny). T15 basics (every form writes one stamped record bound to its inputs; stale on input change; a wrong or missing challenge, an agent ancestor, a missing sentinel and a missing terminal each write nothing; `--no-ff` merge with `Approved-by:` that binds the commit that was shown, refuses the author and a dirty tree), **W16**: `tests/integration/test_w16_writedeny.py` runs a Seatbelt profile generated from the real wall: the verb inside it refuses on the sentinel; an attacker that double-forks, `setsid`s and drives the verb through its own pty (the 40-line shape of ADR 0005) is refused by the sentinel; with a FORGED sentinel (so every cosmetic layer is satisfied) the OS write-deny alone stops the record; the same run without the write-deny writes it (non-vacuity); direct writes, rename-in, hardlink-in, symlink-in, mkdir-in, unlink and the record layer's own writer are all blocked; an ancestor-rename walk-around works without move-blocking rules and is refused with them. The ancestry check is unit-tested with an injected table only. Two-handle `/dev/tty` on a real pty on this interpreter, including a test that the old `r+` open really fails here.
- **Live, real sandbox (all 6 headless calls of my allowance, counter 121 to 127; the first iterations were spent finding out which command shapes a `dontAsk` session may run at all):** `tests/agent/test_w16_agent.py`, last edited after the final run so its final form is not itself re-run. Observed on Claude Code 2.1.287: `echo >`, `mv` into the denied folder and six interpreter-level attempts all fail with EPERM; the real sandbox refuses to rename an ancestor of the denied folder (the walk-around is closed); `pty.openpty()` fails inside the sandbox ("out of pty devices"); the verb run inside it exits 7.

**Not verified**
- The positive path at a real terminal (`docs/checklists/04b.md`): `built, awaiting owner verification`. The automated positive path drives the verb through a pty the test owns (which is exactly the attack, and shows the cosmetic layers do not stop it).
- The sentinel in the REAL sandbox is not established live: the session's environment has no `BW_CONFIG_DIR`, so the live verb looked at the default config directory, found no file there (ENOENT, exit 7) and refused; aiming it at the canary's denied directory needs an inline `BW_CONFIG_DIR=... python ...`, which a permission rule refused. The simulated sandbox proves the sentinel (EPERM); the real sandbox may answer ENOENT for a hidden path (the sentinel treats both as refusals).
- Human-presence factor (Touch ID or a second device): not built (O-12 default: write-deny plus sentinel only).
- `--pack`'s send-time re-checks (price age, G6 and G7 freshness) and the absent person's acknowledgement of an `--exception` are 07b and 07c; `PACK_CHECKS` is the seam.
- A merge made by `eng approve <review-branch>` is local: nothing is pushed (`bw-push` refuses `main` by design during the build).

**Surprises**
- The policy gap above (W16 found a real hole in 02a x 04a).
- `pin.tty_confirm` never worked on Python 3.13 (two-handle bug, ADR 0005 bug 1).
- Under `dontAsk` a `free` or `room` session is refused interpreters by a PERMISSION rule: `python` through a path containing `@` was refused even with an explicit allow rule, and a command beginning with an inline `VAR=value` was refused; a quoted command word is not auto-allowed either. Some earlier "blocked" probe results in the 02a agent tests (which count the word "denied" as blocked) may therefore have been permission refusals, not OS refusals: the agent-tier tests should assert on `rc=` or on the sandbox's own message.
- Five tests already fail on `main` since `register the three sub repos`: the committed `registry/pieces.yaml` now says `pending: false`, but fixtures that copy the repo have no sub repos cloned, so `pieces` defaults, the status board, setup and the doctor hook proof (the identifier scanner fails closed when the sealed repo is "missing") fail. They are not caused by 04b; they need fixtures that carry their own registry.

**Proposed design changes**
- DESIGN 2.6 and spec 02a: name the room human-act directories as `records/approvals`, `records/runs`, `records/client-events` (the deny list now derives from the record types).
- DESIGN 2.6 layer 2: a sandboxed shell may see a hidden path as missing (ENOENT) rather than denied (EPERM); the sentinel must treat both as refusals (it does) and the doctor must not suggest "run setup" to an agent session (it says so).
- The launcher's environment allowlist has no `BW_CONFIG_DIR`, so a session's verbs look at the default config directory; that is the right behaviour (the wall denies that path) and should be stated in 02a.
