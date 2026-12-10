"""Reading one code file without building it: comments blanked, brackets matched, type
names read. Shared by every language parser (mobile_screen_graph.lang) and every toolkit reader.
"""

import codecs
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ClassDef:
    """A class (or struct, object, Objective-C interface) as declared in a file."""

    name: str
    supers: tuple[str, ...]
    file: str
    line: int
    abstract: bool = False


# after these a `/` starts a regex. Not after `<`, `>` or `}`: in JSX (`</View>`, `{x}/`)
# that `/` closes a tag or is text, and taking it for a regex would hide a `//` comment
_REGEX_AFTER = set("(,=:[!&|?{};+-*%^") | {""}
_REGEX_WORDS = ("return", "typeof", "case", "in", "of", "delete", "void", "throw", "yield",
                "await")


def string_end(text: str, i: int) -> int:
    """Where the string opening at text[i] ends (the index after its closing quote; the end
    of the text if it never closes). Knows triple quotes (Kotlin, Swift, Dart, Python),
    backslash escapes, raw strings (`r'\\'`, which escape nothing), and that only a backtick
    string runs past the end of a line."""
    n = len(text)
    quote = text[i]
    raw = (quote in "'\"" and i > 0 and text[i - 1] == "r"
           and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] == "_")))   # Dart r'\'
    if text.startswith(quote * 3, i) and quote in "\"'":
        close = text.find(quote * 3, i + 3)
        while close > 0 and text[close - 1] == "\\":       # an escaped quote, not the end
            close = text.find(quote * 3, close + 1)
        return n if close < 0 else close + 3
    j = i + 1
    while j < n:
        ch = text[j]
        if raw and ch in (quote, "\n"):
            return j + 1 if ch == quote else j
        if raw:
            j += 1
            continue
        if ch == "\\" and text.startswith("(", j + 1):      # Swift's "\(value)"
            j = _code_end(text, j + 2, "(", ")")
            continue
        if ch == "\\":
            j += 2
            continue
        if ch == "$" and text.startswith("{", j + 1):        # "${value}" (Kotlin, Dart, JS)
            j = _code_end(text, j + 2, "{", "}")
            continue
        if ch == quote:
            return j + 1
        if ch == "\n" and quote != "`":
            return j
        j += 1
    return n


def _code_end(text: str, j: int, opener: str, closer: str) -> int:
    """After the code inside a string's `${...}` or `\\(...)` that starts at text[j]: the
    index after its closing bracket. Strings inside it are skipped whole."""
    depth, n = 1, len(text)
    while j < n:
        ch = text[j]
        if ch in "'\"`":
            j = string_end(text, j)
            continue
        if ch == "\n" and depth == 1 and opener == "(":
            return j
        if ch == opener:
            depth += 1
        elif ch == closer:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return n


def _regex_can_start(text: str, i: int) -> bool:
    """A `/` at text[i] starts a regex literal (JS, Swift 5.7), not a division: it follows
    an operator, an opening bracket, a keyword or the start of a line."""
    j = i - 1
    while j >= 0 and text[j] in " \t":
        j -= 1
    if j < 0 or text[j] == "\n":
        return True
    if text[j] in _REGEX_AFTER or text.startswith("=>", j - 1):    # `x => /a/.test(x)`
        return True
    word = re.search(r"(\w+)$", text[max(0, j - 10):j + 1])
    return bool(word and word.group(1) in _REGEX_WORDS)


def _regex_end(text: str, i: int) -> int:
    """The end of the regex literal opening at text[i], or -1 when the line holds none
    (then the `/` was a division after all)."""
    j, n, in_class = i + 1, len(text), False
    while j < n and text[j] != "\n":
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == "[":
            in_class = True
        elif ch == "]":
            in_class = False
        elif ch == "/" and not in_class:
            return j + 1 if j > i + 1 else -1
        j += 1
    return -1


