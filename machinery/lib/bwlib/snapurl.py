"""The URL rules of `engctl snapshot` (spec 07b; blueprint 6; T28), each from a tested bypass.

Why they exist: a claim's URL is authored by a session that holds the room's secrets, so a path, a query or a DNS label could carry
client data out. And a fetch must never reach an internal service. The rules protect the FETCH; they do not depend on the session
having no web (web is allowed in a room, CR-1).

Rules, in the order they are applied (every refusal names the rule, never the URL):
- a string of printable ASCII, at most 200 characters, `https://` and nothing else; no userinfo, no query string, no fragment,
  no `%` anywhere, no brackets or braces or `*` (curl would expand `[1-5]` into five requests unless run with `-g`), no backslash;
- the host is a plain DNS name: two or more labels of letters, digits and hyphens, the last one letters only (so no IPv4 spelling,
  decimal, octal or hex, and no `localhost`), no punycode (a non-ASCII name), no trailing dot; the port is 443 or absent;
- the host is on the operator-confirmed allowlist (the name itself or a subdomain of a listed domain: never a string suffix);
- the path is short, has at most 8 plain segments, climbs nowhere, and holds no segment that looks like data (a long hex or
  base64-ish token): a label or segment of 20 characters or more is refused when it is all hex, has high character entropy, flips
  between letters and digits four or more times or carries three or more capitals. This is a HEURISTIC (a covert channel in plain
  words is not excluded); the allowlist and the fetch log, which a person reads, are the controls that do not depend on it;
- the URL names no client identifier (alias, domain or canary of ANY room, the room's own included);
- the host is resolved ONCE with the resolver curl uses, EVERY answer must be a global address (not loopback, private, link-local,
  `100.64.0.0/10` (CGNAT and a Tailscale tailnet), `0/8`, multicast, broadcast, reserved, documentation, NAT64, 6to4, Teredo or an
  IPv4-mapped address), and curl is told to connect ONLY to that address (`--resolve`), which closes DNS rebinding and the
  differential where `0177.0.0.1` is loopback to curl but a public address to the system resolver;
- curl runs with `--proto =https --proto-redir =https --max-redirs 0 -g -q --noproxy '*'`, a size cap and a time cap; a redirect is
  followed by hand: its target must pass every rule above and stay on the same registrable domain, by a public-suffix list.

Standard library only; no network call is made by `check`, `scan_identifiers` or `curl_argv`; `resolve` calls the resolver it is given.
"""
import ipaddress
import math
import re
import socket
import unicodedata
from collections import Counter
from dataclasses import dataclass

MAX_URL = 200
MAX_SEGMENT = 60
MAX_SEGMENTS = 8
ENTROPY_FROM = 20          # a segment or label this long is checked for entropy
ENTROPY_MAX = 4.0          # bits per character; English slugs sit at 3.6 to 3.9, base64 of text above 3.9, random tokens above 4.0
LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\Z")
TLD = re.compile(r"[a-z]{2,24}\Z")
SEGMENT = re.compile(r"[A-Za-z0-9._~+-]+\Z")
HEX = re.compile(r"[0-9a-fA-F]{16,}\Z")
BAD_TLDS = ("localhost", "local", "internal", "lan", "home", "corp", "intranet", "private")


class UrlRefused(ValueError):
    """A refusal that names the rule, never the URL (it may carry client data)."""


@dataclass(frozen=True)
class Parsed:
    host: str
    path: str


def entropy(text):
    """Shannon entropy of the characters of `text`, in bits per character (0.0 for an empty string)."""
    if not text:
        return 0.0
    n = len(text)
    return -sum(c / n * math.log2(c / n) for c in Counter(text).values())


def _flips(piece):
    kinds = ["d" if c.isdigit() else "l" if c.isalpha() else "-" for c in piece]
    kinds = [k for k in kinds if k != "-"]
    return sum(1 for a, b in zip(kinds, kinds[1:]) if a != b)


def _looks_like_data(piece):
    if HEX.match(piece):
        return True
    if len(piece) < ENTROPY_FROM:
        return False
    return (entropy(piece.lower()) > ENTROPY_MAX or _flips(piece) >= 4
            or (sum(1 for c in piece if c.isupper()) >= 3 and any(c.islower() for c in piece)))


def _listed(host, allow):
    if not isinstance(allow, (list, tuple)):
        return False
    for d in allow:
        if isinstance(d, str) and d and (host == d or host.endswith("." + d)):
            return True
    return False


