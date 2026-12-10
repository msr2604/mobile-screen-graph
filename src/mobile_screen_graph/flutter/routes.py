"""Flutter routes: which widgets are screens, where the app's code navigates, and where the
app opens.

A widget is a screen when it is shown as a route:
- a GoRouter route, `GoRoute(path: ..., builder: ...)` (or `pageBuilder:`), nested
  `routes:` included; a GetX `GetPage(name: ..., page: ...)`
- what a page route builds: `MaterialPageRoute(builder: (_) => X())`,
  `CupertinoPageRoute`, `PageRouteBuilder(pageBuilder: ...)`, an app's own route class
- an entry of a named-route table, `routes: {'/x': (context) => X()}`, and an app's `home:`
- go_router's typed routes: `@TypedGoRoute<HomeRoute>(path: '/', routes: [...])` names a
  `class HomeRoute extends GoRouteData`, and what its `build` (or `buildPage`) builds is
  the screen
- auto_route: a class marked `@RoutePage()`. Its route is named after it (`HomeScreen` ->
  `HomeRoute`, or `@RoutePage(name: ...)`), and `AutoRoute(page: HomeRoute.page, path:
  ...)` (nested `children:` included) gives that route its path
- a widget handed to a navigation wrapper: a widget of the app's whose own page route
  shows one of its parameters (`MaterialPageRoute(builder: (_) => target)` in
  `NavTile({this.target})`). Where the app builds `NavTile(target: AboutPage())`, AboutPage
  is a screen, and the code that builds the tile can open it. A parameter handed a
  variable or anything else that is not a widget written out is counted in the notes.

The widget a builder shows is the first widget of the app's own it builds that is not a
wrapper (a widget handed a `child:`, `body:` or `builder:` is a frame around the screen,
not the screen). A builder that builds no widget itself is followed into the functions it
calls, two calls deep, and each widget they return is a screen.

A navigation call is `Navigator.push(context, MaterialPageRoute(...))` (the route says
where), or a call named `push`, `go`, `pushNamed`, `pushReplacement`, `goNamed`... handed a
route: a path (`'/settings'`, matched against the route table, `:id` matching anything), a
route name, or a constant or a function that names a route's path constant
(`AppRoutes.SEARCH()` whose body is `'/${_Routes.SEARCH_PAGE}'`). What none of these
resolves is counted in the notes, not guessed. A typed route is opened by
`DetailRoute(id: 1).go(context)` (or `.push`), or by its `.location`; an auto_route route by
`context.router.push(DetailRoute(id: 1))`, `context.pushRoute(...)`, `navigate(...)`.

The app opens on the app's `initialRoute:` (`MaterialApp`, `CupertinoApp`, GetX's
`GetMaterialApp`) or GoRouter's `initialLocation:` when one is written, else on `home:` or
the auto_route route marked `initial: true`, else on the `/` route.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from mobile_screen_graph import scan
from mobile_screen_graph.code import close_of
from mobile_screen_graph.flutter.widgets import Code, Piece
from mobile_screen_graph.lang import dart

_GO_ROUTE = re.compile(r"(?<![\w.])@?(GoRoute|GetPage|TypedGoRoute|AutoRoute|CustomRoute|"
                       r"MaterialRoute|CupertinoRoute|AdaptiveRoute)\s*(?:<\s*(\w+)\s*>)?\s*\(")
_AUTO_ROUTES = frozenset({"AutoRoute", "CustomRoute", "MaterialRoute", "CupertinoRoute",
                          "AdaptiveRoute"})
_ROUTE_PAGE = re.compile(r"@RoutePage\b\s*(?:<[^<>(){}]*>)?\s*(\()?")
_CLASS = re.compile(r"\bclass\s+(\w+)")
_REPLACE_IN_NAME = re.compile(r"@AutoRouterConfig\s*\(")
_TYPED_DATA = {"GoRouteData", "RelativeGoRouteData"}
_NEW = re.compile(r"(?<![\w.$])([A-Z]\w*)\s*(?:<[^<>()]*>)?\s*\(")
_TYPED_GO = re.compile(r"\s*\.\s*(go|push|pushReplacement|replace)\s*(?:<[^<>()]*>)?\s*\(")
_APP = re.compile(r"(?<![\w.])(?:MaterialApp|CupertinoApp|WidgetsApp|GetMaterialApp|"
                  r"GetCupertinoApp)(?:\s*\.\s*router)?\s*\(")
_ALIAS = re.compile(r"\bconst\s+(?:\w+\s+)?(\w+)\s*=\s*([A-Za-z_][\w.]*)\s*;")
_ENUM = re.compile(r"\benum\s+(\w+)[^{;]*\{")
_ENUM_VALUE = re.compile(r"(?<![\w$.])(\w+)\s*\(\s*(['\"])([^'\"$\\\n]*)\2\s*\)")
_STRING_FIELD = re.compile(r"\bfinal\s+String\s+(\w+)\s*;")
UNKNOWN = "\0"                # a part of a path written at run time (`'/user/$id'`)
_PAGE_ROUTE = re.compile(r"(?<![\w.])(\w*PageRoute\w*|PageRouteBuilder)\s*(?:<[^<>()]*>)?\s*\(")
_ROUTE_TABLE = re.compile(r"\broutes\s*:\s*(?:<[^<>{}]*>\s*)?\{")
_GO_ROUTER = re.compile(r"(?<![\w.])GoRouter\s*\(")
_NAVIGATES = re.compile(r"(?:\bGet\s*\.\s*(to|toNamed|off|offNamed|offAll|offAllNamed)|"
                        r"\.\s*(push|pushReplacement|replace|go|goNamed|pushNamed|"
                        r"pushReplacementNamed|popAndPushNamed|pushNamedAndRemoveUntil|"
                        r"pushAndRemoveUntil|restorablePushNamed|pushRoute|replaceRoute|"
                        r"navigate|navigateTo|navigateNamed|pushPath|replacePath|"
                        r"navigatePath))\s*(?:<[^<>()]*>)?\s*\(")
_WRAPPER_ARGS = re.compile(r"^\s*(child|body|builder|home)\s*:")
_DOTTED = re.compile(r"[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*")
_CONST = re.compile(r"\b(?:const|static\s+final)\s+(?:String\s+)?(\w+)\s*=\s*(['\"])"
                    r"([^'\"$\\\n]*)\2\s*;")
_RETURN = re.compile(r"\breturn\b|=>")
_LITERAL = re.compile(r"(['\"])((?:[^'\"\\\n]|\\.)*)\1")
_DIALOGS = re.compile(r"\b(showDialog|showModalBottomSheet|showCupertinoModalPopup|"
                      r"showGeneralDialog|showCupertinoDialog)\s*(?:<[^<>()]*>)?\s*\(")
_UNREAD_ROUTERS = re.compile(r"(?<![\w@])(onGenerateRoute|BeamLocation)\b")
FOLLOW = 2                     # how many calls deep a builder is followed


@dataclass(slots=True)
class Route:
    """A route of the app's route table: how it is named, and what it shows."""

    screens: list[str]
    path: str | None = None        # the whole path, when it can be read ("/guides/nova")
    name: str = ""                 # GoRoute(name: ...)
    idents: list[str] = field(default_factory=list)   # constants its path is written with


