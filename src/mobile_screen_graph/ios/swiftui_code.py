"""Reading SwiftUI code without building it: the types and their bodies, the functions and
computed properties, the enums and their cases, and the places an app's own route type is
mapped to the view it shows.

Many SwiftUI apps keep their screens in an enum of their own (`enum Route { case home,
detail(id: String) }`) and show the view for each case in a `switch` (in a
`.navigationDestination(for: Route.self)`, a `.sheet(item:)`, or a view that draws the top
of a stack the app keeps itself) or an `if case .detail = route { ... }`. An enum is a
route type when the code navigates with it: `.navigationDestination(for: E.self)`, a list
of it the app keeps as a stack (`var path: [E]`), a sheet or cover shown for an optional
of it (`.sheet(item: $route)` with `var route: E?`), or a value of it appended to a path
or a stack (`path.append(E.x)`).
Its name says nothing: "Route" is a bus route in a transit app.
"""

import bisect
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.code import ClassDef, blank_strings, close_of, read_code, split_top
from mobile_screen_graph.lang import swift

_TYPE = re.compile(r"(?<![\w.])(struct|class|enum|extension|actor)\s+([A-Za-z_]\w*)"
                   r"(?:\s*<[^>{]*>)?[^{};=]*\{")
_FUNC = re.compile(r"\bfunc\s+(\w+)\s*(?:<[^>{]*>)?\s*\(")
_VAR = re.compile(r"\bvar\s+(\w+)\s*:\s*[^={}\n]+\{")
_CASE_DECL = re.compile(r"(?m)^[ \t]*(?:indirect\s+)?case\s+([^\n]+)")
_SWITCH = re.compile(r"\bswitch\b[^{}\n]*\{")
_IF_CASE = re.compile(r"\bif\s+case\s+(?:let\s+|var\s+)?(\w+)?\.(\w+)\b[^={}\n]*=[^{}\n]*\{")
_LABEL_START = re.compile(r"(?m)^[ \t]*(?:@unknown\s+)?(case\b|default\b)")
_LABEL_ITEM = re.compile(r"^\s*(?:let\s+|var\s+)?(?:(\w+))?\.(\w+)\b")
_OPTIONAL_VAR = re.compile(r"\bvar\s+(\w+)\s*:\s*(\w+)\s*\?")
_ITEM_SHEET = re.compile(r"\.(?:sheet|fullScreenCover|popover)\s*\(\s*item\s*:\s*\$?"
                         r"(?:self\.)?(?:\w+\.)*(\w+)")
_FOR_TYPE = re.compile(r"\.navigationDestination\s*\(\s*for\s*:\s*(\w+)\.self")
# a stack of it the app keeps: `var path: [Route]`, `navigationStack: [Route] = []`
_STACK_OF = re.compile(r"(?i)\b\w*(?:stack|path|history)\s*:\s*(?:\[\s*(\w+)\s*\]|"
                       r"Array\s*<\s*(\w+)\s*>)")
_APPENDED = re.compile(r"(?i)\b\w*(?:path|stack)\s*\.\s*append\s*\(\s*(\w+)\s*\.\s*[a-z_]\w*")
_PREVIEW = re.compile(r"#Preview\b[^{\n]*\{")
_PREVIEW_PROVIDER = re.compile(r"(?<![\w.])(?:struct|class|enum)\s+\w+\s*:[^{]*"
                               r"\bPreviewProvider\b[^{]*\{")
# a view made in code: `Name(`, `Name {`, or `Name` alone on its line
_MADE = re.compile(r"(?<![\w.])([A-Z]\w*)\s*[({]|^[ \t]*([A-Z]\w*)[ \t]*$", re.M)


@dataclass(slots=True)
class Body:
    """A declaration with a body: a type, a function or a computed property."""

    name: str
    owner: str                           # the type it is in ("" for a type, or free code)
    file: str
    start: int
    end: int
    kind: str = ""                       # struct, class, enum, extension, actor (types)
    private: bool = False                # `private` / `fileprivate`: seen in its file only


@dataclass(slots=True)
class SwiftFile:
    """One Swift file. `text` is the code as written (comments blanked), what a screen's
    words are read from; `code` is the same with what is inside each string blanked, what
    its structure is read from, so a `Text("}")` or a `"Detail("` in a string is neither a
    bracket nor a view. Positions are the same in both."""

    rel: str
    text: str
    lines: list[int]
    types: list[Body] = field(default_factory=list)
    members: list[Body] = field(default_factory=list)
    code: str = ""

    def line(self, at: int) -> int:
        return bisect.bisect_right(self.lines, at) + 1

    def owner(self, at: int) -> str:
        """The innermost type whose body holds `at` ("" outside every type)."""
        spans = [t for t in self.types if t.start <= at <= t.end]
        return min(spans, key=lambda t: t.end - t.start).name if spans else ""


