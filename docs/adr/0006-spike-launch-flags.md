# ADR 0006: Spike results, Claude Code launch flags (spec 01a item 1)

Status: recorded 2026-11-17 on the exact pinned binary. Gates spec 02a and the launch function. Re-run (`python3.13 -I spikes/claude/run.py run s01a-tools-flag s01b-settings-file-hook s01c-setting-sources s01d-add-dir s01e-append-system-prompt-file s01f-connector-count s01g-binary-facts`, 35 headless calls) on any binary or model change.

## The binary (s01g, no model call)
- Path `/opt/homebrew/bin/claude`, a symlink to `/opt/homebrew/Caskroom/claude-code/2.1.287/claude`.
- `claude --version`: `2.1.287 (Claude Code)`. Model used: `claude-sonnet-5-5`.
- sha256 of the real file: `6eab8333fe2121553100d8f40bfada384a3e989b94f947e18ba6677a6fcb41ea`.
- `--help` lists `--add-dir`, `--setting-sources` (user, project, local), `--settings`, `--strict-mcp-config`, `--tools`, `--mcp-config`, `--allowedTools`; it does **not** list `--append-system-prompt-file` (only the `--bare` text mentions `--append-system-prompt[-file]`).

## Method
Fixture world only (`spikes/claude/lib/world.py`: a temp path with a space, a throwaway home, decoys). Every headless run used the harness flags `--setting-sources project --strict-mcp-config --mcp-config <empty>` plus `--permission-mode dontAsk`; the `user` source is never passed (`safe_sources` refuses it, unit tested). Evidence is the stream-json init event, hook marker files, Read tool results and `permission_denials`. The one exception is s01e, where the only observable is the model's reply; it uses a per-run unguessable token, so a reply ending with it can only have come from the file. Calls used: s01a 2, s01b 1, s01c 2, s01d 7, s01e 3, s01f 20, s01g 0 = **35**. (The `calls_used` field of `s01f-connector-count.json` says 23: the harness counts the delta of the shared counter, which includes three calls another author made in parallel. The counter's own labels show 20.)

## Results

| Spike | Verdict | Evidence |
|---|---|---|
| s01a `--tools` | **PASS** | init `tools == []` under `--tools ""`; `tools == ["Read"]` under `--tools Read`; `mcp_servers == []` in both. 1 launch each (deterministic). |
| s01b `--settings <file>` | **PASS** | A `SessionStart` hook in a `--settings` file ran, with the interpreter and the marker path both double-quoted and containing spaces (`hook_cmd`), and a second hook whose **script** path contains a space also ran. The settings file path itself contained a space. |
| s01c `--setting-sources` | **PASS** | `project`: markers `project` only (`local_marker == false`). `project,local`: both. **`.claude/settings.local.json` does NOT load under `project`.** |
| s01d `--add-dir=<abs>` | **PASS for the flag; the stated premise is FALSE** | See below. |
| s01e `--append-system-prompt-file` | **PASS** | Accepted in the space form (run 1) and the `=` form (runs 2, 3); 3/3 replies ended with `APPEND-<hex>`. Present in the binary though absent from `--help`. |
| s01f connector count | **PASS** | 20 launches (19 standard flags, 1 with `disableClaudeAiConnectors: true`), default tools (27): every init event had `mcp_servers == []` and zero `mcp__` tools; the key changed nothing (strict already sufficed). |
| s01g binary facts | **PASS** | Above. |

### s01d: a bare `Read` allow is blanket (design assumption false)
The spike was declared with `--allowedTools Read` in dontAsk mode, expecting a Read outside the cwd to be refused without `--add-dir`. **It was not refused**: the first run read the file in a sibling directory outside the cwd with no `--add-dir` (the canary reached the Read result). A bare `Read` allow rule lifts the working-directory confine for every path. With the allow rule removed (dontAsk only, no `--allowedTools`), a Read of the same file was **refused 3/3** (Read result an error, one `permission_denials` entry each, canary in no tool result) and with `--add-dir=<abs>` it **succeeded 3/3**. So the flag works and the `=` form is accepted; the allow rule was the thing that did not scope.

