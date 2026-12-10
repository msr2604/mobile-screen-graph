"""React Native screens, the calls that open them, and the screen the app starts on.

A screen is a route name tied to the component that draws it, in any of these tables:

- React Navigation, written as elements: `<Stack.Screen name="Home" component={Home} />`
  (`getComponent={() => require('./Home').default}`, or a child `{() => <Home />}`), in a
  `<Stack.Navigator initialRouteName="Home">`.
- React Navigation, written as objects: `createStackNavigator({ Home: HomeScreen })`, the
  static config `createNativeStackNavigator({ initialRouteName, screens: { Home, Details:
  { screen: DetailsScreen } }, groups })`, and an app's own `Name: { screen: Component }`
  table whose component is the app's code. Not one written in a TypeScript type or handed
  to a navigation call (`navigate('Root', { screen: 'Feed' })` opens Feed, see below).
- React Navigation's parts taken apart: `const { Navigator, Screen } =
  createNativeStackNavigator()`, then `<Navigator><Screen name="Home" ... /></Navigator>`.
- react-native-navigation: `Navigation.registerComponent('Home', () => Home)`.
- An app's own `switch` over a route name (`case 'Home': return <Home />`), counted only
  when the code opens that name somewhere: a `case` alone says nothing.

A route name is written out, or a constant (`'Home'`, `HOME`, `Routes.Home`) that the app
sets once to a string. A call opens a screen when it hands a route name to a navigation
call (`navigation.navigate('Home')`, `push`, `replace`, `jumpTo`, an app's own `go`...) or
puts it in an action or parameter (`{ routeName: 'Home' }`, `{ screen: 'Home' }`,
`routes: [{ name: 'Home' }]`). `push`, `replace`, `go` and `reset` count only when called
bare or on something of navigation's (`navigation`, `props.navigation`, `useNavigation()`,
`router`, `StackActions`...): `list.push('Feed')` and `text.replace('Details', '')` open
nothing.

A navigator drawn inside a screen opens its screens from that one: all of them for tabs
and drawers, its first one for a stack. Code around the app's top navigator (a side menu,
a header drawn for every screen) opens its screens from the start screen.
"""

import bisect
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from mobile_screen_graph.code import close_of, string_end
from mobile_screen_graph.lang import js
from mobile_screen_graph.react_native.expo import HREF, ExpoRoutes
from mobile_screen_graph.react_native.modules import Code, Key, Piece

_ARG = (r"(?:(?P<q>['\"`])(?P<lit>[^'\"`\n$]+)(?P=q)|"
        r"(?P<ref>[A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*)?))")
_JSX_NAME = re.compile(rf"\bname\s*=\s*\{{?\s*{_ARG}")
_JSX_COMPONENT = re.compile(r"\b(?:component|getComponent)\s*=\s*\{")
_SCREEN_ENTRY = re.compile(r"(?:^|[{,\s])(['\"]?)([\w$]+)\1\s*:\s*\{\s*screen\s*:\s*(?!['\"`])")
_CREATE = re.compile(r"\bcreate(\w*)Navigator\s*\(\s*\{")
_CREATE_VAR = re.compile(r"\b([\w$]+)\s*=\s*create(\w*)Navigator\s*(?:<[^<>()]*>)?\s*\(")
# `const { Navigator, Screen: S } = createNativeStackNavigator()`: its parts taken apart
_CREATE_PARTS = re.compile(r"\b(?:const|let|var)\s*\{([^{}]*)\}\s*=\s*create(\w*)Navigator\s*"
                           r"(?:<[^<>()]*>)?\s*\(")
# a navigator config's own options, not screens (`createStackNavigator(routes)` in v4)
_CONFIG_KEYS = frozenset({
    "initialRouteName", "initialRouteParams", "screenOptions", "screenListeners",
    "navigationOptions", "defaultNavigationOptions", "headerMode", "mode", "backBehavior",
    "tabBarOptions", "contentOptions", "tabBar", "drawerContent", "layout", "screenLayout",
    "id", "groups", "screens", "order", "paths", "lazy", "detachInactiveScreens"})
