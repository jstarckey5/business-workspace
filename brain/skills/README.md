# brain/skills

**Holds:** the single source of skills, generated per agent by spec 02b. One folder per skill with a `SKILL.md` whose front matter has `name`, `description`, `invocation` (`model` or `explicit`), `read_only`, `scope` (`root` or `piece`), `tags` and `cost_note`. Only a read-only root skill may be model-invocable (`router`, `index`); playbooks and every action-taking skill are explicit-only. `AGENTS.md` lists at most twelve; `eng audit` checks the list against this folder (`bwlib/skills.py`, `bwlib/router.py`).

**Must never contain:** client information.
