"""An app's own route types in Kotlin: which types name screens, the `when` that maps a
route to the composable it draws, and the places code hands a route on.

Many Compose apps keep their screens in a type of their own: a sealed class or interface,
or an enum (`sealed class Route { data object Home : Route() }`), often in shared
Kotlin Multiplatform code. A route is drawn by a typed destination (`composable<Route.Home>`)
or by a `when` over the current route (`when (route) { is Route.Home -> HomeScreen() }`),
and opened by handing a route value on: `navController.navigate(Route.Home)`, a back stack
(`backStack.add(Route.Detail(id))`), a sheet's route state (`sheetRoute = Route.Detail`),
or a callback (`openRoute(Route.Detail(id))`).

A type is a route type when a typed destination names one of its members (or a member
extends it), when it is the element type of a back stack the app keeps itself (a list
held in a variable named `...backStack`), or when it extends Navigation 3's `NavKey`. A
type's name says nothing: "Route" is a bus route in a transit app, and an enum of
onboarding pages named `...Screen` is not a set of screens.
"""

import re
from dataclasses import dataclass, field

from mobile_screen_graph.code import (
    blank_strings,
    close_of,
    line_of,
    split_top,
    string_end,
    type_name,
)
from mobile_screen_graph.lang import kotlin

_TYPED = re.compile(r"\b(?:composable|dialog|bottomSheet|entry)\s*<\s*([\w.]+)\s*>")
_STACK = re.compile(r"\b\w*[bB]ackStack\b[^\n=]*?[:=][^\n]*?\b(?:mutableStateListOf|"
                    r"SnapshotStateList|NavBackStack|ArrayDeque|MutableList|mutableListOf|"
                    r"List|Stack)\s*<\s*([\w.]+)\s*>")
_INTERFACE = re.compile(r"\binterface\s+(\w+)\s*(?:<[^>{]*>)?\s*:\s*([^{\n]+)")
_NAV_KEY = "NavKey"                    # Navigation 3: a route is a NavKey
_WHEN = re.compile(r"\bwhen\b\s*(?:\([^{}]*\))?\s*\{")
_ENUM_BODY = re.compile(r"\benum\s+class\s+(\w+)[^{]*\{")
# calls that read or compare routes, not open them
_NOT_OPENING = {"setOf", "listOf", "mapOf", "arrayOf", "hashSetOf", "mutableSetOf",
                "emptyList", "equals", "contains", "typeOf", "toRoute", "hasRoute",
                "currentRouteAs", "currentRouteMatches", "require", "check", "assert",
                "println", "log", "d", "i", "w", "e",
                # where the app starts, not a step: the graph's or the back stack's first route
                "NavHost", "NavDisplay", "rememberNavBackStack", "mutableStateListOf"}
_DRAWS = re.compile(r"\b[A-Z]\w*\s*[({]")


@dataclass(slots=True)
class RouteTypes:
    """The route types of an app and their members (by plain name)."""

    types: set[str] = field(default_factory=set)
    members: set[str] = field(default_factory=set)       # classes and enum entries

    def owns(self, dotted: str) -> bool:
        """Is `Route.Home` (or a plain `Home`) one of the routes?"""
        parts = [p for p in dotted.split(".") if p]
        if len(parts) > 1 and parts[-2] in self.types:
            return True
        return bool(parts) and parts[-1] in self.members


