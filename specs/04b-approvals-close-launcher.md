# Spec 04b: Approvals (terminal-only), close, launcher, hooks, doctor
**Depends on:** 04a, 01c. **Slice:** 1a.

## Goal
The remaining verbs, and human-act records only a person at a terminal can create.

## Design references
DESIGN 2.6, 4.1; blueprint 2, 3.4, 7, 8, 14.1; analysis 8.14, 8.15.

## In scope
- `eng approve` forms (`<review-branch>`, `--attest`, `--pack`, `--exception`): refuse if **any ancestor process is an agent binary**; challenge bound to `/dev/tty`; the human-act verbs live behind a separate wrapper that open and root profiles do not allow; `inputs_digest`; stale on input change. (Results of 01c item 5 decide the final detection.)
- `eng close` (`--checkpoint`, `--for-review`, `--trap`, `--away [--delegate]`): validates; factual handoff by script plus three human lines; commits; pushes to main if integrity checks pass else to `wip/<person>/<slug>`; unclosed-session detection; `--for-review` produces `review/<person>/<id>`.
- `eng open` launcher steps (blueprint 3.4): alias resolution **by script from the sealed registry as the human**, root behaviour (`--free`), bounded fetch, ancestry check, merge-pull, validate, preflight, drift warnings, `Next:` on every block; `eng doctor` (onboarding, weekly check, maintenance due, backup status, marker-per-hook proof, `gh` usernames).
- The five hooks per the blueprint with per-event crash policy (UserPromptSubmit warn-only; Stop exit 0 and a BLOCKED record; PostToolUse fence is built in 07a); pre-commit and pre-push (leak failures block even on wip; integrity failures block only main). Expected collaborator count is a per-machine setting.
- Hook inventory per agent with the owning spec.

## Tests (write first)
T4, T10a, T14a, T15 basics, W12 (two clones and two identities on one machine), **W16** (an agent session, including one holding a pty, cannot create an approval; environment clearing does not bypass), a failing check still pushes to `wip/`, a leak failure blocks even wip.

## Done when
A person can approve, an agent cannot; two simulated operators complete a close-and-open cycle.

## Unknowns and risks
Terminal-versus-agent detection (01c item 5); split into two PRs if large.

## Status block
(fill at the end)
