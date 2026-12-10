"""Android string resources: what `R.string.x`, `R.array.x` and `@string/x` put on screen.

The default-language values are read from res/values: each string's text, each array's
items, and a value that names another (`@string/b`) followed to it. A value is read as
Android draws it: tags dropped, runs of spaces made one (outside quotes), escapes read.
"""

import html
import re
from collections.abc import Iterator
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.code import read_text

CODE_REF = re.compile(r"\bR\.(string|array)\.(\w+)")       # in Kotlin or Java
XML_REF = re.compile(r"@(string|array)/(\w+)")            # in a layout or another value
# opening tags only (`elements` finds where each one closes); no tag has a `<` inside it
_RESOURCE = re.compile(r"<(string|string-array|array)\s+name=\"(\w+)\"[^<>]*>")
_ITEM = re.compile(r"<(item)[^<>]*>")


def read_xml(path: Path) -> str:
    """An XML file's text with its comments blanked (line breaks kept): an activity or a
    string commented out (`<!-- <activity .../> -->`) is not part of the app."""
    return blank_comments(read_text(path))


def blank_comments(text: str) -> str:
    """`text` with each `<!-- ... -->` blanked. A comment that never closes is left as it
    is, and nothing after it is looked at again: the text is read once."""
    out = []
    at = 0
    while (start := text.find("<!--", at)) >= 0:
        end = text.find("-->", start + 4)
        if end < 0:
            break
        out += [text[at:start], re.sub(r"[^\n]", " ", text[start:end + 3])]
        at = end + 3
    return "".join(out) + text[at:]


def _cdata_as_text(raw: str) -> str:
    """`raw` with each `<![CDATA[ ... ]]>` replaced by what is inside it."""
    out = []
    at = 0
    while (start := raw.find("<![CDATA[", at)) >= 0:
        end = raw.find("]]>", start + 9)
        if end < 0:
            break
        out += [raw[at:start], raw[start + 9:end]]
        at = end + 3
    return "".join(out) + raw[at:]


def elements(text: str, opening: re.Pattern[str]) -> Iterator[tuple[re.Match[str], str]]:
    """Each element of `text` that `opening` starts, with its body ("" for `<a ... />`):
    the text up to the first closing tag of its name. `opening` matches a whole opening
    tag and its first group is the tag's name. One that is never closed is no element.
    The text is read once: a tag name with no closing tag left is not looked for again."""
    closing: dict[str, re.Pattern[str] | None] = {}
    at = 0
    while found := opening.search(text, at):
        at = found.start() + 1
        if found.group(0).endswith("/>"):
            yield found, ""
            at = found.end()
            continue
        name = found.group(1)
        if name not in closing:
            closing[name] = re.compile(rf"</{re.escape(name)}\s*>")
        close = closing[name]
        end = close.search(text, found.end()) if close else None
        if end is None:
            closing[name] = None
            continue
        yield found, text[found.end():end.start()]
        at = end.end()


def drawn(raw: str) -> str:
    """A resource value as Android draws it: a CDATA section read as its text, tags
    dropped, runs of spaces made one (outside quotes), escapes read."""
    # <b>, <xliff:g>; no tag has a `<` inside it, so a `<` that opens none costs nothing
    raw = html.unescape(re.sub(r"<[^<>]+>", "", _cdata_as_text(raw))).strip()
    quoted = len(raw) >= 2 and raw[0] == raw[-1] == '"'
    raw = raw[1:-1] if quoted else " ".join(raw.split())
    raw = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), raw)
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), raw)


def code_refs(text: str) -> list[tuple[int, str]]:
    """Where code names a resource, and which (`string:name`, `array:name`)."""
    return [(m.start(), f"{m.group(1)}:{m.group(2)}") for m in CODE_REF.finditer(text)]


class Resources:
    """The default-language values: each string's text, each array's items. A value that
    names another (`@string/b`) is a link to it."""

    def __init__(self, root: Path) -> None:
        self.texts: dict[str, set[str]] = {}
        self.links: dict[str, set[str]] = {}
        for path in scan.source_files(root, (".xml",)):
            if path.parent.name != "values":
                continue
            for m, body in elements(read_xml(path), _RESOURCE):
                kind = "string" if m.group(1) == "string" else "array"
                values = [body] if kind == "string" else [
                    item for tag, item in elements(body, _ITEM)
                    if not tag.group(0).endswith("/>")]
                for value in values:
                    self._add(f"{kind}:{m.group(2)}", value.strip())

    def _add(self, word: str, value: str) -> None:
        ref = XML_REF.fullmatch(value)
        if ref:
            self.links.setdefault(word, set()).add(f"{ref.group(1)}:{ref.group(2)}")
        else:
            self.texts.setdefault(word, set()).add(drawn(value))

    def shown(self, word: str) -> set[str]:
        """What using `word` (`string:name`) can put on screen, through links too."""
        out: set[str] = set()
        todo, seen = [word], set()
        while todo:
            w = todo.pop()
            if w in seen:
                continue
            seen.add(w)
            out |= self.texts.get(w, set())
            todo += self.links.get(w, ())
        return out
