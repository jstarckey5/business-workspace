# spikes/owner

**Holds:** throwaway prototypes for the owner-run checks of spec 01c (`docs/checklists/01c.md`): a world builder, a prototype terminal challenge and the script that attacks it, hand-made settings profiles, a stub skill, a throwaway `STATUS.md`, an optional Touch ID probe.

**Must never contain:** real client data, credentials or contacts; anything that reads or writes a real `~/.claude`, `~/.codex`, `~/.config`, `~/.ssh` or Keychain (the world builder refuses such a destination); the real approval verbs (those are spec 04b).

Run `python3.13 -I spikes/owner/make_world.py` to build the throwaway world; everything else points into it.
