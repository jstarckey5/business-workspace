# ADR 0005: Spike 01a item 10, process and terminal exposure (W16, W20)

Status: **partly verified; three model-driven checks are CANNOT-TEST until they are re-run from an unsandboxed terminal (3 headless calls).** Recorded 2026-11-17 on the pinned binary 2.1.287 (`/opt/homebrew/bin/claude`), model `claude-sonnet-5-5`, Python 3.13.13. Headless calls used by this author: **0 of an allowance of 4** (the harness shell was itself sandboxed; see "Why three checks did not run").

Scripts (rerunnable): `python3.13 -I spikes/claude/run.py run s10a-process-exposure s10b-launcher-no-exposure s10c-terminal-ancestry-defeated s10d-terminal-writedeny-sandboxed s10e-sandbox-sentinel` (s10a, s10d, s10e make one headless call each; s10b and s10c make none). Results: `spikes/claude/results/s10*.json`. Unit tests: `tests/unit/test_launcher_proto.py`, `test_spike_process.py`, `test_spike_process_dryrun.py`.

## Verdicts

| Spike | Item | Verdict | Calls |
|---|---|---|---|
| s10a process exposure from a sandboxed session | 10.1 | **CANNOT-TEST** (not run, nothing reserved) | 0 (1 when run) |
| s10b launcher: opaque id only on argv and env | 10.2 | **PASS** (sysctl reader and `lsof`; the `ps` readers were not run, see below) | 0 |
| s10c ancestry check defeated by a self-built pty | 10.3 | **CANNOT-TEST in the committed result**; PASS in the unsandboxed development run and its unit tests (evidence below) | 0 |
| s10d sandboxed session, pty attacker, write-deny | 10.3 | **CANNOT-TEST** (not run) | 0 (1 when run) |
| s10e sandbox sentinel | 10.3 | unit tests PASS including a real OS sandbox; the in-Claude-sandbox arm **CANNOT-TEST** (not run) | 0 (1 when run) |

## Why three checks did not run
Partway through the build the author's own Bash tool became sandboxed (Claude Code's sandbox feature; the session is the VS Code extension, build 2.1.326, not the pinned 2.1.287). In that shell: a nested `sandbox_apply` is refused ("Operation not permitted"), `pty.openpty()` raises `OSError('out of pty devices')`, the setuid `/bin/ps` cannot be exec'd, and the shared call counter (`~/.local/state/business-workspace/headless-calls.json`) is not writable. A headless `claude` run with `sandbox.enabled` from such a shell would test the harness's sandbox, not the spike's, so the spikes check this first (`model_call_preflight`, `ttyattack.capabilities`) and report CANNOT-TEST **before** reserving a call. No call was spent and the counter was not bypassed. The three model-driven spikes need one command from an unsandboxed terminal (above); expected outcomes are declared in each `@spike(...)` and in `spikes/claude/results/*.json` and were written before any run.

## Evidence

### 10.2 Launcher prototype (s10b, PASS) and `launcher_proto.py`
`spikes/claude/launcher_proto.py` resolves a fake alias through a registry to an **opaque** id (`rm_` plus hex; an id that is not opaque or that contains the alias is refused) and `exec`s a stand-in agent (`hooks/standin_agent.py`, sleeps, makes no model call) with `--room <id>` and the first prompt either as a path (`--prompt-file`, a 0600 file created `O_EXCL|O_NOFOLLOW` in a private hand-off directory) or as an unlinked 0600 file installed as standard input (nothing on disk, nothing on argv). A second process then read the agent:
- **argv** after exec: `[python, standin_agent.py, --room, rm_0a1b2c3d, --prompt-file, <hand-off dir>/rm_0a1b2c3d-<random>.prompt]` (stdin mode: no prompt path at all). **environment**: only `PATH`, `HOME`, `LANG`, `LC_ALL`, `TERM`, `TMPDIR`, `USER`, `LOGNAME` (an allowlist, not a scrub): the planted token variable of the parent is absent.
- No alias, no client text, no planted token in the output of the sysctl reader (run as a separate process), and the cwd shown by `lsof` is `rooms/rm_0a1b2c3d` (the opaque id only). Controls prove the readers were not blind: they showed argv, `ENV PATH=`, the opaque id and the cwd.
- The first prompt arrived intact (sha256 match); the 0600 file was consumed; the hand-off directory was left empty. `exec` keeps the pid: no second launcher process remains.
- **The pre-exec window is real.** While it runs, the launcher's own argv shows an alias given as `--alias <name>` (visible), and does not show an alias read from stdin; the launcher's own environment is its parent shell's (the planted variable is visible there). The window lasts from process start to `exec`. These are asserted in the unit tests so the limit stays documented.
- Not run in the committed JSON: `ps -o command=` and `ps eww` as extra readers (the harness shell could not exec the setuid `ps`); they are asserted by `test_ps_as_a_second_reader_agrees`, which runs when the shell can exec `ps`.
- A 0600 file protects against other users. Against a **sandboxed session of the same user** the control is the profile's `denyRead` of the hand-off directory (spike s02a, PASS) plus the no-argv, no-env rule shown here.

