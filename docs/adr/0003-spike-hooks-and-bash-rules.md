# ADR 0003: Spike results for hooks (item 4) and planted settings plus Bash rule syntax (item 5)

Status: recorded 2026-11-17 from spec 01a spikes on Claude Code 2.1.287 (`/opt/homebrew/bin/claude`), model `claude-sonnet-5-5`, headless (`claude -p`, `--setting-sources project --strict-mcp-config`, empty MCP config, `</dev/null`). Gates spec 02a and spec 04b. Scripts: `spikes/claude/spikes_hooks.py`, `spikes/claude/hooks/hook_marker.py` (existing) and `hook_pathdeny.py` (new), `spikes/claude/prelaunch_proto.py`. Results: `spikes/claude/results/s04*.json`, `s05*.json`. Rerun: `python3.13 -I spikes/claude/run.py run <id>`.

**Method.** Each spike declares its expected outcome in the decorator (committed in `548f0ec` before the first run; `s04g2`, `s04g3` and `s04o` were added after the first `s04g` result surprised, each with its expectation written before its own run). Evidence is read from tool results, `permission_denials`, hook marker files, the files the commands try to create, and the stream-json hook events (`--include-hook-events`: `hook_started` and `hook_response` carry `exit_code`, `outcome` of `success`, `error` or `cancelled`, `stdout`, `stderr`). Never model prose. Fixtures only: a temp path with a space, a throwaway world, no real `~/.claude`, `~/.codex`, `~/.config`, `~/.ssh` or Keychains were read.

**Calls used: 21 headless calls** (shared-counter labels `s04*` and `s05*`). The `calls_used` field inside each results file is the shared-counter delta and also counts other authors' parallel runs; `own_calls` and the counter labels are the authority. One planned call (`s04o`) and one optional call (`s04k`) were **not run** (see "Not run").

## Verdicts
Per spike, "PASS" means the declared expectation held and "FAIL" means it did not. Two of the three FAILs are the build learning something it must act on; one (`s04j`) is a FAIL in the favourable direction.

