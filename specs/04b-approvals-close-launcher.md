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
(fill at the end)