@dataclass(slots=True)
class Routes:
    """What the reader found: the route table, every screen, and where code navigates."""

    table: list[Route] = field(default_factory=list)
    screens: dict[str, None] = field(default_factory=dict)     # in the order found
    start: list[str] = field(default_factory=list)
    unresolved: int = 0
    unread_builders: int = 0
    consts: dict[str, str] = field(default_factory=dict)
    wrappers: dict[str, tuple[str, ...]] = field(default_factory=dict)   # widget id -> the
    #                                         parameters whose widget its page route shows
    unread_handed: int = 0           # widgets handed to a wrapper that cannot be read
    unread_start: int = 0            # `initialRoute:` / `initialLocation:` not resolved


def args(masked: str, open_at: int) -> list[tuple[int, int]]:
    """The top-level arguments of the call whose `(` is at `open_at`, as (start, end)."""
    close = close_of(masked, open_at, "(", ")")
    found, depth, start = [], 0, open_at + 1
    i = open_at + 1
    while i < close:
        ch = masked[i]
        if ch == "<" and open_at < (shut := generic_end(masked, i)) < close:
            i = shut                    # `Map<String, int>`: its comma splits nothing
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            found.append((start, i))
            start = i + 1
        i += 1
    if masked[start:close].strip():
        found.append((start, close))
    return found


def generic_end(masked: str, at: int) -> int:
    """Where the type arguments opening with the `<` at `at` close (`List<Map<K, V>>`):
    the index of their `>`, or -1 when this `<` is a comparison (`n < 3`), as types hold
    only names, commas, dots, `?` and brackets of their own."""
    if not re.match(r"<\s*[A-Za-z_$]", masked[at:at + 64]):
        return -1
    depth = 0
    for i in range(at, min(len(masked), at + 300)):
        ch = masked[i]
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
            if depth == 0:
                return i
        elif not (ch.isalnum() or ch in "_$ \t\n,.?[]"):
            return -1
    return -1


def named(masked: str, spans: list[tuple[int, int]]) -> dict[str, tuple[int, int]]:
    """Named arguments (`path: ...`) -> where their value is."""
    out = {}
    for start, end in spans:
        m = re.match(r"\s*(\w+)\s*:", masked[start:end])
        if m:
            out[m.group(1)] = (start + m.end(), end)
    return out


def lambda_body(masked: str, start: int, end: int) -> tuple[int, int]:
    """The body of a closure written between `start` and `end` (`(ctx) => X()` or
    `(ctx) { ... }`); the whole value when it is not a closure."""
    m = re.match(r"\s*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)\s*)?(?:async\s*)?(=>|\{)",
                 masked[start:end])
    if not m:
        return start, end
    body = start + m.start(1)
    if m.group(1) == "{":
        return body, close_of(masked, body, "{", "}")
    return body + 2, end