### s01c: what loads under `--setting-sources project`
Beyond the hook markers, the init event of every launch listed 3 plugins (all `@builtin`), 7 agents (the built-in set) and 22 skills (all bundled names; none of the owner's own skills), 27 default tools. So user-level plugins, skills and agents are **not** inherited under `project` on this binary (names are in `s01f-connector-count.json`, launch 1). Not tested here: user-level `CLAUDE.md` or memory (the init has a `memory_paths` field; item 7 owns auto-memory).

## Consequences for spec 02a and the launch function
The exact forms 02a may rely on (each observed on this binary):
1. `--setting-sources project` (value exactly `project`). If the launcher ever needs `settings.local.json`, it must pass `project,local`; under `project` that file is **ignored**, so a generated deny written to `settings.local.json` would silently not apply. Prefer `--settings <abs file>`, which loads regardless of sources. Never pass `user`.
2. `--settings <abs path>` (space form; spaces in the path are fine as argv). Hooks in it run; every hook command must quote each path (`"<abs>"`), a space-free wrapper is not needed for hooks.
3. `--strict-mcp-config --mcp-config <file containing {"mcpServers":{}}>` gives zero connector tools (0 of 20 launches). The launcher should still assert `mcp_servers == []` and no `mcp__` tool in the init event of every real launch (02c conformance), and may add `disableClaudeAiConnectors: true` to the generated settings as defence in depth: the key exists in the binary and a launch with it was identical, but strict alone already sufficed, so its own effect is **untested in isolation**. A launch **without** `--strict-mcp-config` was deliberately not run (it would connect the owner's real MCP servers); the owner may run that control at a terminal if the zero-connector result must be shown non-vacuous.
4. `--tools=<csv>` or `--tools=` (equals forms) and `--tools ""` / `--tools Read` (space forms) all produce exactly the listed tools. The default set is 27 tools including `Task`, `ListAgents`, `SendMessage`, `Workflow`, `Skill`, `Cron*`, `RemoteTrigger`, `WebSearch` and the `Artifact*` family, so **profiles must pass an explicit `--tools=` allowlist**; deny rules are not needed to remove tools and are weaker. Use the `=` form: `--tools`, `--allowedTools`, `--add-dir` and `--mcp-config` are variadic in `--help`, and only the `=` forms of `--tools` and `--add-dir` were verified here (`--allowedTools=` and `--mcp-config=` are untested; keep the prompt before variadic flags as the harness does).
5. `--add-dir=<abs>` (equals form) grants Read of that directory. **02a must never emit a bare `Read` allow rule or `--allowedTools Read`**: it makes reads unconfined and the working-directory boundary stops meaning anything. Use the default in-cwd read, `--add-dir=` for extra directories and path-scoped `Read(//abs/**)` rules; the sealed repo still needs its own `Read` deny and sandbox `denyRead` (spec 01a item 2). Whether a `Read` deny overrides a bare allow is not tested here.
6. `--append-system-prompt-file <abs>` or `--append-system-prompt-file=<abs>` is accepted and applied (3/3). Do not use `--help` as the source for what flags exist; this spike is the regression test. From `--help` (untested here): `--system-prompt-snapshot` defaults to `on`, so the appended text is recorded at the first request and **reused on resume even if a later launch passes different text**; a resumed session therefore does not pick up an updated policy text unless the launch passes `--system-prompt-snapshot off`.
7. The pinned binary and its sha256 are above; `eng doctor` already warns when the recorded hash changes.

Observed in `--help`, not tested, relevant to the launch function: `--bare`, `--restricted` (removes command-running tools, ignores user/project/local settings, confines file tools to the working directories) and `--safe-mode`.

## Harness note
`Ctx.calls()` in `spikes/claude/lib/spiketools.py` reports the shared counter's delta, so parallel authors inflate each other's `calls_used`. Fix by counting this context's own `reserve` labels.
