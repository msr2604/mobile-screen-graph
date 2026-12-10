"""The `mobile-screen-graph` command (`screen-graph` for short): list an app's screens
and the paths between them from its source code, and say how much of them a test reached.

    mobile-screen-graph ~/code/app
    mobile-screen-graph wikimedia/apps-android-wikipedia --json graph.json --mermaid graph.mmd
    mobile-screen-graph cover ~/code/app --seen seen.json

A source that is not a folder is a git address (`owner/name` on GitHub, or any URL git
takes); it is cloned once into the cache folder and read from there.

Exit codes: 0 when screens were found, 1 when none were, 2 when the source, an option, an
input file or an output file is wrong (the message says which).
"""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from mobile_screen_graph import __version__, detect, show
from mobile_screen_graph.analyzer import analyze
from mobile_screen_graph.checkout import SHORT_RX, commit_of, ensure_checkout, mask
from mobile_screen_graph.coverage import cover, walks_from
from mobile_screen_graph.detect import guess_framework, guess_platform
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import App, Framework, Platform, ScopeRule
from mobile_screen_graph.model import Scope, SourceMap

__all__ = ["guess_framework", "guess_platform", "main", "rules", "source_folder"]

CACHE = Path("~/.cache/mobile-screen-graph")
EPILOG = ("exit codes: 0 screens found, 1 no screens found, 2 a bad source, option, input "
          "or output file. Clones are kept in the cache folder until you delete it. "
          "To measure coverage: %(prog)s cover --help")
COVER = "cover"          # the first word that asks for coverage instead of the graph
STDOUT = Path("-")       # an output "file" that means: print it


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    return _cover_main(argv[1:]) if argv[:1] == [COVER] else _graph_main(argv)


# ---- the graph -----------------------------------------------------------------------
def _graph_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=_prog(),
        description="List a mobile app's screens and the paths between them from its "
                    "source: the counts, then the screens and the paths.",
        epilog=EPILOG)
    _source_options(parser, "the app's source: a folder, or a git address (owner/name on "
                    "GitHub, or a URL). A folder named 'cover' is written ./cover")
    parser.add_argument("--json", type=Path, metavar="FILE",
                        help="write the whole graph as JSON (- prints it instead of the lists)")
    parser.add_argument("--dot", type=Path, metavar="FILE",
                        help="write the graph for Graphviz (dot -Tsvg FILE > graph.svg; "
                        "- prints it instead of the lists)")
    parser.add_argument("--mermaid", type=Path, metavar="FILE",
                        help="write the graph as a Mermaid flowchart, to paste into GitHub "
                        "or a document (- prints it instead of the lists)")
    parser.add_argument("--all", action="store_true",
                        help="list every screen and path, and draw every one in the Mermaid "
                        f"picture (default: the first {show.ROWS} of each list, "
                        f"{show.MERMAID_SCREENS} screens in the picture)")
    args = parser.parse_args(argv)
    prog = parser.prog
    outputs = {"--json": args.json, "--dot": args.dot, "--mermaid": args.mermaid}
    try:
        printed = _check_outputs(outputs)
        graphs, looked_for = _graphs(args, prog)
        if len(graphs) > 1 and printed:
            raise SetupError(f"found both an Android and an iOS app: give --platform to "
                             f"print one with {printed} -")
    except SetupError as err:
        print(f"{prog}: {err}", file=sys.stderr)
        return 2
    text = "\n\n".join(
        (f"== {Platform(g.platform).label} ==\n" if len(graphs) > 1 else "")
        + show.summary_text(g)
        + ("\n" + show.listing_text(g, None if args.all else show.ROWS) if g.screens else "")
        for g in graphs)
    print(text, file=sys.stderr if printed else sys.stdout)
    try:
        for graph in graphs:
            _write(graph, args, platform_in_name=len(graphs) > 1, prog=prog)
    except OSError as err:
        print(f"{prog}: cannot write the graph: {err}", file=sys.stderr)
        return 2
    if not any(g.screens for g in graphs):
        print(f"{prog}: no screens found in {args.source}. Looked for {looked_for}. Check "
              "--platform, --framework and --subdir.", file=sys.stderr)
        return 1
    return 0


