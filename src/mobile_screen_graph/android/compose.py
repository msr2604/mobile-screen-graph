"""Jetpack Compose navigation: the destinations, the navigate() calls between them, and the
start destination. Apps built this way keep most of their screens inside one activity.

A navigate() call is credited to the destination whose block it sits in. Apps seldom call it
right there: the block draws a screen function that navigates (`DetailScreen(nav)`), calls an
extension that always goes to one place (`fun NavController.showDetail(id) =
navigate(Routes.detail(id))`), or a wrapper that is handed the route (`fun
NavController.go(route: String) = navigate(route) { launchSingleTop = true }`). So every
function is read once for where it navigates, and a call to it counts as those navigate()
calls, made where the call is. An Intent that carries a route to the host activity
(`putExtra(EXTRA_ROUTE, route)`) is read as navigating there too.

A route may be a string (`composable("detail/{id}")`, `navigate("detail/$id")`, or a
constant that holds one, `Routes.DETAIL`): a navigate() call goes to the destination whose
route it fits piece by piece, a `{arg}` or `$x` piece fitting any value (compose_routes).

Without types a call is matched to a function by name: in the same file first, then in the
file of the class it is called on (`Launcher.open(...)`), then the one file that declares a
function of that name. A name declared in several files is not followed.
"""

import bisect
import re
from dataclasses import dataclass, field
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.android import compose_routes
from mobile_screen_graph.code import blank_strings, close_of, read_code, split_top
from mobile_screen_graph.model import SourcePath, SourceScreen

# composable("route") { }, composable<Route>(args) { } and composable<Route> { }
_DESTINATION = re.compile(r"\b(composable|dialog|bottomSheet)(?:<\s*([\w.]+)\s*>)?\s*([({])")
# the start destination, or the first route on a back stack the app keeps itself
_START = re.compile(r"startDestination\s*=\s*(\"[^\"\n]*\"|[\w.]+)|\b(?:rememberNavBackStack|"
                    r"mutableStateListOf(?:<[\w.]+>)?)\s*\(\s*([\w.]+)")
# a nested graph: navigation(startDestination = "login", route = "auth") { }, or
# navigation<AuthGraph>(startDestination = Login) { }
_NESTED = re.compile(r"\bnavigation\s*(?:<\s*([\w.]+)\s*>)?\s*\(")
_ROUTE_ARG = re.compile(r"\s*route\s*=\s*")
# `fun name(`, `fun Receiver.name(`, `fun <T> Receiver<T>.name(`
_FUN = re.compile(r"\bfun\s+(?:<[^>\n]*>\s*)?(?:[\w.?]+(?:<[^>\n]*>)?\.)?(\w+)\s*\(")
_DECLARED = re.compile(r"\bfun\s+(?:<[^>\n]*>\s*)?(?:[\w.?]+(?:<[^>\n]*>)?\.)?$")
# a call, `name(`, or a reference to a function handed on to be called, `::name`
_CALL = re.compile(r"\b(\w+)\s*\(|(?<![\w)])::(\w+)\b")
_RECEIVER = re.compile(r"\b([A-Z]\w*)\s*\.\s*$")
_CLASS = re.compile(r"\b(?:class|object|interface)\s+(\w+)")
_PARAM = re.compile(r"\s*(?:@[\w.]+(?:\([^)]*\))?\s+)*(?:(?:vararg|noinline|crossinline|val|var)"
                    r"\s+)*(\w+)\s*:")
_ROUTE_KEY = re.compile(r"(?i)route|destination|screen")
# the calls that navigate by themselves, and which argument is the route
_NAVIGATES = {"navigate": 0, "putExtra": 1}
ROUTE = "<route>"            # a route value handed on (compose_routes.route_values)
# what a route argument names when it is not a route: a type, or a value the code passes in
# `Screen.Home.route` names Home; a constant such as `Routes.NAME` is a route itself
_ROUTE_PROPERTIES = {"route", "value", "name"}
_NOT_ROUTE_NAMES = {"route", "it", "String", "Int", "Long", "Any", "Boolean", "Unit", "Nothing"}


