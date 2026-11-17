"""Integrity manifest for machinery/vendor/*.py (the control-plane pin hashes it, spec 02a)."""
import hashlib
from pathlib import Path

NAME = "SHA256SUMS"


def _vendor(root):
    return Path(root) / "machinery" / "vendor"


def _entries(root):
    v = _vendor(root)
    return {p.relative_to(v).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(v.rglob("*.py")) if p.is_file()}


def compute(root):
    return "".join("%s  %s\n" % (h, name) for name, h in sorted(_entries(root).items()))


def write(root):
    (_vendor(root) / NAME).write_text(compute(root))


def check(root):
    manifest = _vendor(root) / NAME
    if not manifest.is_file():
        return ["machinery/vendor/%s is missing. Next: eng vendor --write" % NAME]
    expected = {}
    for line in manifest.read_text().splitlines():
        digest, _, name = line.partition("  ")
        expected[name] = digest
    actual = _entries(root)
    problems = []
    for name in sorted(set(expected) | set(actual)):
        if name not in actual:
            problems.append("vendor/%s is listed but missing" % name)
        elif name not in expected:
            problems.append("vendor/%s is not in the manifest" % name)
        elif expected[name] != actual[name]:
            problems.append("vendor/%s differs from the manifest" % name)
    return problems
