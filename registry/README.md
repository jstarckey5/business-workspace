# registry

**Holds:** people.yaml and pieces.yaml (JSON-compatible in slice 1a). Opaque ids only.

- `people.yaml`: `{"people": [{"id": ..., "emails": [...]}]}`. `eng` maps the invoking person from the repo-local git email. The only address committed here is the owner's GitHub no-reply address; schema `machinery/schemas/people.schema.json`, loader `bwlib/people.py`.
- `pieces.yaml`: a list of pieces (id, kind, path, repo, owner, seal, pending, optional `b_prime`); schema `machinery/schemas/pieces.schema.json`, validation `bwlib/pieces.py`.

**Must never contain:** client names.
