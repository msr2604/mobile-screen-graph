"""The fixed words each view controller draws, so a UIKit screen can be told apart by them.

No view dump on iOS names the view controller in front. What it draws is in its code and
its interface files, though. A view controller's code is every line from its declaration to
the next screen declared in that file, and its extensions and Objective-C implementation
(the same rule mobile_screen_graph.ios.references uses for paths). Read from there:

- a string handed to a localization helper as its English text: `value: "Done"`
  (`NSLocalizedString`, and helpers built on it), `fallback: "Done"` (SwiftGen);
- a key handed to `NSLocalizedString("key", ...)`, shown as the app's default-language table
  says (mobile_screen_graph.ios.swiftui_texts.table);
- a string put on screen directly: `title = "Done"`, `label.text = "Done"`,
  `setTitle("Done", ...)`, `placeholder = "Done"`, and the SwiftUI forms
  (`Text("Done")`, `title: "Done"`);
- a named string: `static let done = <one of the above>`, used as `.done` (`L10n.done`,
  `CommonStrings.done`). It is drawn where it is used, not where it is written;
- in a `.xib` or `.storyboard`, the `text`, `title` and `placeholder` of what a view
  controller owns (the file's owner of a xib, the scene of a storyboard).

Only a word that is one screen's alone, drawn by no other screen and by no code outside the
screens, is kept (mobile_screen_graph.words). Words with an interpolation are not read.
"""

import html
import re
from bisect import bisect_right
from itertools import pairwise
from pathlib import Path

from mobile_screen_graph import scan, words
from mobile_screen_graph.code import read_code, read_text
from mobile_screen_graph.ios import references
from mobile_screen_graph.ios.swiftui_texts import _SHOWN as _SWIFTUI_SHOWN
from mobile_screen_graph.ios.swiftui_texts import table
from mobile_screen_graph.model import SourceScreen

_LITERAL = r"@?\"((?:[^\"\\\n]|\\.)*)\""
# English text handed to a localization helper
_GIVEN = re.compile(r"\b(?:value|fallback)\s*:\s*" + _LITERAL)
# a key looked up in the strings table
_KEY = re.compile(r"\bNSLocalizedString\s*\(\s*" + _LITERAL)
# put on screen directly, in UIKit (Swift or Objective-C)
_SET = re.compile(r"(?:\.(?:text|placeholder|prompt)|\btitle)\s*=\s*" + _LITERAL
                  + r"|\bsetTitle\s*(?:\(\s*|:\s*)" + _LITERAL)
_NAMED = re.compile(r"\bstatic\s+(?:let|var)\s+(\w+)\b[^=\n{]*[={]")
_USE = re.compile(r"\.([A-Za-z_]\w*)\b")
_XML_TEXT = re.compile(r"\b(?:text|title|placeholder)=\"([^\"]*)\"")
_OWNER = re.compile(r"placeholderIdentifier=\"IBFilesOwner\"[^>]*?customClass=\"(\w+)\"|"
                    r"customClass=\"(\w+)\"[^>]*?placeholderIdentifier=\"IBFilesOwner\"")
_SCENE = re.compile(r"<scene\b")
_CONTROLLER = re.compile(r"<\w*[cC]ontroller\b[^>]*?customClass=\"(\w+)\"")


def screen_texts(root: Path, mine: list[SourceScreen]) -> dict[str, list[str]]:
    """Each view controller of `mine` (by name) -> the words only it draws, sorted."""
    if not mine:
        return {}
    strings = table(root)
    drawers: dict[str, set[str]] = {}
    spelled: dict[str, str] = {}

    def drawn(shown: str, holder: str) -> None:
        if not shown.strip():
            return
        key = words.normal(shown)
        drawers.setdefault(key, set()).add(holder)
        spelled.setdefault(key, " ".join(shown.split()))

    owners = _owners(root, mine)
    files = [(f, f.relative_to(root).as_posix()) for f in
             scan.source_files(root, references.CODE_EXTS)]
    named: dict[str, list[str]] = {}
    for f, rel in files:
        text = read_code(f)
        owner = _Owner(text, owners.get(rel, []))
        for line_start, line_end in _lines(text):
            line = text[line_start:line_end]
            found = _shown(line, strings)
            if not found:
                continue
            m = _NAMED.search(line)
            if m:                       # drawn where it is used: unless written in a screen
                named.setdefault(m.group(1), []).extend(found)
                holder = owner.at(line_start)
                if holder != words.OUTSIDE:
                    for shown in found:
                        drawn(shown, holder)
                continue
            for shown in found:
                drawn(shown, owner.at(line_start))
    once = {name: shown for name, shown in named.items() if len(shown) == 1}
    for f, rel in files:
        text = read_code(f)
        owner = _Owner(text, owners.get(rel, []))
        for m in _USE.finditer(text):
            if m.group(1) in once:
                drawn(once[m.group(1)][0], owner.at(m.start()))
    for shown, holder in _interface_words(root, {s.name for s in mine}):
        drawn(shown, holder)
    own = words.own_words(drawers, spelled)
    return dict(sorted((name, texts) for name, texts in own.items() if name))