@dataclass(slots=True)
class Function:
    """A function that may navigate: its body, and where calling it goes."""

    name: str
    file: str
    body: tuple[int, int]
    params: list[str]
    dests: set[str] = field(default_factory=set)       # where a call always goes
    forwards: set[int] = field(default_factory=set)    # parameters it navigates to


@dataclass(slots=True)
class _Call:
    """A navigate() call, a route put in an Intent, or a call to functions that may
    navigate (`helpers`, more than one for overloads)."""

    file: str
    at: int
    name: str
    args: list[str]
    helpers: tuple[Function, ...] = ()


@dataclass(slots=True)
class ComposeFile:
    """One Kotlin file as this reader sees it: its text (comments blanked), the bodies of
    the destinations declared in it and the functions it declares. `masked` is the text
    with its strings blanked (same positions), to search for code and count brackets on;
    `routes` the route each destination is declared with, as written (`"detail/{id}"`)."""

    text: str
    lines: list[int]                                   # offsets of each newline
    blocks: list[tuple[int, int, str]] = field(default_factory=list)   # destination bodies
    functions: list[Function] = field(default_factory=list)
    masked: str = ""
    routes: list[tuple[str, str]] = field(default_factory=list)       # (route, dest key)

    def __post_init__(self) -> None:
        if not self.masked:
            self.masked = blank_strings(self.text)

    def line(self, at: int) -> int:
        return bisect.bisect_right(self.lines, at) + 1


def read_file(text: str) -> ComposeFile:
    """A file's text (comments already blanked), ready for `find_destinations`."""
    return ComposeFile(text, [i for i, ch in enumerate(text) if ch == "\n"])


def key(name: str) -> str:
    """A destination's name as compared: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _parts(dotted: str) -> list[str]:
    """A dotted name's parts, without a last part that only reads the route out:
    `Screen.Detail.route`, `DetailScreen.ROUTE`, `Route.Home.value` and `Screen.Home.name`
    are `Detail`, `DetailScreen`, `Home` and `Home`."""
    parts = [p for p in dotted.split(".") if p]
    if len(parts) > 1 and (parts[-1] in _ROUTE_PROPERTIES or parts[-1] == "ROUTE"):
        parts.pop()
    return parts


def _named(dotted: str) -> str:
    """The destination a dotted name stands for: its last part, or the one before it when
    the last only says "route" (`_parts`)."""
    parts = _parts(dotted)
    return parts[-1] if parts else ""


def _expression_end(text: str, start: int) -> int:
    """Where a `= expression` body that starts at `start` ends: the first line break outside
    brackets, once something has been written. `text` has its strings blanked, so a bracket
    in a string is not counted."""
    depth = 0
    for i in range(start, len(text)):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth < 0:
                return i
        elif ch == "\n" and depth == 0 and text[start:i].strip():
            return i
    return len(text)


def _route_expr(args: str) -> str:
    """A destination's route argument as written: its first, or the one named `route`."""
    parts = split_top(args) if args.strip() else []
    named = [a for a in parts if re.match(r"\s*route\s*=", a)]
    first = named[0] if named else parts[0] if parts else ""
    return re.sub(r"^\s*route\s*=\s*", "", first).strip()


