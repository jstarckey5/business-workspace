# registry

**Holds:** people.yaml, pieces.yaml, subprocessors.yaml and tool-versions.yaml (JSON-compatible in slice 1a). Opaque ids only.

- `people.yaml`: `{"people": [{"id": ..., "emails": [...]}]}`. `eng` maps the invoking person from the repo-local git email. The only address committed here is the owner's GitHub no-reply address; schema `machinery/schemas/people.schema.json`, loader `bwlib/people.py`.
- `pieces.yaml`: a list of pieces (id, kind, path, repo, owner, seal, pending, optional `b_prime`); schema `machinery/schemas/pieces.schema.json`, validation `bwlib/pieces.py`.
- `subprocessors.yaml`: `{"reviewed": date, "parties": [...]}`, every outside party that can see client material (spec 07d); schema `machinery/schemas/subprocessors.schema.json`, generator `bwlib/subprocessors.py`; `eng subprocessors --write` writes `docs/SUBPROCESSORS.md`, `--check` fails if it differs, `--schedule` prints the client-facing text (sent only as a draft a person sends).
- `tool-versions.yaml`: `{"tools": {"python"|"claude"|"codex": {"min", "max"}}}`, the tested range of each tool (spec 11); `bwlib/ops.py` reads it and `eng doctor` warns when a recorded version is outside it; widen it only through `docs/runbooks/update-tools.md`.

**Must never contain:** client names.