def _prog() -> str:
    """The command as it was typed, for the help and the messages: `mobile-screen-graph`,
    `screen-graph`, or `python -m mobile_screen_graph`."""
    name = argparse.ArgumentParser().prog
    return "python -m mobile_screen_graph" if name == "__main__.py" else name


def _check_outputs(outputs: dict[str, Path | None]) -> str:
    """Find a bad output path before the work. Gives the option whose output is printed
    (`-`), or ""; only one can be."""
    printed = [option for option, out in outputs.items() if out == STDOUT]
    if len(printed) > 1:
        raise SetupError(f"only one of {' and '.join(printed)} can be printed (-); give "
                         "the other a file")
    for out in outputs.values():
        if out is not None and out != STDOUT and not out.expanduser().parent.is_dir():
            raise SetupError(f"cannot write {out}: no folder {out.parent}")
    return printed[0] if printed else ""


def _write(graph: SourceMap, args: argparse.Namespace, platform_in_name: bool,
           prog: str) -> None:
    """Write (or print) the outputs asked for. With two graphs, each file has its
    platform in its name: graph.json becomes graph.android.json and graph.ios.json."""
    def put(out: Path | None, text: str) -> None:
        if out is None:
            return
        if out == STDOUT:
            sys.stdout.write(text)
            return
        out = out.expanduser()
        if platform_in_name:
            out = out.with_name(f"{out.stem}.{graph.platform}{out.suffix}")
            print(f"{prog}: wrote {out}", file=sys.stderr)
        out.write_text(text, encoding="utf-8")

    put(args.json, json.dumps(graph.to_dict(), indent=1) + "\n")
    put(args.dot, show.to_dot(graph))
    if args.mermaid is not None:
        text, left = show.to_mermaid(graph, capped=not args.all)
        put(args.mermaid, text)
        if left:
            print(f"{prog}: {left}", file=sys.stderr)


# ---- reading the source --------------------------------------------------------------
def _source_options(parser: argparse.ArgumentParser, source_help: str,
                    optional: bool = False) -> None:
    parser.add_argument("source", nargs="?" if optional else None, help=source_help)
    parser.add_argument("--platform", choices=[p.value for p in Platform], default=None,
                        help="which app to read (default: the one the folder has screens "
                        "for; both, each under its heading, when it has both)")
    parser.add_argument("--framework", default=None,
                        help="how the screens are built: " + ", ".join(f.value for f in Framework)
                        + " (default: flutter or react-native when the folder says so, "
                        "else native)")
    parser.add_argument("--subdir", default="", help="where the app sits inside the folder")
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
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")


def _graphs(args: argparse.Namespace, prog: str) -> tuple[list[SourceMap], str]:
    """The source read into one graph for each platform it has screens for (the one
    platform asked for, when one is), and what was looked for, in words. With no screens
    at all, the first platform's empty graph, so the counts and the files still say what
    was read."""
    folder = source_folder(args.source, args.cache.expanduser(), args.update)
    code = folder / args.subdir if args.subdir else folder
    framework = args.framework
    guessed_native = ""
    if framework is None:
        framework, why = guess_framework(code)
        if why:
            print(f"{prog}: reading it as {framework} ({why}); give --framework "
                  "to read it another way", file=sys.stderr)
        else:
            guessed_native = (", as native code: no pubspec.yaml that uses Flutter and no "
                              "package.json that needs react-native or expo is at the top "
                              "of the app's folder")
    parsed = Framework.parse(framework, "--framework", "app")
    app = App(folder.resolve().name, parsed, source_subdir=args.subdir,
              scope_rule=rules(args.rule))
    wanted = ([Platform(args.platform)] if args.platform
              else detect.platforms(parsed, code, folder))
    commit = commit_of(folder)
    graphs = [analyze(app, platform, folder, commit) for platform in wanted]
    found = [g for g in graphs if g.screens]
    if not args.platform and found and found[0].platform != Platform.ANDROID.value:
        print(f"{prog}: reading the {Platform(found[0].platform).label} app (no Android "
              "screens here)", file=sys.stderr)
    return found or graphs[:1], detect.looked_for(parsed, wanted) + guessed_native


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


