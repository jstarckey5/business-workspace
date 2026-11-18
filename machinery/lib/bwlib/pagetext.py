"""The visible text of a filed web page (spec 07b): what a quote is string-matched against.

Standard library only, no network, no process. Script, style, template, noscript and head content is dropped, entities are decoded,
and the result is folded the same way a quote is folded (`roomgates.fold`), so a quote that is on the page matches whatever the
markup around it. A page that needs JavaScript to show its content has almost no visible text: the match then fails and the
claim needs the human capture path (`eng intake --snapshot`).
"""
import html.parser

SKIP = {"script", "style", "template", "noscript", "head", "svg", "iframe"}
BLOCK = {"p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "ul", "ol",
         "table", "header", "footer", "main", "nav", "dd", "dt"}
MAX_CHARS = 2_000_000


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag in BLOCK:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def visible_text(raw):
    """The visible text of an HTML (or plain text) page given as str. Never raises: broken markup yields what could be read."""
    p = _Text()
    try:
        p.feed(raw[:MAX_CHARS])
        p.close()
    except Exception:   # noqa: BLE001 (a malformed page must not crash a gate; it just matches less)
        pass
    return "".join(p.parts)
