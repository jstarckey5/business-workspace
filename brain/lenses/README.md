# brain/lenses

**Holds:** reasoning lenses used by playbooks (spec 03). One short file per lens: `Question`, `Output field` (`lens_answers.<file name>`), `Stop condition`, `Cost note`. A playbook declares which lenses it runs; every declared lens must have a non-empty answer (an obligation, sampled by a person). The operator's own multi-frame tool is not available in sealed rooms, so these stand in. Checked by `bwlib/lenses.py`.

**Must never contain:** client information.
