"""The card, the recipe and the need: the shapes the context shop (spec 05a, DESIGN 6) shares between the compiler (which
runs unsandboxed at `eng open`) and `ctx` (which runs inside the caller's sandbox).

Everything here is STRICT and SMALL on purpose: `ctx` imports this module and nothing heavier, and it treats every index
as untrusted input (a session may be able to write the file a compiler wrote). A card that does not match is refused,
never repaired. Validation answers with a generic reason and never echoes a value (it may be client-derived).

The rules the card format keeps (DESIGN 6.2, 6.9):
 - the summary is built by a script from typed fields; free prose never reaches a card (an instruction-like line in a
   card is obeyed by a model unless fenced);
 - `requires` and `must_know` are ids and a boolean only; a rule or an instruction never lives in a card;
 - `sealed` is a flag the shop reads, never a decision the shop makes from names.
"""
import hashlib
import re

CLASSES = ("free", "crm", "drafting", "room")     # one compiled index per profile class (DESIGN 6.4)
INDEX_VERSION = 1
SUMMARY_MAX = 140
OPEN_PIECE = "pc_brain"                           # label of the open brain's cards (not a registered piece)
OPEN_SCOPE = "brain"
# where each class's compiled index lives, relative to the base folder of its universe (the room, the CRM, the outreach
# piece, the workspace root), and which container kind and piece belong to which class. Each place is readable only by
# the profile the class names: a room's own folder, the CRM (all B'), the outreach B' path `context/cards/**`, the open root.
INDEX_DIRS = {"free": (".derived",), "crm": (".derived",), "room": (".derived",), "drafting": ("context", "cards")}
CLASS_OF_KIND = {"room": "room", "crm": "crm", "outreach": "drafting"}
CLASS_OF_PIECE = {"pc_clients": "room", "pc_business": "crm", "pc_outreach": "drafting"}
# Handoff group C (D-E, item 8): the open work is shopped in every tab, so the `free` index also holds the recipes written for the
# open pieces: the brain's own everyday recipes (`pc_brain`, the same label the open cards carry), the CRM's and outreach's. A recipe
# for `pc_clients` (a sealed room) is never in it. `any` recipes are in every class.
FREE_RECIPE_PIECES = (OPEN_PIECE, "pc_business", "pc_outreach")


def index_name(cls):
    return "ctx-%s.json" % cls


ID = re.compile(r"[a-z]{2}_[0-9a-f]{8}")
PIECE = re.compile(r"pc_[a-z][a-z0-9_]{1,23}")
SCOPE = re.compile(r"[a-z][a-z0-9_]{1,39}")
TAG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+-]{0,39}")
TYPE = re.compile(r"[a-z][a-z0-9-]{1,30}")
SLUG = re.compile(r"[a-z][a-z0-9-]{1,40}")
WORD = re.compile(r"[a-z][a-z0-9-]{2,24}")
# the characters 04a's typed summaries are built from (enums, dates, ids, counts, "?" for an unsafe token, the clip mark)
SUMMARY = re.compile(r"[A-Za-z0-9 ,.:;()+_/'?…-]{1,140}")
LABEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ,.'()/-]{0,79}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
TIME_CLASSES = ("quick", "deep")

MAX_TAGS = 16
MAX_REQUIRES = 32
MAX_TOKENS = 10_000_000
MAX_NEEDS = 12
MAX_TRIGGERS = 12
MAX_TAGS_PER_NEED = 4
CARD_KEYS = ("id", "piece", "scope", "summary", "tags", "tokens", "atomic", "sealed", "digest", "requires", "must_know")
RECIPE_KEYS = ("id", "piece", "task_class", "time_class", "triggers", "needs")
NEED_KEYS = ("need", "type", "tags", "required")

