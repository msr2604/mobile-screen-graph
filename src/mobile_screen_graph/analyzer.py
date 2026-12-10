"""Count an app's screens and the paths between them from its source code.

The work is done by toolkit readers (mobile_screen_graph.reader), picked by the app's
framework (mobile_screen_graph.registry). This module runs them and puts what they found
together.
"""

import os
from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

from mobile_screen_graph import registry, scan, scope, triggers
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import Framework, Platform
from mobile_screen_graph.model import LeftOut, SourceMap, SourcePath, SourceScreen
from mobile_screen_graph.reader import ToolkitReader

START_PATH = triggers.HOST_SITE    # the site of a path into a later reader's start screen:
#                                   the host opens it


class RuleLike(Protocol):
    """A scope rule: `mobile_screen_graph.ScopeRule`, or a caller's own type."""

    @property
    def pattern(self) -> str: ...
    @property
    def scope(self) -> str: ...
    @property
    def why(self) -> str: ...


class AppLike(Protocol):
    """What `analyze` reads of an app: `mobile_screen_graph.App`, or a caller's own type."""

    @property
    def id(self) -> str: ...
    @property
    def framework(self) -> str: ...
    @property
    def source_subdir(self) -> str: ...
    @property
    def scope_rule(self) -> Sequence[RuleLike]: ...


def analyze(app: AppLike, platform: str, root: Path, commit: str = "") -> SourceMap:
    """Read `root` (the app's source for `platform`) into a classified source map.
    `commit` names the version that was read; getting the source, and asking git which
    version it is, is the caller's job, so this reader only ever reads files.
    `platform` and `app.framework` may be this package's enums or their plain values."""
    platform = Platform(platform)
    framework = Framework.parse(app.framework, "analyze", app.id)
    notes: list[str] = []
    code_root = root / app.source_subdir if app.source_subdir else root
    if not code_root.resolve().is_relative_to(root.resolve()):
        raise SetupError(f"app {app.id!r}: source_subdir {app.source_subdir!r} leads out "
                          f"of the source folder {root}")
    if not code_root.is_dir():
        raise SetupError(f"app {app.id!r}: source_subdir {app.source_subdir!r} is not a "
                         f"folder in {root}")
    with scan.noting() as noted:
        source = _classified(app, framework, platform, root, code_root, commit, notes)
    source.left_out = _left_out(noted, code_root)
    source.notes += _left_out_notes(source.left_out)
    return source


def _classified(app: AppLike, framework: Framework, platform: Platform, root: Path,
                code_root: Path, commit: str, notes: list[str]) -> SourceMap:
    """The app's screens and paths as the readers find them, each with its scope."""
    for name in scan.FRAMEWORK_FILES:      # `detect` read these before the framework was
        scan.readable(code_root / name, code_root)    # known: one it was refused is noted
    readers = registry.readers_for(framework, platform)
    if not readers:
        notes.append(f"no reader counts {framework} screens on {platform.label}")
    screens, paths, start = _read(readers, code_root, notes)
    triggers.label(paths, code_root)
    notes += _other_targets(framework, platform, code_root)
    # where the app sits inside the folder read, never the folder's own place on this
    # machine: a graph shared with someone else carries no local path
    source = SourceMap(app=app.id, platform=platform.value,
                       root=code_root.resolve().relative_to(root.resolve()).as_posix(),
                       commit=commit, start=start, screens=screens, paths=paths,
                       notes=notes)
    exts = tuple(dict.fromkeys(e for r in readers for e in r.code_exts))
    files = {s.name: s.file for s in screens}
    links = scan.helper_links(code_root, exts, files)
    # one helper between (a router that names the screen): two hops, at file level, link
    # screens that only share some class, which is no way in past a sign-in check
    routed = scan.helper_links(code_root, exts, files, hops=1, direct=False)
    rules = [(r.pattern, r.scope, r.why) for r in app.scope_rule]
    unnamed = frozenset().union(*(r.unnamed_kinds for r in readers))
    return scope.classify(source, code_root, frozenset(links), rules, unnamed,
                          routed=frozenset(routed))


