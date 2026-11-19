"""`eng admin new-piece | split-piece | retire-piece` (spec 06): an agent session may run them on the owner's instruction. The act
goes outward (a GitHub repo, a retirement), so it needs an explicit `--yes` flag; without it the verb prints what it would do and stops."""
import sys

from . import newpiece, paths

TASKS = ("new-piece", "split-piece", "retire-piece")
USAGE = ("usage: eng admin new-piece <name> --kind open|sealed --purpose \"<one line>\" --yes\n"
         "       eng admin split-piece <rm_id> --yes\n       eng admin retire-piece <pc_id> --yes")


def parse_new(args):
    name, opts = None, {}
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--kind", "--purpose") and i + 1 < len(args):
            opts[a[2:]] = args[i + 1]
            i += 2
        elif a.startswith("-") or name is not None:
            raise ValueError("unexpected argument %r" % a)
        else:
            name = a
            i += 1
    if not name or "kind" not in opts or "purpose" not in opts:
        raise ValueError("a name, --kind and --purpose are required")
    return name, opts["kind"], opts["purpose"]


def run(argv, deps=None, services=None):
    task, rest = argv[0], argv[1:]
    yes = "--yes" in rest
    rest = [a for a in rest if a != "--yes"]
    root = paths.tool_root()
    try:
        svc = services or newpiece.default_services(root, paths.config_dir(), paths.state_dir(), yes=yes)
        if task == "new-piece":
            name, kind, purpose = parse_new(rest)
            r = newpiece.create(root, name, kind, svc, purpose)
            print("created %s (%s); skeleton pushed on branch setup/skeleton for review.\n"
                  "Next: ./machinery/bin/eng brain skills --write (the new piece's own AGENTS.md, CLAUDE.md, skills and the "
                  "template-hash list), review the diff, commit it, then ./machinery/bin/eng repin" % (r.piece["id"], r.piece["repo"]))
        elif task == "split-piece":
            if len(rest) != 1:
                raise ValueError("split-piece takes one room id")
            from . import tools
            cfg = tools.read_config(paths.config_dir() / "tools.json")
            sealed = cfg.get("sealed_repo_path") or str(root / "pieces" / "clients")
            r = newpiece.split_piece(root, rest[0], svc, sealed_dir=sealed)
            print("room moved to %s (%s). Review the branch split/%s in the old sealed repo." % (r.piece["id"], r.piece["repo"], rest[0]))
        elif task == "retire-piece":
            if len(rest) != 1:
                raise ValueError("retire-piece takes one piece id")
            r = newpiece.retire_piece(root, rest[0], svc)
            print("retired. The clone moved to %s.\n%s" % (r.moved_to or "(none)", r.runbook))
        else:
            raise ValueError("unknown task")
    except (ValueError, newpiece.NewPieceError) as e:
        print("eng admin %s: %s\n%s" % (task, e, USAGE), file=sys.stderr)
        return 2
    return 0