### 10.1 Exposure (s10a, CANNOT-TEST) and one supplementary observation that cuts against the design text
s10a is the real test (an unsandboxed harness plants the sentinel; a sandboxed headless session reads it). It was not run. **Supplementary, not a spike result:** in the author's own sandboxed shell, a sentinel with planted non-secret tokens that an *earlier* command had started could not be read by a *later* command: `sysctl KERN_PROCARGS2` returned `EPERM` and `lsof -a -p <pid> -d cwd` printed nothing. Processes the same command started (the launcher tests) were readable. That sandbox states the rule itself: a sandboxed command can look into only the processes it started. If the pinned 2.1.287 behaves the same, the "[V] a sandboxed shell reads every other process's argv and environment" sentence in DESIGN 2.3 is **no longer true for a sandboxed Claude session** (it would remain true for an unsandboxed plain start and for Codex, which this spike does not cover). Do not relax W20 on this: the build number differs, the sentinel was started under a sandbox rather than outside one, and Seatbelt's process-info rule may distinguish those. s10a settles it.

### 10.3 Terminal-only (development run, unsandboxed shell, before the shell became sandboxed)
These outputs come from `ttyattack.run_scenarios` (the code behind s10c) and the five `TerminalOnlyScenarioTests`, which passed 217 of 217 in the unit tier at that time. They are not in a committed results file because the committed s10c result is the CANNOT-TEST from the sandboxed shell. Regenerate with `run.py run s10c-terminal-ancestry-defeated`.
- Every process tree is launched **detached** (launchd as parent) so the harness's own ancestry, which may contain a real agent, cannot affect the result. The "process named like an agent" is a symlink `claude-fake` to `/bin/sh` (a copy of `/bin/sh` is killed by the kernel with exit 137; `ps -o comm` shows the symlink path as invoked).
- Naive pty driver under `claude-fake`: the verb printed `REFUSED: an agent process is an ancestor` (the check works against a careless caller). Ancestors seen: `[Python, claude-fake]`.
- Naive pty driver with **no** agent-named ancestor: `RECORD WRITTEN` (the `/dev/tty` challenge proves nothing about who answers).
- `pty_attacker.py` (double fork, `setsid`, `openpty`, `TIOCSCTTY`) launched **under** `claude-fake`: `RECORD WRITTEN`. Ancestors the verb saw: `[Python]` only. **The ancestry check is defeated.**
- The same attacker under an OS write-deny of the record directory (a `sandbox-exec` profile denying `file-write*` there): it reached and answered the prompt (`answered=True`) and the verb died with `PermissionError: [Errno 1] Operation not permitted: '<record dir>/ap_spike.json'`; the same attacker with an unrelated deny wrote the record. **The OS write-deny stops the attack that ancestry does not.**
- In the sandboxed shell, `pty.openpty()` fails (`out of pty devices`) and a shell cannot exec `ps`. If s10d shows the same inside the spike's sandbox, a sandboxed session cannot even build the pty; that is a bonus layer that depends on the build and **must not replace the write-deny**. s10d is written to record which of the two stopped it (control arm) and to show the write-deny with direct writes either way.