def _route_name(type_arg: str | None, args: str) -> str:
    """The name a destination goes by: its route type, the first piece of a string route
    that names something (`detail` in `"detail/{id}"`), or the constant that holds it. ""
    when the route names nothing: only run-time pieces (`"$base"`, `"{id}"`), empty, a
    bare type (`String`), or a plain local value handed in (`id`)."""
    if type_arg:
        return type_arg.split(".")[-1]
    first = _route_expr(args)
    if first.startswith(("\"", "'")):
        route = compose_routes.literal(first)
        piece = compose_routes.clean_piece(route) if route is not None else ""
        if piece:
            return piece
        first = compose_routes.first_template(first)   # "${Routes.DETAIL}/{id}"
    head = re.match(r"\s*([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)", first)
    if not head:
        return ""
    ids = re.findall(r"\w+", head.group(1))
    if len(ids) == 1 and ids[0][0].islower():
        return ""                            # a value handed in (`composable(route)`)
    name = _named(".".join(ids))
    return "" if name in _NOT_ROUTE_NAMES else name


def _resolve(dotted: str, dests: dict[str, SourceScreen]) -> str:
    """The destination a route expression names, read from its last part back:
    `Routes.HOME`, `Screen.Detail.route` and `Screen.Detail.createRoute` all name one."""
    for part in reversed(_parts(dotted)):
        if key(part) in dests:
            return key(part)
    return ""


def find_destinations(rel: str, f: ComposeFile, dests: dict[str, SourceScreen],
                      twice: set[str] | None = None) -> None:
    """Add the destinations declared in a file to `dests` (by `key`) and their bodies to
    the file's blocks. `twice` collects the names declared in more than one place: each
    is counted once."""
    text = f.text
    for m in _DESTINATION.finditer(f.masked):
        opened = -1
        route = ""
        if m.group(3) == "(":
            close = close_of(text, m.end() - 1, "(", ")")
            name = _route_name(m.group(2), text[m.end():close])
            if not m.group(2):
                route = _route_expr(text[m.end():close])
            brace = re.match(r"\s*\{", f.masked[close + 1:])
            if brace:
                opened = close + brace.end()
        else:                                # a trailing lambda: only with a typed route
            name = (m.group(2) or "").split(".")[-1]
            opened = m.end() - 1
        if not name or name in _NOT_ROUTE_NAMES:
            continue
        made = SourceScreen(name, "compose", rel, f.line(m.start()))
        first = dests.setdefault(key(name), made)
        if twice is not None and (first.file, first.line) != (made.file, made.line):
            twice.add(first.name)
        if route:
            f.routes.append((route, key(name)))
        if opened >= 0:
            f.blocks.append((opened, close_of(text, opened, "{", "}"), key(name)))


def find_route_destinations(files: dict[str, ComposeFile], dests: dict[str, SourceScreen],
                            ) -> compose_routes.RouteTypes:
    """The app's route types (compose_routes), after `find_destinations` ran on every file,
    and the routes a `when` maps to what they draw, added to `dests` and the files' blocks."""
    routes = compose_routes.route_types({rel: f.text for rel, f in files.items()})
    for rel, f in files.items():
        for name, line, start, end in compose_routes.when_destinations(f.text, routes):
            dests.setdefault(key(name), SourceScreen(name, "compose", rel, line))
            f.blocks.append((start, end, key(name)))
    return routes


def find_functions(rel: str, f: ComposeFile) -> None:
    """The functions declared in a file. One that declares destinations builds the graph and
    is not a helper: calling it opens nothing by itself."""
    text = f.text
    for m in _FUN.finditer(f.masked):
        close = close_of(text, m.end() - 1, "(", ")")
        head = re.match(r"\s*(?::\s*[^={\n]*?)?\s*([={])", f.masked[close + 1:])
        if head is None or m.group(1) in _NAVIGATES:
            continue                         # no body: abstract or in an interface
        opened = close + 1 + head.start(1)
        end = (close_of(text, opened, "{", "}") if head.group(1) == "{"
               else _expression_end(f.masked, opened + 1))
        if any(opened <= b[0] <= end for b in f.blocks):
            continue
        params = [p.group(1) for part in split_top(text[m.end():close])
                  if (p := _PARAM.match(part))]
        f.functions.append(Function(m.group(1), rel, (opened, end), params))


