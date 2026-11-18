"""Pre-commit scanner: secrets, forbidden filenames, size, identifier stub.

Rule: output names the path and line and NEVER prints the matched value or the line.
"""
import bisect
import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass

DEFAULT_MAX_BYTES = 1_000_000
MAX_LINE = 20_000

# Instruction files that a later session loads as trusted text. They are refused in EVERY directory (cold review M5: the old
# rule looked inside seven directory names and `drafts/CLAUDE.md`, `docs/AGENTS.md` and `deliverables/x/CLAUDE.md` passed
# the pre-commit and pre-push scan and travelled to the other operator through `eng close`).
FORBIDDEN_NAMES = frozenset({"claude.md", "agents.md", ".claude", ".codex", ".agents", "claude.local.md",
                             "agents.override.md"})
# The only exception without a hash: a repo's own control files, by their EXACT names at the repo root. The root `AGENTS.md`
# of the main repo is hand-written and approved through the control-plane review; a piece's is generated and also in the
# template-hash list. APFS folds case and Unicode, so a different spelling at the root is not the root file.
ROOT_CONTROL_FILES = frozenset({"AGENTS.md", "CLAUDE.md"})
# the room folders of the sealed repo (`rm_<4 to 8 hex>`): where an allow entry marked `"in": "room"` applies
ROOM_DIR = re.compile(r"rm_[0-9a-f]{4,8}/")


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
    "secret-bearer": "contains an Authorization header credential",
    "secret-url-password": "contains a URL with an embedded password",
    "forbidden-filename": "instruction or control file (a later session would load it as trusted text) that is not a generated copy",
    "file-too-large": "file is over the size budget",
    "secret-file": "credential or key file: no keys or tokens in any repo, per-machine files only (docs/SECRETS-POLICY.md)",
    "mailbox-export": "mailbox export: bulk mail is never stored in a repo (docs/SECRETS-POLICY.md)",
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


def _texts(data):
    """The readings of `data` that a token can hide in: latin-1 (every byte is a character, so ASCII and UTF-8 tokens are
    intact), then UTF-16 in both byte orders at both byte alignments (BOM or none, or a UTF-16 stretch inside a larger file).
    A UTF-16 token needs a NUL byte for every character, so a file without one has no second reading (cold review, minor 3)."""
    yield data.decode("latin-1")
    if b"\x00" in data:
        for start in (0, 1):
            for codec in ("utf-16-le", "utf-16-be"):
                yield data[start:].decode(codec, "replace")


_BREAK_JUNK = " \t\r\"'`\\+,"


def _joined(lines):
    """`(text, starts)`: the lines with the line breaks removed, and what usually surrounds a break in a split token (white space,
    quotes, a backslash, `+` or `,`) cut from both sides. `starts[i]` is where line i+1 begins in `text`. Linear: each line is
    stripped once and no pattern runs across lines."""
    out, starts, n = [], [], 0
    for line in lines:
        starts.append(n)
        part = line.strip(_BREAK_JUNK)
        out.append(part)
        n += len(part)
    return "".join(out), starts


def scan_secrets(path, data):
    """One finding per line. Every reading of the bytes is scanned line by line, and each reading again with its line breaks
    removed (only for the shaped tokens, never the assignment rule, which would join unrelated lines). A finding names the line
    where the match starts and never carries the matched text."""
    found = {}
    for text in _texts(data):
        lines = text.split("\n")
        for lineno, line in enumerate(lines, 1):
            if lineno in found:
                continue
            if len(line) > MAX_LINE:       # a minified blob: scan it in bounded windows (linear time)
                wins = [line[i:i + MAX_LINE] for i in range(0, len(line), MAX_LINE - 200)]
            else:
                wins = [line]
            for f in _scan_line(path, lineno, wins):
                found[lineno] = f
        if len(lines) > 1:
            joined, starts = _joined(lines)
            for i in range(0, max(len(joined), 1), MAX_LINE - 200):
                win = joined[i:i + MAX_LINE]
                for rule, pat in _SECRET_PATTERNS:
                    for m in pat.finditer(win):
                        first = bisect.bisect_right(starts, i + m.start())
                        last = bisect.bisect_right(starts, i + max(m.end() - 1, m.start()))
                        # a match inside one line was judged by the line pass; one that touches a flagged line is the same
                        # finding seen through the join (the glued text before a scheme name moves its start up a line)
                        if first == last or any(n in found for n in range(first, last + 1)):
                            continue
                        found[first] = Finding(path, first, rule, _MESSAGES[rule])
                        if len(found) > 500:       # a hostile file: the commit is refused anyway
                            return [found[k] for k in sorted(found)]
    return [found[k] for k in sorted(found)]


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


def _allowed(path, data, allow):
    """True when `data` is byte-identical to a generated file that is listed for THIS path (or, for an entry marked
    `"in": "room"`, for this path inside one room folder: the room's committed `.claude/` baseline)."""
    digest = hashlib.sha256(data).hexdigest()
    for entry in allow:
        if entry.get("sha256") != digest:
            continue
        want = entry.get("path")
        if entry.get("in") == "room":
            m = ROOM_DIR.match(path)
            if m and isinstance(want, str) and path[m.end():] == want:
                return True
        elif want == path:
            return True
    return False


def check_forbidden_name(path, data, allow=()):
    parts = [_fold(p) for p in path.split("/") if p]
    if not any(p in FORBIDDEN_NAMES for p in parts):
        return []
    if path in ROOT_CONTROL_FILES:
        return []
    if data is not None and _allowed(path, data, allow):
        return []
    return [Finding(path, None, "forbidden-filename", _MESSAGES["forbidden-filename"])]


# Spec 07d secrets policy: files that are secrets or bulk mail BY NAME (the content patterns above catch a token inside any file).
# An accident catcher, not a boundary: a renamed file passes. A fixture may be let through by an allow entry (exact path and hash).
SECRET_FILE_NAMES = frozenset({".env", ".netrc", ".git-credentials", ".pgpass", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"})
SECRET_FILE_EXTS = (".pem", ".p12", ".pfx", ".jks", ".keystore", ".kdbx")
ENV_TEMPLATES = frozenset({".env.example", ".env.sample", ".env.template", ".env.dist"})
MAILBOX_EXTS = (".mbox", ".mbx", ".pst", ".ost", ".olm", ".emlx")


def check_secret_filename(path, data=None, allow=()):
    parts = [p for p in path.split("/") if p]
    if not parts:
        return []
    base = _fold(parts[-1])
    rule = None
    if base in SECRET_FILE_NAMES or base.endswith(SECRET_FILE_EXTS) or (base.startswith(".env.") and base not in ENV_TEMPLATES):
        rule = "secret-file"
    elif base.endswith(MAILBOX_EXTS):
        rule = "mailbox-export"
    if rule is None:
        return []
    if data is not None and _allowed(path, data, allow):
        return []
    return [Finding(path, None, rule, _MESSAGES[rule])]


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
        findings += check_secret_filename(e.path, e.data, allow)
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