def _left_out(noted: dict[str, str], code_root: Path) -> list[LeftOut]:
    """What `scan.noting` collected, each place written from the app's folder (never its
    place on this machine)."""
    top = os.path.abspath(code_root)
    found = []
    for place, why in sorted(noted.items()):
        rel = Path(os.path.relpath(place, top)).as_posix()
        found.append(LeftOut(f"{rel}/" if os.path.isdir(place) else rel, why))
    return found


def _left_out_notes(left_out: list[LeftOut], most: int = 8) -> list[str]:
    """What to say about what was not read: one note for the files and folders that are
    links or too large, one for the folders of tests."""
    notes = []
    for said, items in (
            ("{n} files or folders were not read: ",
             [f"{x.file} ({x.why})" for x in left_out if x.why != scan.TESTS]),
            ("{n} folders named as tests were left out: ",
             [x.file for x in left_out if x.why == scan.TESTS])):
        if items:
            more = f" and {len(items) - most} more" if len(items) > most else ""
            notes.append(said.format(n=len(items)) + ", ".join(items[:most]) + more)
    return notes


def _other_targets(framework: Framework, platform: Platform, root: Path) -> list[str]:
    """A note on the folders left out because their name says they hold another target
    (`scan.OTHER_TARGET`), each with the screens found in it. Each folder is read by itself,
    only to be counted, so a screen whose base class is outside it is not counted there."""
    if not root.is_dir():
        return []
    exts = {e for reader in registry.readers_for(framework, platform)
            for e in reader.code_exts}
    counts: list[tuple[str, int]] = []
    for folder in scan.other_target_folders(root):    # never a linked folder
        if scan.source_files(folder, exts):
            names = {s.name for reader in registry.readers_for(framework, platform)
                     for s in reader.screens(folder, [])}       # fresh readers each time
            counts.append((folder.name, len(names)))
    if not counts:
        return []
    return [f"{len(counts)} folders of other targets (a watch, TV or car app, a widget, an "
            "App Clip, an extension) are left out of the phone app's count, with the "
            "screens found in each when read alone: "
            + ", ".join(f"{name} {n}" for name, n in counts)]


def _read(readers: list[ToolkitReader], root: Path, notes: list[str],
          ) -> tuple[list[SourceScreen], list[SourcePath], str]:
    """Every reader's screens (the first reader to name a screen keeps it), paths and the
    app's start screen."""
    found = [(r, r.screens(root, notes)) for r in readers]
    screens: list[SourceScreen] = []
    for _, mine in found:
        known = {s.name for s in screens}
        screens += [s for s in mine if s.name not in known]
    paths: list[SourcePath] = []
    start = ""
    for reader, mine in found:
        words = reader.texts(root, mine)
        for s in mine:
            if words.get(s.name):
                s.texts = words[s.name]
        paths += reader.paths(root, mine, screens)
        own_start = reader.start(root, screens)
        if not start:                  # the first reader that finds a start names it
            start = own_start
        elif own_start and own_start != start:
            paths.append(SourcePath(start, own_start, [START_PATH]))   # the host opens it
    same: dict[str, str] = {}
    for reader, _ in found:
        same.update(reader.same_screens(root, screens))
    return _as_one(same, screens, paths, start) if same else (screens, paths, start)


def _as_one(same: dict[str, str], screens: list[SourceScreen], paths: list[SourcePath],
            start: str) -> tuple[list[SourceScreen], list[SourcePath], str]:
    """Count each screen in `same` (the name to drop -> the name to keep) as the one it is
    the same page as: its paths become that screen's, a path between the two is no path,
    and its own words are kept when the other has none."""
    by_name = {s.name: s for s in screens}
    for dropped, kept in same.items():
        by_name[kept].texts = by_name[kept].texts or by_name[dropped].texts
    merged: dict[tuple[str, str], SourcePath] = {}
    for p in paths:
        p.src, p.dst = same.get(p.src, p.src), same.get(p.dst, p.dst)
        if p.src == p.dst:
            continue
        known = merged.setdefault((p.src, p.dst), p)
        known.sites += [site for site in p.sites if site not in known.sites]
    starts = dict.fromkeys(same.get(name, name) for name in start.split(","))
    return ([s for s in screens if s.name not in same], list(merged.values()),
            ",".join(starts))
