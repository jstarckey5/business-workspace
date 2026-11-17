# brain/facts

**Holds:** (1) verified facts the agents may rely on, one file each: `ft_<8 hex>.json` with `id`, `subject` (slug), `value`, `claim`, `source_url` (https, no query string or fragment), `quote` (at most 60 words, copied from the source), `as_of`, `expires` (a later date) and `tags`. Checked by `bwlib/facts.py` through `eng audit`; an expired fact is re-verified or deleted. None exists yet: a fact is added only with a real source. (2) `rules.json`: the **rules register**, not a fact. Every bullet rule in `AGENTS.md` (the twelve starred invariants, working rules, output rules, escalation) has one entry with its exact line, tags, a cost note and a prune path; the starred invariants come from the clients analysis (section 9) and each line cites the DESIGN section that states it. A rule with no entry, or an entry with no cost note, is an audit finding.

**Must never contain:** client information, names, secrets.