@dataclass(slots=True)
class Mapping:
    """A place a route case is shown: the case, and the block that shows it."""

    enum: str
    case: str
    file: str
    start: int
    end: int
    line: int


@dataclass(slots=True)
class SwiftCode:
    files: dict[str, SwiftFile]
    views: set[str]                                     # every SwiftUI view type
    enums: dict[str, list[str]]                         # enum -> its case names
    route_types: set[str]
    mappings: list[Mapping]
    # a private view whose name another file declares too, by (file, name as written):
    # the name it is known by, its file's name before it (`Feed.Row`)
    local: dict[tuple[str, str], str] = field(default_factory=dict)

    def bodies(self, name: str) -> list[Body]:
        """A type's bodies: its declaration and its extensions."""
        return [t for f in self.files.values() for t in f.types if t.name == name]


def read(root: Path) -> SwiftCode:
    """Every Swift file under `root`, read once."""
    files: dict[str, SwiftFile] = {}
    extended: list[ClassDef] = []
    declared: dict[str, tuple[str, int]] = {}
    for path in scan.source_files(root, (".swift",)):
        text = read_code(path)
        rel = path.relative_to(root).as_posix()
        files[rel] = _read_file(rel, text)
        extended += swift.extensions(text, rel)
        for name, line in swift.declared_names(text):
            declared.setdefault(name, (rel, line))
    # `struct A { }` in one file and `extension A: View { var body ... }` in another is a
    # view: what extensions conform to is merged into each type's supertypes
    classes = swift.merge_extensions(scan.index_classes(root, (".swift",)), extended, declared)
    views = scan.descendants(classes, {"View"})
    local = _private_views(files, views)
    for f in files.values():
        for t in f.types:
            t.name = local.get((f.rel, t.name), t.name)
    views |= set(local.values())
    enums = _enums(files)
    route_types = _route_types(files, enums)
    mappings = [m for f in files.values() for m in _mappings(f, enums, route_types)]
    return SwiftCode(files, views, enums, route_types, mappings, local)


def _private_views(files: dict[str, SwiftFile], views: set[str]) -> dict[tuple[str, str], str]:
    """Private views whose name is declared in more than one file: each file's is its own
    view, named with its file's name before it (`Feed.Row`), so two files' `private struct
    Row: View` are not read as one."""
    declared: dict[str, set[str]] = {}
    for f in files.values():
        for t in f.types:
            if t.kind != "extension" and t.name in views:
                declared.setdefault(t.name, set()).add(f.rel)
    return {(f.rel, t.name): f"{Path(f.rel).stem}.{t.name}"
            for f in files.values() for t in f.types
            if t.private and t.kind != "extension" and len(declared.get(t.name, ())) > 1}


def preview_spans(text: str) -> list[tuple[int, int]]:
    """Where a file's previews are, (start, end): `#Preview { ... }` blocks and types that
    are a `PreviewProvider`. Xcode shows them; the app never runs them."""
    found = []
    for m in [*_PREVIEW.finditer(text), *_PREVIEW_PROVIDER.finditer(text)]:
        found.append((m.start(), close_of(text, m.end() - 1, "{", "}") + 1))
    return sorted(found)


def _without_previews(text: str) -> str:
    """Previews (`preview_spans`) blanked, lines kept: code the app never runs."""
    for start, end in reversed(preview_spans(text)):
        text = text[:start] + re.sub(r"[^\n]", " ", text[start:end]) + text[end:]
    return text


def _read_file(rel: str, text: str) -> SwiftFile:
    text = _without_previews(text)
    f = SwiftFile(rel, text, [i for i, ch in enumerate(text) if ch == "\n"],
                  code=blank_strings(text))
    text = f.code
    for m in _TYPE.finditer(text):
        before = text[max(0, m.start() - 20):m.start()]
        if re.search(r"\b(?:func|var|let|import)\s*$", before):
            continue
        line = text[text.rfind("\n", 0, m.start()) + 1:m.start()]
        f.types.append(Body(m.group(2), "", rel, m.end() - 1,
                            close_of(text, m.end() - 1, "{", "}"), m.group(1),
                            re.search(r"\b(?:private|fileprivate)\b", line) is not None))
    for m in _FUNC.finditer(text):
        close = close_of(text, m.end() - 1, "(", ")")
        head = re.match(r"[^{}\n]*\{", text[close + 1:])
        if head:
            opened = close + head.end()
            f.members.append(Body(m.group(1), f.owner(m.start()), rel, opened,
                                  close_of(text, opened, "{", "}")))
    for m in _VAR.finditer(text):
        opened = m.end() - 1
        f.members.append(Body(m.group(1), f.owner(m.start()), rel, opened,
                              close_of(text, opened, "{", "}")))
    return f