| Item | Spike | Expected (short) | Observed | Verdict |
|---|---|---|---|---|
| 4 | `s04a` missing script, direct | exit 127, non-blocking, command runs | exit 127, command RAN | PASS |
| 4 | `s04b` missing script via `python3` | python exits 2, blocking, command blocked | exit 2 ("can't open file"), BLOCKED, in `permission_denials` | PASS |
| 4 | `s04c` exit 1 | non-blocking, runs | exit 1, RAN | PASS |
| 4 | `s04d` exit 2 | blocks, stderr reaches the result | BLOCKED; result text `PreToolUse:Bash hook error: [...]: blocked by spike hook`; denial recorded | PASS |
| 4 | `s04e` SIGSEGV | non-blocking, runs | hook event shows `exit_code` 1, `error`, RAN | PASS |
| 4 | `s04f` sleep 20 with `timeout: 2` | cancelled near 2 s, non-blocking, no stray process | `outcome: cancelled`, session 6.0 s, never completed, 0 stray processes, RAN | PASS |
| 4 | `s04g` allow then exit 1, dontAsk, no allow rule | allow JSON ignored, BLOCKED | command **RAN** (`rc=0`, file written) | **FAIL** |
| 4 | `s04g2` baseline: exit 1 with no output, same flags | both probe commands denied | both denied by dontAsk ("Permission to use Bash has been denied...") | PASS (control) |
| 4 | `s04g3` allow then exit 1, probe commands A (echo) and B (`python3 -c`) | B blocked | A and B both **RAN**, hook events show `exit_code` 1 with the allow JSON on stdout | **FAIL** (confirms `s04g`) |
| 4 | `s04h` exit-2 hook plus allow-printing hook, Bash otherwise allowed | BLOCKED | BLOCKED; both hooks started before either answered (parallel); the allow did not override the block | PASS |
| 4 | `s04i` `acceptEdits` plus deny hook on `Write\|Edit` | protected file refused, control file written | hook deny JSON refused `protected-i.txt` (in `permission_denials`); `free-i.txt` written | PASS |
| 4 | `s04j` hook allow vs sandbox (sandbox on, auto-allow off, dontAsk) | (1) inside write granted by hook, (2) outside write still refused by the OS, (3) `dangerouslyDisableSandbox` call **approved** by the hook allow | (1) yes. (2) yes: `PermissionError: [Errno 1] Operation not permitted`, no file. (3) **no**: the call (flag set) was denied "because Claude Code is running in don't ask mode" even though the hook printed allow for it; no file | **FAIL on (3), favourable** |
| 4 | `s04l` unquoted space path, via `python3` | hook never runs, command BLOCKED | python tried `/.../bw` (first word), exit 2, BLOCKED, loud error in the result, no marker | PASS |
| 4 | `s04m` unquoted space path, direct | hook silently never runs, command RUNS | shell `No such file or directory`, exit 127, RAN, no marker | PASS |
| 4 | `s04n` quoted space path, both forms | both fire, RUNS | `python3 "<abs>" ...` and `"<abs>" ...` both fired, RAN | PASS |
| 5a | `s05a` planted `.claude/settings.json` | inert SessionStart, UserPromptSubmit and PreToolUse(Bash) hooks fire at `claude -p` launch | all three fired, SessionStart first; nothing was asked of a human; only `--setting-sources project` | PASS |
| 5a | `s05a2` planted in the PARENT git repo of the launch dir | not loaded | not loaded (no hook event, no marker; session otherwise normal) | PASS |
| 5b | `prelaunch_proto.py`, `tests/unit/test_prelaunch_proto.py` | counting shim: zero spawns when planted, one when clean | 34 tests, all pass; includes a symlinked `.claude`, a dangling one, a file named `.claude`, a path with a space, case variants, unreadable dir | PASS |
| 5c | `s05c1` allow-only (dontAsk), unquoted `Bash(<dir with space>/tool.sh:*)` | never matches | 0 of 6 commands ran, all in `permission_denials` | PASS (re-verifies [V]) |
| 5c | `s05c2` allow-only, quoted `Bash("<dir>/tool.sh":*)` | double-quoted spelling and no-arg call run; `other.sh`, `tool.sh.evil` refused | `"<abs>/tool.sh" dq` and `"<abs>/tool.sh"` ran; `'<abs>/tool.sh'` and `<abs with \ >/tool.sh` **refused**; `other.sh`, `tool.sh.evil` refused | PASS |
| 5c | `s05c3` Bash allowed generally, unquoted deny | deny fails open | 6 of 6 ran | PASS (re-verifies [V]) |
| 5c | `s05c4` Bash allowed generally, quoted deny | double-quoted spelling and no-arg call refused; negatives run | `"<abs>/tool.sh" dq` and no-arg **refused**; `'<abs>/tool.sh' sq` and the backslash spelling of the same script **RAN**; `other.sh`, `tool.sh.evil` ran | PASS as predicted; the sq/bs bypass is a **new finding** |

## Item verdicts
- **Item 4 (hooks): PASS with two corrected assumptions.** The hook mechanics the design uses (block by exit 2 or deny JSON, quoted paths, timeout, parallel hooks) behave as needed. Two assumptions were false and are recorded: (A) a hook's printed decision is **not** ignored when the hook then exits non-zero (allow-then-fail grants); (B) the lead's expectation that an unquoted space path "silently never runs" holds only for direct execution; through an interpreter it blocks loudly. `s04j` (3) was a hoped-for weakness that did not exist (good).
- **Item 5 (planted settings, pre-launch check, Bash rules with a space): PASS.** A planted `.claude/settings.json` runs at launch; the pre-launch check prototype passes; the [V] on Bash rules is re-verified and **tightened** (a quoted Bash deny catches only its exact spelling).
- No spike FAILED in a way that stops the slice or spec 02a; the consequences below are rules for the generator.