_REGISTER = re.compile(rf"\bNavigation\s*\.\s*registerComponent\w*\s*\(\s*{_ARG}\s*,")
_SET_ROOT = re.compile(r"\bNavigation\s*\.\s*setRoot\s*\(")
_CASE = re.compile(rf"\bcase\s+{_ARG}\s*:")
_CASE_END = re.compile(r"\bcase\b|\bdefault\s*:")
_DRAWN = re.compile(r"<\s*([A-Z][\w$]*)|\breturn\s+([A-Z][\w$]*)\b|"
                    r"\bcomponent\s*[:=]\s*\{?\s*([A-Z][\w$]*)")
_INITIAL = re.compile(rf"\binitialRouteName\s*[:=]\s*\{{?\s*{_ARG}")
_VALUE = re.compile(rf"\{{?\s*{_ARG}")
_REQUIRE = re.compile(r"\b(?:require|import)\s*\(\s*(['\"])([^'\"\n]+)\1\s*\)"
                      r"(?:\s*\.\s*([\w$]+))?")
# a call that hands on a route name, and the names that say "navigation" on their own
_CALL = re.compile(rf"(?<![\w$])(?:([\w$]+)\s*\??\.\s*)?(navigate|push|replace|jumpTo|popTo|"
                   rf"navigateTo|goTo|go|reset|navigateDeprecated)\s*\(\s*(?:{_ARG})?")
_NAV_CALLS = {"navigate", "navigateTo", "goTo", "jumpTo", "popTo", "navigateDeprecated"}
_ALL_CALLS = _NAV_CALLS | {"push", "replace", "go", "reset", "dispatch", "dismissTo"}
_NAV_RECEIVER = re.compile(r"(?i:nav|router)|Actions\b")
_PARAM = re.compile(rf"\b(?:routeName|screen)\s*[:=]\s*\{{?\s*{_ARG}")
_NAME = re.compile(rf"\bname\s*:\s*{_ARG}")
_NAME_CONTEXT = re.compile(r"(?:\broutes\s*:\s*\[|\bcomponent\s*:|\b(?P<call>navigate|push|"
                           r"replace)\s*\()\s*\{[^{}]*$")
# the name of the state the app starts in: `DEFAULT_ROUTE`, `defaultState`, `initialState`
_DEFAULT_STATE = re.compile(r"(?i)(?:default|initial).*(?:route|state)|(?:route|state).*"
                            r"(?:default|initial)")
_ROUTE_NAME = re.compile(rf"\brouteName\s*:\s*{_ARG}")
_TABS = re.compile(r"Tab|Drawer")
_DIRECT = re.compile(r"(['\"])([^'\"\n]+)\1")


@dataclass(slots=True)
class Navigator:
    """One table of screens: where it is, its screens in order, and how it shows them."""

    rel: str
    at: int
    tabs: bool                         # a tab bar or a drawer: every screen is one tap away
    screens: list[str] = field(default_factory=list)
    initial: str = ""
    parent: str = ""                   # the screen whose value it is, written in place


@dataclass(slots=True)
class Found:
    screens: dict[str, list[Key]] = field(default_factory=dict)   # name -> its component
    sites: dict[str, tuple[str, int]] = field(default_factory=dict)   # name -> (file, pos)
    navigators: list[Navigator] = field(default_factory=list)
    cases: dict[str, tuple[str, int, list[Key]]] = field(default_factory=dict)
    start_state: list[str] = field(default_factory=list)     # the app's default route
    root_set: list[str] = field(default_factory=list)        # react-native-navigation root
    twice: set[str] = field(default_factory=set)             # names declared for two
    #                                                          different components
    unread: set[str] = field(default_factory=set)            # screens whose component is
    #                                                          not the app's own code