class Reader:
    """Reads the routes of one code base (`Code`)."""

    def __init__(self, code: Code) -> None:
        self.code = code
        self.found = Routes(consts=_constants(code))
        self._targets: dict[Piece, list[tuple[int, list[str]]]] = {}
        self.route_classes = scan.descendants(code.classes, {"PageRoute", "MaterialPageRoute",
                                                             "CupertinoPageRoute",
                                                             "PageRouteBuilder"})
        self.typed = scan.descendants(code.classes, _TYPED_DATA)   # GoRouteData classes
        self.auto_pages: dict[str, list[str]] = {}       # auto_route route name -> screens
        self._typed_shown: dict[str, list[str]] = {}
        self._aliases = _aliases(code)

    # ---- what a builder shows ----------------------------------------------------------
    def first_widget(self, rel: str, start: int, end: int) -> str:
        """The first widget of the app's own built between `start` and `end` that is not a
        wrapper around another (see the module's docstring)."""
        masked = self.code.files[rel].masked
        for at, name in self.code.built((rel, start, end)):
            paren = masked.find("(", at)
            spans = args(masked, paren)
            if not any(_WRAPPER_ARGS.match(masked[s:e]) for s, e in spans):
                return name
        return ""

    def shown(self, rel: str, start: int, end: int, depth: int = 0) -> list[str]:
        """The screens a builder's body (between `start` and `end`) shows."""
        masked = self.code.files[rel].masked
        found = [w for at in _returns(masked, start, end)
                 if (w := self.first_widget(rel, at, _expression_end(masked, at, end)))]
        if not found and depth == 0:
            found = [w] if (w := self.first_widget(rel, start, end)) else []
        if not found and depth < FOLLOW:
            for piece in self.code.calls((rel, start, end)):
                found += self.shown(*piece, depth=depth + 1)
        return list(dict.fromkeys(found))

    def _builder(self, rel: str, value: tuple[int, int]) -> list[str]:
        """The screens a `builder:` value shows: a closure, or a function named."""
        masked = self.code.files[rel].masked
        start, end = lambda_body(masked, *value)
        if (start, end) == value and re.fullmatch(r"\s*\w+\s*", masked[start:end]):
            # a builder handed by name (a tear-off): the function's body
            pieces = self.code.function(rel, masked[start:end].strip())
            return [s for p in pieces for s in self.shown(*p, depth=1)]
        return self.shown(rel, start, end)

    def _add(self, screens: list[str]) -> list[str]:
        """Note `screens` as screens of the app, and hand them back."""
        for s in screens:
            self.found.screens.setdefault(s, None)
        return screens

    # ---- the route table -----------------------------------------------------------
    def read_table(self) -> None:
        """Every GoRoute / GetPage / typed route / auto_route route, named-route table
        entry and `home:` of the app."""
        self.read_route_pages()
        for rel, f in self.code.files.items():
            nest: list[tuple[int, str | None]] = []           # enclosing routes' ends, paths
            for m in _GO_ROUTE.finditer(f.masked):
                open_at = m.end() - 1
                while nest and nest[-1][0] < open_at:
                    nest.pop()
                route = self._go_route(rel, m.group(1), m.group(2) or "", open_at,
                                       nest[-1][1] if nest else "", top=not nest)
                nest.append((close_of(f.masked, open_at, "(", ")"), route.path))
            for m in _ROUTE_TABLE.finditer(f.masked):
                self._route_table(rel, m.end() - 1)
            for m in _APP.finditer(f.masked):            # the app's own `home:` only
                home = named(f.masked, args(f.masked, m.end() - 1)).get("home")
                if home:
                    self.found.start += self._add(self._builder(rel, home))

    def _go_route(self, rel: str, kind: str, typed: str, open_at: int, parent: str | None,
                  top: bool = False) -> Route:
        """One GoRoute, GetPage, TypedGoRoute (`typed`: its class) or auto_route route,
        inside the route whose path is `parent` ("" at the top, None when that path cannot
        be read). `top`: no route encloses it."""
        f = self.code.files[rel]
        values = named(f.masked, args(f.masked, open_at))
        path_at = values.get("name" if kind == "GetPage" else "path")
        written = f.text[path_at[0]:path_at[1]] if path_at else ""
        idents = [_last(d) for d in _DOTTED.findall(_code_of(written))]
        screens: list[str] = []
        if kind == "TypedGoRoute":
            cls = self.code.class_id(rel, typed) if typed else None
            screens = self._add(self.typed_screens(cls)) if cls else []
            idents.append(typed)
            reads_a_build = True
        elif kind in _AUTO_ROUTES:
            page = values.get("page")
            reads_a_build = page is not None
            if page:
                route_name, screens = self._auto_page(rel, f.text[page[0]:page[1]])
                idents.append(route_name)
            initial = values.get("initial")
            if top and initial and f.masked[initial[0]:initial[1]].strip() == "true":
                self.found.start += screens
        else:
            build = values.get("builder") or values.get("pageBuilder") or values.get("page")
            screens = self._add(self._builder(rel, build)) if build else []
            reads_a_build = build is not None
        if reads_a_build and not screens:
            self.found.unread_builders += 1
        name_at = values.get("name") if kind != "GetPage" else None
        route = Route(screens, _join(parent, self._literal(written)),
                      _unquote(f.text[name_at[0]:name_at[1]]) if name_at else "", idents)
        self.found.table.append(route)
        return route

    # ---- typed routes and auto_route ----------------------------------------------
    def typed_screens(self, cls: str) -> list[str]:
        """The screens a typed route class (a GoRouteData, by id) shows: what its `build`
        or `buildPage` builds."""
        if cls not in self._typed_shown:
            found: list[str] = []
            if cls in self.typed:
                for rel, start, end in self.code.bodies.get(cls, ()):
                    for method in ("build", "buildPage"):
                        for piece in self.code.in_file.get((rel, method), ()):
                            if start <= piece[1] <= end:
                                found += self.shown(*piece)
            self._typed_shown[cls] = list(dict.fromkeys(found))
        return self._typed_shown[cls]

    def read_route_pages(self) -> None:
        """Every class marked `@RoutePage()` (auto_route) is a screen, known by its route's
        name (`HomeScreen` -> `HomeRoute`, the replacement `@AutoRouterConfig(
        replaceInRouteName: ...)` names, or `@RoutePage(name: 'X')`)."""
        replace = self._replace_in_route_name()
        for rel, f in self.code.files.items():
            for m in _ROUTE_PAGE.finditer(f.masked):
                head = _CLASS.search(f.masked, m.end())
                if not head or "{" in f.masked[m.end():head.start()]:
                    continue
                cls = self.code.class_id(rel, head.group(1))
                if cls is None:
                    continue
                names = _route_names(head.group(1), replace)
                if m.group(1):
                    given = named(f.masked, args(f.masked, m.end() - 1)).get("name")
                    if given:
                        names = [_unquote(f.text[given[0]:given[1]])]
                for n in names:
                    self.auto_pages.setdefault(n, []).append(cls)
                self._add([cls])
                self.found.table.append(Route([cls], None, "", names))

    def _replace_in_route_name(self) -> tuple[str, str]:
        """auto_route's `replaceInRouteName` ('Page|Screen,Route' unless the app's
        `@AutoRouterConfig` says otherwise): what of a page's class name is replaced, and
        with what, to name its route."""
        for f in self.code.files.values():
            for m in _REPLACE_IN_NAME.finditer(f.masked):
                value = named(f.masked, args(f.masked, m.end() - 1)).get("replaceInRouteName")
                if value:
                    pattern, _, by = _unquote(f.text[value[0]:value[1]]).partition(",")
                    if by:
                        return pattern, by
        return "Page|Screen", "Route"

    def _auto_page(self, rel: str, written: str) -> tuple[str, list[str]]:
        """An auto_route `page:` value: `HomeRoute.page` (the route of a `@RoutePage`
        class), or, in older auto_route, the page's class itself. Its route's name and the
        screens it shows."""
        dotted = _DOTTED.match(written.strip())
        if not dotted:
            return "", []
        parts = dotted.group(0).replace(" ", "").split(".")
        if len(parts) > 1 and parts[-1] == "page":
            return parts[-2], self.auto_pages.get(parts[-2], [])
        cls = self.code.class_id(rel, parts[-1])
        if cls in self.code.widgets:
            for n in _route_names(parts[-1], self._replace_in_route_name()):
                self.auto_pages.setdefault(n, [cls])
            return parts[-1], self._add([cls])
        return parts[-1], self.auto_pages.get(parts[-1], [])

    def _route_table(self, rel: str, brace: int) -> None:
        """A named-route table `{'/x': (context) => X(), ...}` whose `{` is at `brace`."""
        f = self.code.files[rel]
        close = close_of(f.masked, brace, "{", "}")
        for start, end in _entries(f.masked, brace, close):
            key, _, _ = f.masked[start:end].partition(":")
            colon = start + len(key) + 1
            written = f.text[start:start + len(key)]
            screens = self._add(self._builder(rel, (colon, end)))
            self.found.table.append(Route(screens, self._literal(written), "",
                                          [_last(d) for d in _DOTTED.findall(_code_of(written))]))

    def read_wrappers(self) -> None:
        """Every navigation wrapper of the app (the module's docstring): widget id -> the
        parameters its page route shows."""
        for widget in sorted(self.code.widgets):
            params = self._parameters(widget)
            if not params[0] and not params[1]:
                continue
            handed: set[str] = set()
            for rel, start, end in self.code.class_code(widget):
                masked = self.code.files[rel].masked
                for m in _PAGE_ROUTE.finditer(masked, start, end):
                    build = named(masked, args(masked, m.end() - 1))
                    value = build.get("builder") or build.get("pageBuilder")
                    if value and not self._builder(rel, value):
                        shown = set(re.findall(r"(?<![\w$])(?:widget\s*\.\s*)?([a-z_]\w*)",
                                               masked[value[0]:value[1]]))
                        handed |= shown & ({p for p in params[0] if p} | params[1])
            if handed:
                self.found.wrappers[widget] = tuple(sorted(handed))

    def _parameters(self, widget: str) -> tuple[list[str | None], set[str]]:
        """A widget's constructor parameters that set a field (`this.x`): the positional
        ones in order (None for one that sets no field), and the named ones."""
        cls = self.code.classes[widget]
        for rel, start, end in self.code.bodies.get(widget, ())[:1]:
            masked = self.code.files[rel].masked
            m = re.compile(rf"(?<![\w.$]){re.escape(cls.name)}\s*\(").search(masked, start, end)
            if not m:
                break
            positional: list[str | None] = []
            by_name: set[str] = set()
            for s, e in args(masked, m.end() - 1):
                value = masked[s:e].strip()
                inner = re.findall(r"\bthis\s*\.\s*(\w+)", value)
                if value[:1] == "{":                    # the named ones
                    by_name.update(inner)
                elif value[:1] == "[":                  # optional positional ones
                    positional.extend(inner)
                else:
                    field_ = re.search(r"\bthis\s*\.\s*(\w+)", value)
                    positional.append(field_.group(1) if field_ else None)
            return positional, by_name
        return [], set()

    def handed(self, piece: Piece) -> Iterator[tuple[int, list[str]]]:
        """The widgets `piece` hands to a navigation wrapper, with where: each is a screen
        the wrapper can open."""
        rel = piece[0]
        masked = self.code.files[rel].masked
        for at, widget in self.code.built(piece):
            params = self.found.wrappers.get(widget)
            if not params:
                continue
            spans = args(masked, masked.find("(", at))
            values = named(masked, spans)
            positional = [s for s in spans if not re.match(r"\s*\w+\s*:", masked[s[0]:s[1]])]
            fields, _ = self._parameters(widget)
            for p in params:
                value = values.get(p)
                if value is None and p in fields and fields.index(p) < len(positional):
                    value = positional[fields.index(p)]
                if value is None:
                    continue
                shown = self.first_widget(rel, *value)
                if shown:
                    yield at, [shown]
                elif masked[value[0]:value[1]].strip() not in ("null", ""):
                    self.found.unread_handed += 1

    def read_page_routes(self) -> None:
        """What every page route in the code builds is a screen, and so is what a
        navigation call's builder builds (`Get.to(() => X())`, `push(myRoute((_) => X()))`)
        and a widget handed to a navigation wrapper."""
        self.read_wrappers()
        for rel, f in self.code.files.items():
            for _, screens in self.handed((rel, 0, len(f.masked))):
                self._add(screens)
        self.found.unread_handed = 0          # counted again where a screen's code hands it
        for rel, f in self.code.files.items():
            for _, screens in self.page_routes((rel, 0, len(f.masked))):
                self._add(screens)
            for m in _NAVIGATES.finditer(f.masked):
                route = _route_argument(f.masked, args(f.masked, m.end() - 1))
                if route and "=>" in f.masked[route[0]:route[1]] \
                        and not _PAGE_ROUTE.search(f.masked, *route):
                    self._add(self._closure_route(rel, route))

    def _closure_route(self, rel: str, route: tuple[int, int]) -> list[str]:
        """The screen a route argument built from a closure shows: the first widget the
        closure builds."""
        return [w] if (w := self.first_widget(rel, *route)) else []

    def page_routes(self, piece: Piece) -> Iterator[tuple[int, list[str]]]:
        """The page routes made in `piece`, with where and what each shows."""
        rel, start, end = piece
        masked = self.code.files[rel].masked
        for m in _PAGE_ROUTE.finditer(masked, start, end):
            values = named(masked, args(masked, m.end() - 1))
            build = values.get("builder") or values.get("pageBuilder")
            if build:
                yield m.start(), self._builder(rel, build)
        for at, name in self.code.built(piece):
            if name in self.route_classes:              # the app's own route class
                close = close_of(masked, masked.find("(", at), "(", ")")
                yield at, [w] if (w := self.first_widget(rel, at + len(name), close)) else []

    # ---- where code navigates ------------------------------------------------------
    def targets(self, piece: Piece) -> list[tuple[int, list[str]]]:
        """The navigation in `piece`: where each call is and the screens it opens (worked
        out once a piece)."""
        if piece not in self._targets:
            self._targets[piece] = [*self.page_routes(piece), *self._navigation(piece),
                                    *self.handed(piece)]
        return self._targets[piece]

    def _navigation(self, piece: Piece) -> Iterator[tuple[int, list[str]]]:
        rel, start, end = piece
        f = self.code.files[rel]
        if self.typed:
            yield from self._typed_navigation(piece)
        for m in _NAVIGATES.finditer(f.masked, start, end):
            spans = args(f.masked, m.end() - 1)
            route = _route_argument(f.masked, spans)
            if route is None:
                continue
            value, call = f.text[route[0]:route[1]], m.group(1) or m.group(2)
            if _PAGE_ROUTE.search(f.masked, *route):
                continue                                   # the page route says where
            if "=>" in value:          # Get.to(() => X()), or a route made by the app's own
                found = self._closure_route(rel, route)         # function from a builder
            else:
                found = self.resolve(rel, value, by_name=call.endswith("Named"))
            if found:
                yield m.start(), found
            else:
                self.found.unresolved += 1

    def _typed_navigation(self, piece: Piece) -> Iterator[tuple[int, list[str]]]:
        """`DetailRoute(id: 1).go(context)` (or `.push`, `.pushReplacement`, `.replace`):
        a typed route made and opened."""
        rel, start, end = piece
        masked = self.code.files[rel].masked
        for m in _NEW.finditer(masked, start, end):
            cls = self.code.class_id(rel, m.group(1)) if m.group(1) in self.code.ids_of else None
            if cls not in self.typed:
                continue
            close = close_of(masked, m.end() - 1, "(", ")")
            if _TYPED_GO.match(masked, close + 1, end):
                found = self.typed_screens(cls) if cls else []
                if found:
                    yield m.start(), found
                else:
                    self.found.unresolved += 1

    def resolve(self, rel: str, value: str, by_name: bool = False,
                depth: int = 0) -> list[str]:
        """The screens a route argument (a path, a name, a constant, a call) opens. A
        constant that names another (`INITIAL = Routes.HOME`) is followed."""
        value = re.sub(r"^const\s+", "", value.strip())
        if value[:1] in "'\"":
            return self._by_literal(self._literal(value, loose=True), _unquote(value), by_name)
        head = _DOTTED.match(value)
        if not head:
            return []
        last = _last(head.group(0))
        receiver = head.group(0).replace(" ", "").split(".")[-2] if "." in head.group(0) else ""
        path = self._literal(value) if head.end() == len(value) else None
        found = self._by_literal(path, path, by_name) if path is not None else []
        found = found or self._by_ident([last])
        if not found:
            for piece in self.code.function(rel, last, receiver):
                found += self._by_body(piece)
        if not found and last in self._aliases and depth < 3:
            found = self.resolve(rel, self._aliases[last], by_name, depth + 1)
        return list(dict.fromkeys(found))

    def _by_body(self, piece: Piece) -> list[str]:
        """A function or getter that makes a route: the last route constant it names, or
        the path it writes."""
        rel, start, end = piece
        text = self.code.files[rel].text[start:end]
        found = self._by_ident([_last(d) for d in _DOTTED.findall(_code_of(text))])
        if not found:
            literal = _LITERAL.search(text)
            found = self._by_literal(self._literal(literal.group(0)), "", False) if literal else []
        return found

    def _by_ident(self, idents: list[str]) -> list[str]:
        for ident in reversed(idents):
            routes = [r for r in self.found.table if ident in r.idents and r.screens]
            if routes:
                return [s for r in routes for s in r.screens]
        return []

    def _by_literal(self, path: str | None, name: str, by_name: bool) -> list[str]:
        if by_name or path is None:
            hits = [r for r in self.found.table if name and r.name == name]
            if hits or path is None:
                return [s for r in hits for s in r.screens]
        scored = [(score, r) for r in self.found.table if r.path is not None
                  and (score := _path_match(r.path, path)) is not None]
        best = min((score for score, _ in scored), default=0)
        return [s for score, r in scored if score == best for s in r.screens]

    def _const(self, dotted: str) -> str | None:
        """The string a constant names (`kHome`, `Routes.home`, `HomePage.routeName`,
        `AppRoute.home.path` of an enum); None when it is not one, or not one value."""
        return const_value(self.found.consts, dotted)

    def _literal(self, written: str, loose: bool = False) -> str | None:
        """A path as written (a string, a constant, `'${A.B}/:id'`), read through the app's
        constants; None when part of it cannot be read. `loose`: a part that cannot be read
        (`'/user/$id'`) is kept as UNKNOWN, which only a `:param` of a route matches."""
        written = written.strip()
        if not written:
            return None
        if written[:1] not in "'\"":
            return self._const(written) if _DOTTED.fullmatch(written) else None
        out = ""
        for piece in re.split(r"(\$\{[^}]*\}|\$\w+)", _unquote(written)):
            if piece.startswith("$"):
                inner = piece.strip("${}").strip()
                value = self._const(inner) if _DOTTED.fullmatch(inner) else None
                if value is None and not loose:
                    return None
                out += UNKNOWN if value is None else value
            else:
                out += piece
        return out

    # ---- where the app opens -------------------------------------------------------
    def read_start(self) -> None:
        """Where the app opens: the app's `initialRoute:` or GoRouter's `initialLocation:`
        when written; else `home:` or the auto_route route marked `initial: true` (read
        with the table); else the `/` route."""
        chosen: list[str] = []
        for rel, f in self.code.files.items():
            for regex, key in ((_GO_ROUTER, "initialLocation"), (_APP, "initialRoute")):
                for m in regex.finditer(f.masked):
                    value = named(f.masked, args(f.masked, m.end() - 1)).get(key)
                    if value:
                        chosen += self._start_at(rel, f.text[value[0]:value[1]])
        if chosen:
            self.found.start = list(dict.fromkeys(chosen))
        elif not self.found.start:
            self.found.start += [s for r in self.found.table if r.path == "/" for s in r.screens]

    def _start_at(self, rel: str, written: str) -> list[str]:
        """The screens an `initialRoute:` / `initialLocation:` value opens; one that cannot
        be resolved is counted for the notes (`'/'` is `home:` when no route has it)."""
        found = self.resolve(rel, written)
        if not found and self._literal(written) != "/":
            self.found.unread_start += 1
        return found

    def notes(self) -> list[str]:
        """What a person should know about what was not read."""
        out = []
        if self.found.unread_builders:
            out.append(f"{self.found.unread_builders} flutter routes build their screen in a "
                       "way this reader cannot follow; they are not counted")
        if self.found.unresolved:
            out.append(f"{self.found.unresolved} calls in flutter screens' code that may "
                       "navigate (push, go...) name a route this reader cannot resolve (built "
                       "at run time, handed in, or not a route at all); they are not counted "
                       "as paths")
        if self.found.wrappers:
            out.append(f"{len(self.found.wrappers)} flutter widgets open the page they are "
                       "handed (" + ", ".join(sorted(self.found.wrappers)) + "); each page "
                       "handed to one is read as a screen")
        if self.found.unread_start:
            out.append(f"{self.found.unread_start} flutter initialRoute / initialLocation "
                       "values name a route this reader cannot resolve (built at run time, "
                       "or not in the route table); the start screen is read from home: or "
                       "the / route instead")
        if self.found.unread_handed:
            out.append(f"{self.found.unread_handed} pages handed to such a widget in "
                       "flutter screens' code are a variable or built at run time; they are "
                       "not counted")
        if self.code.unsettled:
            out.append("flutter classes declared in more than one file are used where this "
                       "reader cannot tell which one is meant (" +
                       ", ".join(sorted(self.code.unsettled)) + "); those uses are not "
                       "followed")
        dialogs = sum(len(_DIALOGS.findall(f.masked)) for f in self.code.files.values())
        if dialogs:
            out.append(f"{dialogs} flutter dialogs and bottom sheets are shown over a screen; "
                       "they are not counted as screens of their own")
        unread = {m.group(1) for f in self.code.files.values()
                  for m in _UNREAD_ROUTERS.finditer(f.text)}
        if unread:
            out.append("routes made by " + ", ".join(sorted(unread)) + " are not read")
        return out


