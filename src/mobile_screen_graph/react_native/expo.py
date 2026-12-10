"""Expo Router: screens are files, paths are the URLs the code opens.

An app uses Expo Router when its package.json depends on `expo-router`, its code imports
it, or its route folder has a `_layout` file. The route folder is `app/` or `src/app/`
(the one with a `_layout`, else the one with an `index`; `app/` first). Each code file in
it is a screen, named by its path in the folder with the extension and a trailing `index`
dropped: `app/index.tsx` is `/`, `app/items/[id].tsx` is `/items/[id]`,
`app/(tabs)/settings.tsx` is `/(tabs)/settings`. Not screens: `_layout` (it draws the
navigator around its folder's screens), `_sitemap`, and the `+` files (`+not-found`,
`+html`, `x+api` server routes). The screen draws the file's default export.

A URL opens the screen whose path it matches, the `(group)` folders left out of both
(`/(tabs)/items/7` is `/items/7`):
`router.push('/x')`, `replace`, `navigate`, `dismissTo`, `<Link href="/x">`,
`<Redirect href="/x">`, and `{ pathname: '/x/[id]' }`. A `[id]` segment matches any value,
a `[...rest]` one or more segments; a segment built at run time (`` `/items/${id}` ``) matches
only those. A plain segment beats `[id]`, which beats `[...rest]`, as Expo Router picks.
The start screen is the one `/` matches. A `_layout` that draws `<Tabs>` or `<Drawer>`
puts its folder's screens one tap from each other; what a layout's own code opens (a
header button, a sign-in redirect) is counted from the start screen.
"""

import json
import posixpath
import re
from dataclasses import dataclass, field
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.react_native.modules import EXTS, Code, Key

ROUTE_DIRS = ("app", "src/app")
LAYOUT_NAMES = tuple(f"_layout{ext}" for ext in EXTS)
_PLATFORMS = (".native", ".android", ".ios")
_IMPORTS_ROUTER = re.compile(r"""\bfrom\s*['"]expo-router['"]|require\(\s*['"]expo-router['"]""")
_TABS = re.compile(r"<\s*(?:Tabs|Drawer)\b")
# a URL handed to the router: (the call's name, the URL as written)
HREF = re.compile(r"(?:\bhref\s*=\s*\{?\s*|\bpathname\s*:\s*|"
                  r"(?<![\w$])(?P<call>push|replace|navigate|dismissTo)\s*\(\s*)"
                  r"(?P<q>['\"`])(?P<url>/[^'\"`\n]*)(?P=q)")
_RUN_TIME = re.compile(r"\$\{[^{}]*\}")
_ANY = "\0"                        # a segment whose value is known only at run time


@dataclass(slots=True)
class Route:
    """One screen file: its name, its file, the component it draws and its URL pattern
    (`(group)` folders left out)."""

    name: str
    rel: str
    keys: list[Key]
    segments: tuple[str, ...]


@dataclass(slots=True)
class ExpoRoutes:
    """An app's Expo Router screens, read from its route folder."""

    code: Code
    folder: str
    routes: list[Route] = field(default_factory=list)
    layouts: list[str] = field(default_factory=list)         # the `_layout` files
    tab_groups: list[tuple[str, int, list[str]]] = field(default_factory=list)
    #                                    (layout file, where it draws the tabs, the screens)

    def holds(self, rel: str) -> bool:
        """Is file `rel` in the route folder?"""
        return rel.startswith(self.folder + "/")

    def start(self) -> str | None:
        return self.match("/")

    def match(self, url: str) -> str | None:
        """The screen a URL opens (see the module's docstring); None when none does."""
        path = re.split(r"[?#]", _RUN_TIME.sub(_ANY, url), maxsplit=1)[0]
        exact = "/" + "/".join(s for s in path.split("/") if s)
        if any(r.name == exact for r in self.routes):   # its group written out: that one
            return exact
        wanted = [s for s in path.split("/") if s and not _is_group(s)]
        best: tuple[tuple[int, ...], str] | None = None
        for route in self.routes:
            score = _score(route.segments, wanted)
            if score is not None and (best is None or score > best[0]):
                best = (score, route.name)
        return best[1] if best else None