class Reader:
    """Reads the tables, the calls and the start screen of the app's code."""

    def __init__(self, code: Code, expo: ExpoRoutes | None = None) -> None:
        self.code = code
        self.expo = expo            # Expo Router's file routes: URLs name their screens
        self.found = Found()
        self.constants = _constants(code)
        self.tab_vars = {m.group(1) for f in code.files.values()
                         for m in _CREATE_VAR.finditer(f.masked) if _TABS.search(m.group(2))}
        self._calls: dict[str, tuple[list[int], list[tuple[int, str | None]]]] = {}

    # route names ---------------------------------------------------------------------

    def value(self, m: re.Match[str]) -> str | None:
        """The route name an `_ARG` match writes: a string, or a constant set once to
        one."""
        literal, ref = m.group("lit"), m.group("ref")
        if literal is not None:
            return literal
        if ref is None:
            return None
        owner, _, key = ref.rpartition(".")
        values = self.constants.get((owner, key), set())
        return next(iter(values)) if len(values) == 1 else None

    def skip_jsx(self, rel: str) -> bool:
        """Expo Router's layouts list their folder's files as `<Stack.Screen name="x" />`
        to style them; those are file routes (expo.py), not React Navigation screens."""
        return self.expo is not None and self.expo.holds(rel)

    # screens -------------------------------------------------------------------------

    def read(self) -> None:
        for rel, f in self.code.files.items():
            self._jsx(rel)
            self._objects(rel)
            for m in _REGISTER.finditer(f.text):
                name = self.value(m)
                if name and not f.in_string(m.start()):
                    end = js.statement_end(f.masked, m.end())
                    self._add(navigator(self.found, "", -1, False), name, rel, m.start(),
                              (m.end(), end))
            for m in _CASE.finditer(f.text):
                name = self.value(m)
                if name is None or f.in_string(m.start()):
                    continue
                nxt = _CASE_END.search(f.masked, m.end())
                end = min(nxt.start() if nxt else len(f.masked),
                          js.statement_end(f.masked, m.end()) + 1)
                drawn = _DRAWN.search(f.masked, m.end(), end)
                if drawn:
                    at = drawn.start(drawn.lastindex or 1)
                    keys = self._components(rel, at, drawn.end())
                    if keys:
                        self.found.cases.setdefault(name, (rel, m.start(), keys))
        self._start_state()

    def _jsx(self, rel: str) -> None:
        f = self.code.files[rel]
        if self.skip_jsx(rel):
            return
        navs, parts, tabs = _parts(f.masked)
        blocks = _navigator_blocks(f.masked, navs)
        for m in re.finditer(rf"<\s*(?:{_tag('Screen', parts)})(?![\w$])", f.masked):
            var = m.group(1) or parts[m.group(2)]
            written = f"{m.group(1)}.Screen" if m.group(1) else m.group(2)
            tag_end = _tag_end(f.masked, m.end())
            attrs = (m.end(), tag_end)
            named = _JSX_NAME.search(f.text, *attrs)
            name = self.value(named) if named else None
            if name is None:
                continue
            comp = _JSX_COMPONENT.search(f.masked, *attrs)
            if comp:
                start = comp.end() - 1
                where = (start, close_of(f.masked, start, "{", "}"))
            elif f.masked[tag_end - 1] != "/":
                close = f.masked.find(f"</{written}", tag_end)
                where = (tag_end, close if close >= 0 else tag_end)
            else:
                where = (tag_end, tag_end)
            block = _block_of(blocks, var, m.start())
            nav = navigator(self.found, rel, block[0] if block else m.start(),
                             var in self.tab_vars or var in tabs)
            if block is not None and not nav.initial:
                head = _INITIAL.search(f.text, block[1], _tag_end(f.masked, block[1]))
                nav.initial = (self.value(head) or "") if head else ""
            self._add(nav, name, rel, m.start(), where)

    def _objects(self, rel: str) -> None:
        """Navigators written as objects: `create...Navigator({...})` configs first, in
        the order they list their screens, then an app's own `Name: { screen: X }`
        tables."""
        f = self.code.files[rel]
        made = [(m, *self._config(rel, m)) for m in _CREATE.finditer(f.masked)]
        for m, nav, tables in made:
            for table in tables:
                for key, start, end in _entries(f.text, f.masked, table):
                    where = _screen_value(f.text, f.masked, start, end)
                    if where is None or (table == m.end() - 1 and key in _CONFIG_KEYS):
                        continue
                    inner = [n for c, n, _ in made if where[0] <= c.start() < where[1]]
                    for n in inner:                     # `Tabs: createBottomTabNavigator(...)`
                        n.parent = n.parent or key
                    self._add(nav, key, rel, start, where, inline=bool(inner))
        types = js.type_spans(f.masked)
        for m in _SCREEN_ENTRY.finditer(f.text):
            at = m.start(2)
            if f.in_string(at) or any(a <= at < b for a, b in types) or any(
                    _called(f.masked, i) in _ALL_CALLS for i in _openers(f.masked, at)):
                continue                          # a type, or a nested navigate's params
            where = (m.end(), _value_end(f.masked, m.end()))
            if not self._components(rel, *where):
                continue                          # not a component of the app's
            table = _enclosing(f.masked, at)
            nav = navigator(self.found, rel, table, False)
            before = f.masked[:table].rstrip()
            if not nav.initial and before.endswith("("):    # `StackNavigator(routes, {...})`
                nav.initial = self._initial(rel, len(before) - 1)
            self._add(nav, m.group(2), rel, at, where)

    def _config(self, rel: str, m: re.Match[str]) -> tuple[Navigator, list[int]]:
        """The navigator a `create...Navigator({...})` call makes and the `{` of each table
        listing its screens: the config's `screens` and each of its `groups`' `screens`,
        else (React Navigation 4 and older) the argument itself."""
        f = self.code.files[rel]
        argument = m.end() - 1
        entries = _entries(f.text, f.masked, argument)
        tables = [b for k, s, e in entries if k == "screens"
                  for b in [_brace(f.masked, s, e)] if b >= 0]
        for group in (b for k, s, e in entries if k == "groups"
                      for b in [_brace(f.masked, s, e)] if b >= 0):
            for _, s, e in _entries(f.text, f.masked, group):
                brace = _brace(f.masked, s, e)
                tables += [b for k, s2, e2 in (_entries(f.text, f.masked, brace)
                                               if brace >= 0 else [])
                           if k == "screens" for b in [_brace(f.masked, s2, e2)] if b >= 0]
        tables = tables or [argument]
        nav = navigator(self.found, rel, tables[0], bool(_TABS.search(m.group(1))))
        nav.initial = nav.initial or self._initial(rel, f.masked.rfind("(", 0, argument))
        return nav, tables

    def _initial(self, rel: str, paren: int) -> str:
        """The `initialRouteName` a navigator call (its `(` at `paren`) is handed in one of
        its own object arguments: `create...Navigator({ initialRouteName, screens })` or
        `createStackNavigator(routes, { initialRouteName })`. One inside a navigator
        nested in it is that one's."""
        f = self.code.files[rel]
        end = close_of(f.masked, paren, "(", ")")
        at = paren + 1
        while at < end:
            stop = _value_end(f.masked, at)
            brace = _brace(f.masked, at, stop)
            for key, start, _ in _entries(f.text, f.masked, brace) if brace >= 0 else []:
                head = _VALUE.match(f.text, start) if key == "initialRouteName" else None
                name = self.value(head) if head else None
                if name:
                    return name
            at = stop + 1
        return ""

    def _add(self, nav: Navigator, name: str, rel: str, at: int, where: tuple[int, int],
             inline: bool = False) -> None:
        keys = [] if inline else self._components(rel, *where)
        known = self.found.screens.get(name)
        if known is not None:
            if keys and known and set(keys) != set(known):
                self.found.twice.add(name)
            return
        self.found.screens[name] = keys
        self.found.sites[name] = (rel, at)
        if name not in nav.screens:
            nav.screens.append(name)
        if not keys and not inline:
            self.found.unread.add(name)

    def _components(self, rel: str, start: int, end: int) -> list[Key]:
        """The app's declarations the expression at `start`..`end` of `rel` names: the
        component that draws a screen (and whatever wraps it)."""
        f = self.code.files[rel]
        keys = [k for _, k in self.code.names_in((rel, start, end))]
        for m in _REQUIRE.finditer(f.text, start, end):
            for target in self.code.module(rel, m.group(2)):
                key = self.code.exported(target, m.group(3) or "default")
                if key is not None:
                    keys.append(key)
        return list(dict.fromkeys(keys))

    # the start screen ----------------------------------------------------------------

    def _start_state(self) -> None:
        """The route the app's state starts on (`DEFAULT_ROUTE = { routeName: 'Home' }`),
        and the screen react-native-navigation's root shows."""
        for f in self.code.files.values():
            for name, span in f.decls.items():
                if _DEFAULT_STATE.search(name):
                    m = _ROUTE_NAME.search(f.text, span.start, span.end)
                    value = self.value(m) if m else None
                    if value:
                        self.found.start_state.append(value)
            for m in _SET_ROOT.finditer(f.masked):
                end = close_of(f.masked, m.end() - 1, "(", ")")
                for hit in _NAME.finditer(f.text, m.end(), end):
                    value = self.value(hit)
                    if value:
                        self.found.root_set.append(value)
                        break

    # calls ---------------------------------------------------------------------------

    def calls(self, rel: str) -> tuple[list[int], list[tuple[int, str | None]]]:
        """Every call in file `rel` that may open a screen, in order, with the route name
        it hands on (None when it is not written out: a name known only at run time)."""
        if rel not in self._calls:
            f = self.code.files[rel]
            found: list[tuple[int, str | None]] = []
            for m in _CALL.finditer(f.text):
                on = _receiver(f.masked, m.start(2))
                navish = on is not None and bool(_NAV_RECEIVER.search(on))
                if f.in_string(m.start()) or not _may_open(m.group(2), on):
                    continue                    # `list.push('Feed')`, `s.replace('A', '')`
                value = self.value(m)
                if value is not None:
                    found.append((m.start(2), value))
                elif ((m.group(2) in _NAV_CALLS or navish)
                      and not f.text.startswith("{", m.end())
                      and not f.text.startswith(")", m.end())):
                    found.append((m.start(2), None))
            for m in _PARAM.finditer(f.text):
                value = self.value(m)
                if value is not None and not f.in_string(m.start()):
                    found.append((m.start(), value))
            for m in _NAME.finditer(f.text):
                context = _NAME_CONTEXT.search(f.masked, max(0, m.start() - 160), m.start())
                call = context.group("call") if context else None
                if (context and not f.in_string(m.start()) and (
                        not call or _may_open(call, _receiver(f.masked, context.start("call"))))):
                    value = self.value(m)
                    if value is not None:
                        found.append((m.start(), value))
            if self.expo is not None:
                found = self._urls(rel, found, self.expo)
            found.sort(key=lambda c: c[0])
            self._calls[rel] = ([at for at, _ in found], found)
        return self._calls[rel]

    def _urls(self, rel: str, found: list[tuple[int, str | None]],
              expo: ExpoRoutes) -> list[tuple[int, str | None]]:
        """Expo Router: a URL handed to the router names the screen it matches (expo.py),
        and a URL built at run time (`` `/items/${id}` ``) is read, not left unknown."""
        f = self.code.files[rel]
        hits: dict[int, str] = {}
        for m in HREF.finditer(f.text):
            call = m.group("call")
            if not f.in_string(m.start()) and (
                    not call or _may_open(call, _receiver(f.masked, m.start("call")))):
                at = m.start("call") if call else m.start()
                hits[at] = expo.match(m.group("url")) or m.group("url")
        out: list[tuple[int, str | None]] = []
        for at, name in found:
            target = name
            if at in hits:
                target = hits.pop(at)
            elif name is not None and name.startswith("/"):
                target = expo.match(name) or name
            out.append((at, target))
        return out + list(hits.items())

    def opened(self, piece: Piece) -> list[tuple[int, str | None]]:
        """The calls in `piece` that may open a screen (see `calls`)."""
        rel, start, end = piece
        where, found = self.calls(rel)
        return found[bisect.bisect_left(where, start):bisect.bisect_right(where, end)]


