# Runbook: update a pinned tool (the agents, Python, git, gh, jq)

Status: written for spec 11 (trimmed), 2026-11-18. The pin is already built: `./setup.sh` records each tool's absolute path, real path, sha256 and version in the per-machine tools file (`~/.config/business-workspace/tools.json`, never in a repository); the launcher never resolves a tool through `PATH` and refuses a changed agent binary; `eng doctor` warns when any recorded tool changed since setup or when a version is outside its tested range (`registry/tool-versions.yaml`). Nothing here is automatic: an update is a decision a person makes at a terminal.

## Why a tested range
Every `[V]` fact in `design/DESIGN.md` was tested on one Claude Code build (2.1.287) and the Codex adapter on one Codex build (0.169.0). A newer build may change how deny rules, hooks or settings layers behave, so a build outside the range is not trusted until the checks below pass on it. The range is a claim about what was tested, not a wish.

## Steps
1. **Update one machine first.** Install the new build the usual way (Homebrew or the vendor's installer). Do not update during a client session, and not on the day a client deliverable is due.
2. **Re-record:** `./setup.sh`. It writes the new path, sha256 and version. `eng doctor` now reports the new version as outside the tested range: that warning is expected until step 4.
3. **Run the checks for that tool**, in this order, and read every line:
   - the machinery: `./machinery/bin/eng doctor` (no FAIL), then `./machinery/bin/eng test` and `./machinery/bin/eng test --slow`;
   - Claude Code: the spike checks on the new build (`docs/spikes-summary.md` lists them) and the owner checklist `docs/checklists/01c.md`; for a room, `eng open` on the practice room;
   - Codex: `./machinery/bin/eng agents check codex --force` (the model-free probes) and `docs/checklists/01b.md`;
   - Python: the full test tiers above are the check.
   A check that fails is a finding: do not widen the range, do not skip the check. Stay on the old build (re-run `./setup.sh` after restoring it) and write the failure in `specs/NEXT.md`.
4. **Widen the range only when step 3 passed.** Edit `registry/tool-versions.yaml` (`min` and `max`) on an admin branch the other operator approves (it is control plane: after the merge run `eng repin`), and write the build and the date in `docs/decisions.md`. For Codex also change `VERIFIED_BUILD` in `bwlib/codex_adapter.py` in the same change.
5. **Update the other machine the same day**, run `./setup.sh` and `eng doctor` there, and check that both machines show the same versions. Two machines on different builds is a warning to fix, not to live with.
6. **The editor.** The VS Code extension has its own version. After an update, repeat `docs/checklists/CR-6.md` items 1 and 2 (deny rules and hooks) and write the editor and extension versions in the checklist's result column.
7. **Monthly:** read the stable-channel release notes of Claude Code and Codex for security fixes; a security fix is a reason to run steps 1 to 5 now.

## What this does not do
- It does not stop a tool from updating itself in the background; `eng doctor` notices it (the sha256 differs) and the launcher refuses a changed agent binary until step 2.
- It does not pin `git`, `gh` or `jq` to a range (none is claimed): it only warns that the file changed.

Next: `./machinery/bin/eng doctor`