def apostrophe(text: str, i: int) -> bool:
    """A `'` between two letters ("Don't" in JSX text, a Swift or Kotlin comment's words
    aside): an apostrophe, not a string's quote. Dart's raw string (`r'...'`) is a quote."""
    if text[i] != "'" or i == 0 or i + 1 >= len(text):
        return False
    before, after = text[i - 1], text[i + 1]
    raw = before in "rR" and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] == "_"))
    return before.isalpha() and after.isalpha() and not raw


def strip_comments(text: str) -> str:
    """Blank out comments and keep every line number. Strings (triple-quoted ones too) and
    regex literals are respected, so a URL, a glob or a `/*` inside them is not taken for a
    comment."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "'\"`" and not apostrophe(text, i):
            end = string_end(text, i)
            out.append(text[i:end])
            i = end
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i))
            i = end
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            out.append(re.sub(r"[^\n]", " ", text[i:end]))
            i = end
        elif ch == "/" and _regex_can_start(text, i) and (end := _regex_end(text, i)) > 0:
            out.append(text[i:end])
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def blank_strings(text: str) -> str:
    """The text with what is inside each string blanked (quotes, length and line breaks
    kept), so brackets and commas can be counted without a `"}"` in a string throwing the
    count off. Positions stay the same as in `text`."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "'\"`" and not apostrophe(text, i):
            end = string_end(text, i)
            q = 3 if text.startswith(ch * 3, i) else 1
            close = q if end - i >= 2 * q and text[end - q:end] == ch * q else 0
            inner = re.sub(r"[^\n]", " ", text[i + q:end - close])
            out.append(ch * q + inner + ch * close)
            i = end
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def lines_of(text: str) -> list[str]:
    """Split into lines on line breaks only. `str.splitlines` also splits on form feeds and
    other separators, which would shift every line number after them."""
    return text.split("\n")


def read_text(path: Path) -> str:
    """A file's text; every reader reads through here. A byte order mark at the start is
    not part of the text: UTF-8's is dropped (or the file's first word is not seen as a
    word), and a file marked as UTF-16 (Xcode wrote `.strings` files so) is read as that."""
    raw = path.read_bytes()
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="ignore")
    return raw.decode("utf-8-sig", errors="ignore")


def read_code(path: Path) -> str:
    """A file's text with its comments blanked."""
    return strip_comments(read_text(path))


def line_of(text: str, pos: int) -> int:
    """The line number (from 1) of position `pos`."""
    return text.count("\n", 0, pos) + 1


def split_top(text: str) -> list[str]:
    """Split on commas that are not inside brackets or strings."""
    parts, depth, cur = [], 0, ""
    masked = blank_strings(text)
    for i, ch in enumerate(text):
        depth += nesting(masked, i, "(<[", ")>]")
        if ch == "," and masked[i] != ",":
            cur += ch
            continue
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    return [*parts, cur] if cur.strip() else parts


def nesting(text: str, i: int, openers: str = "(<", closers: str = ")>") -> int:
    """+1 when text[i] opens a bracket, -1 when it closes one, else 0. The `>` of a
    function type's arrow (`(Int) -> Unit`) closes nothing."""
    ch = text[i]
    if ch in openers:
        return 1
    if ch in closers and not (ch == ">" and i > 0 and text[i - 1] == "-"):
        return -1
    return 0


def type_name(text: str) -> str:
    """The plain name of a type as written (`a.b.Base<T>(x)` -> `Base`)."""
    text = re.sub(r"[<(].*", "", text.strip(), flags=re.S)
    return text.strip().split(".")[-1].strip()


def close_of(text: str, start: int, opener: str, closer: str) -> int:
    """Where the bracket opened at (or after) `start` closes; the end of the text if never.
    Brackets inside strings (`Text("}")`) are not counted."""
    depth, i, n = 0, start, len(text)
    while i < n:
        if text[i] in "'\"`":
            i = string_end(text, i)
            continue
        if text[i] == opener:
            depth += 1
        elif text[i] == closer:
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return len(text) - 1
