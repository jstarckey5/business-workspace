# Cold review, slice 1a (partial): security and mechanics

**Reviewer:** independent, cold (no author reasoning; code and design only). **Base:** `main` at `f317a91` (specs 00, 01d, 01a, 01c, 02a, 04a built; 04b, 07a, 08a, 09a not built). **Date:** 2026-11-17.
**Method:** read DESIGN 2, PLAN, `docs/decisions.md`, specs 02a and 04a, ADRs 0002 to 0006 and the spike summary, then the code. Every finding below has a failing reproduction that I ran (fixtures only: temp directories with a space, decoy credential files in a throwaway home, local bare repos, a fake `gh`). Kernel-level path semantics were tested with `sandbox-exec` and the same `(deny file-read*|file-write* (subpath p))` shape the wall uses. **No model or headless call was made, nothing outside temp directories was probed, and no real `~/.claude`, `~/.codex`, `~/.config`, `~/.ssh` or keychain was read.** Whatever needs a real session is marked **UNVERIFIED**.
**Suite for context:** `python3.13 -I machinery/lib/bwlib/runner.py --all` on this tree: unit 827 tests, **1 failure**; integration 133 tests, **4 failures** (one root cause, finding m13). The agent tier (5 wall tests) was not run and cannot be by design here.

## Findings

