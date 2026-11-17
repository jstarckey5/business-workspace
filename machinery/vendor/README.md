# machinery/vendor

**Holds:** small, in-house, standard-library-only modules that other code depends on and that must not change unreviewed: `jsonload.py` (duplicate-rejecting JSON loader), `schemacheck.py` (minimal schema validator), `tomlw.py` (TOML writer). None is third-party code; nothing is downloaded. `SHA256SUMS` pins their bytes (`eng vendor --check`; the control-plane pin of spec 02a hashes it).

**Must never contain:** unreviewed downloads, client data, secrets. Keep it tiny: a new vendored file needs an ADR and a manifest update (`eng vendor --write`).
