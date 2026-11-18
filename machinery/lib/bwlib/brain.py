"""Everything the brain checks, in one place (spec 03): the content checks that `eng brain check` and `eng audit` share.

Each check returns Issues (brainfiles.Issue: level fail | warn | info). A fail blocks (exit 1); a warn is shown and does
not. Nothing here writes anything.
"""
from . import contextmd, facts, lenses, maps, memory, playbooks, router, rules, skills


def dedupe(issues):
    seen, out = set(), []
    for i in issues:
        key = (i.code, i.level, i.where, i.message)
        if key not in seen:
            seen.add(key)
            out.append(i)
    return out


def content_issues(root, *, identifiers, today=None, clones=None, cfg=None):
    issues = []
    issues += router.check(root)
    issues += rules.check(root)
    issues += skills.check(root)
    issues += playbooks.check(root)
    issues += lenses.check(root)
    issues += facts.check(root, today=today)
    issues += memory.check(root)
    issues += maps.check(root, clones=clones, cfg=cfg)
    issues += contextmd.check_file(root, identifiers)
    return dedupe(issues)


def failed(issues):
    return any(i.level == "fail" for i in issues)


def render(issues, ok_message="no findings"):
    if not issues:
        return ok_message
    order = {"fail": 0, "warn": 1, "info": 2}
    return "\n".join(i.line() for i in sorted(issues, key=lambda i: (order.get(i.level, 3), i.code, i.where, i.message)))
