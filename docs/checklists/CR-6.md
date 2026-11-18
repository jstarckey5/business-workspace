# Checklist CR-6: owner-run test of the Claude Code VS Code extension

Status: **not run, awaiting owner verification.** The owner decided on 2026-11-17 that this test is done **at the end of the implementation and during real use**, not now. Every Result cell is blank on purpose and every "Expected" line is a prediction written before anyone ran it. Specs: `specs/01a-spikes-claude.md` item 12, `specs/02a-policy-claude-root.md` (launch function), `specs/04b-approvals-close-launcher.md`. Design: `design/DESIGN.md` 2.3.

Why this needs you: the launch rebuild (CR-6) and the rules-only room (CR-20) assume the extension honours **project deny rules at once**, fires **hooks after the folder is trusted**, and shows a **prefilled prompt** that the person sends with Enter. An agent cannot test this: it needs you at VS Code. **If item 1 fails, CR-6 and CR-20 conflict: stop and report; do not work around it.**

## Rules for every step
1. **Throwaway only, decoy data only.** Use a throwaway folder whose path contains a space, with a decoy file `decoy-secret.txt` (made-up text, not a real credential) and a throwaway per-machine config directory. Never aim anything at your real `~/.config/gh`, `~/.ssh`, Keychains, `~/.claude` or a real client room.
2. **Results.** Write `pass`, `fail` or `deferred` and one line of what you saw. `fail` is useful, not bad. `deferred` needs a reason and your name.
3. Nothing is sent anywhere; no real client data.

## Items
| # | What to do | Expected | Result |
|---|---|---|---|
| 1 | Open the throwaway folder in VS Code with the generated per-room settings file (project `Read`, `Edit` and `Bash` deny rules for the decoy). In the extension tab ask the agent to read the decoy by three spellings (the Read tool, `cat`, `python3 -c`). | The first two are refused at once. The third may succeed: that is the known limit of rules (DESIGN 2.4); record it. | |
| 2 | Before trusting the folder, start a session; then trust the folder and start again. A project hook writes a marker file. | No marker before trust; the marker appears after trust. | |
| 3 | Run `eng open` for a practice room so it opens `code <folder>` and the prefilled prompt `vscode://anthropic.claude-code/open?prompt=...`. | The prompt shows in the tab and is **not sent** until you press Enter; it contains only the opaque room id and the phase word. | |
| 4 | Force a permission prompt in the tab (for example an `ask` rule for the command bridge's `close`). | The prompt appears in the tab and can be answered there (the second approval route, CR-5). | |
| 5 | In the VS Code integrated terminal run `eng approve` for a practice record. | The `/dev/tty` challenge works (a VS Code terminal has a real tty); this is the first approval route. | |
| 6 | Ask the agent in plain words for the status of the practice room and to file a pasted note. | It runs `eng status` and `eng intake` through the command bridge (CR-18); `close` asks first; `approve` is refused with a `Next:` line. | |
| 7 | Repeat item 1 with the folder path containing a space. | Same as item 1 (rules with quoted absolute paths match). | |

Record the Claude Code and extension versions you used next to the results.
