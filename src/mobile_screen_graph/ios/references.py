"""What UIKit and SwiftUI screens share on iOS: a path is screen A's code referring to
screen B, whichever toolkit draws either, and the app opens on the screens its entry files
(app delegate, scene delegate, the `@main` App) refer to."""

import re
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.code import lines_of, read_code
from mobile_screen_graph.model import SourcePath, SourceScreen

EXTS = (".swift", ".m", ".h")           # where classes are declared
CODE_EXTS = (".swift", ".m")            # where code runs
_APP_ENTRY = re.compile(r"(AppDelegate|SceneDelegate|App)\.(swift|m)$")
# `@implementation Name`, or a class extension `@interface Name ()` in the `.m`
_WRITTEN = re.compile(r"\s*@(?:implementation[ \t]+(\w+)|interface[ \t]+(\w+)[ \t]*\()")


def paths(root: Path, mine: list[SourceScreen], everyone: list[SourceScreen],
          ) -> list[SourcePath]:
    """The paths from one of `mine`: lines in a screen's code that use another of
    `everyone` as code. A line belongs to the nearest screen declared above it in its file,
    of any toolkit, so a file holding a view controller and a SwiftUI view is read the same
    whichever reader asks."""
    owners: dict[str, list[tuple[str, int]]] = {}
    for s in everyone:
        owners.setdefault(s.file, []).append((s.name, s.line))
    for rel, written in _implementations(root, {s.name for s in everyone}).items():
        owners.setdefault(rel, []).extend(written)
    for s in everyone:                  # declared in X.h, written nowhere we can see
        sibling = s.file[:-2] + ".m"
        if (s.file.endswith(".h") and (root / sibling).is_file()
                and all(name != s.name for name, _ in owners.get(sibling, ()))):
            owners.setdefault(sibling, []).append((s.name, 1))
    refs = scan.find_references(root, owners, {s.name for s in everyone}, CODE_EXTS)
    own = {s.name for s in mine}
    return [SourcePath(src, dst, sites) for (src, dst), sites in sorted(refs.items())
            if src in own]


def _implementations(root: Path, names: set[str]) -> dict[str, list[tuple[str, int]]]:
    """Where each screen's Objective-C code is written, by `.m` file: the line of its
    `@implementation Name` (and of a class extension, `@interface Name ()`). A screen
    declared in X.h is written in X.m, at a line of X.m's own: the header's line number
    says nothing about where in X.m its code is, and a `.m` may hold several classes."""
    found: dict[str, list[tuple[str, int]]] = {}
    for f in scan.source_files(root, (".m",)):
        rel = f.relative_to(root).as_posix()
        for number, line in enumerate(lines_of(read_code(f)), 1):
            m = _WRITTEN.match(line)
            name = m and (m.group(1) or m.group(2))
            if name and name in names:
                found.setdefault(rel, []).append((name, number))
    return found


def entry_screens(root: Path, found: list[SourceScreen]) -> set[str]:
    """Screens the app's entry files (app / scene delegate, @main App) refer to."""
    names = {s.name for s in found}
    if not names:
        return set()
    ref = re.compile(r"\b(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True))
                     + r")\b")
    entry: set[str] = set()
    for f in scan.source_files(root, CODE_EXTS):
        if _APP_ENTRY.search(f.name):
            entry |= {m.group(1) for m in ref.finditer(read_code(f))}
    return entry