def _constants(code: Code) -> dict[str, str]:
    """The app's string constants: `const NAME = 'value'` (and `static final`) by its name
    when that name holds one value across the app, and by `Owner.NAME` when it is declared
    in a class (`HomePage.routeName`); an enum's values that each hand one string to its
    one `final String` field, as `Enum.value.field` (`AppRoute.home.path`). A constant
    that names another (`static const HOME = _Paths.HOME;`) holds what that one holds."""
    seen: dict[str, set[str]] = {}
    links: dict[str, set[str]] = {}
    for f in code.files.values():
        owners = [(s.start, s.end, s.name) for s in dart.class_bodies(f.text)]
        owners += _enum_bodies(f.masked)
        for found, rx, group in ((seen, _CONST, 3), (links, _ALIAS, 2)):
            for m in rx.finditer(f.masked if rx is _ALIAS else f.text):
                value = m.group(group).replace(" ", "")
                found.setdefault(m.group(1), set()).add(value)
                for start, end, owner in owners:
                    if start < m.start() < end:
                        found.setdefault(f"{owner}.{m.group(1)}", set()).add(value)
        for start, end, owner in _enum_bodies(f.masked):
            _enum_strings(f.text, f.masked, (start, end), owner, seen)
    consts = {k: next(iter(v)) for k, v in seen.items() if len(v) == 1}
    for _ in range(3):                    # constants naming constants, three deep
        for key, targets in links.items():
            if key not in consts and key not in seen and len(targets) == 1:
                value = const_value(consts, next(iter(targets)))
                if value is not None:
                    consts[key] = value
    return consts


