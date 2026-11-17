"""Pre-commit scanner: secrets, forbidden filenames, size, identifier stub.

Rule: output names the path and line and NEVER prints the matched value or the line.
"""
import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass

DEFAULT_MAX_BYTES = 1_000_000
MAX_LINE = 20_000

# Directories whose contents are imported or generated material: instruction files are refused there.
GUARDED_DIRS = frozenset({
    "inputs", "imports", "imported", "research", "prospect-research", "fixtures", "fixture",
})
FORBIDDEN_NAMES = frozenset({"claude.md", "agents.md", ".claude", ".codex", ".agents", "claude.local.md",
                             "agents.override.md"})


def _fold(name):
    """APFS folds case and Unicode: `AGENT\u017f.md` opens `AGENTS.md`. Compare NFKC-casefolded, trailing dots and spaces cut."""
    return unicodedata.normalize("NFKC", name).casefold().rstrip(". ")


@dataclass(frozen=True)
class Finding:
    path: str
    line: object  # int or None
    rule: str
    message: str


@dataclass(frozen=True)
class Entry:
    path: str
    data: object  # bytes, or None when the content was not read (oversize)
    size: object = None

    @property
    def nbytes(self):
        return self.size if self.size is not None else len(self.data or b"")


_SECRET_PATTERNS = (
    ("secret-github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("secret-github-token", re.compile(r"github_pat_[A-Za-z0-9_]{22,}")),
    ("secret-aws-key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("secret-api-key", re.compile(r"sk-(?:ant|proj)-[A-Za-z0-9_\-]{20,}")),
    ("secret-api-key", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("secret-api-key", re.compile(r"[sr]k_live_[A-Za-z0-9]{16,}")),
    ("secret-api-key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("secret-api-key", re.compile(r"eyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("secret-bearer", re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{20,}")),
    ("secret-url-password", re.compile(r"[a-z][a-z0-9+.\-]{1,20}://[^\s:/@]{1,60}:[^\s@/]{4,80}@")),
    ("secret-private-key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")),
)
_ASSIGNMENT = re.compile(
    r"(?i)(?:secret|token|passw(?:or)?d|api[_-]?key|private[_-]?key|access[_-]?key|credential)"
    r"[\w.-]{0,40}[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9+/=_\-]{20,})"
)
_MESSAGES = {
    "secret-github-token": "looks like a GitHub token",
    "secret-aws-key": "looks like an AWS access key id",
    "secret-private-key": "contains a private key header",
    "secret-assignment": "assigns a high-entropy value to a secret-like name",
    "secret-api-key": "looks like an API key or token",
    "secret-bearer": "contains a bearer token",
    "secret-url-password": "contains a URL with an embedded password",
    "forbidden-filename": "instruction or control file in imported material, inputs, research or fixtures",
    "file-too-large": "file is over the size budget",
}


def _entropy(value):
    counts = {}
    for ch in value:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(value)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


def _high_entropy(value):
    return (len(value) >= 20 and any(c.isdigit() for c in value)
            and any(c.isalpha() for c in value) and _entropy(value) >= 3.5)


def scan_secrets(path, data):
    findings = []
    text = data.decode("latin-1")
    for lineno, line in enumerate(text.split("\n"), 1):
        if len(line) > MAX_LINE:           # a minified blob: scan it in bounded windows (linear time)
            wins = [line[i:i + MAX_LINE] for i in range(0, len(line), MAX_LINE - 200)]
        else:
            wins = [line]
        findings += _scan_line(path, lineno, wins)
    return findings


def _scan_line(path, lineno, wins):
    findings = []
    for line in wins:
        rules = [rule for rule, pat in _SECRET_PATTERNS if pat.search(line)]
        if not rules:
            for m in _ASSIGNMENT.finditer(line):
                if _high_entropy(m.group(1)):
                    rules.append("secret-assignment")
                    break
        for rule in rules[:1]:
            findings.append(Finding(path, lineno, rule, _MESSAGES[rule]))
        if findings:
            break                       # one finding per line, however many windows it spans
    return findings


def check_forbidden_name(path, data, allow=()):
    parts = [_fold(p) for p in path.split("/") if p]
    if not any(p in GUARDED_DIRS for p in parts[:-1]):
        return []
    if not any(p in FORBIDDEN_NAMES for p in parts):
        return []
    if data is not None:
        digest = hashlib.sha256(data).hexdigest()
        for entry in allow:
            if entry.get("path") == path and entry.get("sha256") == digest:
                return []
    return [Finding(path, None, "forbidden-filename", _MESSAGES["forbidden-filename"])]


def check_size(path, size, limit=DEFAULT_MAX_BYTES):
    if size > limit:
        return [Finding(path, None, "file-too-large",
                        "%s (%d bytes, limit %d)" % (_MESSAGES["file-too-large"], size, limit))]
    return []


def identifier_scan_stub(sealed_state):
    """DESIGN 2.2: fail closed when the sealed registry is expected but cannot be read.

    sealed_state: 'pending' (no sealed repo yet), 'present', 'missing' (expected, absent).
    The real identifier scan (client names from the sealed registry) arrives with spec 07a.
    """
    if sealed_state == "pending":
        return [], ["identifier scan: no sealed repo exists yet, so there are no client names to scan for"]
    if sealed_state == "present":
        return [], ["identifier scan: sealed repo present; the name scan is built in spec 07a (not yet active)"]
    return [Finding("(commit)", None, "identifier-scan-unavailable",
                    "the sealed repo is expected but is not readable here, so identifiers cannot be checked. "
                    "Next: run ./setup.sh to clone it, or ./machinery/bin/eng doctor")], []


def scan_entries(entries, allow=(), max_bytes=DEFAULT_MAX_BYTES):
    findings = []
    for e in entries:
        findings += check_size(e.path, e.nbytes, max_bytes)
        findings += check_forbidden_name(e.path, e.data, allow)
        if e.data is not None:
            findings += scan_secrets(e.path, e.data)
    return sorted(findings, key=lambda f: (f.path, f.line or 0, f.rule))


def _clean(text):
    return "".join("?" if (ord(c) < 32 or ord(c) == 127) else c for c in str(text))


def format_findings(findings):
    lines = []
    for f in findings:
        where = "%s:%d" % (_clean(f.path), f.line) if f.line else _clean(f.path)
        lines.append("%s: [%s] %s" % (where, f.rule, f.message))
    return "\n".join(lines)
