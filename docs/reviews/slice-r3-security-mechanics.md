# Cold review round 3 (security and mechanics): everything merged since #41 (2026-11-18)
Reviewer: an independent read-only subagent on main at the merge of #58 (rules-only generator). Repro scripts were kept in `/private/tmp/bw-review3/` (gen.py, matcher.py, consent1.py, vol1.py, out1.py, dos1.py, golden1.py) and are not in the repo. **0 blockers, 5 majors, 6 minors.** CONFIRMED = run, or fixed by the code as read; PLAUSIBLE = needs a live Claude session.

## Major
| ID | Finding | Status | Disposition |
|---|---|---|---|
| M1 | A free or admin session can `git push` (main too), `gh pr merge`, `gh api` with the person's token; the old sandbox denied the credential reads and no rule or hook now ties pushes to `bw-push` (pre-push main check is off at one collaborator). CONFIRMED by rule listing | open | fix with the rooms-and-profiles author: deny `git push`, `gh` in free and admin; pre-push refuses `refs/heads/main` without the `bw-push` marker |
| M2 | The author-identity layer (DESIGN 2.6 layer 3) is blind to the normal flow: a session-written record is untracked and `eng close` commits it under the person. CONFIRMED | accepted limit | CR-20 makes human-act records accident protection plus second-developer review; DESIGN 2.6 corrected. A per-machine digest ledger was rejected: it would flag the second operator's pulled records |
| M3 | The send gate (`outreach.lenient_consent`) is less fail-safe than the CRM consent view (three cases leave a draft `ready` while the CRM says `unknown`). CONFIRMED by run | open | fix with the outreach author: reuse `crm.lenient_suppressions` and `consent_states` |
| M4 | Bash path rules are absolute substrings but free and admin work from the repo root: relative spellings (`grep -r .`, `rg`, relative redirects into `machinery/`, `perl -i`, `patch`, `git -C pieces/clients`, `$HOME`) match no rule. PLAUSIBLE | open | fix with the rooms-and-profiles author and verify live |
| M5 | No profile denies Edit on `.git/config`, `.git/hooks`, `.git/HEAD`, `.git/info` or a nested `<room>/.git` (round-2 m10, still deferred): one Edit of `core.fsmonitor`/`hooksPath` runs code as the person at the next `eng close`. CONFIRMED by rule listing | open | fix with the rooms-and-profiles author plus a doctor key comparison |

## Minor
m1 tmpguard purges `/tmp/claude-<uid>` when no launcher session is live, though a plain `claude` the owner runs shares it (rooms-and-profiles author). m2 the volume guard trusts the draft's own `created` date (outreach author). m3 the outbound check ignores bare hosts with a non-ASCII letter (outreach author). m4 the page parser is quadratic in nesting depth: 37 s at 360 KB (outreach author). m5 (a) `sed` and `cp` in WRITERS refuse reads, (b) under `enforce: os` a web-yes profile has the web tools but no allow rule (documented, golden frozen). m6 `eng approve --sent` rollback only on three exception types; `--crm` accepts any CRM container; `gh_config_dir` is in no deny list.

## Checked and holds
The `enforce: os` output is byte-identical to the pre-#58 renderer on all six profiles (golden file); `effective_enforce` is raise-only and `tools.json` is read-denied and outside every Edit allow; no hook prints `allow` or `ask`; `Bash(*)` comes after every deny rule; tmpguard refuses names other than `claude-<uid>` and symlinks; `bw-push` cannot push main or force-push and checks the account it uses; the room index gets CRM and outreach cards and never another room's folder (from the diff only).

## Not read or not run
No live Claude session (M4 unsettled); no full test run; not reviewed: the Codex adapter and launch (WP6 in progress), the pre-commit and pre-merge-commit hook scripts, setup.sh, render.py, playbooks.py, outreachboard.py, the WP5 runbook, the WP3 removals, doctor beyond `check_enforcement`, the ctx hook and ledger internals; not tested: case-insensitive spellings, symlinked homes.