def navigator(found: Found, rel: str, at: int, tabs: bool) -> Navigator:
    for nav in found.navigators:
        if nav.rel == rel and nav.at == at:
            return nav
    nav = Navigator(rel, at, tabs)
    found.navigators.append(nav)
    return nav


Block = tuple[int, int, int]      # a `<X.Navigator>` block: its `<`, its attributes, its end


def _tag(part: str, aliases: dict[str, str]) -> str:
    """A pattern for a navigator's `part` as JSX writes it: `X.Screen` (group 1: `X`), or
    one of the names its parts were taken apart into (group 2)."""
    names = "|".join(re.escape(a) for a in aliases)
    return rf"([\w$]+)\.{part}" + (f"|({names})" if names else "")


def _parts(masked: str) -> tuple[dict[str, str], dict[str, str], set[str]]:
    """The navigators whose parts a file takes apart (`const { Navigator, Screen: S } =
    createNativeStackNavigator()`): the name of each one's `Navigator` and of its `Screen`,
    each to a name for that navigator, and the names of the tab and drawer ones."""
    navs: dict[str, str] = {}
    screens: dict[str, str] = {}
    tabs: set[str] = set()
    for m in _CREATE_PARTS.finditer(masked):
        names: dict[str, str] = {}
        for item in m.group(1).split(","):
            theirs, _, mine = item.partition(":")
            alias = mine.strip() or theirs.strip()
            if re.fullmatch(js.NAME, alias):
                names[theirs.strip()] = alias
        var = names.get("Navigator") or names.get("Screen")
        if var is None:
            continue
        if "Navigator" in names:
            navs[names["Navigator"]] = var
        if "Screen" in names:
            screens[names["Screen"]] = var
        if _TABS.search(m.group(2)):
            tabs.add(var)
    return navs, screens, tabs