def _shown(line: str, strings: dict[str, str]) -> list[str]:
    """The words one line of code puts on screen. English text handed to a helper wins:
    in `NSLocalizedString("key", value: "Text", ...)` the text is shown, not the key."""
    given = _literals(_GIVEN, line)
    if given:
        return given
    found = [strings.get(k, k) for k in _literals(_KEY, line)]
    found += _literals(_SET, line)
    found += [strings.get(k, k) for k in _literals(_SWIFTUI_SHOWN, line)]
    return list(dict.fromkeys(found))


def _literals(pattern: re.Pattern[str], line: str) -> list[str]:
    found = []
    for m in pattern.finditer(line):
        raw = next((g for g in m.groups() if g is not None), "")
        if "\\(" not in raw and raw.strip():
            found.append(_unescape(raw))
    return found


def _owners(root: Path, mine: list[SourceScreen]) -> dict[str, list[tuple[str, int]]]:
    """Where each screen's code starts, by file: its declaration, its Swift extensions and
    its Objective-C implementation."""
    names = {s.name for s in mine}
    owners: dict[str, list[tuple[str, int]]] = {}
    for s in mine:
        owners.setdefault(s.file, []).append((s.name, s.line))
    for rel, written in [*references._implementations(root, names).items(),
                         *references._extensions(root, names).items()]:
        owners.setdefault(rel, []).extend(written)
    return owners


class _Owner:
    """Whose code a place in one file is: the nearest screen declared above it."""

    def __init__(self, text: str, starts: list[tuple[str, int]]) -> None:
        self._breaks = [0]
        for i, ch in enumerate(text):
            if ch == "\n":
                self._breaks.append(i + 1)
        ordered = sorted(starts, key=lambda s: s[1])
        self._lines = [line for _, line in ordered]
        self._names = [name for name, _ in ordered]

    def at(self, pos: int) -> str:
        line = bisect_right(self._breaks, pos)
        i = bisect_right(self._lines, line) - 1
        return self._names[i] if i >= 0 else words.OUTSIDE


def _lines(text: str) -> list[tuple[int, int]]:
    spans, start = [], 0
    for i, ch in enumerate(text):
        if ch == "\n":
            spans.append((start, i))
            start = i + 1
    spans.append((start, len(text)))
    return spans


def _interface_words(root: Path, names: set[str]) -> list[tuple[str, str]]:
    """(word, who draws it) for each text in the app's `.xib` and `.storyboard` files."""
    found: list[tuple[str, str]] = []
    for f in scan.source_files(root, (".xib", ".storyboard")):
        text = read_text(f)
        if f.suffix == ".xib":
            m = _OWNER.search(text)
            owner = (m.group(1) or m.group(2)) if m else f.stem
            holder = owner if owner in names else words.OUTSIDE
            found += [(html.unescape(t), holder) for t in _XML_TEXT.findall(text)]
            continue
        cuts = [m.start() for m in _SCENE.finditer(text)] + [len(text)]
        found += [(html.unescape(t), words.OUTSIDE)
                  for t in _XML_TEXT.findall(text, 0, cuts[0])]
        for begin, end in pairwise(cuts):
            scene = text[begin:end]
            m = _CONTROLLER.search(scene)
            holder = m.group(1) if m and m.group(1) in names else words.OUTSIDE
            found += [(html.unescape(t), holder) for t in _XML_TEXT.findall(scene)]
    return found


def _unescape(text: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), text)