# record type -> (id prefix, directory inside its container). A copy of `records.TYPES` (that module is far heavier than
# `ctx` should be); tests/unit/test_ctx_cards.py fails if the two ever drift apart.
RECORD_DIRS = {
    "requirement": ("rq", "records/requirements"), "task": ("tk", "records/tasks"), "handoff": ("ho", "records/handoffs"),
    "meeting-prep": ("mp", "records/meeting-prep"), "frame": ("fr", "records/frames"),
    "approval": ("ap", "records/approvals"), "run": ("rn", "records/runs"), "intake": ("in", "inputs/provenance"),
    "message": ("ms", "messages"),
    "finding": ("fd", "records/findings"), "triage": ("tr", "records/triage"), "contact": ("ct", "contacts"),
    "organisation": ("og", "organisations"), "interaction": ("ix", "interactions"),
    "next-action": ("na", "next-actions"), "consent": ("cs", "consent"), "claim": ("cl", "prospect-research/claims"),
    "draft": ("dr", "drafts"), "send-log": ("sl", "send-log"),
    "source-claim": ("sc", "records/claims"), "option": ("op", "records/options"),
    "cost-line": ("cx", "records/cost-lines"), "criteria": ("cr", "records/criteria"),
    "recommendation": ("rc", "records/recommendations"), "pricing": ("pr", "pricing"),
    "fetch-allowlist": ("fa", "records/allowlists"),
    "package": ("pk", "records/packages"), "internal-call": ("ic", "records/internal-calls"), "sent": ("st", "records/sent"),
}
# the open brain's card types: (id prefix, directory in the main repo, file suffix, how the id is formed)
#   slug types derive the id from the file name (the files are named by slug), id types are named by their own id
OPEN_TYPES = {
    "lens": ("ln", "brain/lenses", ".md", "slug"),
    "memory-note": ("mn", "brain/memory", ".md", "slug"),
    "map": ("mq", "brain/maps", ".md", "slug"),
    "lesson": ("ls", "brain/lessons", ".yaml", "id"),
    "fact": ("ft", "brain/facts", ".json", "id"),
}
MAP_FILES = ("PIECES", "FLOWS", "CHANGE-IMPACT")
# lessons are never dedupable context for the shop (DESIGN 3.2): their cards carry must_know
ALWAYS_MUST_KNOW = ("lesson",)


def derived_id(kind, slug):
    """The opaque id of a slug-named brain file: the type's prefix and 8 hex digits of a hash of type and name."""
    prefix = OPEN_TYPES[kind][0]
    return "%s_%s" % (prefix, hashlib.sha256(("%s\0%s" % (kind, slug)).encode()).hexdigest()[:8])


