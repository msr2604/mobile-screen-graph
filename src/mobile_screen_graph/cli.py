"""The `screen-graph` command: count the screens and paths in an app's source code.

    screen-graph ~/code/app --platform android --framework native
    screen-graph wikimedia/apps-android-wikipedia --json graph.json --dot graph.dot

A source that is not a folder is a git address (`owner/name` on GitHub, or any URL git
takes); it is cloned once into the cache folder and read from there.

Exit codes: 0 when screens were found, 1 when none were, 2 when the source, an option or
an output file is wrong (the message says which).
"""

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

from mobile_screen_graph import __version__
from mobile_screen_graph.analyzer import analyze
from mobile_screen_graph.checkout import SHORT_RX, commit_of, ensure_checkout, mask
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import App, Framework, Platform, ScopeRule
from mobile_screen_graph.model import Certainty, Scope, SourceMap

CACHE = Path("~/.cache/mobile-screen-graph")
EPILOG = ("exit codes: 0 screens found, 1 no screens found, 2 a bad source, option or "
          "output file. Clones are kept in the cache folder until you delete it.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="screen-graph",
        description="Count a mobile app's screens and the paths between them from its source.",
        epilog=EPILOG)
    parser.add_argument("source", help="the app's source: a folder, or a git address "
                        "(owner/name on GitHub, or a URL)")
    parser.add_argument("--platform", choices=[p.value for p in Platform], default=None,
                        help="which app to read (default: android, or ios when the folder "
                        "has no Android app but has an iOS one)")
    parser.add_argument("--framework", default=None,
                        help="how the screens are built: " + ", ".join(f.value for f in Framework)
                        + " (default: flutter or react-native when the folder says so, "
                        "else native)")
    parser.add_argument("--subdir", default="", help="where the app sits inside the folder")
    parser.add_argument("--json", type=Path, metavar="FILE", help="write the whole graph as JSON")
    parser.add_argument("--dot", type=Path, metavar="FILE",
                        help="write the graph for Graphviz (dot -Tsvg FILE > graph.svg)")
    parser.add_argument("--cache", type=Path, default=CACHE, metavar="FOLDER",
                        help=f"where git addresses are cloned (default {CACHE})")
    parser.add_argument("--update", action="store_true",
                        help="move a clone made earlier to the newest commit first "
                        "(otherwise it is read as it was cloned)")
    parser.add_argument("--rule", action="append", default=[], metavar="SCOPE:PATTERN",
                        help="set the scope of screens and paths whose name matches PATTERN "
                        "(a regular expression; a path's name is 'From -> To'), over the "
                        "built-in rules. SCOPE is one of: " + ", ".join(s.value for s in Scope)
                        + ". Repeat it for more rules; the first match wins. Example: "
                        "--rule in:SuccessStories")
    parser.add_argument("--version", action="version", version=f"screen-graph {__version__}")
    args = parser.parse_args(argv)
    try:
        for out in (args.json, args.dot):       # find a bad output path before the work
            if out is not None and not out.expanduser().parent.is_dir():
                raise SetupError(f"cannot write {out}: no folder {out.parent}")
        folder = source_folder(args.source, args.cache.expanduser(), args.update)
        code = folder / args.subdir if args.subdir else folder
        framework = args.framework
        if framework is None:
            framework, why = guess_framework(code)
            if why:
                print(f"screen-graph: reading it as {framework} ({why}); give --framework "
                      "to read it another way", file=sys.stderr)
        app = App(folder.resolve().name, Framework.parse(framework, "--framework", "app"),
                  source_subdir=args.subdir, scope_rule=rules(args.rule))
        platform = Platform(args.platform) if args.platform else guess_platform(code, folder)
        graph = analyze(app, platform, folder, commit_of(folder))
    except SetupError as err:
        print(f"screen-graph: {err}", file=sys.stderr)
        return 2
    print(summary_text(graph))
    try:
        if args.json:
            args.json.expanduser().write_text(json.dumps(graph.to_dict(), indent=1) + "\n",
                                              encoding="utf-8")
        if args.dot:
            args.dot.expanduser().write_text(to_dot(graph), encoding="utf-8")
    except OSError as err:
        print(f"screen-graph: cannot write the graph: {err}", file=sys.stderr)
        return 2
    if not graph.screens:
        print(f"screen-graph: no {platform.value} screens found in {folder}. Check "
              "--platform, --framework and --subdir.", file=sys.stderr)
        return 1
    return 0


def rules(given: list[str]) -> tuple[ScopeRule, ...]:
    """`--rule SCOPE:PATTERN` options as scope rules. A bad scope or pattern is refused
    when the rules are applied, with the rule named."""
    out = []
    for rule in given:
        scope, _, pattern = rule.partition(":")
        if not pattern:
            raise SetupError(f"--rule {rule!r}: write it as SCOPE:PATTERN, e.g. in:SuccessStories")
        out.append(ScopeRule(pattern, scope.strip(), "given with --rule"))
    return tuple(out)


_NOT_APP = {".git", "node_modules", "build", "Pods", ".gradle", "DerivedData", ".build",
            "Carthage", ".dart_tool", ".venv"}


