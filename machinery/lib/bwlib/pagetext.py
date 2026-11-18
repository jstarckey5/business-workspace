"""The visible text of a filed web page (spec 07b): what a quote is string-matched against.

Standard library only, no network, no process. Script, style, template, noscript and head content is dropped, entities are decoded,
and the result is folded the same way a quote is folded (`roomgates.fold`), so a quote that is on the page matches whatever the
markup around it. A page that needs JavaScript to show its content has almost no visible text: the match then fails and the
claim needs the human capture path (`eng intake --snapshot`).
"""
import html.parser
import re

SKIP = {"script", "style", "template", "noscript", "head", "svg", "iframe"}
BLOCK = {"p", "div", "br", "li", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "ul", "ol",
         "table", "header", "footer", "main", "nav", "dd", "dt"}
MAX_CHARS = 2_000_000


VOID = {"br", "img", "input", "hr", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr", "param"}
HIDDEN_STYLE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d])|opacity\s*:\s*0(?![.\d])", re.I)


def _hidden(attrs):
    for k, v in attrs:
        if k == "hidden" or (k == "style" and v and HIDDEN_STYLE.search(v)) or (k == "type" and (v or "").lower() == "hidden"):
            return True
    return False


class _Text(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.stack = [], 0, []     # stack: (tag, hides) of the open elements

    def handle_starttag(self, tag, attrs):
        hides = tag in SKIP or _hidden(attrs)
        if tag not in VOID:
            self.stack.append((tag, hides))
            if hides:
                self.skip += 1
        if not hides and tag in BLOCK:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):          # close the nearest open element of this name (broken markup safe)
            if self.stack[i][0] == tag:
                for _t, hid in self.stack[i:]:
                    if hid:
                        self.skip = max(0, self.skip - 1)
                del self.stack[i:]
                break
        if tag in BLOCK:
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