def _enum_bodies(masked: str) -> list[tuple[int, int, str]]:
    """Each enum of a file: where its body is, and its name."""
    return [(m.end() - 1, close_of(masked, m.end() - 1, "{", "}"), m.group(1))
            for m in _ENUM.finditer(masked)]


def _enum_strings(text: str, masked: str, body: tuple[int, int], owner: str,
                  seen: dict[str, set[str]]) -> None:
    """An enum's values that hand a string to its one `final String` field: noted in
    `seen` as `Enum.value.field`."""
    start, end = body
    fields = _STRING_FIELD.findall(masked, start, end)
    stop = masked.find(";", start, end)
    if len(fields) != 1:
        return
    for m in _ENUM_VALUE.finditer(text, start + 1, end if stop < 0 else stop):
        seen.setdefault(f"{owner}.{m.group(1)}.{fields[0]}", set()).add(m.group(3))


def const_value(consts: dict[str, str], dotted: str) -> str | None:
    """The string the constant `dotted` names in `consts` (see `_constants`): by its whole
    name, then by its owner and name; by its name alone only when no class is named
    (`kHome`, or `c.kHome` through an import's prefix)."""
    parts = dotted.replace(" ", "").split(".")
    for size in (3, 2):
        if len(parts) >= size and ".".join(parts[-size:]) in consts:
            return consts[".".join(parts[-size:])]
    if len(parts) == 1 or not parts[-2][:1].isupper():
        return consts.get(parts[-1])
    return None


