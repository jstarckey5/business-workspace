# brain/lessons

**Holds:** approved one-line lessons, one loop for both agents (spec 03; DESIGN 3.2; measured and pruned by spec 10). One file per lesson, `ls_<8 hex>.yaml` (JSON content): `id`, `line` (one imperative sentence), `cost_note`, `piece`, `phase`, `scope`, `when`, `tags`, `evidence_id`, `failing_case`, `applies_to`, `tested_on` (agent, **pinned model id**, date, verdict; a verdict expires when the model id changes), `expires`, `derived_into`. `vocab.json` is the closed vocabulary (phases, scopes, when, tags, verdicts) plus the public list of proper nouns and our own verbs the scanner allows. The scanner is an accident catcher, not a boundary: the real control is the other operator's approval. None exists yet; the first arrives through `promote` in spec 10.

**Must never contain:** client names, numbers, secrets.
