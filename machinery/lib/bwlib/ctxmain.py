"""The `ctx` command (spec 05a; DESIGN 6.4): `plan`, `receipt`, `fetch`, `more`.

A dedicated binary, allowlisted by absolute path in the profiles that may shop (rule form per DESIGN 2.3), run with the pinned
interpreter and `-I`. It runs INSIDE the caller's sandbox and keeps the contract of DESIGN 6.4:
 - a fixed set of subcommands; arguments are typed needs (`type=<record type>` and `tag=<tag>`), recipe ids and OPAQUE ids;
   there is no `--index`, no path option and no environment input: the environment is never read, and the universe comes from
   what the sandbox lets this process read (the compiled index it can open), never from a session id;
 - the universe is found by walking up from the working directory to the nearest container marker and trying that class's
   index, then the open (`free`) index at the workspace root; an index the sandbox cannot read, or that cannot be trusted, is
   skipped silently, so a free session that wanders into a room folder simply gets the open universe;
 - every answer, including a refusal about an id, is printed inside the nonce fence (stdout); usage errors and "no index"
   go to stderr with a `Next:` line; an id outside the universe gets ONE identical answer (exit 3);
 - nothing here imports another `eng` verb: a free session cannot reach any other `eng` form through `ctx`.
Exit codes: 0 ok, 2 usage, 3 a request could not be met (an unavailable id or recipe), 4 no usable index, 5 internal error.
"""
import os
import sys
from pathlib import Path

import jsonload

from . import container, ctxcards, ctxshop

EXIT_OK, EXIT_USAGE, EXIT_UNAVAILABLE, EXIT_NO_INDEX, EXIT_INTERNAL = 0, 2, 3, 4, 5
MODES = ("plan", "receipt", "fetch", "more")
MAX_WALK = 24
USAGE = ("usage: ctx plan    [--recipe <recipe id>] [--need type=<record type>[,tag=<tag>...]]... [--budget items=N,tokens=N]\n"
         "       ctx receipt [--recipe <recipe id>] [--need type=<record type>[,tag=<tag>...]]...\n"
         "       ctx fetch   <id> [<id>...]\n"
         "       ctx more    <id>\n"
         "A need names a record type or a tag (tag=<tag>), never free text. Ids look like rq_0a1b2c3d.")


class Usage(Exception):
    pass


def tool_root():
    """The main repo that holds this machinery (machinery/lib/bwlib/ctxmain.py -> the repo root)."""
    return Path(__file__).resolve().parents[3]


def parse(argv):
    """argv -> {mode, recipe, needs, ids, budget}. Strict: any word that is not part of the grammar is a usage error."""
    if not argv or argv[0] not in MODES:
        raise Usage("a subcommand is one of: plan, receipt, fetch, more")
    mode, rest = argv[0], list(argv[1:])
    out = {"mode": mode, "recipe": None, "needs": [], "ids": [], "budget": None}
    if mode in ("fetch", "more"):
        if (mode == "more" and len(rest) != 1) or not 1 <= len(rest) <= ctxshop.HARD_ITEMS:
            raise Usage("%s takes %s" % (mode, "one id" if mode == "more" else "1 to %d ids" % ctxshop.HARD_ITEMS))
        for a in rest:
            if not ctxcards.ID.fullmatch(a):
                raise Usage("an id looks like rq_0a1b2c3d (ids only, never a path or a name)")
        out["ids"] = rest
        return out
    i = 0
    while i < len(rest):
        flag = rest[i]
        if flag not in ("--recipe", "--need", "--budget") or i + 1 >= len(rest) or (flag == "--budget" and mode == "receipt"):
            raise Usage("unknown option or missing value")
        val = rest[i + 1]
        i += 2
        if flag == "--recipe":
            if out["recipe"] is not None or not ctxcards.SLUG.fullmatch(val):
                raise Usage("one --recipe <recipe id> at most")
            out["recipe"] = val
        elif flag == "--need":
            if len(out["needs"]) >= ctxcards.MAX_NEEDS:
                raise Usage("at most %d needs" % ctxcards.MAX_NEEDS)
            try:
                out["needs"].append(ctxcards.parse_need(val))
            except ctxcards.NeedError as e:
                raise Usage(str(e)) from None
        else:
            if out["budget"] is not None:
                raise Usage("one --budget at most")
            out["budget"] = _budget(val)
    if out["recipe"] is None and not out["needs"]:
        raise Usage("give --recipe <id> or at least one --need")
    return out


def _budget(text):
    kw = {}
    for part in text.split(","):
        key, sep, val = part.partition("=")
        if not sep or key not in ("items", "tokens") or key in kw or not val.isascii() or not val.isdigit() or len(val) > 9:
            raise Usage("a budget is items=N,tokens=N with whole numbers of at least 1")
        kw[key] = int(val)
    try:
        return ctxshop.Budget(**kw)
    except ctxshop.ShopError as e:
        raise Usage(str(e)) from None


# ------------------------------------------------------------------------------------------------ the universe