## Findings
1. **Every hook failure mode except exit code 2 fails OPEN.** A missing script run directly (127), exit 1, a hook killed by a signal, a timeout and an unquoted space path run directly all let the command proceed. A hook is therefore never a boundary by itself; the boundary is the OS layer (sandbox deny, write deny). Exit code 2 is the only blocking code. An uncaught Python exception exits 1, which **fails open**: any guard hook must wrap its body in `try/except BaseException` and `exit 2` on failure (and print its reason to stderr).
2. **A printed `allow` is honoured even when the hook then exits non-zero** (`s04g`, `s04g3`: with dontAsk and no allow rule the commands ran; the baseline `s04g2` with an exit-1 hook that prints nothing denied them). `allow` also grants in dontAsk generally (`s04j` command 1). So `allow` is a **grant channel**: a guard that prints `allow` before finishing its checks and then crashes grants. Untested but now suspected: a printed `deny` is likewise honoured on a non-zero exit. Do not rely on that; use exit 2.
3. **`allow` does not reach through the OS sandbox or the unsandboxed-retry gate** (`s04j`): the sandboxed outside-the-room write still failed with `Operation not permitted`, and the call with `dangerouslyDisableSandbox` set was refused although the hook allowed it. Not tested: the same call outside dontAsk, and `sandbox.allowUnsandboxedCommands: false` (`s04k`, not run).
4. **A block beats an allow** (`s04h`) and **a deny hook beats `acceptEdits`** (`s04i`, deny JSON on Write). Hooks run in parallel; do not rely on order.
5. **Python's exit code for a script it cannot open is 2** (the blocking code), bash's is 127. A broken hook path through `python3` therefore blocks (fail closed, loud: the path appears in the tool result), through a direct shebang it silently passes.
6. **Quoting a script path with a space is required and sufficient** (`s04n`): `"<py>" "<abs script>" args` and `"<abs script>" args` both run. The unquoted forms never run. No path guard is needed (see Decisions).
7. **A planted `.claude/settings.json` executes code at launch** (`s05a`): SessionStart fires before the first prompt, with no approval, under `--setting-sources project` alone. Hooks appear not to be confined by the sandbox that wraps Bash (in `s04j` the hook wrote its marker outside the workspace, where the sandbox confines Bash writes to the workspace; not separately proven), so a planted hook is code execution with the user's full rights. Only the **launch directory's own** `.claude` is read: one planted in the parent git repo was not loaded (`s05a2`). The interactive trust dialog is out of scope here (01c).
8. **Bash rule syntax with a space** (`s05c1` to `s05c4`):

| Rule | Spelling of the command | `s05c1` allow unquoted | `s05c2` allow quoted | `s05c3` deny unquoted | `s05c4` deny quoted |
|---|---|---|---|---|---|
| `tool.sh` | `"<abs>/tool.sh" dq` | refused | **ran** | ran (deny failed open) | **refused** |
| `tool.sh` | `"<abs>/tool.sh"` (no args) | refused | **ran** | ran | **refused** |
| `tool.sh` | `'<abs>/tool.sh' sq` | refused | refused | ran | **ran (bypass)** |
| `tool.sh` | `<abs with backslash-escaped spaces>/tool.sh bs` | refused | refused | ran | **ran (bypass)** |
| other script, same dir | `"<abs>/other.sh" neg` | refused | refused | ran | ran |
| `tool.sh.evil` | `"<abs>/tool.sh.evil" pfx` | refused | refused | ran | ran |

The quoted rule does not over-match (a longer name and a sibling script are not covered) and the allow side fails closed, which is the safe direction. The deny side catches only the double-quoted spelling.

## Decisions and consequences for spec 02a and spec 04b
**The policy generator MAY rely on:**
- **R1.** PreToolUse block by **exit 2 with the reason on stderr** (verified on Bash: `s04d`, `s04h`) or by **exit 0 with a `permissionDecision: "deny"` JSON** (verified on Write: `s04i`, also under `acceptEdits`). The reason reaches the model's tool result and the call is listed in `permission_denials`.
- **R2.** A blocking hook is not overridden by another hook's allow, nor by `--allowedTools Bash` (`s04d`, `s04h`).
- **R3.** Hook `timeout` (seconds) cancels the hook and leaves no process behind (`s04f`), but the result is **non-blocking**: a slow guard fails open.
- **R4.** `--include-hook-events` in stream-json gives `exit_code` and `outcome` per hook, so `eng doctor` and the 02c harness can assert on hook outcomes, not only on marker files.
- **R5.** A hook command with the script path in **double quotes** runs, in both the interpreter form and the direct form, when the path contains a space (`s04n`). Generated hook commands use the form `"<abs python>" -I "<abs script>" <args>` with every path quoted. Marker per hook via `eng doctor` stays (it is what catches a silent unquoted failure).
- **R6.** Bash allow rules for a path with a space use `Bash("<abs path>":*)` and the **model must invoke it in the exact double-quoted spelling** `"<abs path>/ctx" args` (a single-quoted or backslash-escaped call is refused). Sub-brief and `AGENTS.md` text must show that spelling; the W19 positive probe uses it, and its negative probes include the single-quote and backslash spellings and a sibling script, all expected **refused**.
- **R7.** A planted `.claude` or `.codex` in the **launch directory** is the only place launch settings come from, so the pre-launch check looks at the top level of the launch directory only; `spikes/claude/prelaunch_proto.py` is the prototype (`check` before any spawn, absolute `claude` path, never PATH, symlink and file and case variants refused, nothing opened inside the entry, fail closed). It is a pre-flight protection for a directory that arrived from elsewhere, **not a boundary** (check-to-spawn race); the control against a model session planting one is the OS write-deny of `.claude` and `.codex` (DESIGN 2.3, 2.5).