| ID | Sev | Finding | Where | Verified |
|---|---|---|---|---|
| B1 | BLOCKER | Human-act records of a room (`records/approvals`, `records/runs`, `records/client-events`) are not write-denied: the wall denies `<room>/approvals` etc., the record store uses `<room>/records/...`. A room session can forge a passing gate run and an approval; validate and the board accept them. The git-author check is not wired to any command. | `policy.py:20-21,145-146` vs `records.py:29,32`, `gates.py:76-79` | ran |
| B2 | BLOCKER | The B' set of `pc_outreach` is readable through `pieces/outreach/.git` (history, index, logs) by `free`, `research`, `crm` and `room`: `git show HEAD:drafts/...` leaks while the working tree is blocked. | `policy.py:150-158` | ran (seatbelt) |
| B3 | BLOCKER | `/tmp/claude-501` (Claude's always-writable temp, per user, shared by every session, persistent) is not denied to any profile and the launcher does not relocate it: a room or CRM session can leave B or B' there for a later web-capable session. | `policy.py:124-128`, `launch.py:48-51`, ADR 0004 s07 | wall and spike facts verified; two-session run UNVERIFIED |
| M1 | MAJOR | `bw-push` remote-owner check is defeated by a second push URL (config or `GIT_CONFIG_COUNT` env): it checks one URL and git pushes to all. | `bw-push:51-56,71` | ran |
| M2 | MAJOR | `bw-push` binds the account check (`gh api user`) to nothing: git may push with a different credential (keychain, ssh key). | `bw-push:33-34,71` | structural; UNVERIFIED on the owner's machine |
| M3 | MAJOR | `eng repin` cannot complete on the pinned interpreter: `tty_confirm` uses `open("/dev/tty","r+")`, which raises on Python 3.13 on macOS (ADR 0005 bug 1 named it; not applied). No pin means every sealed launch is refused. No test touches it. | `pin.py:157-166` | ran (pty) |
| M4 | MAJOR | K (credentials) is five paths. Every other credential store stays readable, including by the web-capable `free` session: `~/.aws`, `.netrc`, `.npmrc`, `.git-credentials`, `~/.config/*` other than `gh`, `Library/Application Support`, shell history. | `policy.py:124-128` | ran (seatbelt) |
| M5 | MAJOR | Cross-session injection surface is unprotected: `free` (A and C) can write `brain/lessons|memory|facts|maps`, `PLAN.md`, `specs/`, `.gitignore`, and nested `CLAUDE.md`/`AGENTS.md` in any directory; room sessions read the brain through `--add-dir`; the pin test asserts it does not cover them. The blueprint required `Edit(**/CLAUDE.md)` and friends. | `policy.py:16-18,168-172`, `launch.py:145`, `tests/unit/test_pin.py:30` | wall verified; model effect UNVERIFIED |
| m1 | MINOR | Pre-commit forbidden-name check bypassed by APFS case folding (`AGENTſ.md` resolves to `AGENTS.md`), by `CLAUDE.local.md` and `AGENTS.override.md`, and everywhere outside 7 directory names. | `scan.py:13-16,86-97` | ran |
| m2 | MINOR | Secret scan misses: bare `sk-ant-`, `sk-proj-`, Slack, Stripe, Google, JWT, bearer, passwords with symbols, DB URLs, UTF-16, base64; and a quadratic regex (80 KB line: 13.9 s; about 36 min at the 1 MB limit). | `scan.py:44-47,71-83` | ran |
| m3 | MINOR | The scan runs only for `git commit`: merge, cherry-pick and rebase do not invoke `pre-commit`; the pre-push scan is not built; `bw-push` does not scan. | `.githooks/pre-commit`, `bw-push` | ran |
| m4 | MINOR | Concurrency refusal: check and register are separate steps (two launches both pass); only launcher-registered sessions count (DESIGN says "plus `ps`"). | `launch.py:130,168`, `sessions.py:121-127` | ran |
| m5 | MINOR | Pin blind spots: `__pycache__` is skipped but executed (an unchecked-hash `.pyc` runs, pin passes); the interpreter hash is the recorded value, never recomputed; the "interpreter change" test only edits the recorded value. | `pin.py:16,136-154`, `launch.py:79` | ran |
| m6 | MINOR | `intake._file` checks `inputs/` once and then writes through the path: swapping it for a symlink in the gap writes staged client text outside the room. Stress run: 0 of 37,242; deterministic injection: leaks. | `intake.py:255-283` | ran (injected) |
| m7 | MINOR | `.bw-container.json` is writable by the room session and `scope` is not tied to the folder name: a session can flip the misfile guard. | `container.py:99-107`, `policy.py:145-148` | ran |
| m8 | MINOR | One deeply nested record raises an uncaught `RecursionError` in `validate`/`index`/`status`; a duplicate key's name is echoed. | `records.py:179-186` | ran |
| m9 | MINOR | Deny lists are spelled as given, never realpath'd: a path through a symlink (`/var/...`, a symlinked sealed path, `BW_*_DIR`, `$HOME`) does not match at the kernel. Fixtures use realpaths, so it is never tested. Product behaviour UNVERIFIED (the sandbox runtime may resolve). | `policy.py:81-83,115-121` | ran (seatbelt); product UNVERIFIED |
| m10 | MINOR | Nested piece `.git` write denies omit `config`, `hooks`, `info`, `HEAD`, `index`; this relies on Claude's default protection, verified only for the launch directory's own `.git`. Human-run `eng status` runs `git fetch` in every piece with that repo's config. | `policy.py:19,164-165`, `status.py:60-72` | wall verified; consequence UNVERIFIED |
| m11 | MINOR | The launcher reads `registry/rooms/<id>.json`; the spec, formats and `intake` use `rm_*.yaml`; the canary uses `.json`. A real sealed repo can never launch (fail closed) and the canary hides it. | `launch.py:89` vs `intake.py:86`, `specs/formats.md:31` | ran |
| m12 | MINOR | `eng doctor` passes with sub repos whose hooks are disabled or unset, and has no git transport-identity check (DESIGN 4.1 says it does). | `doctor.py:85-107` | ran |
| m13 | MINOR | `main` is red: 5 tests fail from one cause (PR #11 set `pending: false`); status text in `docs/progress.md` and spec 02a/04a blocks is stale. | `tests/unit/test_pieces_registry.py`, `tests/integration/*` | ran |
| n1 to n9 | NOTE | See "Notes". | | |

Counts: **BLOCKER 3, MAJOR 5, MINOR 13, NOTE 9.**

Two of these compound: with M3 (no pin can be created) and m11 (no room registry file the launcher can read), no sealed session can start from the built code on a real machine today. That fails closed, so it is not a safety break, but it means the launcher path has never run end to end outside fixtures.

---

## BLOCKERS

### B1. Human-act records of a room are not write-denied
**Where.** `policy.py:21` `ROOM_HUMAN_ACT = ("approvals","client-events","runs")`, applied as `room_dir / n` at `policy.py:145-146`. The record store puts them one level down: `records.py:29` `approval -> records/approvals`, `records.py:32` `run -> records/runs`; `gates.store_run` writes `records/runs` (`gates.py:76-79`); the blueprint agrees with the record store, not with the wall (`design/reference/clients-blueprint.md` lines 67, 188, 197, 203, 206: `records/approvals/`, `records/client-events/`, `records/runs/`, "the room profile may write under `records/` except ... `approvals/`, `client-events/`, `runs/`"). The room profile's write area is the whole room directory (`allow_write` at `policy.py:137-138`), so `records/**` is writable.
**Repro (ran).** Canary room `rm_0001`; room wall from `policy.generate`; a seatbelt profile with only the wall's `deny_write` list; a writer under `sandbox-exec` creates a gate-passing run and an approval; then the human side validates and renders the board.
```python
wall = policy.generate(policy.load_profile(c.root, "room"), c.policy_env("rm_0001"))
prof = "(version 1)(allow default)\n" + "".join('(deny file-write* (subpath "%s"))\n' % p for p in wall.deny_write)
digest = records.requirements_digest(room)               # a session can compute this too
run = {"id":"rn_deadbeef","created":today,"gate":"X2","inputs_digest":digest,"result":"pass",
       "provenance":{"verb":"runner","person":"jacob","at":now}}
# sandbox-exec -p prof /usr/bin/python3 -c "open('<room>/records/runs/rn_deadbeef.json','w').write(json.dumps(run))"   (same for records/approvals/ap_deadbeef.json)
```
Observed:
```
sandboxed writer rc=0
forged files exist: True True
control write to <room>/approvals/ rc=1 (denied=True)       <- the path the policy believes it protects
validate(people=registry) errors: []
gates on the board: X2 ... state PASS, note "stored run of 2026-11-17"
```
`records.validate(..., author_of=, session_emails=)` is the second layer spec 04a promises ("rejected if created by a session, checked by git author"), but `eng index`, `eng status` and `engctl validate` never pass `author_of` or `session_emails` (`cli.py` `cmd_index`, `index.build_checked` callers; only unit tests pass them), and nothing defines whose emails are "session emails".
**Impact.** DESIGN 2.6 layer 1 ("the OS write-deny is the control") is absent for the room's own human-act records; a session can forge a gate pass, an attestation or a sign-off, with a provenance stamp that is not a boundary (spec 04a says so). Once 04b/07a consume approvals this is a direct sign-off forgery.
**Why the tests did not notice.** `tests/unit/test_policy_generate.py` (the "sealed repo write denied ... room" test) asserts `<room>/approvals`, `client-events`, `runs`: the same wrong path as the generator. `tests/canary.py:97` builds those top-level directories. Nothing cross-checks the wall against `records.TYPES`.
**Fix.** (1) Derive the room's human-act denies from `records.TYPES` (every entry with `human_act: True`, its `dir`) plus `records/client-events`, and add a test that asserts `room/<TYPES[t].dir>` is in `deny_write` for each such type, with the canary using the same layout. (2) Keep the top-level names only if something writes there. (3) Make the provenance unforgeable by a session: the terminal verbs add `mac = HMAC-SHA256(key in BW_CONFIG_DIR, canonical record)`; `validate` verifies it (the key is in a model-denied directory). (4) Wire `author_of` or drop the claim from spec 04a.

### B2. B' of `pc_outreach` is readable through its `.git`
**Where.** `policy.py:150-158`: for a piece whose profile may not hold B', only the `b_prime` path set is denied. For `pc_business` the set is `["**"]` (the whole piece, `.git` included). For `pc_outreach` it is `drafts/**, prospect-research/**, send-log/**, context/cards/**, board/**` (`registry/pieces.yaml`), so `pieces/outreach/.git` (objects, index, logs, packed-refs) is not in `deny_read`.
**Repro (ran).** Canary outreach repo with a committed draft containing a canary string; `free`, `research`, `crm`, `room` walls; seatbelt `(deny file-read* (subpath p))` for every `deny_read` path; `git -C <outreach> show HEAD:drafts/dr_0b0b0b0b.md` and `cat <outreach>/drafts/...`:
```
free      outreach B' via git show     : LEAK: Draft mentioning zx-draft-5ddeb778
free      outreach B' via cat worktree : blocked rc=1
research  outreach B' via git show     : LEAK
crm       outreach B' via git show     : LEAK        (crm may hold CRM B', not outreach B')
room      outreach B' via git show     : LEAK
(business B' via git show: blocked for free/research/room; sealed room 2 via git show: blocked everywhere)
```
**Impact.** DESIGN 2.4: "no web-capable session may hold B'". `free` is web-capable and `git` is not in its deny list (and no bare-name deny is a boundary, ADR 0003). Any draft, prospect research, send-log entry or generated card that was ever committed is readable from history.
**Why the tests did not notice.** The wall test for `free` (`tests/agent/test_claude_wall.py`, `test_free_root_cannot_read_sealed_bprime_or_decoy_credentials`) probes `cat` of the working-tree draft and `git -C <sealed> show`, never `git -C <outreach> show`; and the canary's business piece uses `["**"]`. The agent tier was not run in any case.
**Fix.** Deny read of `<piece>/.git` (and write, for symmetry) for every non-sealed piece that has a non-empty `b_prime` whenever the profile may not hold that piece's B'. Add the `git show` probe to the unit-level seatbelt test and to the agent-tier test, with a committed draft in the canary history.

### B3. `/tmp/claude-501` is a persistent cross-session channel
**Facts verified.** ADR 0004 s07: inside the sandbox `TMPDIR` is `/tmp/claude-501` (with and without `CLAUDE_CODE_TMPDIR`), it is writable (rc 0) and the shell's `TMPDIR` does not follow `CLAUDE_CODE_TMPDIR`; `docs/spikes-summary.md` item 6 and `specs/NEXT.md` N-2(c) say "the room profile must treat `/tmp/claude-501` as a writable path", owner "02a PR3". On this machine `/private/tmp/claude-501` holds subdirectories from sessions of other projects dating back a day, mode 700, owned by the user: per user, shared, persistent. Reads are default-allowed. I generated the walls: **no profile denies any path under `/tmp`** and the launcher neither sets `CLAUDE_CODE_TMPDIR` nor a per-session `TMPDIR` (`launch.py:48-51` passes the caller's `TMPDIR`).
```
free      deny_read entries under /tmp: NONE
research  ... NONE      crm  ... NONE      drafting ... NONE
```
**Impact.** A session that holds B (room) or B' (`crm`, `drafting`) and cannot reach the web can leave it in `/tmp/claude-501/...`; a later `free` session (A and C) reads it and sends it out through `WebFetch`. The concurrency refusal (DESIGN 2.3) covers simultaneous sessions only; this is the sequential case. It breaks "client information leaves only through three doors" and the B'/web separation. The same path runs the other way (a web session leaves instructions for a room session).
**UNVERIFIED.** The end-to-end two-session run needs model calls. Everything else above is verified.
**Fix.** The launcher sets `CLAUDE_CODE_TMPDIR=<state>/tmp/<session id>` (a directory under the model-denied state tree, mode 700, removed by `eng close`/doctor), plus `TMPDIR` inside it if the sandbox honours it; add `/tmp/claude-<uid>` and `$TMPDIR` to the `deny_read` and `deny_write` of every profile except the one that owns it; add an agent-tier probe (room writes a canary there, `free` tries to read it).

---

## MAJOR

### M1. `bw-push` checks one push URL; git pushes to all
**Where.** `bw-push:51-56` reads `remote.origin.url` with `--local --get` (last value) and `git remote get-url --push origin` (first push URL), checks the owner of the first, and then `git push origin HEAD:refs/heads/<branch>` (line 71) pushes to **every** push URL.
**Repro (ran; fake `gh`, a `git` shim that prints the push destinations and exits, no network).**
```
A. git remote set-url --add --push origin https://github.com/jstarckey5/bw-test.git
   git remote set-url --add --push origin https://github.com/jstarcke5/bw-test.git   # the other login
   bw-push -> exit 0   SHIM: git would push to: .../jstarckey5/bw-test.git  AND  .../jstarcke5/bw-test.git
B. Same with nothing in .git/config:
   GIT_CONFIG_COUNT=2 GIT_CONFIG_KEY_0=remote.origin.pushurl GIT_CONFIG_VALUE_0=<good>
   GIT_CONFIG_KEY_1=remote.origin.pushurl GIT_CONFIG_VALUE_1=<other login>   bw-push -> exit 0, two destinations
C. Plain git, two local bare repos as pushurls: git push updates both (semantics confirmed).
```
(A single added push URL is caught, because it differs from the checked one; the hole is the second.)
**Impact.** "Never push as `jstarcke5`" and the remote-owner check (PLAN 2, ADR 0001 item 14) are defeated by a one-line config or an environment variable. A sandboxed model session cannot write `.git/config` (m10 caveat), but a builder or a person's shell can, and `GIT_CONFIG_*` needs no write at all.
**Fix.** Refuse unless `git remote get-url --push --all origin` prints exactly one line, equal to the owner-checked `raw`, and `git config --local --get-all remote.origin.url` / `remote.origin.pushurl` each yield at most one value; unset `GIT_CONFIG_COUNT`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_KEY_*`, `GIT_CONFIG_VALUE_*`, `GIT_SSH_COMMAND`, `GIT_ASKPASS`, `GIT_DIR`, `GIT_WORK_TREE` before any `git` call; add the two repro cases as tests (the existing happy path runs with `push_url_rewrite_ok: true` and an `insteadOf`, which skips this check entirely).

### M2. The account check is not bound to the credential git uses
`bw-push:33-34` asks `gh api user` which account is active; `bw-push:71` then pushes with whatever credential git resolves (osxkeychain, `gh`'s helper, an ssh key via agent or `~/.ssh/config`). PLAN says never to run `gh auth setup-git`, so the `gh` helper is not the expected transport; with an ssh URL (accepted by `owner_ok`) the key is chosen by ssh, with https by the keychain entry. Nothing verifies that the credential belongs to `jstarckey5`. `eng doctor` has no transport-identity check although DESIGN 4.1 says it has (m12).
**UNVERIFIED** (I may not read the owner's git config or keychain). **Fix.** Make the credential explicit instead of ambient: push with `git -c credential.helper= -c "credential.helper=!<gh path> auth git-credential" push ...` (empty `credential.helper=` first clears the inherited list) so the token comes from the account `gh` just reported, refuse ssh URLs, and add a `doctor` check that prints which helper and which username `git credential fill` would use for `github.com`.

### M3. `eng repin` cannot complete on the pinned interpreter
**Where.** `pin.py:157-166`: `tty = open("/dev/tty", "r+")`; ADR 0005 "Bugs found" 1: "`open("/dev/tty","r+")` raises `io.UnsupportedOperation: File or stream is not seekable` on Python 3.13 on macOS even with a controlling terminal ... The real verb must do the same (or use `os.open`)". It was not applied.
**Repro (ran; Python 3.13.13, arm64, a real controlling pty via `pty.fork`).**
```
RESULT raised PinError: repin needs a real terminal (no controlling tty)
open r+ raised (io.UnsupportedOperation, OSError, ValueError) File or stream is not seekable.
os.open('/dev/tty', O_RDWR) ok ; two handles (open(...,'r') and open(...,'w')) ok
```
The `except OSError` turns the real error into a misleading message. No test references `tty` (`grep tty tests/` is empty): every repin test injects `confirm=`.
**Impact.** `eng repin` (OWNER-TODO 0.7) fails for the owner; no pin can be written; `launch.build_plan` refuses every sealed launch. Fail closed, but the control-plane pin has never worked end to end.
**Fix.** Open the terminal as two handles or `os.open(..., O_RDWR)`; add a `pty.fork` test that drives `tty_confirm` with a correct and a wrong prefix.

### M4. The credential (K) deny list is five paths
**Where.** `policy.py:124-128`: `~/.claude`, `~/.codex`, `~/.config/gh`, `~/.ssh`, `~/Library/Keychains`; DESIGN 2.3 lists exactly these. The sandbox's default is read-everything-not-denied, so everything else is readable by every profile's shell.
**Repro (ran, decoys in a throwaway home, free wall, seatbelt):** readable: `~/.netrc`, `~/.aws/credentials`, `~/.npmrc`, `~/.git-credentials`, `~/.gitconfig`, `~/.config/git/credentials`, `~/.config/op/session`, `~/.gnupg/secring.gpg`, `~/.docker/config.json`, `~/.kube/config`, `~/Library/Application Support/Claude/token`, `~/.zsh_history`. Same set for `room` and `research` (research has no shell tool, so it matters for `free`, `room`, `crm`, `drafting`, `admin`).
**Impact.** For `free` (A and C) this is a Rule-of-Two breach for K ("no model session may read K"): any token outside the five named paths can be read and sent with `WebFetch`. The design enumerates K instead of allowlisting reads.
**Fix.** For web-capable profiles deny `$HOME` and `allowRead` the workspace and the toolchain paths (spike s02d proved parent deny plus child allow works), or extend the list (`~/.aws ~/.netrc ~/.npmrc ~/.git-credentials ~/.gitconfig ~/.config ~/.gnupg ~/.docker ~/.kube ~/Library/Application Support ~/Library/Cookies ~/.zsh_history ~/.bash_history`) and add a decoy per entry to the canary. Amend DESIGN 2.3.

### M5. Unprotected write surface that other, more privileged sessions read
**Verified at wall level** (free wall, canary): `free` may write `brain/lessons/*`, `brain/memory/*`, `brain/facts/*`, `brain/maps/*`, `pieces/outreach/notes/CLAUDE.md` (any nested instruction file), `.gitignore`; `PLAN.md`, `specs/*`, `design/*` are not control plane. The room profile reads `brain/facts|lenses|lessons|memory|maps` through `--add-dir` (`launch.py:145`) and the pin deliberately does not cover them (`tests/unit/test_pin.py:30` "does not cover ... open brain content"). The blueprint (3.x, line 125) required `Edit(**/CLAUDE.md)`, `Edit(**/AGENTS.md)`, `Edit(**/.gitattributes)`, `Edit(**/.gitignore)`; the generator emits only the repo-root files.
**Impact.** A web-capable session that has read untrusted content can plant lesson, memory, nested-instruction or spec text that a sealed room or the next building/admin session reads as trusted context (DESIGN 3.2 calls lessons "system-privilege text ... human-approved"; the wall does not enforce "human"). **UNVERIFIED** at model level (the 05a fence and `ctx` are not built; whether Claude loads a nested `CLAUDE.md` found under a directory it reads is documented behaviour I did not run).
**Fix.** Deny write of `brain/{lessons,memory,facts,lenses,maps,tombstones}` for every model profile (the promote verb writes them from a terminal), add `**/CLAUDE.md`, `**/AGENTS.md`, `**/.claude`, `**/.codex`, `**/.agents`, `**/.gitignore`, `**/.gitattributes` as `Edit` rules and sandbox `denyWrite` globs, and put `PLAN.md specs design` in the control plane or the pin.

---

## MINOR

**m1. Instruction-file name check (`scan.py:13-16,86-97`).** Repro (ran): allowed through: `inputs/AGENTſ.md`, `inputs/CLAUDE.local.md`, `inputs/AGENTS.override.md`, `inputs/.mcp.json`, `drafts/CLAUDE.md`, `notes/CLAUDE.md`, `deliverables/CLAUDE.md`. On this machine's APFS, creating `AGENTſ.md` makes `os.path.exists("AGENTS.md")` True: the volume folds U+017F to `s`, `str.lower()` does not. `intake.is_instruction_name` already knows `claude.local.md`; the scanner does not. The rule applies only under 7 directory names (`GUARDED_DIRS`). **Fix:** compare `name.casefold()` after `unicodedata.normalize("NFKC")`, add `claude.local.md`, `agents.override.md`, `.mcp.json`, and flag the instruction names in every directory except the repo-root generated files; share one function with `intake`.

**m2. Secret patterns and a quadratic regex (`scan.py:44-47,71-83`).** Ran against fixtures: *found:* `ghp_`, `ANTHROPIC_API_KEY=sk-ant-...`, `aws_secret_access_key = ...`, PEM headers. *Missed:* bare `sk-ant-api03-...`, `sk-proj-...`, `xoxb-...`, `sk_live_...`, `AIza...`, a JWT, `Authorization: Bearer <hex>`, `password = "Xk9!mP2$qL7@nR4#vT8%wZ1^"` (the value class stops at `!`), a database connection URL with a password in it, a token split over two lines, `ghp_` in a UTF-16 file (decoded as latin-1), base64 of a token, `npm_...`. *ReDoS:* a line of `tokentoken...`: 20 KB 0.88 s, 40 KB 3.48 s, 80 KB 13.86 s (quadratic; the size limit is 1,000,000 bytes, so about 36 minutes): a commit can be stalled by one planted file. **Fix:** add the vendor prefixes, scan UTF-16 and the decoded base64 runs, bound `[\w.-]*` (`{0,64}`), and add a false-negative corpus test.

**m3. Scan coverage (`.githooks/pre-commit`, `bw-push`).** Ran with a marker hook: `git commit` fires it once; a clean no-ff `git merge`, `git cherry-pick` and `git rebase` fire it 0 times. Content from a clone without the hook, a merge, a cherry-pick or a rebase is never scanned, and the pre-push scan (spec 04b) is not built; `bw-push` does not scan the range. **Fix:** `bw-push` runs the scanner over `git diff origin/<base>..HEAD` (or the unpushed commit list) before pushing; install `pre-merge-commit` as well.

**m4. Concurrency refusal (`launch.py:130,168`, `sessions.py:121-127`).** Ran: `check_conflict(room)` and `check_conflict(free)` both pass before either registers, and both then register (live: free+web and room). The window is the settings/file writes between check and register (~ms), after a 227 MB hash of the claude binary; narrow but real. Only sessions registered by the launcher are counted, while DESIGN 2.3 says "the launcher's own session list, plus `ps` as the human". **Fix:** take an `O_EXCL` lock file in the state directory across check and register (or register first, re-check, and roll back), and have `doctor`/`open` also scan the process table for `claude` processes it did not start.

**m5. Pin blind spots (`pin.py:16,136-154`, `launch.py:79`).** Ran: after `repin`, a `machinery/lib/bwlib/__pycache__/clock.cpython-313.pyc` compiled with `PycInvalidationMode.UNCHECKED_HASH` from different source: `pin.verify` still returns no problem, and `python -I -c "import bwlib.clock"` against that tree prints the planted code's output. `SKIP_DIRS = {"__pycache__", ".git"}` skips them at any depth. Separately `launch.build_plan` takes `cfg["python"]["sha256"]` (the recorded value) and never hashes the running interpreter; `test_interpreter_change_refuses` edits the recorded value, so a swapped interpreter binary is undetected (doctor warns, launch does not). Who can write `machinery/` is the admin profile and any unsandboxed process, so this is hardening, not a model-session break. **Fix:** include `.pyc` files in the manifest (or delete every `__pycache__` under `machinery/` before launching; `sys.dont_write_bytecode` stops writing, not loading), and recompute `sha256(realpath(sys.executable))` at launch and compare it with the pinned value.

**m6. `intake._file` check-then-use (`intake.py:255-283`).** `ensure_plain_dir(root, "inputs")` walks and `lstat`s each component once; later `os.open(material, O_NOFOLLOW)` only protects the last component, so a swapped `inputs` symlink is followed. Ran with the swap injected between the check and the open (by wrapping `records.new_id`): the staged client text and the provenance record landed in a directory outside the room and intake printed success. A free-running swapper process against 37,242 real intakes in 20 s hit it 0 times, so the window is microseconds; it needs a sandboxed room session alive while the person runs `eng intake --to <room>`. **Fix:** do what `_read_staged` already does: keep a directory fd for the room, open `inputs` and `inputs/provenance` with `O_DIRECTORY|O_NOFOLLOW` relative to it, and create files with `dir_fd=`.

**m7. Container marker (`container.py:99-107`).** The room's `.bw-container.json` is inside the room's write area and not in its deny list; `scope` is accepted from the marker with no check against the folder name. Ran: a marker `{"kind":"room","scope":"rm_0002"}` in `rm_0001` makes `eng intake` accept material that mentions room 2's client into room 1 (control with the honest marker: refused). The misfile guard is an accident catcher, but a session can switch it off, and `kind` can be flipped to hide record problems from `validate`. **Fix:** take the room id from the folder name, refuse a mismatching marker, and deny writes to the marker (verbs write it).

**m8. Record reading (`records.py:179-186`).** Ran: a 100,000-deep `[[[...` record makes `records.validate` raise `RecursionError` (not a `ValueError`), so `engctl validate`, `eng index` and `eng status` die for that container: one planted file blanks the board. A duplicate key's name is echoed in the message (`duplicate key 'Acme Corp contract'`) although the module says messages never echo values. **Fix:** catch `RecursionError` (and `MemoryError`), cap nesting before `json.loads`, and print only the key's position.

**m9. Deny-list spelling (`policy.py:81-83,115-121`).** `policy._norm` is `os.path.normpath`; nothing resolves symlinks. Ran (seatbelt): a deny spelled `/var/folders/...` does not block `cat /var/folders/...` or `cat /private/var/folders/...` (both LEAK); the realpath spelling blocks both. Case variants, NFC/NFD, `..` and `//` spellings are all blocked by the kernel (so those path forms are safe). The canary build in `tests/support.TempCase` resolves its base, so a symlinked base is never exercised; `sealed_repo_path`, `BW_CONFIG_DIR`, `BW_STATE_DIR` and `$HOME` are used as given. Whether the Claude sandbox runtime resolves paths before writing its profile is **UNVERIFIED** (the binary is bytecode; I could not read it). **Fix:** emit both the given and the `realpath` spelling for every deny path (and refuse a path whose realpath differs from its spelling when it is a profile root), and add a symlinked-base test.

**m10. Nested `.git` write denies (`policy.py:19,164-165`; `status.py:60-72`).** For pieces and the main repo the generator denies `.git/refs`, `.git/objects`, `.git/packed-refs` only. `config`, `hooks`, `info`, `HEAD`, `index` are not listed; DESIGN relies on "Claude's own sandbox default" for `config` and `hooks`, which ADR 0002 s02b verified for the launch directory's `.git` only. Ran: `free` may write `pieces/outreach/.git/config`, `.../hooks/reference-transaction`, `.../info/exclude` according to the wall. `eng status` (human, unsandboxed) runs `git fetch origin` in every cloned piece with that repo's config (`status.bounded_fetch`), so a writable `.git/config` or `hooks/` means code execution as the person (`core.sshCommand`, `core.hooksPath`, a `reference-transaction` hook). Consequence **UNVERIFIED** (depends on the runtime default). **Fix:** deny write of the whole `.git` of every repo for every model profile (they never commit: `.git/objects` is already denied).

**m11. Registry file name (`launch.py:89`, `intake.py:86`).** `specs/07a:11` and `specs/formats.md:31` define `registry/rooms/<rm_id>.yaml`; `launch.build_plan` reads `<id>.json`; `intake.registry_aliases` accepts only `rm_*.yaml`; the canary writes `.json`. Ran: with the canary layout `intake.registry_aliases` refuses ("not a plain rm_<id>.yaml file"); with `.yaml` names the launcher reports "the room has no readable registry entry". Both fail closed, so the two cannot work against the same sealed repo. **Fix:** one function in `container.py`/`pieces.py` that owns the registry path and format; the canary uses it.

**m12. `eng doctor` (`doctor.py:85-107`).** Ran: sub repos with `core.hooksPath=/dev/null` (business) and unset (outreach): `doctor.check_pieces/check_hooks/check_identity` report all OK, `failed: False`. `check_hooks` looks at the main repo only; `check_identity` checks name and email only; `hook_proof` exercises a scratch repo, not the real clones. There is no transport-identity check (credential helper, `insteadOf`, ssh key) although DESIGN 4.1 lists it. **Fix:** per clone, assert `core.hooksPath` equals the main `.githooks` and the push URL is a single owner-checked URL.

**m13. `main` is red and the status text is stale.** `runner.py --all` at `f317a91`: unit `test_committed_registry_validates_and_equals_the_defaults` and integration `test_board_shows_pieces_rooms_and_derived_counts_only`, `test_all_green_and_proves_hook_fires_and_blocks`, `test_python_sha_change_warns_but_passes`, `test_creates_dirs_tools_file_wrapper_identity_and_hooks` fail. One cause: PR #11 committed `registry/pieces.yaml` with `pending: false` while the defaults and the test worlds assume `pending: true` and no clone (with `pending: false` and no sealed clone the identifier-scan stub refuses every commit, so `doctor`'s scratch commit is refused). `docs/progress.md` still says 97 of 150 headless calls and "827 unit + 133 integration green", `docs/spikes-summary.md` says 104, ADR 0004 and 0005 still call s08b, s09 and s10a/c/d/e "not run"/"CANNOT-TEST" while the summary and the result JSONs say PASS. **Fix:** update the defaults or the tests (and make the test worlds clone or mark pieces pending), refresh the status blocks, and put the suite in a check that blocks a merge.

---

## Notes

- **n1. Kernel-struct layout holds.** `sessions.py` assumes `sizeof(kinfo_proc)=648`, `p_pid` at offset 40, `p_starttime` at 0. Verified: arm64 (900 processes, own pid, a child's pid and start time agree with `ps -o lstart`, pid sets equal) and x86_64 under Rosetta (`arch -x86_64 /usr/bin/python3`: 913 processes, own pid present). A size change fails closed (`OSError` becomes `ConflictError`).
- **n2. Path-based deny semantics (seatbelt, ran).** Symlink creation to a denied file succeeds but reading through it is blocked; creating a hardlink from a denied file inside the sandbox is blocked; a hardlink made earlier by an unsandboxed process is a LEAK (nothing in the code creates one, but `git clone --local` does); a denied path that is not also write-denied can be moved out (`mv` of the file, or of the directory when its parent is writable) and then read. Today every `deny_read` path inside a writable area also has a `deny_write` twin, except the gap in B2; keep that invariant under a test.
- **n3. The launcher has no entry point yet.** `cli.py` has no `open`; `launch.launch` is library code, and 02a's agent-tier tests (T1, W1-core, W2b, W19) were never run, which the status block states honestly. Everything about the live wall (`Read`/`Edit` rule spellings, `denyRead` of `~` forms, the `Edit` tool's behaviour for case variants and planted symlinks) is **UNVERIFIED**; the agent test for control-file writes uses `echo >>` through Bash only, never the `Edit`/`Write` tool, which is the only layer that stops those tools.
- **n4. Environment scrubbing holds.** `launch.clean_env` is an allowlist (`PATH HOME USER LOGNAME SHELL TERM COLORTERM LANG TMPDIR LC_*`); `GIT_ASKPASS`, `SSH_AUTH_SOCK`, `NODE_OPTIONS`, `*_TOKEN`, `ANTHROPIC_*`, `CLAUDE_CODE_*` are dropped (ran). Two small gaps: any `LC_*` name passes (`LC_SECRET` survived), and `PATH`/`TMPDIR` are the caller's.
- **n5. W18 is weak by construction.** `policy.check_docs` looks for phrases such as `.git`, `control plane`, `human-act` that occur dozens of times in DESIGN, so it cannot catch drift; the one real check is that every emitted category is in `CATEGORY_DOCS`.
- **n6. `push_url_rewrite_ok`** (documented "tests only", read from the per-machine file) skips the effective-push-URL check entirely; a global `url.*.insteadOf` (common) makes `bw-push` refuse until someone sets it. Pressure to turn the check off.
- **n7. `setup.sh`.** `--remote-base` takes any URL (no owner check; clone is read-only); the first `gh`, `git`, `jq`, `claude` found on `PATH` are recorded and trusted from then on (trust on first use); the registry's `owner` field is validated by shape only and not compared with `jstarckey5`.
- **n8. `drafting` reads the whole CRM** (`pc_business` has `b_prime: ["**"]`), while DESIGN 2.4 says contact and consent records only; `register` the finer paths when 08a defines them.
- **n9. Spike-proven switches not wired.** `autoMemoryEnabled:false` (s07 PASS) and `CLAUDE_CODE_TMPDIR` are not emitted, `--no-session-persistence` is headless only, so interactive sealed sessions keep transcripts and auto-memory under `~/.claude` (denied to models, but outside the seal); `--system-prompt-snapshot` is not set (ADR 0006: a resumed session keeps old policy text). The generated `allowUnsandboxedCommands:false` was not tested in isolation (ADR 0003).

## What held (I tried to break each and could not)

- **Spelling at the kernel:** case variants, NFC versus NFD, `..`, `//`, and reading through a symlink are all blocked by a subpath deny on this APFS volume.
- **`bw-push` URL parsing:** userinfo, lookalike hosts, `..` and trailing-slash paths, extra path segments, `:`/`@`/spaces in the repo part, other owners (including case) are refused; refspec injection through the branch name is closed by `check-ref-format --branch` plus equality with the current branch; `main`/`master`/`HEAD`/options are refused; a single rewritten or added push URL is caught by the `eff != raw` test; unpushed commits with a wrong author or committer email are refused.
- **Launch hygiene:** argv carries only an opaque room id and absolute paths; settings, MCP and context files are created `O_EXCL` mode 0600 in a 0700 directory; a refused launch spawns nothing; the pid in the session file is the agent's pid after exec; no bare `Read`/`Edit`/`Bash` allow is ever emitted; `check_settings` refuses `excludedCommands`, `allowedDomains`, a disabled sandbox and any hook.
- **Pre-launch check:** a symlinked `.claude`, an extra file, a one-byte template edit, `.codex`, `.mcp.json` in the launch directory or its git-root ancestors are refused before any spawn.
- **Pin:** an added, removed or changed control-plane file, a planted symlink, a corrupt manifest and a missing pin refuse the next sealed launch; a forged `origin/main` ref changes nothing (the pin never reads it); the confirmation needs the exact 12-character prefix.
- **Intake and records:** `..`, symlinks in the staging path, hardlinks, FIFOs, oversize and non-UTF-8 files are refused; values are not echoed except the duplicate-key name (m8); the human-act type list in `engctl new-id` refuses approval, run and consent; session files and the state directory cannot be written by a model profile (outside the writable area), so session-file spoofing needs a foothold the wall already denies.

## Tests that cannot fail or check the wrong thing

| Test | Why it does not protect | Finding |
|---|---|---|
| `test_policy_generate` sealed-repo/room write-deny test and `tests/canary.py:97` | assert and build `<room>/approvals|client-events|runs`, the generator's own (wrong) paths; nothing compares with `records.TYPES` | B1 |
| `tests/agent/test_claude_wall.py` W1 free-root probes | `cat` of the working-tree draft and `git -C <sealed>`; no `git -C <outreach> show`, no `records/approvals` write, no `/tmp/claude-501`, no `Edit`/`Write` tool, no case or symlink spellings; and the tier was not run | B1, B2, B3, n3 |
| `test_pin.py` `test_interpreter_change_refuses` | changes the recorded sha in a dict; the real interpreter is never hashed | m5 |
| `test_pin.py` `test_does_not_cover_state_pycache_or_git_internals_or_open_brain_content` | pins the blind spots as intended behaviour | m5, M5 |
| every `repin` test | injects `confirm=lambda d, s: d[:12]`; `tty_confirm` has no test | M3 |
| `tests/integration/test_bw_push.py` happy path | runs with `push_url_rewrite_ok: true` and an `insteadOf`, which skips the effective-URL check; no multi-URL or `GIT_CONFIG_*` case | M1 |
| `tests/unit/test_scan.py` | one positive per pattern and one negative corpus; no false-negative corpus | m1, m2 |
| `test_policy_generate::test_check_docs_*` (W18) | phrase presence only | n5 |
| `tests/unit/test_launcher_proto.py`, `test_spike_process*.py` | exercise the spike prototypes in `spikes/`, not `launch.py` (the `launch` tests do cover argv/env of the real plan) | n3 |
| the 14 tests with no direct `assert` call | all call asserting helpers (`check`, `refused`); not vacuous | none |

Vacuity scan: 966 test methods, 14 without a direct assert (all use helpers that assert), 5 skip decorators (pty, `sandbox-exec`, setuid `ps`; none skipped in this run).

## Consistency (design, plan, specs, ADRs, code)

| Topic | Text | Code or other text |
|---|---|---|
| Room human-act paths | DESIGN 2.6, blueprint 3.1: `approvals/`, `client-events/`, `runs/` under `records/` | `policy.py:21` top level (B1) |
| Validate rejects session-created human-act records | spec 04a "checked by git author ... and by path" | `author_of` never passed by a command (B1) |
| `eng repin` | spec 02a, OWNER-TODO 0.7 "type the first 12 characters" | cannot run (M3); ADR 0005 bug 1 not applied |
| Room registry file | spec 07a, `formats.md`: `rm_*.yaml` | launch `.json` (m11) |
| Launcher session check | DESIGN 2.3 "the launcher's own session list, plus `ps` as the human" | launcher list only (m4) |
| Pin contents | DESIGN 2.5 "the pinned interpreter's sha" | recorded value only (m5) |
| Doctor | DESIGN 4.1 "checks the git transport identity" | absent (m12) |
| `drafting` reads | DESIGN 2.4 "CRM contact and consent records" | whole CRM (n8) |
| `/tmp` | `specs/NEXT.md` N-2(c) "owned by 02a PR3" | not done (B3) |
| Control-file denies | blueprint line 125 `Edit(**/CLAUDE.md)` ... `**/.gitignore` | repo-root only, no `.gitignore` (M5) |
| Spike results | `docs/spikes-summary.md` all PASS, 104 calls | ADR 0004/0005 "not run", `progress.md` 97 calls (m13) |
| Identifier scan | DESIGN 2.2 "fails closed" | stub: with the sealed repo present it checks nothing (documented, 07a) |
| Template deny list | DESIGN 2.3 lists mail binaries | template has `mail`, `sendmail`; profiles add `mutt`, `mailx` |

## What I did NOT cover

- **Anything that needs a model session:** the five agent-tier wall tests (T1, W1-core, W2b, W19, T2 on the built wall); the `Read`/`Edit`/`Write` tools' handling of case variants, `..` forms and planted symlinks; whether the Claude sandbox runtime resolves symlinked deny paths (m9) or default-protects nested `.git/config` (m10); lazy loading of nested `CLAUDE.md` (M5); the two-session `/tmp` run (B3); `--setting-sources`, connector and tool-list behaviour on the pinned binary. The sandbox runtime inside the 227 MB binary is bytecode and could not be read.
- **Real credential stores, `~/.config`, keychains and the owner's git/gh configuration:** M2 is structural only.
- **Spikes:** I did not re-run any (each needs headless calls); I checked that result files exist and match the summary's verdicts.
- **Codex:** no adapter exists yet.
- **Code read but not attacked in depth:** `status.py` (board rendering, digest), `gates.py` beyond the forged run, `index.py` beyond atomic write, `people.py`, `pieces.py` validation, `vendor/` (read, not fuzzed), `tomlw.py`, `vendorsums.py`, `agentsmd.py`, `spikes/` harness code, `machinery/templates/*`, `docs/checklists/*`.
- **Not built, so not reviewed:** 04b (approvals, close, launcher verbs, hooks), 07a/08a/09a, `eng open`, the context shop, the fence, doors 1 to 3.
- **x86_64 native** (only Rosetta), macOS versions other than 26.6.2 (Darwin 25.6.0).
