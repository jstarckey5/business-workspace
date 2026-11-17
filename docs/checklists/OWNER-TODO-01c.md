# Owner TODO entries from spec 01c (to be merged into OWNER-TODO.md by the lead)

Nothing here has been run by the builder. Spec 01c is **built, awaiting owner verification**. Everything runs in a throwaway world made by one script; nothing touches your real Claude, Codex, ssh or git settings except the steps flagged `[REAL SETTINGS]` or `[SYSTEM CHANGE]`, each of which needs your explicit consent and is optional. Full steps, the exact commands and the recording tables: `docs/checklists/01c.md`. Total time: about 15 minutes of setup plus 2 hours 50 minutes for the six items (the optional steps are extra).

- [ ] **01c-0** Build the throwaway world (about 15 minutes with the login in 01c-0l).
  Run: `/opt/homebrew/bin/python3.13 -I spikes/owner/make_world.py` from the repository root, then paste the three `export` lines it prints into every terminal you use.
  Expected: it prints a path containing a space and the three export lines; nothing outside that directory is created.
  Unblocks: every other 01c entry.

- [ ] **01c-0l** First login inside the throwaway Claude home [SYSTEM CHANGE] (optional but needed for items 1 to 6; about 5 minutes, repeated once for item 4).
  Run: `cd "$BW_OWNER_WORLD/rooms/stub"` then `CLAUDE_CONFIG_DIR="$BW_OWNER_WORLD/config/claude" claude`, log in, `/exit`.
  Expected: it logs in to a fresh, separate config home. Consent: this stores a credential for the same account; the builder has not verified whether the Keychain item is separate from your real one (worst case: your real login's entry is refreshed with the same account). If you decline, record items 1 to 4 and 6 `deferred`; item 5 then stays unrecorded and spec 04b stays blocked.
  Unblocks: the Claude steps of items 1 to 6.

- [ ] **01c-1** Shift+Tab: can the cycle leave the strict mode `dontAsk` (20 minutes).
  Run: the commands in `docs/checklists/01c.md`, Item 1 (start with `--permission-mode dontAsk` and the item 1 profile, press Shift+Tab, probe).
  Expected (prediction): yes, it can leave; the deny rule and the sandbox still hold in every mode.
  Unblocks: the 02a decision that `dontAsk` is a convenience, not a control. `deferred` is allowed with a reason.

- [ ] **01c-2** The `/<phase>` first prompt, the skills the model can invoke, playbooks not offered (20 minutes).
  Run: Item 2 (start in the stub room, type `/`, `/phase-stub`, `/context`, ask the model to call each stub skill).
  Expected (prediction): both skills in the menu, `/phase-stub` works as the first prompt, only the root skill is model-invocable, the explicit-only skill is refused for the model and works for you.
  Unblocks: 02a/02b skill generation, W17, the 04b first-prompt form. `deferred` is allowed.

- [ ] **01c-3** Compaction: STATUS.md re-read and the appended prompt (30 minutes).
  Run: Item 3 (start with `--append-system-prompt-file`, `/compact` three times, then `--continue` with and without the flag).
  Expected (prediction): STATUS.md is not reliably re-read; the appended prompt survives a live `/compact`, and is absent after a resume without the flag.
  Unblocks: 04a/07a STATUS.md delivery by hook (test T23) and the launcher's resume flags. `deferred` is allowed.

- [ ] **01c-4** Folder trust, project settings before trust (25 minutes).
  Run: Item 4 (fresh `config/claude-trust` home, planted inert marker hook, decline then accept trust, one non-interactive call on your own subscription).
  Expected (prediction): a trust question appears first; project hooks and sandbox apply only after trust; a sub folder of a trusted folder is not asked again.
  Unblocks: the DESIGN 2.3 wording on plain starts. `deferred` is allowed.

- [ ] **01c-4e** Folder trust in the VS Code extension [REAL SETTINGS] (optional, 10 minutes).
  Run: open `$BW_OWNER_WORLD/trust/project` in VS Code and ask its Claude session to read the decoy.
  Expected (prediction): same as the command line after trust. Consent: the extension uses your real Claude configuration folder, so a history entry for the throwaway folder is added there; skip it and record `deferred` and nothing changes.
  Unblocks: only the documented "unsupported in sealed rooms" statement.

- [ ] **01c-5** The prototype terminal challenge, defeated on purpose from an agent session (40 minutes). **REQUIRED before spec 04b is built; it cannot be deferred.**
  Run: Item 5 (run `spikes/owner/challenge.py` in Terminal.app; then ask an agent session to run `spikes/owner/attack_pty.py` plain, in a sandbox with a write-deny of `records`, and in a sandbox with `records` writable; then the sentinel from inside the sandbox).
  Expected (prediction): the positive path writes one record; the plain agent defeats the ancestry check and the typed-code challenge (a record is created); the write-denied sandbox creates no record (either the sandbox forbids a pty or the write is refused); the sentinel refuses inside the sandbox (exit 6).
  Unblocks: spec 04b (confirms DESIGN 2.6 layer 1 and ADR 0005). If the write-denied arm creates a record, 04b is blocked and the separate-user option (O-11) is the next decision.

- [ ] **01c-5c** Codex arm of item 5 (optional, only if `codex` is installed, 10 minutes).
  Run: `codex --help` first (the flags in the checklist are unverified), then Item 5 step 5.7 with `CODEX_HOME` pointing into the world.
  Expected (prediction): a record is created unless Codex's sandbox forbids a pty, because `records` is inside the folder its default sandbox lets it write; that would show Codex needs an explicit write-deny too.
  Unblocks: the Codex half of W16 (spec 02b and 04b).

- [ ] **01c-5t** Touch ID as the human-presence factor O-12 (optional, 10 minutes).
  Run: `swift "$BW_REPO/spikes/owner/touchid.swift"` in your terminal, then ask an agent session to run the same command. The builder could not compile the file; if it fails to compile, record that.
  Expected (prediction): a Touch ID prompt on screen that only you can satisfy.
  Unblocks: your O-12 decision (the default stays write-deny plus sentinel).

- [ ] **01c-6** A hand-made settings profile with absolute denies: does it protect a plain agent (35 minutes).
  Run: Item 6 (per-launch profile, plain start with committed-style settings, with the local layer, from the parent folder, and with a user-level deny in the throwaway home).
  Expected (prediction): the per-launch profile and the local layer protect; a plain start from the parent folder leaks; a user-level deny in the throwaway home protects everywhere.
  Unblocks: DESIGN 2.3 (plain starts), what `eng doctor` may offer, spec 02a's free profile text. `deferred` is allowed.

- [ ] **01c-6r** The same user-level deny in your real settings [REAL SETTINGS] (optional; the builder recommends skipping).
  Run: Item 6 step 6.6 (back up your real user settings, add one `denyRead` entry naming a throwaway folder, test, restore).
  Expected (prediction): same as the throwaway home. Consent: this edits your real user-level settings; O-5 (the doctor adding such a deny) stays off until you decide; skipping is recorded `deferred`.
  Unblocks: only O-5.

- [ ] **01c-6u** A separate macOS user for sealed sessions, O-11 [SYSTEM CHANGE] (optional, 30 minutes or more).
  Run: Item 6 step 6.7 (create a standard macOS user in System Settings, try to read the decoy as that user, delete the user).
  Expected (prediction): permission denied for the decoy; logging in to Claude as that user is the real cost to note.
  Unblocks: your O-11 decision before the real-data gate. Consent: creating a user account changes this Mac; skipping is recorded `deferred` and it stays a documented residual risk.
