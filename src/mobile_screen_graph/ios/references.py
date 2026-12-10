"""What UIKit and SwiftUI screens share on iOS: a path is screen A's code referring to
screen B, whichever toolkit draws either, and the app opens on the screens its entry files
(app delegate, scene delegate, the `@main` App) refer to."""

import re
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.code import blank_strings, lines_of, read_code
from mobile_screen_graph.ios.swiftui_code import preview_spans
from mobile_screen_graph.model import SourcePath, SourceScreen

EXTS = (".swift", ".m", ".h")           # where classes are declared
CODE_EXTS = (".swift", ".m")            # where code runs
_APP_ENTRY = re.compile(r"(AppDelegate|SceneDelegate|App)\.(swift|m)$")
# `@implementation Name`, or a class extension `@interface Name ()` in the `.m`
_WRITTEN = re.compile(r"\s*@(?:implementation[ \t]+(\w+)|interface[ \t]+(\w+)[ \t]*\()")
# `extension Name`, after attributes and access words
_EXTENSION = re.compile(r"\s*(?:@\w+(?:\([^)]*\))?\s+)*(?:(?:public|internal|private|"
                        r"fileprivate|open)\s+)?extension\s+(\w+)\b")


def paths(root: Path, mine: list[SourceScreen], everyone: list[SourceScreen],
          ) -> list[SourcePath]:
    """The paths from one of `mine`: lines in a screen's code that use another of
    `everyone` as code. A line belongs to the nearest screen declared above it in its file,
    of any toolkit, so a file holding a view controller and a SwiftUI view is read the same
    whichever reader asks."""
    owners: dict[str, list[tuple[str, int]]] = {}
    for s in everyone:
        owners.setdefault(s.file, []).append((s.name, s.line))
    names = {s.name for s in everyone}
    for rel, written in [*_implementations(root, names).items(),
                         *_extensions(root, names).items()]:
        owners.setdefault(rel, []).extend(written)
    for s in everyone:                  # declared in X.h, written nowhere we can see
        sibling = s.file[:-2] + ".m"
        if (s.file.endswith(".h") and scan.readable(root / sibling, root)
                and all(name != s.name for name, _ in owners.get(sibling, ()))):
            owners.setdefault(sibling, []).append((s.name, 1))
    refs = scan.find_references(root, owners, {s.name for s in everyone}, CODE_EXTS)
    own = {s.name for s in mine}
    previews = _preview_lines(root, {site.rpartition(":")[0] for sites in refs.values()
                                     for site in sites})
    found = []
    for (src, dst), sites in sorted(refs.items()):
        kept = [site for site in sites if site not in previews]
        if src in own and kept:
            found.append(SourcePath(src, dst, kept))
    return found


def _extensions(root: Path, names: set[str]) -> dict[str, list[tuple[str, int]]]:
    """Where a screen's Swift extensions are, by file: the line of each `extension Name`.
    The code in an extension is the screen's own, in whatever file it is written."""
    found: dict[str, list[tuple[str, int]]] = {}
    for f in scan.source_files(root, (".swift",)):
        rel = f.relative_to(root).as_posix()
        for number, line in enumerate(lines_of(read_code(f)), 1):
            m = _EXTENSION.match(line)
            if m and m.group(1) in names:
                found.setdefault(rel, []).append((m.group(1), number))
    return found


def _preview_lines(root: Path, files: set[str]) -> set[str]:
    """The "file:line" sites inside a Swift file's previews (`#Preview`, a
    `PreviewProvider`): code Xcode shows, never the app."""
    found: set[str] = set()
    for rel in files:
        if not rel.endswith(".swift"):
            continue
        text = read_code(root / rel)
        for start, end in preview_spans(blank_strings(text)):
            first, last = text.count("\n", 0, start) + 1, text.count("\n", 0, end) + 1
            found |= {f"{rel}:{n}" for n in range(first, last + 1)}
    return found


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