def piece_dir(root, piece_id):
    """The folder of an OPEN piece from the registry (ids and relative paths only), or None."""
    try:
        data = jsonload.load(Path(root) / "registry" / "pieces.yaml")
        for p in data:
            if p.get("id") == piece_id and p.get("seal") is False:
                rel = p["path"]
                parts = rel.split("/")
                if not isinstance(rel, str) or rel.startswith("/") or any(x in ("", ".", "..") for x in parts):
                    return None
                d = Path(root).joinpath(*parts)
                return d if d.is_dir() and not d.is_symlink() else None
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None
    return None


def bases_for(cls, base, root):
    """{piece id: folder} the card types of this class resolve their files under (only OPEN pieces: `piece_dir` never returns a
    sealed one)."""
    if cls == "room":
        out = {"pc_clients": base}                  # CR-2: a room's index also holds the open pieces' cards (CRM, outreach)
        for pid in ("pc_business", "pc_outreach"):
            d = piece_dir(root, pid)
            if d is not None:
                out[pid] = d
        return out
    if cls == "crm":
        return {"pc_business": base}
    if cls == "drafting":
        out = {"pc_outreach": base}
        crm = piece_dir(root, "pc_business")
        if crm is not None:
            out["pc_business"] = crm
        return out
    out = {}                                        # free (handoff group C, D-E): the open pieces' cards live in its index too
    for pid in ("pc_business", "pc_outreach"):
        d = piece_dir(root, pid)
        if d is not None:
            out[pid] = d
    return out


def candidates(cwd, root):
    """[(class, base folder)] to try, most specific first: the nearest container above the working directory, then the open
    index at the workspace root. A container whose marker cannot be read (the sandbox denies it) is passed over."""
    out = []
    try:
        d = os.path.realpath(cwd)
    except OSError:
        d = None
    for _ in range(MAX_WALK):
        if d is None:
            break
        try:
            kind = container.marker_kind(d)
        except (container.ContainerError, OSError):
            kind = None
        if kind in ctxcards.CLASS_OF_KIND:
            out.append((ctxcards.CLASS_OF_KIND[kind], Path(d)))
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    out.append(("free", Path(root)))
    return out


def universe_ok(idx, cls, base):
    """True when the index's universe is the folder it was found in (a room index copied into another room, or a CRM index
    in the wrong place, is refused rather than trusted)."""
    if cls == "free":
        return idx.universe == "workspace"
    if cls == "crm":
        return idx.universe == "pc_business"
    if cls == "drafting":
        return idx.universe == "pc_outreach"
    try:
        return idx.universe == container.read(base).scope
    except container.ContainerError:
        return False


def open_universe(cwd, root):
    """(Index, FileReader) of the first candidate index that can be read and trusted, else IndexRefused."""
    for cls, base in candidates(cwd, root):
        path = base.joinpath(*ctxcards.INDEX_DIRS[cls], ctxcards.index_name(cls))
        try:
            idx = ctxshop.load_index_file(path, expect_class=cls, under=base)
        except ctxshop.IndexRefused:
            continue
        if not universe_ok(idx, cls, base):
            continue
        return idx, ctxshop.FileReader(bases_for(cls, base, root), root)
    raise ctxshop.IndexRefused("no context index can be read here. Next: ask the person to run eng open (it builds the index)")


# ------------------------------------------------------------------------------------------------ the command

def run(argv, cwd=None, root=None, out=None, err=None, nonce_fn=None):
    out = out if out is not None else sys.stdout
    err = err if err is not None else sys.stderr
    try:
        req = parse(argv)
    except Usage as e:
        err.write("ctx: %s\n%s\n" % (e, USAGE))
        return EXIT_USAGE
    root = Path(root) if root is not None else tool_root()
    try:
        index, reader = open_universe(cwd if cwd is not None else _cwd(), root)
    except ctxshop.IndexRefused as e:
        err.write("ctx: %s\n" % e)
        return EXIT_NO_INDEX
    try:
        needs = None
        if req["mode"] in ("plan", "receipt"):
            needs = (ctxshop.recipe_needs(index, req["recipe"]) if req["recipe"] else []) + req["needs"]
        text, plan = ctxshop.answer(index, reader, req["mode"], needs=needs, ids=req["ids"], budget=req["budget"],
                                    nonce_fn=nonce_fn)
    except ctxshop.ShopError as e:
        err.write("ctx: %s\n" % e)
        return EXIT_UNAVAILABLE
    out.write(text)
    out.flush()
    unavailable = any(l["why"] == ctxshop.WHY_UNAVAILABLE for l in plan.lines)
    return EXIT_UNAVAILABLE if unavailable else EXIT_OK


def _cwd():
    try:
        return os.getcwd()
    except OSError:
        return "/"


def main(argv):
    try:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
        return run(list(argv))
    except BrokenPipeError:
        return EXIT_OK
    except BaseException:                      # a refusal, never a traceback (it could carry a path or a value)
        try:
            sys.stderr.write("ctx: an internal error stopped this request. Next: ask the person to run eng doctor\n")
        except BaseException:
            pass
        return EXIT_INTERNAL