def _aliases(code: Code) -> dict[str, str]:
    """`const NAME = Other.NAME;` across the app (a constant that names another), for
    names declared once."""
    seen: dict[str, set[str]] = {}
    for f in code.files.values():
        for m in _ALIAS.finditer(f.masked):
            seen.setdefault(m.group(1), set()).add(m.group(2))
    return {name: next(iter(values)) for name, values in seen.items() if len(values) == 1}


def _route_names(cls: str, replace: tuple[str, str]) -> list[str]:
    """The names auto_route may give the route of page class `cls`: with
    `replaceInRouteName` applied (`HomeScreen` -> `HomeRoute`), and with `Route` added."""
    try:
        replaced = re.sub(replace[0], replace[1], cls)
    except re.error:
        replaced = cls
    return list(dict.fromkeys(n for n in (replaced, cls + "Route") if n != cls))


def _returns(masked: str, start: int, end: int) -> list[int]:
    """Where each `return` / `=>` expression between `start` and `end` begins, of the code
    itself: one inside a call's brackets belongs to a closure handed to that call."""
    found = []
    for m in _RETURN.finditer(masked, start, end):
        inside = masked[start:m.start()]
        if inside.count("(") + inside.count("[") == inside.count(")") + inside.count("]"):
            found.append(m.end())
    return found


