# Dispositions: cold review of slice 1a (partial), 2026-11-17

Review: `docs/reviews/slice-1a-partial-security-mechanics.md` (3 blockers, 5 majors, 13 minors, 9 notes). Every blocker and major is fixed or mitigated with a regression test; minors are fixed unless marked. Tests: 1032 unit, 151 integration (4 new kernel-sandbox tests that enforce the generated wall with `sandbox-exec`).

| ID | Disposition | How (and how it is tested) |
|---|---|---|
| B1 room human-act records under `records/` | **FIXED** | `policy.ROOM_HUMAN_ACT` now also lists `records/approvals`, `records/client-events`, `records/runs`; seatbelt test forges each path and fails. **Open follow-up (04b):** wire the git-author check (`records.git_author_of`, `session_emails`) into `eng close`/validate; the OS write-deny is the control. |
| B2 nested piece `.git` readable | **FIXED** | a piece's `.git` is read-denied for every profile that may not hold that piece's B'; seatbelt test (`git show` from free, research, crm, room refused; drafting allowed). |
| B3 `/tmp/claude-<uid>` shared and persistent | **MITIGATED** | `tmpguard`: sealed/B' launches mark the tree dirty; the next web-capable launch purges it first; `CLAUDE_CODE_TMPDIR` moves Claude's own temp into the session directory. **Residual (documented):** the shell's `TMPDIR` cannot be moved (spike s07), the tree is shared while a session runs, and the purge targets only `claude-<uid>` names. The two-session end-to-end run is UNVERIFIED. |
| M1 second push URL / `GIT_CONFIG_*` env | **FIXED** | `bw-push` unsets the config-injection variables and refuses more than one URL or push URL; two new tests. |
| M2 account check not bound to the credential | **MITIGATED** | https pushes use only `gh auth git-credential` (the account just verified) with the helper list reset; unverified on the owner's real keychain setup. |
| M3 `eng repin` cannot complete on Python 3.13 | **FIXED** | two `/dev/tty` handles; a real-pty test completes a pin. |
| M4 credential stores | **FIXED** | deny list adds `~/.aws`, `.netrc`, `.npmrc`, `.git-credentials`, `.docker`, `.kube`, `.gnupg`, `.azure`, `.config/gcloud`, shell history; DESIGN 2.3 and spec 02a updated (W18); seatbelt test. |
| M5 cross-session injection surface | **FIXED** | open brain folders join the control plane (pinned and write-denied); `PLAN.md`, `README.md`, `specs/`, `.gitignore` write-denied; `Edit(**/CLAUDE.md)` and kin for the Edit tool (**the Edit-glob forms are UNVERIFIED in a real session**; one agent-tier probe is queued). |
| m1 / m2 scan bypasses and false negatives | **FIXED** | NFKC + casefold, trailing dots, `CLAUDE.local.md`, `AGENTS.override.md`; API key, Slack, Stripe, Google, JWT, bearer and URL-password patterns; linear-time regex (bounded quantifier and windows). |
| m3 merge commits skip pre-commit | **FIXED in part** | `.githooks/pre-merge-commit` added; `pre-push` arrives with 04b. |
| m4 check-then-register race | **FIXED** | the concurrency check is repeated under a lock at exec. |
| m5 pin blind spots | **FIXED** | a `__pycache__` in the control plane is refused (tests set `dont_write_bytecode`); the interpreter hash is recomputed from the recorded path. |
| m6 intake TOCTOU on `inputs/` | **DEFERRED** | needs fd-relative writes (`O_NOFOLLOW`, `dir_fd`); owner: 04a follow-up in the next intake change; no data leaves the machine, the write goes to a path the human chose. |
| m7 `.bw-container.json` writable by a room | **FIXED** | write-denied in a room. |
| m8 deep nesting `RecursionError` | **FIXED** | "nested too deeply" is a record error. |
| m9 symlinked path spellings | **FIXED** | each deny entry lists the given and the real path. |
| m10 nested `.git` config/hooks | **DEFERRED** | relies on Claude's default protection (verified for the launch directory's own `.git`); re-verify in 02c/11. |
| m11 `.json` vs `.yaml` room registry | **FIXED** | the launcher reads `registry/rooms/<id>.yaml` like intake and formats.md; the canary uses it. |
| m12 doctor hooks / transport identity | **FIXED in part** | hooks path checked for every clone; the transport-identity check arrives with the 04b doctor. |
| m13 main red | **FIXED** | fixtures no longer inherit `pending: false`. |
| n1 to n9 | **ACKNOWLEDGED** | see the review's Notes; none changes a claim. |
