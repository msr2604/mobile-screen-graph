"""JavaScript and TypeScript (with JSX) declarations: what a file declares at its top
level, what it imports and what it exports.

Read from text with comments blanked (mobile_screen_graph.code). Brackets are matched on a copy
of the text whose strings are blanked (`mask_strings`), so a `{` inside a string or a
template literal never opens a block. Only the top level is read: a function declared
inside another is part of that one's body.
"""

import re
from dataclasses import dataclass, field

from mobile_screen_graph.code import blank_strings, close_of, string_end

NAME = r"[A-Za-z_$][\w$]*"
_FUNCTION = re.compile(rf"^[ \t]*(export[ \t]+)?(default[ \t]+)?(?:async[ \t]+)?function\b"
                       rf"[ \t]*\*?[ \t]*({NAME})?", re.M)
_CLASS = re.compile(rf"^[ \t]*(export[ \t]+)?(default[ \t]+)?(?:abstract[ \t]+)?class\b"
                    rf"[ \t]*({NAME})?", re.M)
# a top-level variable, up to its `=` or the `:` of its type (`type_end` finds the `=`)
_VARIABLE = re.compile(rf"^[ \t]*(export[ \t]+)?(?:const|let|var)[ \t]+({NAME})[ \t]*"
                       rf"(:|=(?![=>]))", re.M)
_ENUM = re.compile(rf"^[ \t]*(export[ \t]+)?(?:declare[ \t]+)?(?:const[ \t]+)?enum[ \t]+"
                   rf"({NAME})[ \t]*\{{", re.M)
_DEFAULT = re.compile(r"^[ \t]*export[ \t]+default[ \t]+(?!(?:async[ \t]+)?function\b|"
                      r"(?:abstract[ \t]+)?class\b)", re.M)
_PLAIN = re.compile(rf"({NAME})[ \t]*;?[ \t]*$", re.M)
# what is imported ends at the line's end unless it is inside `{ }`, so in code written
# without semicolons `import 'side-effect'` does not swallow the import on the next line
_IMPORT = re.compile(r"^[ \t]*import[ \t]+(?!type\b)((?:[^;{}\n'\"]|\{[^{}]*\})*?)[ \t]*"
                     r"\bfrom[ \t]*(['\"])([^'\"\n]+)\2", re.M)
_REQUIRE = re.compile(rf"\b(?:const|let|var)[ \t]+({NAME}|\{{[^{{}}]*\}})[ \t]*=[ \t]*require"
                      rf"\([ \t]*(['\"])([^'\"\n]+)\2[ \t]*\)(?:[ \t]*\.[ \t]*({NAME}))?")
_EXPORT_LIST = re.compile(r"^[ \t]*export[ \t]+(?!type\b)(\*(?:[ \t]+as[ \t]+[\w$]+)?|\{[^{}]*\})"
                          r"[ \t]*(?:from[ \t]*(['\"])([^'\"\n]+)\2)?", re.M)
# a TypeScript type, up to its `=` or the `{` of its body
_TYPE_DECL = re.compile(rf"^[ \t]*(?:export[ \t]+)?(?:declare[ \t]+)?(?:type[ \t]+{NAME}\b[^=\n]*="
                        rf"|interface[ \t]+{NAME}\b[^{{\n]*\{{)", re.M)
# what may end a line and still go on to the next one: an operator, an open bracket
_GOES_ON_AFTER = tuple("=([{,.?:+-*/%&|<>!")
_GOES_ON_BEFORE = tuple(".?:)]}+-*/%&|=<>,")


@dataclass(frozen=True, slots=True)
class Span:
    """A top-level declaration: its name and where its body (or value) is."""

    name: str
    start: int
    end: int
    at: int                      # where the declaration starts


@dataclass(frozen=True, slots=True)
class Import:
    """`local` is the module's `imported` export (`default`, a name, or `*` for all)."""

    local: str
    module: str
    imported: str


@dataclass(slots=True)
class Exports:
    """What a file exports: its own names (exported name -> local name), names it passes
    on from another module (exported name -> (module, its name)), and modules it passes
    on whole (`export * from`)."""

    own: dict[str, str] = field(default_factory=dict)
    passed: dict[str, tuple[str, str]] = field(default_factory=dict)
    whole: list[str] = field(default_factory=list)