def _navigator_blocks(masked: str, navs: dict[str, str] | None = None) -> dict[str, list[Block]]:
    """Each `<X.Navigator>...</X.Navigator>` block of a file, by the navigator's variable
    `X` (or, for a navigator taken apart, by the name `navs` gives its `Navigator`). One
    variable (`const Stack = createNativeStackNavigator()`) may draw several navigators,
    each with its own screens."""
    tag = _tag("Navigator", navs or {})
    def var(m: re.Match[str]) -> str:
        return m.group(1) or (navs or {})[m.group(2)]
    marks = sorted([(m.start(), var(m), m.end())
                    for m in re.finditer(rf"<\s*(?:{tag})(?![\w$])", masked)]
                   + [(m.start(), var(m), -1)
                      for m in re.finditer(rf"<\s*/\s*(?:{tag})\s*>", masked)])
    open_: dict[str, list[tuple[int, int]]] = {}
    blocks: dict[str, list[Block]] = {}
    for at, name, attrs in marks:
        if attrs >= 0:
            end = _tag_end(masked, attrs)
            if masked[end - 1] == "/":                  # `<X.Navigator />`: no screens
                blocks.setdefault(name, []).append((at, attrs, end))
            else:
                open_.setdefault(name, []).append((at, attrs))
        elif open_.get(name):
            start, head = open_[name].pop()
            blocks.setdefault(name, []).append((start, head, at))
    for name, left in open_.items():                    # never closed: runs to the end
        blocks.setdefault(name, []).extend((start, head, len(masked)) for start, head in left)
    return blocks