def check(url, allow):
    """The parsed host and path of a URL that passes every shape rule and is on the allowlist, else UrlRefused."""
    if not isinstance(url, str):
        raise UrlRefused("the URL is not a string")
    if not url or len(url) > MAX_URL or not all(0x21 <= ord(c) <= 0x7e for c in url):
        raise UrlRefused("the URL must be 1 to %d printable ASCII characters with no space" % MAX_URL)
    if not url.startswith("https://"):
        raise UrlRefused("only an https:// URL is fetched")
    rest = url[len("https://"):]
    if "?" in rest or "#" in rest:
        raise UrlRefused("a URL with a query string or a fragment is not fetched")
    if any(c in rest for c in "%@\\[]{}*|;'\"`$<>^!(),=&"):
        raise UrlRefused("the URL has a character that does not belong in a plain page address")
    authority, slash, path = rest.partition("/")
    path = "/" + path if slash else "/"
    if authority.count(":") > 1:
        raise UrlRefused("the host is not a plain DNS name")
    host, colon, port = authority.partition(":")
    if colon and port != "443":
        raise UrlRefused("only port 443 is allowed")
    host = host.lower()
    labels = host.split(".")
    if len(labels) < 2 or not all(LABEL.match(x) for x in labels) or not TLD.match(labels[-1]) or labels[-1] in BAD_TLDS \
            or any(x.startswith("xn--") for x in labels):
        raise UrlRefused("the host is not a plain DNS name (letters, digits and hyphens, a name and a suffix)")
    if any(_looks_like_data(x) for x in labels[:-1]):
        raise UrlRefused("a part of the host looks like data, not a name")
    if not _listed(host, allow):
        raise UrlRefused("the host is not on the confirmed domain list (eng approve --domains)")
    segments = path.split("/")[1:]
    if segments and segments[-1] == "":
        segments = segments[:-1]                  # one trailing slash is fine
    if len(segments) > MAX_SEGMENTS:
        raise UrlRefused("the path has too many parts")
    for seg in segments:
        if not seg or seg in (".", "..") or not SEGMENT.match(seg):
            raise UrlRefused("the path has an empty, climbing or unusual part")
        if len(seg) > MAX_SEGMENT:
            raise UrlRefused("a part of the path is too long")
        if _looks_like_data(seg):
            raise UrlRefused("a part of the path looks like data, not a page name")
    return Parsed(host, path)


# ------------------------------------------------------------------------------------------------- identifiers

def _alnum(text):
    t = unicodedata.normalize("NFKC", str(text))
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    return re.sub(r"[^a-z0-9]", "", t.casefold())


def scan_identifiers(url, names):
    """Refuse a URL that mentions a client identifier in any spelling (case, width, separators). `names` is every alias, domain and
    canary of every room, the room's own included. A list that cannot be used fails CLOSED."""
    if not isinstance(names, (list, tuple)) or not all(isinstance(n, str) for n in names):
        raise UrlRefused("the client identifiers could not be read, so the URL cannot be checked")
    flat = _alnum(url)
    pieces = {_alnum(p) for p in re.split(r"[/.]", str(url)) if p}
    for name in names:
        n = _alnum(name)
        if not n:
            continue
        if (len(n) >= 4 and n in flat) or n in pieces:
            raise UrlRefused("the URL mentions a client identifier")


# ------------------------------------------------------------------------------------------------------ addresses

_BLOCKED = tuple(ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24",
    "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4",
    "240.0.0.0/4", "255.255.255.255/32",
    "::/8", "64:ff9b::/96", "64:ff9b:1::/48", "100::/64", "2001::/32", "2001:2::/48", "2001:db8::/32", "2002::/16", "fc00::/7",
    "fe80::/10", "fec0::/10", "ff00::/8", "::ffff:0:0/96"))


def is_global(addr):
    """True only for a plain global unicast address that is none of the special ranges above (Python's own is_private and
    is_loopback miss CGNAT, NAT64, 6to4 and Teredo). Any text that is not an address is False."""
    if not isinstance(addr, str) or addr != addr.strip() or "%" in addr or "[" in addr:
        return False
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    if any(ip in net for net in _BLOCKED if net.version == ip.version):
        return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_unspecified or ip.is_loopback
                                 or ip.is_link_local or ip.is_private)


def system_resolver(host, port):
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return sorted({i[4][0] for i in infos})


