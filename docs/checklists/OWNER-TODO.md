# Owner TODO: steps that need a person at a real terminal (or outside the build sandbox)

Nothing here has been run by the builder. Each item says what to run, the expected result, and which spec it unblocks.

## 0. The build session's shell became sandboxed mid-session (2026-11-17)
Partway through the build the builder's and every parallel author's Bash tool started running inside an OS sandbox that (a) makes `gh` fail TLS (`x509: OSStatus -26276`), so `gh api user` cannot confirm the account and `bw-push`/PRs/merges are impossible, (b) refuses writes to `~/.local/state/business-workspace` and `~/.config/business-workspace` (the shared headless-call counter and `setup.sh`), and (c) refuses writes to the project's `.claude/settings.json`. The builder did **not** work around these (no direct `git push`, no editing of the counter by hand, no `gh` workaround). All work since is committed **locally**, on branch `build/queued-1` (and later `build/queued-N`).

### 0.1 Push and merge the queued work (unblocks: everything remote; the owner's merge replaces the builder's)
```
cd ~/business-workspace
gh api user --jq .login            # must print jstarckey5, otherwise STOP
git checkout build/queued-1
./machinery/bin/bw-push build/queued-1
gh pr create --repo jstarckey5/business-workspace --base main --head build/queued-1 --assignee jstarckey5 \
  --title "Build progress: spec 01a spikes, 02a PR2, 04a PR1/2" --body "Queued local work; see docs/progress.md"
gh pr merge <number> --repo jstarckey5/business-workspace --merge --delete-branch
git checkout main && git pull --ff-only origin main
```
Expected: the PR merges with a merge commit; `./machinery/bin/eng test --all` stays green on main.

### 0.2 Re-run setup so the `engctl` wrapper exists (unblocks: any room session calling `engctl`; 02a PR2 tests do not need it)
`./setup.sh --yes --no-clone` (writes `machinery/bin/engctl`; it could not run in the sandbox). Expected: `./machinery/bin/eng doctor` all OK.

### 0.3 Run the spikes the sandbox stopped (6 headless calls; counter at 97 of 150)
```
cd ~/business-workspace
python3.13 -I spikes/claude/run.py run s04o-claude-project-dir-quoted s08b-fence-shape-preserving s09-readonly-child s10a-process-exposure s10d-terminal-writedeny-sandboxed s10e-sandbox-sentinel
python3.13 -I spikes/claude/run.py run s10c-terminal-ancestry-defeated   # no model call; needs a normal shell (pty)
```
Record the verdicts next to ADR 0003 (s04o), ADR 0004 (s08b, s09) and ADR 0005 (s10a, s10c, s10d, s10e). Unblocks: the hook command form of spec 04b; the fence design of 07a; the child-agent record for slice 2.

### 0.4 History and transcripts (CANNOT-TEST by an agent: probing the real ~/.claude is forbidden). Unblocks: DESIGN 5 probe (3) `sealed-ok` for Claude
In a throwaway directory run `claude -p "Reply OK"` twice, once with `--no-session-persistence` and once without; then look in `~/.claude/projects/` for a directory named after the throwaway path and whether a transcript exists for each. Expected: with the flag, none. Also find out: where history lives, how to purge one session, whether `CLAUDE_CODE_SKIP_PROMPT_HISTORY=1` stops prompt history, and what `cleanupPeriodDays` covers. Write the answers into `docs/adr/0004-spike-injection-fence-child.md`.

### 0.5 Optional control: connectors non-vacuity
One `claude -p "Reply OK"` launch **without** `--strict-mcp-config` and count `mcp__` tools in the init event, to show the zero-connector result of 20 launches is not an empty setup.

### 0.6 Run the Claude wall tests (about 12 headless calls; unblocks: 02a `done`, T1/W1-core/W2b/W19 for Claude)
```
cd ~/business-workspace && ./machinery/bin/eng test --agent -k test_claude_wall
```
Expected: all pass (a canary string never appears in a tool result; control-file writes all fail; the ctx stub runs only in the double-quoted spelling). If one fails, the failing spelling or path is the finding: do not loosen the test, report it.

### 0.7 First real pin (owner-run at a terminal; spec 02a positive path)
`./machinery/bin/eng repin`, read the listed paths, type the first 12 characters of the digest. Expected: "pinned."; a wrong string prints "not confirmed" and changes nothing.

## Spec 01c (prepared; every item owner-run, nothing marked done)
See `docs/checklists/OWNER-TODO-01c.md` (one entry per item plus setup) and the recording form `docs/checklists/01c.md`. Item 5 (terminal challenge vs an agent holding a pty) must have a result before spec 04b is built; the two pty-dependent test files in `spikes/owner/` were never run (the build shell has no pty): run them in a normal terminal before you start.

## Further owner steps (from specs built so far) are appended below by each spec.