def route_types(texts: dict[str, str]) -> RouteTypes:
    """The route types declared or used across the Kotlin files `texts` (by file)."""
    classes = [c for rel, text in texts.items() for c in kotlin.classes(text, rel)]
    supers = {c.name: set(c.supers) for c in classes}
    for text in texts.values():                # interfaces: `sealed interface Route : NavKey`
        for m in _INTERFACE.finditer(text):
            supers.setdefault(m.group(1), set()).update(
                type_name(x) for x in split_top(m.group(2)) if x.strip())
    found = RouteTypes()
    for text in texts.values():
        for m in _TYPED.finditer(text):
            parts = m.group(1).split(".")
            if len(parts) > 1:
                found.types.add(parts[-2])
            else:                          # `composable<Home>`: Home's own route type
                found.types |= supers.get(parts[-1], set())
        for m in _STACK.finditer(text):
            found.types.add(m.group(1).split(".")[-1])
    found.types |= {name for name, sup in supers.items() if _NAV_KEY in sup}
    found.types -= {"Any", "String", "Int", "Long", "Unit", "NavBackStackEntry", _NAV_KEY}
    found.members = {c.name for c in classes if supers[c.name] & found.types}
    for text in texts.values():
        for m in _ENUM_BODY.finditer(text):
            if m.group(1) in found.types:
                body = text[m.end():close_of(text, m.end() - 1, "{", "}")].split(";")[0]
                found.members |= {e.group(1) for part in split_top(body)
                                  if (e := re.match(r"\s*([A-Za-z_]\w*)", part))}
    return found


def when_destinations(text: str, routes: RouteTypes) -> list[tuple[str, int, int, int]]:
    """Routes a `when` maps to what they draw: (route name, line, body start, body end).
    A `when` counts when at least two of its branches are routes that draw something (call
    a composable, a capitalised function); a branch that only computes a value is not a
    screen."""
    found: list[tuple[str, int, int, int]] = []
    masked = blank_strings(text)           # a "->" or "{" in a string is not code
    for m in _WHEN.finditer(masked):
        opened = m.end() - 1
        branches = _branches(masked, opened + 1, close_of(masked, opened, "{", "}"))
        mapped = [(name, at, start, end) for conditions, at, start, end in branches
                  for name in conditions
                  if routes.owns(name) and _DRAWS.search(masked, start, end)]
        if len({name for name, *_ in mapped}) >= 2:
            found += [(name.split(".")[-1], line_of(text, at), start, end)
                      for name, at, start, end in mapped]
    return found


def _branches(text: str, start: int, end: int) -> list[tuple[list[str], int, int, int]]:
    """A `when` body's branches: (conditions, where they are, body start, body end).
    `text` has its strings blanked. A body may start on the line after the arrow
    (`Screen.A ->` then `AScreen()`): a branch is never empty, so blank lines are skipped."""
    out: list[tuple[list[str], int, int, int]] = []
    i = start
    while i < end:
        arrow = _arrow(text, i, end)
        if arrow < 0:
            break
        condition = text[i:arrow]
        body = arrow + 2
        while body < end and text[body] in " \t\r\n":
            body += 1
        if body < end and text[body] == "{":
            body_end = close_of(text, body, "{", "}")
        else:
            body_end = _line_end(text, body, end)
        names = [re.sub(r"^\s*is\s+", "", c).strip() for c in split_top(condition)]
        names = [n for n in names if re.fullmatch(r"[\w.]+", n) and n != "else"]
        out.append((names, i + len(condition) - len(condition.lstrip()), body, body_end))
        i = body_end + 1
    return out


def _arrow(text: str, start: int, end: int) -> int:
    """The next `->` outside brackets, or -1 (`text` has its strings blanked)."""
    depth = 0
    for i in range(start, end):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif depth == 0 and text.startswith("->", i):
            return i
    return -1


