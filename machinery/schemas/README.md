# machinery/schemas

**Holds:** JSON schemas for records (spec 04a, `records/`), for `registry/people.yaml` (`people.schema.json`) and for `registry/pieces.yaml` (`pieces.schema.json`), the policy profile schema, and the context shop's card and recipe-template schemas (`ctx-card.schema.json`, `ctx-recipe.schema.json`, spec 05a; `bwlib/ctxcards.py` is the strict validator and re-checks every pattern with `fullmatch`). They use the vendored validator's subset; rules it cannot express (uniqueness, no `..`, real calendar dates, consistency between fields) are checked in code next to each loader.

**Must never contain:** client data.