def guess_framework(folder: Path) -> tuple[str, str]:
    """(framework, why) from the files at the top of the app's folder: Flutter when its
    pubspec.yaml uses Flutter, React Native when its package.json needs react-native or
    expo, else native (with no why: that is the default)."""
    pubspec = folder / "pubspec.yaml"
    if pubspec.is_file() and re.search(r"(?m)^\s+(?:sdk:\s*)?flutter\b",
                                       _text(pubspec)):
        return Framework.FLUTTER.value, "its pubspec.yaml uses Flutter"
    package = folder / "package.json"
    if package.is_file():
        try:
            data = json.loads(_text(package))
        except ValueError:
            data = {}
        needs = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})} \
            if isinstance(data, dict) else {}
        for name in ("react-native", "expo"):
            if name in needs:
                return Framework.REACT_NATIVE.value, f"its package.json needs {name}"
    return Framework.NATIVE.value, ""


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def guess_platform(folder: Path, top: Path | None = None) -> Platform:
    """Android, unless the folder holds no Android app (no AndroidManifest.xml) but does
    hold an iOS one (an Xcode project or Swift package). With --subdir, the Xcode project
    usually sits above the app's folder (`top`), so the folders up to `top` count too."""
    if top is not None and folder != top and not _has_android(folder):
        above = folder
        while above.resolve().is_relative_to(top.resolve()):
            if _ios_marks(above):
                return Platform.IOS
            if above.resolve() == top.resolve():
                break
            above = above.parent
    ios = False
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in _NOT_APP and not d.endswith(".xcodeproj")]
        if "AndroidManifest.xml" in files:
            return Platform.ANDROID
        ios = ios or _ios_marks(Path(here))
    return Platform.IOS if ios else Platform.ANDROID


def _ios_marks(folder: Path) -> bool:
    try:
        names = os.listdir(folder)
    except OSError:
        return False
    return "Package.swift" in names or any(
        d.endswith((".xcodeproj", ".xcworkspace")) for d in names)


def _has_android(folder: Path) -> bool:
    for _, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in _NOT_APP]
        if "AndroidManifest.xml" in files:
            return True
    return False


def source_folder(source: str, cache: Path, update: bool = False) -> Path:
    """The folder to read: `source` itself when it is one, else a clone of it in `cache`."""
    folder = Path(source).expanduser()
    if folder.is_dir():
        return folder
    if folder.exists():
        raise SetupError(f"{source} is not a folder")
    first = Path(source).parts[0] if SHORT_RX.match(source) else ""
    if first and Path(first).is_dir():          # "app/src" mistyped, not a GitHub repository
        raise SetupError(f"there is no folder {source} (there is a folder {first}). For the "
                         f"GitHub repository, write https://github.com/{source}")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", mask(source).removesuffix(".git")).strip("_.")
    print(f"getting {mask(source)} into {cache / name} ...", file=sys.stderr)
    return ensure_checkout(source, cache / name, update=update)


def summary_text(graph: SourceMap) -> str:
    s = graph.summary()
    lines = [f"{s['screens']} screens ({s['screens_in_scope']} in scope), "
             f"{s['paths']} paths ({s['paths_in_scope']} in scope)",
             f"start: {graph.start or 'not found'}"]
    if graph.commit:
        lines.append(f"read at commit {graph.commit}")
    out = {k.removeprefix("screens_").replace("_", " "): v for k, v in s.items()
           if k.startswith("screens_") and k != "screens_in_scope" and v}
    if out:
        lines.append("out of scope: " + ", ".join(f"{n} {k}" for k, n in out.items()))
    sure = graph.certainty_counts()
    lines.append(f"how sure: {sure['call']} paths are navigation calls, "
                 f"{sure['reference']} only name the screen")
    for label, values in (("opened by", [p.trigger for p in graph.paths]),
                          ("opens as", [p.how for p in graph.paths])):
        counts = Counter(v for v in values if v)
        if counts:
            lines.append(f"{label}: " + ", ".join(f"{n} {k}" for k, n in counts.most_common()))
    lines += [f"note: {note}" for note in graph.notes]
    return "\n".join(lines)


def to_dot(graph: SourceMap) -> str:
    """The graph in Graphviz's language: screens in scope solid, the rest dashed and grey;
    a path that only names its screen dotted, and each path labelled with how it opens."""
    def q(name: str) -> str:
        return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = [f"digraph {q(graph.app)} {{", "  rankdir=LR;", "  node [shape=box];"]
    starts = set(graph.start.split(",")) if graph.start else set()
    for s in graph.screens:
        style = [] if s.scope is Scope.IN else ["style=dashed", "color=grey", "fontcolor=grey"]
        if s.name in starts:
            style.append("penwidth=2")
        lines.append(f"  {q(s.name)}" + (f" [{', '.join(style)}];" if style else ";"))
    for p in graph.paths:
        style = [] if p.scope is Scope.IN else ["style=dashed", "color=grey"]
        if p.scope is Scope.IN and p.certainty is Certainty.REFERENCE:
            style.append("style=dotted")
        if p.how:
            style.append(f"label={q(p.how)}")
        lines.append(f"  {q(p.src)} -> {q(p.dst)}" + (f" [{', '.join(style)}];" if style else ";"))
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