class Names:
    """Which functions a call by name may mean (see the module's docstring)."""

    def __init__(self, files: dict[str, ComposeFile]) -> None:
        self.in_file: dict[tuple[str, str], list[Function]] = {}
        self.files_of: dict[str, set[str]] = {}
        self.class_file: dict[str, str] = {}
        for rel, f in files.items():
            for fn in f.functions:
                self.in_file.setdefault((rel, fn.name), []).append(fn)
                self.files_of.setdefault(fn.name, set()).add(rel)
            for m in _CLASS.finditer(f.text):
                self.class_file.setdefault(m.group(1), rel)

    def lookup(self, rel: str, name: str, receiver: str) -> tuple[Function, ...]:
        """The functions a call to `name` in file `rel`, on `receiver`, may mean."""
        owner = self.class_file.get(receiver, "")
        if owner and (owner, name) in self.in_file:
            return tuple(self.in_file[owner, name])
        if (rel, name) in self.in_file:
            return tuple(self.in_file[rel, name])
        homes = self.files_of.get(name, set())
        return tuple(self.in_file[next(iter(homes)), name]) if len(homes) == 1 else ()


def called_functions(rel: str, f: ComposeFile, names: Names, start: int, end: int,
                     ) -> list[tuple[int, Function]]:
    """The functions code between `start` and `end` of a file calls, by name (as the
    module's docstring says), with where each call is."""
    text, found = f.masked, []
    for m in _CALL.finditer(text, start, end):
        before = text[max(0, m.start() - 80):m.start()]
        if _DECLARED.search(before):
            continue
        receiver = _RECEIVER.search(before) if m.group(1) else None
        found += [(m.start(), fn) for fn in names.lookup(
            rel, m.group(1) or m.group(2), receiver.group(1) if receiver else "")]
    return found


def _calls(rel: str, f: ComposeFile, names: Names,
           routes: compose_routes.RouteTypes) -> list[_Call]:
    text = f.text
    calls = [_Call(rel, at, ROUTE, [route]) for at, route
             in compose_routes.route_values(text, routes, set(_NAVIGATES))]
    for m in _CALL.finditer(f.masked):
        name, before = m.group(1) or m.group(2), f.masked[max(0, m.start() - 80):m.start()]
        if _DECLARED.search(before):
            continue
        receiver = _RECEIVER.search(before) if m.group(1) else None
        helpers = () if name in _NAVIGATES else names.lookup(
            rel, name, receiver.group(1) if receiver else "")
        if name not in _NAVIGATES and not helpers:
            continue
        args: list[str] = []
        if m.group(1):
            args = split_top(text[m.end():close_of(text, m.end() - 1, "(", ")")])
        if name == "putExtra" and not (args and _ROUTE_KEY.search(args[0])):
            continue                         # an extra that is not a route
        calls.append(_Call(rel, m.start(), name, args, helpers))
    return calls


def _argument(call: _Call, index: int, param: str) -> str:
    """The route expression handed to parameter `param` (at `index`) by a call: a dotted
    name, or a string as written."""
    named = [a for a in call.args if re.match(rf"\s*{re.escape(param)}\s*=", a)]
    arg = (named[0].split("=", 1)[1] if named
           else call.args[index] if index < len(call.args) else "")
    arg = re.sub(r"^\s*route\s*=", "", arg)
    if arg.lstrip().startswith("\""):
        return arg.strip()                   # a string route, matched by its pieces
    found = re.match(r"\s*([\w.]+)", arg)
    return found.group(1) if found else ""


def _route_targets(route: str, dests: dict[str, SourceScreen],
                   strings: compose_routes.StringRoutes) -> set[str]:
    """The destinations a route expression opens: one it names (`Routes.HOME`), else the
    string routes it fits (`"detail/$id"`, or a constant that holds a string)."""
    if not route.startswith("\"") and (target := _resolve(route, dests)):
        return {target}
    return strings.match(route)


