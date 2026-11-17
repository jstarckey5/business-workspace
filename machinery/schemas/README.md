# machinery/schemas

**Holds:** JSON schemas for records (spec 04a, `records/`), for `registry/people.yaml` (`people.schema.json`) and for `registry/pieces.yaml` (`pieces.schema.json`), and the policy profile schema. They use the vendored validator's subset; rules it cannot express (uniqueness, no `..`, real calendar dates, consistency between fields) are checked in code next to each loader.

**Must never contain:** client data.