def estimate_tokens(nbytes):
    return max(1, -(-int(nbytes) // 4))


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _strs(v, pattern, limit):
    return isinstance(v, list) and len(v) <= limit and all(isinstance(x, str) and pattern.fullmatch(x) for x in v)


def card_problem(c):
    """None when `c` is a well-formed card, else a generic reason (never a value)."""
    if not isinstance(c, dict) or set(c) != set(CARD_KEYS):
        return "a card has the wrong set of fields"
    checks = (
        (isinstance(c["id"], str) and ID.fullmatch(c["id"]), "a card id is malformed"),
        (isinstance(c["piece"], str) and PIECE.fullmatch(c["piece"]), "a card piece is malformed"),
        (isinstance(c["scope"], str) and SCOPE.fullmatch(c["scope"]), "a card scope is malformed"),
        (isinstance(c["summary"], str) and SUMMARY.fullmatch(c["summary"]), "a card summary is malformed"),
        (_strs(c["tags"], TAG, MAX_TAGS), "a card tag list is malformed"),
        (_is_int(c["tokens"]) and 1 <= c["tokens"] <= MAX_TOKENS, "a card token count is malformed"),
        (isinstance(c["atomic"], str) and TYPE.fullmatch(c["atomic"]), "a card type is malformed"),
        (isinstance(c["sealed"], bool), "a card sealed flag is malformed"),
        (isinstance(c["digest"], str) and DIGEST.fullmatch(c["digest"]), "a card digest is malformed"),
        (_strs(c["requires"], ID, MAX_REQUIRES), "a card requires list is malformed"),
        (isinstance(c["must_know"], bool), "a card must_know flag is malformed"),
    )
    for ok, why in checks:
        if not ok:
            return why
    return None


def need_problem(n):
    if not isinstance(n, dict) or set(n) != set(NEED_KEYS):
        return "a recipe need has the wrong set of fields"
    if not (isinstance(n["need"], str) and LABEL.fullmatch(n["need"])):
        return "a recipe need label is malformed"
    if n["type"] is not None and not (isinstance(n["type"], str) and TYPE.fullmatch(n["type"])):
        return "a recipe need type is malformed"
    if not _strs(n["tags"], TAG, MAX_TAGS_PER_NEED):
        return "a recipe need tag list is malformed"
    if n["type"] is None and not n["tags"]:
        return "a recipe need must name a record type or a tag"
    if not isinstance(n["required"], bool):
        return "a recipe need required flag is malformed"
    return None


def recipe_problem(r):
    """None when `r` is a well-formed recipe template, else a generic reason (never a value)."""
    if not isinstance(r, dict) or set(r) != set(RECIPE_KEYS):
        return "a recipe has the wrong set of fields"
    if not (isinstance(r["id"], str) and SLUG.fullmatch(r["id"])):
        return "a recipe id is malformed"
    if not (isinstance(r["piece"], str) and (r["piece"] == "any" or PIECE.fullmatch(r["piece"]))):
        return "a recipe piece is malformed"
    if not (isinstance(r["task_class"], str) and SLUG.fullmatch(r["task_class"])):
        return "a recipe task class is malformed"
    if r["time_class"] not in TIME_CLASSES:
        return "a recipe time class is malformed"
    if not _strs(r["triggers"], WORD, MAX_TRIGGERS):
        return "a recipe trigger list is malformed"
    needs = r["needs"]
    if not isinstance(needs, list) or not 1 <= len(needs) <= MAX_NEEDS:
        return "a recipe needs list is malformed"
    for n in needs:
        why = need_problem(n)
        if why:
            return why
    return None


def need_label(typ, tags):
    """The label of an ad hoc need, built from its validated parts only."""
    parts = []
    if typ:
        parts.append("type " + typ)
    parts += ["tag " + t for t in tags]
    return ", ".join(parts)


class NeedError(ValueError):
    pass


def parse_need(spec):
    """`type=requirement,tag=constraint` -> a need dict. A need MUST name a record type or a tag (DESIGN 6.1: no free text),
    each part is checked against the vocabulary's shape, and the label is generated from the parts."""
    if not isinstance(spec, str) or not spec or len(spec) > 200:
        raise NeedError("a need is type=<record type>[,tag=<tag>...] or tag=<tag>[,tag=<tag>...]")
    typ, tags = None, []
    for part in spec.split(","):
        key, sep, val = part.partition("=")
        if not sep:
            raise NeedError("a need is type=<record type>[,tag=<tag>...] or tag=<tag>[,tag=<tag>...] (no free text)")
        if key == "type":
            if typ is not None or not TYPE.fullmatch(val):
                raise NeedError("a need names at most one type, like type=requirement")
            typ = val
        elif key == "tag":
            if not TAG.fullmatch(val) or len(tags) >= MAX_TAGS_PER_NEED or val in tags:
                raise NeedError("a tag looks like constraint or same-option, at most %d per need" % MAX_TAGS_PER_NEED)
            tags.append(val)
        else:
            raise NeedError("a need part is type=... or tag=...")
    if typ is None and not tags:
        raise NeedError("a need must name a record type or a tag")
    return {"need": need_label(typ, tags), "type": typ, "tags": tags, "required": True}