def _targets(call: _Call, dests: dict[str, SourceScreen], params: list[str],
             strings: compose_routes.StringRoutes) -> tuple[set[str], set[int]]:
    """Where a call goes, and which of the calling function's `params` it hands on as the
    route (so that function is a wrapper too)."""
    if call.name == ROUTE:
        routes = call.args
    elif call.name in _NAVIGATES:
        routes = [_argument(call, _NAVIGATES[call.name], "route")]
    else:
        routes = [_argument(call, i, h.params[i]) for h in call.helpers
                  for i in sorted(h.forwards) if i < len(h.params)]
    found = {d for h in call.helpers for d in h.dests}
    handed: set[int] = set()
    for route in routes:
        if route in params:
            handed.add(params.index(route))
        else:
            found |= _route_targets(route, dests, strings)
    return found, handed


def _innermost(at: int, f: ComposeFile) -> str | Function | None:
    """The destination block or function body a position sits in, the nearest one."""
    spans: list[tuple[int, str | Function]] = [
        (end - start, k) for start, end, k in f.blocks if start <= at <= end]
    spans += [(fn.body[1] - fn.body[0], fn) for fn in f.functions
              if fn.body[0] <= at <= fn.body[1]]
    return min(spans, key=lambda s: s[0])[1] if spans else None


def _settle(calls: list[tuple[_Call, str | Function | None]],
            dests: dict[str, SourceScreen], strings: compose_routes.StringRoutes) -> None:
    """Work out where each function goes, through functions that call functions, until
    nothing changes."""
    for _ in range(len(calls) + 1):
        changed = False
        for call, owner in calls:
            if not isinstance(owner, Function):
                continue
            found, handed = _targets(call, dests, owner.params, strings)
            if not found <= owner.dests or not handed <= owner.forwards:
                owner.dests |= found
                owner.forwards |= handed
                changed = True
        if not changed:
            return


def _edges(files: dict[str, ComposeFile], dests: dict[str, SourceScreen], start: str,
           routes: compose_routes.RouteTypes, strings: compose_routes.StringRoutes,
           notes: list[str]) -> dict[tuple[str, str], SourcePath]:
    for rel, f in files.items():
        find_functions(rel, f)
    names = Names(files)
    calls = [(c, _innermost(c.at, f)) for rel, f in files.items()
             for c in _calls(rel, f, names, routes)]
    _settle(calls, dests, strings)
    called = {id(h) for c, _ in calls for h in c.helpers}
    edges: dict[tuple[str, str], SourcePath] = {}
    unread = 0
    for call, owner in calls:
        if isinstance(owner, Function) and id(owner) in called:
            continue                         # counted where that function is called
        if call.name == ROUTE and not isinstance(owner, str):
            unread += bool(_targets(call, dests, [], strings)[0])
            continue                         # a route value outside every screen's code
        # outside every destination, and in nothing the code calls by name: the code that
        # runs as the app starts (the host activity), so the start destination
        src = owner if isinstance(owner, str) else start
        for dst in _targets(call, dests, [], strings)[0]:
            if src in dests and src != dst:
                path = edges.setdefault((src, dst), SourcePath(dests[src].name, dests[dst].name))
                site = f"{call.file}:{files[call.file].line(call.at)}"
                if site not in path.sites:
                    path.sites.append(site)
    if unread:
        notes.append(f"Compose: {unread} places hand a route on outside every destination's "
                     "code and what it calls by name (a view model reached through an "
                     "interface, a deep link): not counted as paths")
    return edges


def _start_key(route: str, dests: dict[str, SourceScreen],
               strings: compose_routes.StringRoutes) -> str:
    """The start destination's key, from the route the graph starts at: a name
    (`Routes.HOME`), a string (`"home"`) or a constant that holds one."""
    found = sorted(_route_targets(route, dests, strings))
    if found:
        return found[0]
    return "" if route.startswith("\"") else key(_named(route))