def _expression_end(masked: str, at: int, limit: int) -> int:
    depth = 0
    for i in range(at, limit):
        ch = masked[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth < 0:
                return i
        elif ch in ";," and depth == 0:
            return i
    return limit


def _entries(masked: str, brace: int, close: int) -> list[tuple[int, int]]:
    """The top-level `key: value` entries of a map literal from `{` to `}`."""
    found, depth, start = [], 0, brace + 1
    for i in range(brace + 1, close):
        ch = masked[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            found.append((start, i))
            start = i + 1
    if masked[start:close].strip():
        found.append((start, close))
    return [(s, e) for s, e in found if ":" in masked[s:e]]


def _route_argument(masked: str, spans: list[tuple[int, int]]) -> tuple[int, int] | None:
    """The argument of a navigation call that is the route: the first that is not the
    `context` or a named argument (`extra:`)."""
    for start, end in spans:
        value = masked[start:end].strip()
        if value in ("context", "ctx", "_") or re.match(r"\w+\s*:", value):
            continue
        return start, end
    return None


def _code_of(written: str) -> str:
    """The code in a value, in order: what is outside strings and what is inside a
    `${...}` written in one. The words and quotes of the strings are blanked. Strings end
    where Dart ends them (`dart.string_close`: escapes, triple quotes, raw strings, a string
    inside `${...}`), so a quote or `}` among the words moves nothing."""
    out = list(written)
    i, n = 0, len(written)
    while i < n:
        if written[i] not in "'\"":
            i += 1
            continue
        end = dart.string_close(written, i)
        raw = dart.is_raw(written, i)
        if raw:
            out[i - 1] = " "                        # the `r` of `r'...'` is no code
        j = i
        while j < end:
            if written[j] == "\\" and not raw:
                out[j:j + 2] = "  "[:len(out[j:j + 2])]
                j += 2
            elif written.startswith("${", j) and not raw:
                close = close_of(written, j + 1, "{", "}")
                inner = _code_of(written[j + 2:close])
                out[j:close + 1] = "  " + inner + " "
                j = close + 1
            else:
                out[j] = " "
                j += 1
        i = end
    return "".join(out)


def _last(dotted: str) -> str:
    return dotted.replace(" ", "").split(".")[-1]


def _unquote(written: str) -> str:
    m = _LITERAL.search(written)
    return m.group(2) if m else written.strip()


def _join(parent: str | None, child: str | None) -> str | None:
    if child is None or parent is None:
        return None
    if child.startswith("/") or not parent:
        return child
    return parent.rstrip("/") + "/" + child


def _path_match(route: str, path: str) -> int | None:
    """Does `path` (from a navigation call) open the route's path? None when not, else how
    many of the route's `:params` it fills, so the route that matches with the fewest wins
    (`/user/new` opens a `/user/new` route over `/user/:id`). A `:param` matches anything;
    a part written at run time (UNKNOWN) matches only a `:param`. The query and a trailing
    slash do not count."""
    def parts(p: str) -> list[str]:
        return [x for x in p.split("?", maxsplit=1)[0].split("/") if x]
    a, b = parts(route), parts(path)
    if len(a) != len(b):
        return None
    if all(x.startswith(":") or (x == y and UNKNOWN not in y)
           for x, y in zip(a, b, strict=True)):
        return sum(x.startswith(":") for x in a)
    return None
