# machinery/templates

**Holds:** templates and the allow lists the scanners read.
- `claude-project-settings.json`: the generic Claude project settings a launch directory must equal (pre-launch check, T17a).
- `shopping-rule.txt`: the canonical context-shopping rule; the root `AGENTS.md`, every generated piece `AGENTS.md` and each sub-brief template carry it byte for byte.
- `piece-agents.tmpl`: the layout of a piece's generated `AGENTS.md` (spec 02b; `bwlib/controlfiles.py` fills it from `design/standing-orders.txt`, `shopping-rule.txt`, `brain/policy`, `brain/skills` and the main `AGENTS.md`).
- `forbidden-allow.json`: the path-specific sha256 list of the generated instruction files and skills the pre-commit scan accepts (the scan refuses an instruction-named file in every directory), plus the `.claude/` baseline of a client room, marked `"in": "room"` and accepted only as `rm_<id>/.claude/...`. **Generated** by `eng brain skills --write`; never edit it by hand. `eng audit`, `eng doctor` and a unit test regenerate it in memory and compare, so any change to `AGENTS.md`, `brain/policy`, `brain/skills`, the registry, the standing orders or this folder's templates makes it stale until it is regenerated and committed.
- `room/`: the client room template: `README.md`, `gitignore` and `agents.tmpl`, the client invariants and client rules (CR-25). `eng new` copies `agents.tmpl` into each room as its own `AGENTS.md` (plus a `CLAUDE.md` that imports it); the clients piece's generated `AGENTS.md` carries the text between its `client-rules` marker lines. Its name is not `AGENTS.md` because the pre-commit scan refuses that name anywhere but a hash-listed path; the room copies are listed in `forbidden-allow.json` as `"in": "room"` entries.
- `recipes/`: the context shop's recipe templates (spec 05a), one JSON file per task class named `<recipe id>.yaml`, each a needs list whose every need names a record type or a tag. Control plane (pinned, write-denied to every model session); copied into each profile class's compiled index at `eng open`.

**Must never contain:** client data.