def uses_router(root: Path, code: Code) -> bool:
    """Does the app use Expo Router (see the module's docstring)?"""
    if any((root / d / name).is_file() for d in ROUTE_DIRS for name in LAYOUT_NAMES):
        return True
    try:
        package = json.loads(scan.read_inside(root / "package.json", root))
    except ValueError:
        package = {}
    if isinstance(package, dict) and any(
            isinstance(package.get(k), dict) and "expo-router" in package[k]
            for k in ("dependencies", "devDependencies", "peerDependencies")):
        return True
    return any(_IMPORTS_ROUTER.search(f.text) for f in code.files.values())


def read(root: Path, code: Code) -> ExpoRoutes | None:
    """The app's Expo Router screens; None when it does not use Expo Router or has no
    route folder."""
    if not uses_router(root, code):
        return None
    folder = _folder(root, code)
    if folder is None:
        return None
    found = ExpoRoutes(code, folder)
    for rel in sorted(code.files):
        if not found.holds(rel):
            continue
        inside = rel[len(folder) + 1:]
        stem = _stem(posixpath.basename(inside))
        if stem == "_layout":
            found.layouts.append(rel)
            continue
        if stem.startswith("_") or "+" in stem:
            continue
        parts = [*posixpath.dirname(inside).split("/"), stem]
        parts = [p for p in parts if p]
        if parts[-1] == "index":
            parts.pop()
        name = "/" + "/".join(parts)
        if any(r.name == name for r in found.routes):     # Home.ios.tsx beside Home.tsx
            continue
        default = code.exported(rel, "default")
        found.routes.append(Route(name, rel, [default] if default else [],
                                  tuple(p for p in parts if not _is_group(p))))
    for rel in found.layouts:
        tabs = _TABS.search(code.files[rel].masked)
        if tabs:
            here = posixpath.dirname(rel)
            members = [r.name for r in found.routes if posixpath.dirname(r.rel) == here
                       or (posixpath.dirname(posixpath.dirname(r.rel)) == here
                           and _stem(posixpath.basename(r.rel)) == "index")]
            found.tab_groups.append((rel, tabs.start(), members))
    return found


def _folder(root: Path, code: Code) -> str | None:
    """The route folder: the first of `app/`, `src/app/` with a `_layout`, else with an
    `index` file."""
    def has(folder: str, stem: str) -> bool:
        return any(posixpath.dirname(rel) == folder and _stem(posixpath.basename(rel)) == stem
                   for rel in code.files)
    for stem in ("_layout", "index"):
        for folder in ROUTE_DIRS:
            if has(folder, stem):
                return folder
    return None


def _stem(filename: str) -> str:
    """A file's name without its extension or platform (`home.ios.tsx` -> `home`)."""
    for ext in EXTS:
        if filename.endswith(ext):
            filename = filename[:-len(ext)]
            break
    for platform in _PLATFORMS:
        if filename.endswith(platform):
            return filename[:-len(platform)]
    return filename


def _is_group(segment: str) -> bool:
    return segment.startswith("(") and segment.endswith(")")


def _score(pattern: tuple[str, ...], wanted: list[str]) -> tuple[int, ...] | None:
    """How closely URL segments `wanted` match a route's `pattern`, one number a segment
    (3 plain, 2 `[id]`, 1 `[...rest]`); None when they do not match."""
    if not pattern:
        return () if not wanted else None
    head, rest = pattern[0], pattern[1:]
    optional = head.startswith("[[...")
    if head.startswith(("[...", "[[...")):
        best: tuple[int, ...] | None = None
        for taken in range(0 if optional else 1, len(wanted) + 1):
            tail = _score(rest, wanted[taken:])
            if tail is not None:
                score = (1,) * max(taken, 1) + tail
                best = score if best is None or score > best else best
        return best
    if not wanted:
        return None
    if head.startswith("[") and head.endswith("]"):
        mark = 2
    elif head == wanted[0] and wanted[0] != _ANY:
        mark = 3
    else:
        return None
    tail = _score(rest, wanted[1:])
    return None if tail is None else (mark, *tail)