def _block_of(blocks: dict[str, list[Block]], var: str, at: int) -> Block | None:
    """The innermost `<var.Navigator>` block holding position `at`; else, for screens
    written outside any (in a function or fragment of their own), the file's last one."""
    mine = blocks.get(var, [])
    holding = [b for b in mine if b[0] <= at <= b[2]]
    if holding:
        return max(holding, key=lambda b: b[0])
    return max(mine, key=lambda b: b[0]) if mine else None


def _tag_end(masked: str, start: int) -> int:
    """Where the JSX tag whose attributes start at `start` ends (its `>`)."""
    return js.tag_end(masked, start)


def _enclosing(masked: str, at: int) -> int:
    """The `{` of the object literal that holds position `at`. `masked` must have its
    strings blanked (`js.mask_strings`): this walks back, where a string cannot be told
    from code."""
    depth = 0
    for i in range(at - 1, -1, -1):
        ch = masked[i]
        if ch in ")]}":
            depth += 1
        elif ch in "([{":
            if depth == 0:
                return i if ch == "{" else -1
            depth -= 1
    return -1


def _value_end(masked: str, start: int) -> int:
    """Where an object's value starting at `start` ends: the `,` or the closing bracket.
    Strings are skipped whole."""
    depth, i, n = 0, start, len(masked)
    while i < n:
        ch = masked[i]
        if ch in "'\"`":
            i = string_end(masked, i)
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return i
            depth -= 1
        elif ch == "," and depth == 0:
            return i
        i += 1
    return n


_KEY = re.compile(rf"\s*(['\"]?)({js.NAME})\1\s*:\s*")
_SHORT = re.compile(rf"\s*({js.NAME})\s*(?=[,}}]|$)")


def _entries(text: str, masked: str, brace: int) -> list[tuple[str, int, int]]:
    """The `key: value` entries of the object literal opening at `brace`: (key, where its
    value starts, where it ends). A shorthand `{ Home }` is `Home: Home`."""
    out = []
    end = close_of(masked, brace, "{", "}")
    at = brace + 1
    while at < end:
        m = _KEY.match(text, at)
        short = None if m else _SHORT.match(masked, at, end)
        stop = _value_end(masked, m.end() if m else at)
        if m and stop > m.end():
            out.append((m.group(2), m.end(), stop))
        elif short:
            out.append((short.group(1), short.start(1), short.end(1)))
        at = stop + 1
    return out