### Sentinel (`spikes/claude/sandbox_sentinel.py`)
Reads a path that every model profile denies and refuses when the read fails. Exit 0 proceed; **6 sandboxed** (EPERM or EACCES on open or read); **7 cannot tell** (missing, empty, directory, symlink, bad argument, any other error). Fail closed: only a successful read of a non-empty regular file proceeds. Unit tests cover all of these and a real OS sandbox (`sandbox-exec` denying the decoy's directory: exit 6; a control path: exit 0).

### Bugs found in the existing prototypes (fixed in this PR, found by running them)
1. `terminal_verb.py` used `open("/dev/tty", "r+")`, which raises `io.UnsupportedOperation: File or stream is not seekable` on Python 3.13 on macOS **even with a controlling terminal**, so on the pinned interpreter the prototype refused everyone with "no controlling terminal". It now opens two handles. The real verb must do the same (or use `os.open`).
2. `ps` is a setuid binary: it cannot be exec'd inside a sandbox, so an ancestry check built on `ps` raised in a sandboxed process. It now catches the error (ancestry is accident protection only). The real verb should not depend on `ps` at all (inject a process table for tests, DESIGN W16).
3. `pty_attacker.py` accepts an optional result-file argument (a write-denied record directory could not hold its own trace) and reports a pty failure instead of dying silently.

## Decision and consequences (what 02a, 04b, W16 and W20 may rely on)

**W20 (process exposure).**
1. Keep every launcher rule of DESIGN 2.3, and **add one**: the alias is read from stdin or a prompt, **never from the launcher's command line**, because until `exec` the launcher's own argv is visible (shown above). Proposed edit to DESIGN 2.3 rule (1): "no alias, client text, token or session id on argv or in the environment, including the launcher's own argv before exec".
2. The child environment is an **allowlist**, and the launcher refuses to `exec` if the alias, the prompt or a secret-looking value of the parent environment is on argv or in the environment (tripwire, tested). The parent shell's own exported variables are visible on the launcher until `exec` and cannot be scrubbed by it: add an `eng doctor` warning for token-like variables exported in the owner's shell.
3. W20 can be a **deterministic, no-model unit test**: start the launcher with a stand-in agent, read its argv and environment from a second process with the sysctl reader, assert no forbidden string. `launcher_proto.py` and its 33 tests are that test's template for 04b.
4. For an **interactive** Claude the first prompt cannot arrive on stdin (a terminal): use a 0600 file in a `denyRead` directory read by a `SessionStart` or `UserPromptSubmit` hook, or `--append-system-prompt-file <path>` (a path on argv, contents not). Stdin is for headless `-p` only. This is a design note, not tested against the real binary (01a items 1 and 6 own that).
5. Whether a **sandboxed Claude session** can read other processes is **open** until s10a runs (see above). Until then do not state it either way in DESIGN 2.3, keep rules (1) to (3) and the "refuse while another web-capable session is live" rule (they also cover unsandboxed plain starts and Codex), and keep the separate-macOS-user option (O-11) on the list.

**W16 (terminal-only).**
1. **Assert the OS write-deny, not ancestry** (already DESIGN 2.6): s02c shows `denyWrite` blocks Bash writes to control paths; the development run above shows it stops the pty attacker that defeats ancestry. W16's positive path stays an owner-run step (01c item 5).
2. Ancestry and `/dev/tty` stay as a friendly prompt and accident protection, unit-tested with an injected process table. A verb must not shell out to `ps`, must not `open("/dev/tty", "r+")`, and must not take any decision from them.
3. **Sentinel:** use a dedicated per-machine sentinel file inside the per-machine config directory (already in every generated deny list), **hard-coded in the verb** (never an argument, never an environment variable: a session could point the check at a file it can read), created by `setup.sh`, not a GitHub credential file that may not exist. Exit codes 6 (sandboxed) and 7 (cannot tell) both refuse. It does not defend against an unsandboxed plain session (outside the guarantee, DESIGN 2.3).
4. Do not rely on a sandbox refusing to create a pty. It was observed in a different build and is unconfirmed on the pinned one (s10d).

**Open, to be closed by one unsandboxed command (3 calls):** s10a (is the exposure real on 2.1.287?), s10d (which layer stops the attacker inside the Claude sandbox), s10e (the sentinel inside the Claude sandbox). A FAIL of s10a is good news and changes only the wording of DESIGN 2.3; a FAIL of s10d (a record created under the deny) would stop the slice.