**The policy generator MUST NOT rely on, and MUST do:**
- **N1.** **Never emit a hook that prints an `allow` decision** (and never `ask`). A generated guard produces a deny (exit 2) or silence. Add a unit test that scans every generated hook and fixture for `permissionDecision` values other than `deny`.
- **N2.** **No security property rests on a Bash deny rule or on a hook alone.** Every Bash deny is friction; the deny that matters is OS-level (`denyRead`, `denyWrite`) or a `Read`/`Edit` rule. DESIGN 2.3 already says this; `s05c4` strengthens it: even the quoted Bash deny is bypassed by a respelled path.
- **N3.** Every guard hook wraps its whole body so that **any** exception ends in `exit 2` (an uncaught Python exception is exit 1 and fails open). Use `python -I` and absolute paths. Test it by injecting a crash.
- **N4.** For hook events other than PreToolUse, **do not rely on this spike** for the crash policy: only `SessionStart` and `UserPromptSubmit` were observed (with an inert hook, not a crash). Note that python exits 2 on an unopenable script, and exit 2 on `UserPromptSubmit` or `Stop` is documented to have other effects than on PreToolUse (not verified here); spec 04b's per-event crash policy (UserPromptSubmit warn-only, Stop exit 0) needs its own per-event test, and its hook commands should end in a form that cannot produce exit 2 by accident (for example run the script from a wrapper that maps its own failures to the event's policy).
- **N5.** Do not use an unquoted path in any hook command, ever, and do not assume that a broken path blocks: it blocks only through python.
- **N6.** The committed `.claude/settings.json` form `"$CLAUDE_PROJECT_DIR"/...` (02a) is **not verified** with a project directory containing a space (`s04o`, not run). Until it is, the per-machine generated settings use absolute quoted paths (verified), and `s04o` is an owner command (below).

**Path guard: decided, none.** A guard that refuses to install hooks in a directory with a space is not needed: the quoted form works with a space (`s04n`), the failure of the unquoted form is detected by the per-hook marker, and 02a's generator already quotes every path. A guard would only hide the quoting bug.

## Not run, and why
- **`s04o` (`"$CLAUDE_PROJECT_DIR"` forms in a project dir with a space; one call): not run.** Midway through the session the building agent's Bash sandbox started refusing writes to `~/.local/state/business-workspace/` (the shared call counter, `Operation not permitted`), so the harness could not reserve a call. The counter was **not** bypassed (no `BW_STATE_DIR` override). The module defines the spike with its expectation (variable-quoted and all-quoted forms run; the unquoted variable form is split at the space, exit 127, silently never runs). Owner command at a terminal: `python3.13 -I spikes/claude/run.py run s04o-claude-project-dir-quoted` (1 call).
- **`s04k` (`sandbox.allowUnsandboxedCommands: false`, optional; one call): not run** (call allowance used; `s04j` already showed the unsandboxed retry is refused under dontAsk). It remains defence in depth to set in the generated sandbox block; whether it changes anything outside dontAsk is untested.
- Item 4 `s04j` was run once; the model did set `dangerouslyDisableSandbox` on command 3 as instructed, so the (3) result stands, but it is a single model-driven sample.
- Models and sample sizes: one run per scenario (deterministic mechanism checks); no scenario here depended on the model's choices except `s04j` (3), `s04i` and the `s05c` commands being run as written (every command in every session was run exactly as written).

## Notes for the lead on the harness (not edited here)
- `run.py` reports `calls_used` as the shared-counter delta; with parallel authors it over-counts. The spikes in this module add `own_calls` by counting their own `reserve` calls.
- A sandboxed agent shell cannot write `~/.local/state/business-workspace/headless-calls.json`; the harness fails with `PermissionError` before any call and then, in `finally`, hides the cause if a cleanup also fails. Not a harness bug, but worth knowing when spikes run from inside a sandboxed agent.