def mask_strings(text: str) -> str:
    """`text` with the inside of every string and template literal blanked; quotes, line
    breaks and every position are kept (mobile_screen_graph.code.blank_strings: a template
    literal's `${...}`, and strings inside it, are blanked with it). A quote that is not
    closed on its line (an apostrophe in JSX text) ends at the line's end."""
    return blank_strings(text)


def declarations(masked: str) -> list[Span]:
    """Every top-level function, class, variable and enum of a file (`masked`: comments and
    strings blanked), and an `export default` of an expression, named `default`."""
    found: list[Span] = []
    for m in _FUNCTION.finditer(masked):
        name = m.group(3) or ("default" if m.group(2) else "")
        paren = masked.find("(", m.end())
        if not name or paren < 0:
            continue
        brace = masked.find("{", close_of(masked, paren, "(", ")"))
        if brace >= 0:
            found.append(Span(name, brace, close_of(masked, brace, "{", "}"), m.start()))
    for m in _CLASS.finditer(masked):
        name = m.group(3) or ("default" if m.group(2) else "")
        brace = masked.find("{", m.end())
        if name and brace >= 0:
            found.append(Span(name, brace, close_of(masked, brace, "{", "}"), m.start()))
    for m in _VARIABLE.finditer(masked):
        start = m.end() if m.group(3) != ":" else type_end(masked, m.end())
        if start >= 0:
            found.append(Span(m.group(2), start, statement_end(masked, start), m.start()))
    for m in _ENUM.finditer(masked):
        brace = m.end() - 1
        found.append(Span(m.group(2), brace, close_of(masked, brace, "{", "}"), m.start()))
    for m in _DEFAULT.finditer(masked):
        end = statement_end(masked, m.end())
        if not _PLAIN.fullmatch(masked, m.end(), end):
            found.append(Span("default", m.end(), end, m.start()))
    return _top_level(masked, found)


def type_spans(masked: str) -> list[tuple[int, int]]:
    """Where each TypeScript `type X = ...` and `interface X { ... }` of a file (`masked`:
    comments and strings blanked) is: (start, end). What is written there is a type, not
    code that runs."""
    out = []
    for m in _TYPE_DECL.finditer(masked):
        if masked[m.end() - 1] == "{":
            out.append((m.start(), close_of(masked, m.end() - 1, "{", "}")))
        else:
            out.append((m.start(), statement_end(masked, m.end())))
    return out


def type_end(masked: str, start: int) -> int:
    """After a variable's type, which starts at `start` (just after its `:`): the index
    after the `=` that gives the variable its value, or -1 when the statement ends first
    (`let a: number;`). An arrow inside the type (`React.FC<{ onPress: () => void }>`) and
    a type written over several lines are part of the type."""
    depth, i, n = 0, start, len(masked)
    while i < n:
        ch = masked[i]
        if ch in "'\"`":
            i = string_end(masked, i)
            continue
        if ch == "=" and masked.startswith("=>", i):
            i += 2
            continue
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
            if depth < 0:
                return -1
        elif depth == 0 and ch == "=" and not masked.startswith("==", i):
            return i + 1
        elif depth == 0 and ch in ";\n" and not masked[start:i].rstrip().endswith(
                _GOES_ON_AFTER) and not masked[i:].lstrip().startswith(("|", "&", "=", "<")):
            return -1
        i += 1
    return -1


def _top_level(masked: str, spans: list[Span]) -> list[Span]:
    """The spans declared outside every bracket, in order. Brackets inside strings are not
    counted."""
    out: list[Span] = []
    depth, pos = 0, 0
    for span in sorted(spans, key=lambda s: s.at):
        while pos < span.at:
            ch = masked[pos]
            if ch in "'\"`":
                pos = string_end(masked, pos)
                continue
            depth += 1 if ch in "([{" else -1 if ch in ")]}" else 0
            pos += 1
        pos = max(pos, span.at)
        if depth <= 0 and not (out and out[-1].start <= span.at <= out[-1].end):
            out.append(span)
    return out


