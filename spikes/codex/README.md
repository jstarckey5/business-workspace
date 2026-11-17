# spikes/codex

**Holds:** the spec 01b helpers for Codex: the local-primitive spikes that need no agent session (`run.py`, `spikes_local.py`, `lib/cxlab.py`, `results/`), and the owner's throwaway world for `docs/checklists/01b.md` (`make_world.py`, `hooks/`, `templates/`).

**Must never contain:** real client data, credentials or contacts; anything that reads, lists or writes a real `~/.codex`, `~/.claude`, `~/.config`, `~/.ssh` or Keychain (the lab and the world builder refuse such a destination); any call that starts a model session (`codex exec`, `review`, `login`, `resume`, a bare prompt): the harness guard refuses them, per O-3 and `docs/external-questions.md` Q-A2.

Run `python3.13 -I spikes/codex/run.py list`. Re-run on any Codex binary change: `python3.13 -I spikes/codex/run.py run all`. The owner's real-session checks are in `docs/checklists/01b.md`; `python3.13 -I spikes/codex/make_world.py` builds the throwaway world they use.