def resolve(host, resolver=None):
    """Resolve once; EVERY answer must be global. Returns the address curl will be told to use. Raises UrlRefused."""
    try:
        answers = (resolver or system_resolver)(host, 443)
    except Exception:   # noqa: BLE001 (any resolver failure is a refusal: nothing is fetched)
        raise UrlRefused("the host could not be resolved") from None
    if not isinstance(answers, (list, tuple)) or not answers:
        raise UrlRefused("the host has no address")
    if not all(is_global(a) for a in answers):
        raise UrlRefused("the host resolves to an address that is not a plain public one")
    return answers[0]


def curl_argv(curl, host, addr, url, out_path, max_bytes, max_seconds):
    """The curl command as a list (never a shell string). `-q` first so no ~/.curlrc is read; `-g` so a glob is never expanded;
    `--resolve` so curl connects ONLY to the address already checked; no redirect is followed (`--max-redirs 0`)."""
    target = "[%s]" % addr if ":" in addr else addr
    return [curl, "-q", "-sS", "-g", "--proto", "=https", "--proto-redir", "=https", "--max-redirs", "0", "--noproxy", "*",
            "--max-filesize", str(int(max_bytes)), "--max-time", str(int(max_seconds)),
            "--resolve", "%s:443:%s" % (host, target), "--output", out_path,
            "--write-out", "%{http_code} %{redirect_url}", "--url", url]


# ---------------------------------------------------------------------------------------------------- redirects

# a compact public-suffix subset: the multi-label suffixes under which unrelated parties register names. A two-letter country
# code with a generic second level (`co.uk`, `com.au`) is also treated as a suffix. Unknown suffixes fall back to one label, and the
# allowlist (every hop must be on it) is the control that does not depend on this list being complete.
_SUFFIXES = {"github.io", "gitlab.io", "herokuapp.com", "appspot.com", "vercel.app", "netlify.app", "pages.dev", "workers.dev",
             "web.app", "firebaseapp.com", "cloudfront.net", "azurewebsites.net", "blogspot.com", "wordpress.com",
             "s3.amazonaws.com", "myshopify.com", "wixsite.com", "squarespace.com", "notion.site", "carrd.co"}
_CCSLD = re.compile(r"(?:co|com|org|net|gov|ac|edu|or|ne|ltd|plc|sch)\.[a-z]{2}\Z")


def registrable(host):
    labels = host.lower().split(".")
    for take in (3, 2):
        if len(labels) > take and ".".join(labels[-take:]) in _SUFFIXES:
            return ".".join(labels[-(take + 1):])
    if len(labels) > 2 and _CCSLD.match(".".join(labels[-2:])):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def check_redirect(base_url, location, allow):
    """The parsed target of a redirect hop: it passes every rule and sits on the same registrable domain as the page it came from."""
    here = check(base_url, allow)
    there = check(location, allow)
    if registrable(here.host) != registrable(there.host):
        raise UrlRefused("a redirect leaves the site (a different registrable domain)")
    return there


# ------------------------------------------------------------------------------------------------ the domain list

MAX_DOMAINS = 20


def parse_domains(text):
    """The domain list a person confirms with `eng approve --domains`: comma or space separated plain DNS names, each of which
    covers itself and its subdomains. Raises UrlRefused naming the rule (never echoing the entry). A public suffix (`com`,
    `co.uk`, `github.io`) is not a domain anyone owns, so it is refused: it would allow every site under it."""
    if not isinstance(text, str) or not text.strip():
        raise UrlRefused("the list is empty")
    out = []
    for raw in re.split(r"[,\s]+", text.strip()):
        d = raw.lower()
        labels = d.split(".")
        if (not d or len(d) > 253 or not all(0x21 <= ord(c) <= 0x7e for c in d) or len(labels) < 2
                or not all(LABEL.match(x) for x in labels) or not TLD.match(labels[-1]) or labels[-1] in BAD_TLDS
                or any(x.startswith("xn--") for x in labels)):
            raise UrlRefused("an entry is not a plain DNS name (letters, digits and hyphens, a name and a suffix; no scheme, "
                             "path, wildcard or address)")
        if d in _SUFFIXES or _CCSLD.match(d):
            raise UrlRefused("an entry is a public suffix, which would allow every site under it")
        if d not in out:
            out.append(d)
    if len(out) > MAX_DOMAINS:
        raise UrlRefused("at most %d domains" % MAX_DOMAINS)
    return out
