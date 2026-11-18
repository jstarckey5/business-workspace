# machinery/templates

**Holds:** templates and the allow lists the scanners read (for example `forbidden-allow.json`, the path-specific hash list for instruction files that are byte-identical to a template; spec 02b fills it), and `recipes/`: the context shop's recipe templates (spec 05a), one JSON file per task class, `<recipe id>.yaml`, each a needs list whose every need names a record type or a tag. They are control plane (pinned, write-denied to every model session) and are copied into each profile class's compiled index at `eng open`.

**Must never contain:** client data.