def statement_end(masked: str, start: int) -> int:
    """Where the statement going on at `start` ends: a `;` outside brackets, a closing
    bracket of an enclosing block, or a line break after which nothing goes on. Strings are
    skipped whole, so a line break inside a template literal ends nothing."""
    depth = 0
    i, n = start, len(masked)
    while i < n:
        ch = masked[i]
        if ch in "'\"`":
            i = string_end(masked, i)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth < 0:
                return i
        elif depth == 0 and ch == ";":
            return i
        elif depth == 0 and ch == "\n":
            before = masked[start:i].rstrip()
            after = masked[i:].lstrip()
            if before and not before.endswith(_GOES_ON_AFTER) and not before.endswith("=>") \
                    and not after.startswith(_GOES_ON_BEFORE):
                return i
        i += 1
    return n


def tag_end(masked: str, start: int) -> int:
    """Where the JSX tag whose attributes start at `start` ends (its `>`): brackets and
    strings in the attributes are skipped, and so is the `>` of an arrow (`=>`)."""
    depth, i, n = 0, start, len(masked)
    while i < n:
        ch = masked[i]
        if ch in "'\"`":
            i = string_end(masked, i)
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        elif ch == ">" and depth == 0 and masked[i - 1] != "=":
            return i
        i += 1
    return n


def imports(text: str) -> list[Import]:
    """`import X, { a as b } from 'm'`, `import * as NS from 'm'`, `const X = require('m')`
    and `const { a } = require('m')`. Type-only imports are left out."""
    found: list[Import] = []
    for m in _IMPORT.finditer(text):
        clause, module = m.group(1).strip(), m.group(3)
        names = re.search(r"\{([^{}]*)\}", clause)
        if names:
            found += _listed(names.group(1), module)
            clause = clause[:names.start()] + clause[names.end():]
        whole = re.search(rf"\*\s*as\s+({NAME})", clause)
        if whole:
            found.append(Import(whole.group(1), module, "*"))
            clause = clause[:whole.start()] + clause[whole.end():]
        default = re.match(rf"\s*({NAME})\b", clause)
        if default and default.group(1) != "type":
            found.append(Import(default.group(1), module, "default"))
    for m in _REQUIRE.finditer(text):
        bound, module, member = m.group(1), m.group(3), m.group(4)
        if bound.startswith("{"):
            found += _listed(bound[1:-1], module, ":")
        else:
            found.append(Import(bound, module, member or "*"))
    return found


def _listed(names: str, module: str, rename: str = "as") -> list[Import]:
    """`a, b as c` (or `a, b: c` when destructuring a require) -> imports."""
    found = []
    for part in names.split(","):
        words = part.replace(":", " : ").split()
        words = [w for w in words if w != "type"]
        if not words:
            continue
        if rename in words and words.index(rename) + 1 < len(words):
            at = words.index(rename)
            found.append(Import(words[at + 1], module, words[at - 1] if at else words[0]))
        else:
            found.append(Import(words[0], module, words[0]))
    return found


def exports(text: str) -> Exports:
    """What `text` (comments blanked) exports."""
    out = Exports()
    for m in re.finditer(rf"^[ \t]*export[ \t]+(?:declare[ \t]+)?(?:async[ \t]+)?"
                         rf"(?:function\*?|class|const|let|var|enum|abstract[ \t]+class)"
                         rf"[ \t]+({NAME})", text, re.M):
        out.own[m.group(1)] = m.group(1)
    for m in re.finditer(rf"^[ \t]*export[ \t]+default[ \t]+(?:(?:async[ \t]+)?function\*?|"
                         rf"(?:abstract[ \t]+)?class)[ \t]*({NAME})", text, re.M):
        out.own["default"] = m.group(1)
    for m in _DEFAULT.finditer(text):           # `export default Name;`, else an expression
        plain = _PLAIN.match(text, m.end())     # declared as `default` (`declarations`)
        out.own["default"] = plain.group(1) if plain else "default"
    for m in _EXPORT_LIST.finditer(text):
        what, module = m.group(1), m.group(3)
        if what.startswith("*"):
            if module and " as " not in what:
                out.whole.append(module)
            continue
        for item in _listed(what[1:-1], module or ""):
            # `export { a as b }`: item.local is the exported name, item.imported the own
            if module:
                out.passed[item.local] = (module, item.imported)
            else:
                out.own[item.local] = item.imported
    return out