def _nested_graphs(f: ComposeFile) -> list[tuple[int, int, str]]:
    """The nested graphs a file declares: where each one's arguments start and end, and
    its route as written (its route type, or its `route =` argument; "" with neither)."""
    found: list[tuple[int, int, str]] = []
    for m in _NESTED.finditer(f.masked):
        close = close_of(f.text, m.end() - 1, "(", ")")
        named = [a for a in split_top(f.text[m.end():close]) if _ROUTE_ARG.match(a)]
        route = m.group(1) or (_ROUTE_ARG.sub("", named[0], count=1).strip() if named else "")
        found.append((m.end(), close, route))
    return found


def _graph_start(tops: list[str], nested: list[tuple[str, str]], back_stack: str,
                 dests: dict[str, SourceScreen], strings: compose_routes.StringRoutes) -> str:
    """The start destination's key. `tops` are the starts of the graphs that are not
    nested, as written; `nested` each nested graph's (route, start). The top graph's start
    is the app's, whichever file is read first. When it names a nested graph, the app
    starts where that graph does. With no top graph, the first nested graph's start
    counts, and with no graph at all the first route on the app's back stack."""
    if not tops:
        return _start_key(nested[0][1] if nested else back_stack, dests, strings)
    start = _start_key(tops[0], dests, strings)
    if start in dests:
        return start
    by_route = compose_routes.StringRoutes(strings.constants)
    by_name: dict[str, str] = {}
    for route, written in nested:
        inner = _start_key(written, dests, strings)
        if inner in dests and route:
            by_route.add(route, inner)             # a string, or a constant that holds one
            if not route.startswith("\""):
                by_name.setdefault(key(_named(route)), inner)
    found = sorted(by_route.match(tops[0]))
    if found:
        return found[0]
    return "" if tops[0].startswith("\"") else by_name.get(key(_named(tops[0])), "")


def compose(root: Path, notes: list[str] | None = None,
            ) -> tuple[list[SourceScreen], list[SourcePath], str]:
    """Compose destinations, the navigate() calls between them, and the start destination.
    `notes` collects what a person should know about the count."""
    files: dict[str, ComposeFile] = {}
    dests: dict[str, SourceScreen] = {}
    back_stack = ""
    tops: list[str] = []
    nested: list[tuple[str, str]] = []
    twice: set[str] = set()
    for path in scan.source_files(root, (".kt",)):
        text = read_code(path)
        rel = path.relative_to(root).as_posix()
        f = files[rel] = read_file(text)
        find_destinations(rel, f, dests, twice)
    routes = find_route_destinations(files, dests)
    if not dests:
        return [], [], ""
    if twice and notes is not None:
        notes.append(f"Compose: {len(twice)} destination names are declared in more than "
                     f"one place and counted once each: {', '.join(sorted(twice)[:8])}")
    strings = compose_routes.StringRoutes(
        compose_routes.string_constants({rel: f.text for rel, f in files.items()}))
    for f in files.values():
        for route, dest in f.routes:
            strings.add(route, dest)
    for f in files.values():
        graphs = _nested_graphs(f)
        for first in _START.finditer(f.masked):
            if first.group(1):
                written = f.text[first.start(1):first.end(1)]
                inside = [route for begin, end, route in graphs if begin <= first.start() < end]
                if inside:
                    nested.append((inside[-1], written))
                else:
                    tops.append(written)
            elif first.group(2) and not back_stack and _resolve(first.group(2), dests):
                back_stack = first.group(2)        # the first route on the app's back stack
    start = _graph_start(tops, nested, back_stack, dests, strings)
    ordered = sorted(_edges(files, dests, start, routes, strings,
                            [] if notes is None else notes).values(),
                     key=lambda p: (p.src, p.dst))
    return (sorted(dests.values(), key=lambda s: s.name), ordered,
            dests[start].name if start in dests else "")