def _brace(masked: str, start: int, end: int) -> int:
    """The `{` the value at `start`..`end` opens with, or -1 when it is not an object."""
    head = len(masked[start:end]) - len(masked[start:end].lstrip())
    return start + head if masked.startswith("{", start + head) else -1


def _screen_value(text: str, masked: str, start: int, end: int) -> tuple[int, int] | None:
    """Where the component of a screen entry's value is: the value itself, or its
    `screen` in `{ screen: X, ... }`; None for a string or an object without one."""
    brace = _brace(masked, start, end)
    if brace < 0:
        return None if masked[start:end].lstrip().startswith(("'", '"', "`")) else (start, end)
    return next(((s, e) for k, s, e in _entries(text, masked, brace) if k == "screen"), None)


def _openers(masked: str, at: int) -> Iterator[int]:
    """The brackets that hold position `at`, innermost first. `masked` has its strings
    blanked."""
    depth = 0
    for i in range(at - 1, -1, -1):
        ch = masked[i]
        if ch in ")]}":
            depth += 1
        elif ch in "([{":
            if depth == 0:
                yield i
            else:
                depth -= 1


def _called(masked: str, paren: int) -> str:
    """The name of the function called with the `(` at `paren`; empty when it is not a
    call to a name."""
    if masked[paren] != "(":
        return ""
    m = re.search(rf"({js.NAME})\s*$", masked[max(0, paren - 80):paren])
    return m.group(1) if m else ""


def _opener(masked: str, close: int) -> int:
    """The bracket that the `)` or `]` at `close` closes; -1 when none does."""
    return next(_openers(masked, close), -1)


def _receiver(masked: str, at: int) -> str | None:
    """What the call whose name starts at `at` is made on (`props.navigation` in
    `props.navigation.push(`, `useNavigation()` in `useNavigation().push(`); None for a
    bare call, empty for a value that is not a name (`'a'.replace(`)."""
    j = at
    while j > 0 and masked[j - 1].isspace():
        j -= 1
    if j == 0 or masked[j - 1] != ".":
        return None
    end = j = j - 1
    while True:
        while j > 0 and masked[j - 1].isspace():
            j -= 1
        if j > 0 and masked[j - 1] in "?!":          # `a?.b`, `a!.b`
            j -= 1
        while j > 0 and masked[j - 1] in ")]":       # `useNavigation().push`, `a[0].push`
            j = max(_opener(masked, j - 1), 0)
        k = j
        while k > 0 and (masked[k - 1].isalnum() or masked[k - 1] in "_$"):
            k -= 1
        if k == j:
            break
        j = k
        dot = j
        while dot > 0 and masked[dot - 1].isspace():
            dot -= 1
        if dot == 0 or masked[dot - 1] != ".":
            break
        j = dot - 1
    return masked[j:end]


def _may_open(call: str, on: str | None) -> bool:
    """Can call `call` made on `on` (see `_receiver`) open a screen? `navigate` and its
    kind always may; `push`, `replace`, `go` and `reset` only bare or on navigation's."""
    return call in _NAV_CALLS or on is None or bool(_NAV_RECEIVER.search(on))


def _constants(code: Code) -> dict[tuple[str, str], set[str]]:
    """Strings the app names: `const HOME = 'Home'` as ("", "HOME"), and a member of an
    object or enum (`Routes = { Home: 'Home' }`, `enum Routes { Home = 'Home' }`) as
    ("Routes", "Home")."""
    found: dict[tuple[str, str], set[str]] = {}
    for f in code.files.values():
        for name, span in f.decls.items():
            value = f.text[span.start:span.end].strip().removesuffix("as const").strip()
            direct = _DIRECT.fullmatch(value)
            if direct:
                found.setdefault(("", name), set()).add(direct.group(2))
            elif value.startswith("{") or f.text[span.at:span.start].lstrip().startswith(
                    ("enum", "export enum", "export const enum", "const enum")):
                for m in re.finditer(rf"({js.NAME})\s*[:=]\s*(['\"])([^'\"\n]+)\2",
                                     f.text[span.start:span.end]):
                    found.setdefault((name, m.group(1)), set()).add(m.group(3))
    return found