# ---- coverage ------------------------------------------------------------------------
def _cover_main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog=f"{_prog()} {COVER}",
        description="Say how much of an app's screen graph a test reached: the share of "
                    "its in-scope screens and paths, and which were missed. The graph is "
                    "read from the source, or from a graph saved earlier with --json.",
        epilog="SEEN.json is a list of walks; a walk is a list of steps; a step is "
               '{"screens": ["Main", "Home"], "reopened": false}: the screens showing at '
               "that step, outermost first, and whether the app had just been reopened "
               "(then no path is counted from the screen before). Exit codes: 0 measured, "
               "1 the graph has no screens, 2 a bad source, option or file.")
    _source_options(parser, "the app's source: a folder or a git address (not needed "
                    "with --graph)", optional=True)
    parser.add_argument("--seen", type=Path, required=True, metavar="SEEN.json",
                        help="what was showing at each step of each walk")
    parser.add_argument("--graph", type=Path, metavar="GRAPH.json",
                        help="a graph saved earlier with --json, instead of reading the source")
    parser.add_argument("--json", type=Path, metavar="FILE",
                        help="write the coverage as JSON (- prints it instead of the text)")
    parser.add_argument("--all", action="store_true",
                        help=f"name every screen and path (default: the first {show.ROWS} "
                        "of each list)")
    args = parser.parse_args(argv)
    prog = parser.prog
    try:
        _check_outputs({"--json": args.json})
        walks = walks_from(_json_file(args.seen), str(args.seen))
        graph = _cover_graph(args, prog)
    except SetupError as err:
        print(f"{prog}: {err}", file=sys.stderr)
        return 2
    result = cover(graph, walks)
    text = show.coverage_text(result, None if args.all else show.ROWS)
    print(text, file=sys.stderr if args.json == STDOUT else sys.stdout)
    if args.json is not None:
        saved = json.dumps(result.to_dict(), indent=1) + "\n"
        try:
            if args.json == STDOUT:
                sys.stdout.write(saved)
            else:
                args.json.expanduser().write_text(saved, encoding="utf-8")
        except OSError as err:
            print(f"{prog}: cannot write the coverage: {err}", file=sys.stderr)
            return 2
    if not graph.screens:
        print(f"{prog}: the graph has no screens, so nothing can be covered",
              file=sys.stderr)
        return 1
    return 0


def _cover_graph(args: argparse.Namespace, prog: str) -> SourceMap:
    """The graph to measure against: the saved one, or the source read now."""
    if (args.graph is None) == (args.source is None):
        raise SetupError("give the app's source or --graph GRAPH.json (one of the two)")
    if args.graph is not None:
        try:
            return SourceMap.from_dict(_json_file(args.graph))
        except (KeyError, TypeError, ValueError, AttributeError) as err:
            raise SetupError(f"{args.graph} is not a graph written by --json "
                             f"({type(err).__name__}: {err})") from None
    graphs, _ = _graphs(args, prog)
    if len(graphs) > 1:
        raise SetupError("found both an Android and an iOS app: give --platform to say "
                         "which one the walks are of")
    return graphs[0]


def _json_file(path: Path) -> Any:
    try:
        return json.loads(path.expanduser().read_text(encoding="utf-8"))
    except OSError as err:
        raise SetupError(f"cannot read {path}: {err.strerror or err}") from None
    except ValueError as err:
        raise SetupError(f"{path} is not JSON: {err}") from None


if __name__ == "__main__":
    sys.exit(main())
