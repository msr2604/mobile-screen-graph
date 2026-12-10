"""SwiftUI screens: views used as a screen, not every view, the paths between them, and the
view the app opens on.

A view is a screen when it is the root of a hosting controller, what a NavigationLink,
sheet, cover, popover or navigation destination opens, the view shown for a case of the
app's own route type (swiftui_code), or the root of the `@main` App's `WindowGroup`. A
route case shown by no view of the app's own (a `List` written right in the `switch`) is a
screen of its own, named `Route.case`.

A screen's code is its type (with its extensions), the blocks that show it for a route
case, and what those use: the helper views they make that are not screens, and the
functions they call that are declared once in the app. A path is that code making another
screen (`NavigationLink { Detail() }`, `.sheet { Detail() }`) or handing a route value on
(`path.append(Route.detail(id))`, `navigationManager.push(.detail(id))`, `NavigationLink(
value: Route.detail(id))`, `sheetRoute = .detail(id)`), which opens the view that route
case shows. Reading or comparing a route (`case .detail:`, `if case .detail = route`,
`== .detail`) is not opening it.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import pairwise

from mobile_screen_graph.code import close_of
from mobile_screen_graph.ios.swiftui_code import Body, SwiftCode, SwiftFile, views_made
from mobile_screen_graph.model import SourcePath, SourceScreen

_SCREEN = re.compile(
    r"(?:rootView:\s*|destination:\s*|NavigationLink\s*\{\s*|(?:\.sheet|\.fullScreenCover|"
    r"\.navigationDestination|\.popover)\b[^\n{]*\{\s*(?:\w+\s+in\s+)?)(\w+)\s*\(")
# a SwiftUI container written right in a route's case: the case draws a screen. A case
# that only draws a `Text`, an `Image`, a `Label` or a `Button` (an icon or a title for the
# route, `case .home: Image(systemName: "house")`) draws no screen
_DRAWS = re.compile(r"(?<![\w.])(?:List|ScrollView|VStack|HStack|ZStack|LazyVStack|LazyHStack|"
                    r"LazyVGrid|Form|NavigationStack|TabView|GeometryReader)\s*[({]")
# what a view draws or opens itself: a view holding one of these is no mere wrapper
_OWN_CONTENT = re.compile(r"(?<![\w.])(?:Text|Button|List|Image|Label|Form|TextField|"
                          r"SecureField|Toggle|Picker|Link|Menu|NavigationLink|ForEach)"
                          r"\s*[({]|\.(?:sheet|fullScreenCover|popover|navigationDestination)\b")
_ELSE = re.compile(r"\belse\b")
_LINK = re.compile(r"(?<![\w.])NavigationLink\s*\(")
_PRESENTER = re.compile(r"\.(?:sheet|fullScreenCover|navigationDestination|popover)\b")
_CALL = re.compile(r"(?<![\w])\.?([a-z_]\w*)\s*\(")
# a view for tests or previews, by the words of its name (`TestHostView`, not `LatestNews`)
_ROOT_SKIP = re.compile(r"\b(?:tests?|ui tests?|previews?|dummy|mock|placeholder)\b")
_WINDOW = re.compile(r"\bWindowGroup\b[^{\n]*\{")
_MAIN = re.compile(r"@main\b|@UIApplicationMain\b")
_APP = re.compile(r"@main\s+(?:(?:public|final)\s+)*(?:struct|class)\s+(\w+)\s*:[^{]*\bApp\b")
# a folder holding another target, by the words of its name: `Watch`, `WatchKit Extension`,
# `Acme Watch App`, `WidgetExtension`, `App Clip`, `TV App` (not `Watchlist`, `Extensions`)
_OTHER_TARGET = re.compile(r"\b(?:watch|widgets?|intents?|clip|tv|tv os|mac os|vision os|"
                           r"\w+ extension)(?: kit)?(?: app)?"
                           r"(?: extension)?$")
FOLLOW_DEPTH = 3             # how deep a route case's helper properties are followed


def name_words(name: str) -> str:
    """A name as lower-case words: "WatchKit Extension" -> "watch kit extension"."""
    spaced = re.sub(r"([a-z0-9])([A-Z])|([A-Z])([A-Z][a-z])", r"\1\3 \2\4", name)
    return re.sub(r"[_\W]+", " ", spaced).strip().lower()


def key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


@dataclass(slots=True)
class Routes:
    """What every route case shows (screen names), by (route type, case)."""

    shows: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    places: dict[str, tuple[str, int]] = field(default_factory=dict)   # Route.case screens


def routes(code: SwiftCode) -> Routes:
    found = Routes()
    for m in code.mappings:
        f = code.files[m.file]
        views = _shown(code, f, m.case, m.start, m.end)
        if not views and _DRAWS.search(f.code, m.start, m.end):
            views = [f"{m.enum}.{m.case}"]
            found.places.setdefault(views[0], (m.file, m.line))
        shown = found.shows.setdefault((m.enum, m.case), [])
        shown += [v for v in views if v not in shown]
    return found


def _shown(code: SwiftCode, f: SwiftFile, case: str, start: int, end: int) -> list[str]:
    """The view a route case's block shows: the one named for the case, else the first view
    it makes. A block that only uses a helper property (`case .home: homeTab`) shows the
    view named for the case that the helper makes."""
    made = list(dict.fromkeys(name for _, name in views_made(code, f, start, end)))
    named = [v for v in made if key(v).startswith(key(case))]
    if named or made:
        return named or made[:1]
    helped = _helped_views(code, f, start, end, FOLLOW_DEPTH, set())
    return [v for v in dict.fromkeys(helped) if key(v).startswith(key(case))]


def _helped_views(code: SwiftCode, f: SwiftFile, start: int, end: int, depth: int,
                  seen: set[tuple[str, int]]) -> list[str]:
    if depth == 0:
        return []
    used = set(re.findall(r"\b([a-z_]\w*)\b", f.code[start:end]))
    out: list[str] = []
    for member in f.members:
        spot = (member.file, member.start)
        if member.name in used and spot not in seen and not start <= member.start <= end:
            seen.add(spot)
            out += [n for _, n in views_made(code, f, member.start, member.end)]
            out += _helped_views(code, f, member.start, member.end, depth - 1, seen)
    return out


def screens(code: SwiftCode, found_routes: Routes) -> list[SourceScreen]:
    """The SwiftUI views opened as a screen, by name."""
    # where a view is declared, not where an extension of it is written
    classes = {t.name: t for f in code.files.values() for t in f.types
               if t.name in code.views and t.kind == "extension"}
    classes |= {t.name: t for f in code.files.values() for t in f.types
                if t.name in code.views and t.kind != "extension"}
    names: set[str] = set()
    for f in code.files.values():
        made = (code.local.get((f.rel, m.group(1)), m.group(1)) for m in _SCREEN.finditer(f.code))
        names |= {name for name in made if name in code.views}
        names |= set(_presented(code, f))
        names |= set(_link_destinations(code, f))
    for shown in found_routes.shows.values():
        names |= set(shown)
    root = window_root(code)
    if root:
        names.add(root)
    found: list[SourceScreen] = []
    for name in sorted(names):
        if name in found_routes.places:
            rel, line = found_routes.places[name]
            found.append(SourceScreen(name, "swiftui", rel, line))
        elif name in classes:
            t = classes[name]
            found.append(SourceScreen(name, "swiftui", t.file,
                                      code.files[t.file].line(t.start)))
    return found


def _presented(code: SwiftCode, f: SwiftFile) -> Iterator[str]:
    """The first view of the app's own that a sheet, cover, popover or navigation
    destination's content makes, also inside an `if let` or a `NavigationStack`, and the
    first one of each `else`."""
    text = f.code
    for m in _PRESENTER.finditer(text):
        at, blocks = m.end(), []
        if text.startswith("(", at):
            close = close_of(text, at, "(", ")")
            content = re.compile(r"\bcontent\s*:\s*\{").search(text, at, close)
            if content:
                blocks.append(content.end() - 1)
            at = close + 1
        trailing = re.match(r"\s*\{", text[at:at + 200])
        if trailing:
            blocks.append(at + trailing.end() - 1)
        for opened in blocks:
            closed = close_of(text, opened, "{", "}")
            cuts = [opened, *(e.end() for e in _ELSE.finditer(text, opened, closed)), closed]
            for start, end in pairwise(cuts):
                made = views_made(code, f, start, end)
                if made:
                    yield made[0][1]


def _link_destinations(code: SwiftCode, f: SwiftFile) -> Iterator[str]:
    """The first view of the app's own in the trailing closure of `NavigationLink("Title")
    { Detail() }`: the destination. After a `value:` or `destination:` argument the closure
    is only the link's label."""
    text = f.code
    for m in _LINK.finditer(text):
        close = close_of(text, m.end() - 1, "(", ")")
        if re.search(r"\b(?:value|destination)\s*:", text[m.end():close]):
            continue
        trailing = re.match(r"\s*\{", text[close + 1:close + 200])
        if trailing:
            opened = close + trailing.end()
            made = views_made(code, f, opened, close_of(text, opened, "{", "}"))
            if made:
                yield made[0][1]


def window_root(code: SwiftCode) -> str:
    """The view the phone app's `@main` App shows in its `WindowGroup` (one named for tests
    or previews is not it), followed down through views that only wrap one other view. ""
    when the phone app starts from a UIKit app delegate, or no App is found. A watch app,
    a widget, an extension, an App Clip or a TV app has its own `@main`: not the phone
    app's."""
    apps: list[tuple[SwiftFile, str]] = []
    for f in code.files.values():
        if _other_target(f.rel) or not _MAIN.search(f.code):
            continue
        app = _APP.search(f.code)
        if app is None:
            return ""                         # a UIKit app delegate starts the app
        apps.append((f, app.group(1)))
    for f, name in apps:
        body = next((t for t in f.types if t.name == name and t.kind != "extension"), None)
        window = _WINDOW.search(f.code, body.start) if body else None
        if body is None or window is None or window.start() > body.end:
            continue
        made = [n for _, n in views_made(code, f, window.end() - 1, body.end)
                if not _ROOT_SKIP.search(name_words(n))]
        if made:
            return _unwrapped(code, made[0])
    return ""


def _other_target(rel: str) -> bool:
    """Is a file in a folder of another target (`_OTHER_TARGET`, by whole words)?"""
    return any(_OTHER_TARGET.search(name_words(part)) for part in rel.split("/")[:-1])


def _unwrapped(code: SwiftCode, root: str) -> str:
    """The view under a root that only wraps one other view: it makes that one view and
    draws nothing of its own (no words, no list, no link, no sheet)."""
    seen = {root}
    while True:
        bodies = code.bodies(root)
        inner = list(dict.fromkeys(n for b in bodies
                                   for _, n in views_made(code, code.files[b.file],
                                                          b.start, b.end)))
        if len(inner) != 1 or inner[0] in seen or any(
                _OWN_CONTENT.search(code.files[b.file].code, b.start, b.end) for b in bodies):
            return root
        root = inner[0]
        seen.add(root)


@dataclass(slots=True)
class Span:
    file: str
    start: int
    end: int


def paths(code: SwiftCode, found_routes: Routes, mine: list[SourceScreen],
          everyone: list[SourceScreen]) -> list[SourcePath]:
    """The paths from each of `mine` (see the module's docstring)."""
    screen_names = {s.name for s in everyone}
    unique = unique_members(code)
    blocked = blocked_code(code, screen_names, found_routes)
    implicit = _implicit_cases(code)
    edges: dict[tuple[str, str], SourcePath] = {}
    for s in mine:
        for span in closure(code, s.name, found_routes, screen_names, unique, blocked):
            f = code.files[span.file]
            for at, dsts in _opened(code, f, span, found_routes, screen_names, implicit,
                                    blocked):
                for dst in dsts:
                    if dst != s.name and dst in screen_names:
                        path = edges.setdefault((s.name, dst), SourcePath(s.name, dst))
                        site = f"{f.rel}:{f.line(at)}"
                        if site not in path.sites:
                            path.sites.append(site)
    return sorted(edges.values(), key=lambda p: (p.src, p.dst))


def unique_members(code: SwiftCode) -> dict[str, Body]:
    """Functions and computed properties declared once in the app, by name. A name that
    is also an enum case is left out: `.detail(id)` makes a value, it calls nothing."""
    cases = {c for cs in code.enums.values() for c in cs}
    count: dict[str, list[Body]] = {}
    for f in code.files.values():
        for m in f.members:
            count.setdefault(m.name, []).append(m)
    return {n: b[0] for n, b in count.items()
            if len(b) == 1 and n != "body" and n not in cases}


def blocked_code(code: SwiftCode, screens: set[str], found_routes: Routes,
             ) -> dict[str, list[tuple[int, int]]]:
    """Code that is some screen's own, by file: route case blocks and screens' types."""
    out: dict[str, list[tuple[int, int]]] = {}
    for m in code.mappings:
        if found_routes.shows.get((m.enum, m.case)):
            out.setdefault(m.file, []).append((m.start, m.end))
    for f in code.files.values():
        out.setdefault(f.rel, []).extend((t.start, t.end) for t in f.types if t.name in screens)
    return out


def inside_other(at: int, span: Span, blocked: list[tuple[int, int]]) -> bool:
    """Is `at` in a block that is not this span but nested in it (another screen's code)?"""
    return any(span.start <= s and e <= span.end and (s, e) != (span.start, span.end)
               and s <= at <= e for s, e in blocked)


def closure(code: SwiftCode, name: str, found_routes: Routes, screens: set[str],
             unique: dict[str, Body], blocked: dict[str, list[tuple[int, int]]],
             ) -> Iterator[Span]:
    """A screen's code: its type's bodies, the route blocks that show it, and the helper
    views and once-declared functions they use, each once."""
    todo = [Span(b.file, b.start, b.end) for b in code.bodies(name)]
    todo += [Span(m.file, m.start, m.end) for m in code.mappings
             if name in found_routes.shows.get((m.enum, m.case), [])]
    seen: set[tuple[str, int, int]] = set()
    while todo:
        span = todo.pop()
        if (span.file, span.start, span.end) in seen:
            continue
        seen.add((span.file, span.start, span.end))
        yield span
        f = code.files[span.file]
        stop = blocked.get(span.file, [])
        for at, view in views_made(code, f, span.start, span.end):
            if view not in screens and not inside_other(at, span, stop):
                todo += [Span(b.file, b.start, b.end) for b in code.bodies(view)]
        for m in _CALL.finditer(f.code, span.start, span.end):
            body = unique.get(m.group(1))
            if body is not None and not inside_other(m.start(), span, stop) and not (
                    body.file == span.file and span.start <= body.start <= span.end):
                todo.append(Span(body.file, body.start, body.end))


def _implicit_cases(code: SwiftCode) -> dict[str, str]:
    """Route cases that can be written without their type (`.detail(id)`): a case name
    that only one enum in the app has, and that enum is a route type."""
    owners: dict[str, set[str]] = {}
    for enum, cases in code.enums.items():
        for case in cases:
            owners.setdefault(case, set()).add(enum)
    return {case: next(iter(enums)) for case, enums in owners.items()
            if len(enums) == 1 and next(iter(enums)) in code.route_types}


def _opened(code: SwiftCode, f: SwiftFile, span: Span, found_routes: Routes,
            screens: set[str], implicit: dict[str, str],
            blocked: dict[str, list[tuple[int, int]]]) -> Iterator[tuple[int, list[str]]]:
    """Where a span opens screens: views it makes that are screens, and route values."""
    stop = blocked.get(f.rel, [])
    for at, view in views_made(code, f, span.start, span.end):
        if view in screens and not inside_other(at, span, stop):
            yield at, [view]
    for at, enum, case in route_values(code, f, span.start, span.end, implicit):
        if not inside_other(at, span, stop):
            yield at, found_routes.shows.get((enum, case), [])


def route_values(code: SwiftCode, f: SwiftFile, start: int, end: int,
                 implicit: dict[str, str]) -> Iterator[tuple[int, str, str]]:
    """Route values handed on between `start` and `end`: (where, route type, case)."""
    if not code.route_types:
        return
    types = "|".join(sorted(map(re.escape, code.route_types), key=len, reverse=True))
    pattern = re.compile(rf"(?<![\w.])(?:({types})\s*)?\.\s*([a-z_]\w*)\b")
    text = f.code
    for m in pattern.finditer(text, start, end):
        enum = m.group(1) or implicit.get(m.group(2), "")
        if not enum or m.group(2) not in code.enums.get(enum, ()):
            continue
        line_start = text.rfind("\n", 0, m.start()) + 1
        line = text[line_start:m.start()]
        if re.match(r"\s*(?:@unknown\s+)?case\b", line) or re.search(
                r"\b(?:if|guard|while)\s+case\b", line):
            continue                          # a pattern: reading the route, not opening it
        before = text[max(0, m.start() - 200):m.start()].rstrip()[-12:]
        if re.search(r"(?:[=!]=|~=)$", before) or not re.search(
                r"(?:[(,:?\[]|[^=!<>]=|\breturn|\bin)$", before):
            continue
        if not m.group(1) and _modifier_argument(text, m.start()):
            continue                          # `.submitLabel(.search)`: not the route
        yield m.start(), enum, m.group(2)


def _modifier_argument(text: str, at: int) -> bool:
    """Is `at` an argument of a view modifier, `.name(` chained on a view (`Text("")
    .submitLabel(.search)`), rather than of the app's own call (`router.push(.search)`,
    `path.append(.search)`, `open(.search)`)? `text` has its strings blanked."""
    depth, i = 0, at - 1
    while i >= max(0, at - 400):
        if text[i] in ")]}":
            depth += 1
        elif text[i] in "([{":
            if depth == 0:
                break
            depth -= 1
        i -= 1
    else:
        return False
    if text[i] != "(":
        return False
    call = re.search(r"\.\s*\w+\s*$", text[max(0, i - 200):i])
    if call is None:
        return False
    receiver = text[max(0, i - 200):i][:call.start()].rstrip()
    return not receiver or receiver[-1] in ")]}"
