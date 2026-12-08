"""The `screen-graph` command: count the screens and paths in an app's source code.

    screen-graph ~/code/app --platform android --framework native
    screen-graph wikimedia/apps-android-wikipedia --json graph.json --dot graph.dot

A source that is not a folder is a git address (`owner/name` on GitHub, or any URL git
takes); it is cloned once into the cache folder and read from there.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from mobile_screen_graph import __version__
from mobile_screen_graph.analyzer import analyze
from mobile_screen_graph.checkout import commit_of, ensure_checkout, mask
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import App, Framework, Platform
from mobile_screen_graph.model import Scope, SourceMap

CACHE = Path("~/.cache/mobile-screen-graph")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="screen-graph",
        description="Count a mobile app's screens and the paths between them from its source.")
    parser.add_argument("source", help="the app's source: a folder, or a git address "
                        "(owner/name on GitHub, or a URL)")
    parser.add_argument("--platform", choices=[p.value for p in Platform], default="android")
    parser.add_argument("--framework", default="native",
                        help="how the screens are built: " + ", ".join(f.value for f in Framework))
    parser.add_argument("--subdir", default="", help="where the app sits inside the folder")
    parser.add_argument("--json", type=Path, metavar="FILE", help="write the whole graph as JSON")
    parser.add_argument("--dot", type=Path, metavar="FILE",
                        help="write the graph for Graphviz (dot -Tsvg FILE > graph.svg)")
    parser.add_argument("--cache", type=Path, default=CACHE, metavar="FOLDER",
                        help=f"where git addresses are cloned (default {CACHE})")
    parser.add_argument("--version", action="version", version=f"screen-graph {__version__}")
    args = parser.parse_args(argv)
    try:
        folder = source_folder(args.source, args.cache.expanduser())
        app = App(folder.resolve().name, Framework.parse(args.framework, "--framework", "app"),
                  source_subdir=args.subdir)
        graph = analyze(app, Platform(args.platform), folder, commit_of(folder))
    except SetupError as err:
        print(f"screen-graph: {err}", file=sys.stderr)
        return 2
    print(summary_text(graph))
    if args.json:
        args.json.write_text(json.dumps(graph.to_dict(), indent=1) + "\n", encoding="utf-8")
    if args.dot:
        args.dot.write_text(to_dot(graph), encoding="utf-8")
    return 0


def source_folder(source: str, cache: Path) -> Path:
    """The folder to read: `source` itself when it is one, else a clone of it in `cache`."""
    folder = Path(source).expanduser()
    if folder.is_dir():
        return folder
    if folder.exists():
        raise SetupError(f"{source} is not a folder")
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", mask(source).removesuffix(".git")).strip("_.")
    print(f"getting {mask(source)} ...", file=sys.stderr)
    return ensure_checkout(source, cache / name)


def summary_text(graph: SourceMap) -> str:
    s = graph.summary()
    lines = [f"{s['screens']} screens ({s['screens_in_scope']} in scope), "
             f"{s['paths']} paths ({s['paths_in_scope']} in scope)",
             f"start: {graph.start or 'not found'}"]
    out = {k.removeprefix("screens_").replace("_", " "): v for k, v in s.items()
           if k.startswith("screens_") and k != "screens_in_scope" and v}
    if out:
        lines.append("out of scope: " + ", ".join(f"{n} {k}" for k, n in out.items()))
    lines += [f"note: {note}" for note in graph.notes]
    return "\n".join(lines)


def to_dot(graph: SourceMap) -> str:
    """The graph in Graphviz's language: screens in scope solid, the rest dashed and grey."""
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
        dashed = "" if p.scope is Scope.IN else " [style=dashed, color=grey]"
        lines.append(f"  {q(p.src)} -> {q(p.dst)}{dashed};")
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