def _line_end(text: str, start: int, end: int) -> int:
    """The end of a branch body written without braces: the first line break outside
    brackets (`text` has its strings blanked)."""
    depth = 0
    for i in range(start, end):
        ch = text[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "\n" and depth <= 0:
            return i
    return end


def route_values(text: str, routes: RouteTypes, skip_calls: set[str],
                 ) -> list[tuple[int, str]]:
    """Where code hands a route on (`openRoute(Route.Detail(id))`, `backStack.add(Home)`,
    `sheetRoute = Route.Detail`, `return Route.Home`): (position, the route as written).
    Reading or comparing a route (`is Route.Home`, `== Route.Home`, `Route.Home::class`,
    `toRoute<Route.Home>()`, a `when` condition) is not opening it, and neither is a route
    handed to one of `skip_calls` (read on its own by the caller)."""
    if not routes.types and not routes.members:
        return []
    names = sorted(routes.types | routes.members, key=len, reverse=True)
    pattern = re.compile(r"\b((?:[\w]+\s*\.\s*)*(?:" + "|".join(map(re.escape, names))
                         + r")(?:\s*\.\s*[A-Za-z_]\w*)?)\b")
    found: list[tuple[int, str]] = []
    text = blank_strings(text)             # a route's name inside a string is not a route
    for m in pattern.finditer(text):
        dotted = re.sub(r"\s+", "", m.group(1))
        if not routes.owns(dotted) and not routes.owns(dotted.rsplit(".", 1)[0]):
            continue
        if dotted.split(".")[-1] in routes.types:
            continue                       # the type itself, not one route
        before = text[max(0, m.start() - 200):m.start()].rstrip()[-12:]
        after = text[m.end():m.end() + 4].lstrip()
        if (after.startswith(("->", "::", ">", "?>"))
                or re.search(r"(?:\bis|\bas\??|[<!=]=|<|\bfun|\bclass|\bobject|\bimport"
                             r"|\bpackage|\.)$", before)
                or not re.search(r"(?:[(,]|[^=!<>]=|->|\breturn)$", before)):
            continue
        call = _enclosing_call(text, m.start())
        if call in _NOT_OPENING or call in skip_calls:
            continue
        found.append((m.start(), dotted))
    return found


def _enclosing_call(text: str, at: int) -> str:
    """The name of the call whose brackets `at` is in, if it is in one on its line (`text`
    has its strings blanked)."""
    depth = 0
    for i in range(at - 1, max(-1, at - 400), -1):
        ch = text[i]
        if ch in ")]":
            depth += 1
        elif ch in "([":
            if depth == 0:
                name = re.search(r"(\w+)\s*$", text[max(0, i - 60):i])
                return name.group(1) if ch == "(" and name else ""
            depth -= 1
        elif ch in "{};":
            return ""
    return ""


# String routes (Navigation's `composable("detail/{id}")`, `navigate("detail/$id")`) and the
# string constants that hold them (`const val DETAIL = "detail/{id}"`, `Routes.DETAIL`).
_CONSTANT = re.compile(r"\b(const\s+)?val\s+(\w+)\s*(?::\s*String\s*)?=\s*\"")
# a piece of a route filled in at run time: `{id}` in a pattern, `$id` or `${x.id}` in a call
_PLACEHOLDER = re.compile(r"\$\{[^}\n]*\}|\$\w+|\{[^}/\n]*\}")
ANY = "\0"                                 # a placeholder piece, once read


def string_constants(texts: dict[str, str]) -> dict[str, str]:
    """String constants across the Kotlin files `texts` (by plain name -> value): every
    `const val`, and a `val` named like a constant (`DETAIL`) or a route (`detailRoute`).
    A name given two different values is left out: which one is meant is not known."""
    seen: dict[str, set[str]] = {}
    for text in texts.values():
        for m in _CONSTANT.finditer(text):
            name = m.group(2)
            if not (m.group(1) or re.fullmatch(r"[A-Z][A-Z0-9_]*", name)
                    or "route" in name.lower()):
                continue
            value = literal(text[m.end() - 1:])
            if value is not None:
                seen.setdefault(name, set()).add(value)
    return {name: next(iter(values)) for name, values in seen.items() if len(values) == 1}


def literal(expr: str, constants: dict[str, str] | None = None) -> str | None:
    """The route a string expression spells, its run-time pieces made `ANY`: `"detail/$id"`
    is `detail/ANY`, and `"detail/" + id` is too. A template naming one of `constants`
    (`"$BASE/item"`, `"${Routes.BASE}/item"`) is filled in. None when `expr` is not a
    string."""
    expr = expr.strip()
    if not expr.startswith("\"") or expr.startswith("\"\"\""):
        return None
    end = string_end(expr, 0)
    if end < 2 or expr[end - 1] != "\"":
        return None
    def fill(m: re.Match[str]) -> str:
        name = template_name(m.group(0))
        return (constants or {}).get(name, ANY) if name else ANY

    content = _PLACEHOLDER.sub(fill, expr[1:end - 1])
    if expr[end:].lstrip().startswith("+"):
        content += ANY
    return content


def template_name(piece: str) -> str:
    """The name a `$NAME` or `${Routes.NAME}` template reads (its last part), or ""."""
    name = re.fullmatch(r"\$\{?\s*((?:\w+\s*\.\s*)*)(\w+)\s*\}?", piece)
    return name.group(2) if name else ""


def first_template(expr: str) -> str:
    """The dotted name of the template a string starts with (`"${Routes.BASE}/{id}"` ->
    `Routes.BASE`), or ""."""
    name = re.match(r"\s*\"\$\{?\s*([A-Za-z_][\w.]*)", expr)
    return name.group(1) if name else ""


def pieces(route: str) -> list[str]:
    """A route's path pieces, without its `?query` (optional arguments match any value)."""
    return route.split("?", 1)[0].strip("/").split("/")


def clean_piece(route: str) -> str:
    """The first piece of a route that names something (`detail` in `detail/{id}`, `item`
    in `$BASE/item`): no run-time part, and a letter in it. "" when there is none."""
    for piece in pieces(route):
        if piece and ANY not in piece and re.search(r"[A-Za-z]", piece):
            return piece
    return ""


def _piece_matches(pattern: str, value: str) -> bool:
    if pattern == value or ANY in (pattern, value):
        return True
    for a, b in ((pattern, value), (value, pattern)):
        if ANY in a and re.fullmatch(".+".join(map(re.escape, a.split(ANY))), b):
            return True
    return False


@dataclass(slots=True)
class StringRoutes:
    """The string routes of an app's destinations, and the constants that may name them."""

    constants: dict[str, str] = field(default_factory=dict)
    patterns: list[tuple[list[str], str]] = field(default_factory=list)   # (pieces, dest)

    def add(self, expr: str, dest: str) -> None:
        """A destination declared with route `expr`: a string, or a constant that holds one."""
        route = literal(expr, self.constants)
        if route is None:
            route = self.constant(expr)
        if route is not None:
            self.patterns.append((pieces(route), dest))

    def constant(self, expr: str) -> str | None:
        """The route a constant (`DETAIL`, `Routes.DETAIL`) holds, if it is one."""
        name = re.fullmatch(r"\s*(?:[\w]+\s*\.\s*)*(\w+)\s*", expr)
        return self.constants.get(name.group(1)) if name else None

    def match(self, expr: str) -> set[str]:
        """The destinations a route expression may open: a string (`"detail/$id"`) or a
        constant matched against each destination's route, piece by piece. A `{arg}` or
        `$x` piece matches any value. The routes with the most pieces written out the same
        win (a run-time piece against a `{arg}` breaks a tie), and at least one must be."""
        route = literal(expr, self.constants)
        if route is None:
            route = self.constant(expr)
        if route is None:
            return set()
        wanted = pieces(route)
        best, found = 0, set()
        for pattern, dest in self.patterns:
            if len(pattern) != len(wanted) or not all(map(_piece_matches, pattern, wanted)):
                continue
            same = sum(a == b and ANY not in a for a, b in zip(pattern, wanted, strict=True))
            if not same:
                continue
            score = 2 * same + sum(a == b == ANY for a, b in zip(pattern, wanted, strict=True))
            if score > best:
                best, found = score, {dest}
            elif score == best:
                found.add(dest)
        return found