def _enums(files: dict[str, SwiftFile]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for f in files.values():
        for t in f.types:
            if t.kind != "enum":
                continue
            body = f.code[t.start + 1:t.end]
            cases = found.setdefault(t.name, [])
            depth_ok = _top_level(body)
            for m in _CASE_DECL.finditer(body):
                if not depth_ok(m.start()):
                    continue
                for item in split_top(m.group(1)):
                    name = re.match(r"\s*(\w+)", item)
                    if name and name.group(1) not in cases:
                        cases.append(name.group(1))
    return found


def _top_level(body: str) -> Callable[[int], bool]:
    """A test: is a position in `body` outside every nested bracket? `body` is code with
    its strings blanked (`SwiftFile.code`), so a `"}"` in a string counts for nothing."""
    depth, marks = 0, list[int]()
    for ch in body:
        marks.append(depth)
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
    return lambda at: at < len(marks) and marks[at] == 0


def _route_types(files: dict[str, SwiftFile], enums: dict[str, list[str]]) -> set[str]:
    optionals: dict[str, set[str]] = {}
    for f in files.values():
        for m in _OPTIONAL_VAR.finditer(f.code):
            optionals.setdefault(m.group(1), set()).add(m.group(2))
    found: set[str] = set()
    for f in files.values():
        found |= {m.group(1) for m in _FOR_TYPE.finditer(f.code)}
        found |= {m.group(1) or m.group(2) for m in _STACK_OF.finditer(f.code)}
        found |= {m.group(1) for m in _APPENDED.finditer(f.code)}
        for m in _ITEM_SHEET.finditer(f.code):
            found |= optionals.get(m.group(1), set())
    return {t for t in found if enums.get(t)}


def enum_of(names: list[tuple[str, str]], enums: dict[str, list[str]],
            route_types: set[str]) -> str:
    """The route type whose cases these (qualifier, case) labels are, or ""."""
    qualified = {q for q, _ in names if q}
    if qualified:
        q = next(iter(qualified))
        return q if len(qualified) == 1 and q in route_types else ""
    wanted = {c for _, c in names}
    fits = [e for e in route_types if wanted <= set(enums[e])]
    return fits[0] if len(fits) == 1 else ""


def _mappings(f: SwiftFile, enums: dict[str, list[str]],
              route_types: set[str]) -> list[Mapping]:
    """Each route case shown in this file: its `switch` case blocks and `if case` blocks."""
    text, found = f.code, []
    if not route_types:
        return []
    for m in _SWITCH.finditer(text):
        opened = m.end() - 1
        closed = close_of(text, opened, "{", "}")
        labels = _labels(text, opened + 1, closed)
        names = [n for items, *_ in labels for n in items]
        enum = enum_of(names, enums, route_types) if names else ""
        if not enum:
            continue
        for items, at, start, end in labels:
            for _, case in items:
                found.append(Mapping(enum, case, f.rel, start, end, f.line(at)))
    for m in _IF_CASE.finditer(text):
        enum = enum_of([(m.group(1) or "", m.group(2))], enums, route_types)
        if enum:
            opened = m.end() - 1
            found.append(Mapping(enum, m.group(2), f.rel, opened,
                                 close_of(text, opened, "{", "}"), f.line(m.start())))
    return found


def _labels(text: str, start: int, end: int) -> list[tuple[list[tuple[str, str]], int, int, int]]:
    """A switch body's cases: ((qualifier, case) labels, where, body start, body end).
    `default` has no labels and is left out."""
    top = _top_level(text[start:end])
    heads = [(m.start(1), m.group(1)) for m in _LABEL_START.finditer(text, start, end)
             if top(m.start(1) - start)]
    out: list[tuple[list[tuple[str, str]], int, int, int]] = []
    for i, (at, word) in enumerate(heads):
        colon = _colon(text, at, end)
        stop = heads[i + 1][0] if i + 1 < len(heads) else end
        if word == "default" or colon < 0:
            continue
        items = [(m.group(1) or "", m.group(2)) for part in split_top(text[at + 4:colon])
                 if (m := _LABEL_ITEM.match(part))]
        if items and len(items) == len(split_top(text[at + 4:colon])):
            out.append((items, at, colon + 1, stop))
    return out


def _colon(text: str, start: int, end: int) -> int:
    """The `:` that ends a case label, outside brackets, or -1. `text` has its strings
    blanked."""
    depth = 0
    for i in range(start, end):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ":" and depth == 0:
            return i
    return -1


def views_made(code: SwiftCode, f: SwiftFile, start: int, end: int) -> list[tuple[int, str]]:
    """The app's views made between `start` and `end` of a file, in order: (where, name).
    A declaration (`struct Name`) or an extension is not making one."""
    found = []
    for m in _MADE.finditer(f.code, start, end):
        name, at = (m.group(1), m.start(1)) if m.group(1) else (m.group(2), m.start(2))
        name = code.local.get((f.rel, name), name)
        if name in code.views and not re.search(
                r"(?:\b(?:struct|class|enum|extension|protocol|some|any|as\??|is)|->)\s*$",
                f.code[max(0, at - 20):at]):
            found.append((at, name))
    return found
