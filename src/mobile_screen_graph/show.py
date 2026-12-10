"""A screen graph, written out for a person: the counts, the screens and the paths as
plain text, and the graph as a picture for Graphviz or Mermaid. Coverage too.
"""

from collections import Counter
from collections.abc import Sequence

from mobile_screen_graph.coverage import Coverage
from mobile_screen_graph.model import Certainty, Scope, SourceMap, SourcePath, SourceScreen

ROWS = 25                # the rows of a list shown before "...and N more"
MERMAID_SCREENS = 80     # a larger picture is not one a person can read (or GitHub draw)
MERMAID_PATHS = 200


def summary_text(graph: SourceMap) -> str:
    """The counts, the start screen and the notes."""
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


def _in_scope_first[T: (SourceScreen, SourcePath)](items: Sequence[T]) -> list[T]:
    return sorted(items, key=lambda item: item.scope is not Scope.IN)     # a stable sort


def _table(rows: Sequence[tuple[str, ...]], most: int | None) -> list[str]:
    """`rows` in columns of one width each; past `most` rows, a line that says how many
    more there are."""
    shown = rows if most is None else rows[:most]
    widths = [max(len(row[i]) for row in shown) for i in range(len(shown[0]))] if shown else []
    lines = ["  " + "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)
                              ).rstrip() for row in shown]
    if len(rows) > len(shown):
        lines.append(f"  ...and {len(rows) - len(shown)} more (use --all)")
    return lines


def listing_text(graph: SourceMap, most: int | None = ROWS) -> str:
    """The screens (name, kind, file:line, scope) and the paths (from -> to, how sure, and
    its scope when it is out), those in scope first. `most`: the rows shown of each; None
    for all."""
    screens = [(s.name, s.kind, f"{s.file}:{s.line}", s.scope.value)
               for s in _in_scope_first(graph.screens)]
    paths = [(f"{p.src} -> {p.dst}", p.certainty.value,
              "" if p.scope is Scope.IN else f"out: {p.scope.value}")
             for p in _in_scope_first(graph.paths)]
    return "\n".join([f"screens ({len(screens)}): name, kind, file:line, scope",
                      *_table(screens, most),
                      f"paths ({len(paths)}): from -> to, how sure",
                      *_table(paths, most)])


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


_MERMAID_CODES = {"#": "#35;", '"': "#quot;", "<": "#lt;", ">": "#gt;", "&": "#amp;",
                  "`": "#96;", "|": "#124;", "%": "#37;", "\n": " ", "\r": " "}


def _label(text: str) -> str:
    """`text` as a quoted Mermaid label: nothing in it can end the label or be read as
    Mermaid, HTML or Markdown."""
    return '"' + "".join(_MERMAID_CODES.get(ch, ch) for ch in text) + '"'


def to_mermaid(graph: SourceMap, capped: bool = True) -> tuple[str, str]:
    """The graph as a Mermaid flowchart (GitHub and many editors draw it from a
    ```mermaid block), and a line saying what was left out when it is `capped` ("" when
    nothing was). Screens in scope are solid, the rest dashed and grey; the start screen
    has a thick border; a path that only names its screen is dotted; each path is labelled
    with how it opens. A capped picture keeps the screens and paths in scope first."""
    screens = _in_scope_first(graph.screens)
    paths = _in_scope_first(graph.paths)
    if capped:
        screens = screens[:MERMAID_SCREENS]
    ids = {s.name: f"s{i}" for i, s in enumerate(screens)}
    drawn = [p for p in paths if p.src in ids and p.dst in ids]
    if capped:
        drawn = drawn[:MERMAID_PATHS]
    left = ""
    if len(screens) < len(graph.screens) or len(drawn) < len(graph.paths):
        left = (f"the picture shows {len(screens)} of {len(graph.screens)} screens and "
                f"{len(drawn)} of {len(graph.paths)} paths, those in scope first"
                + (" (use --all for every one)" if capped else ""))
    starts = set(graph.start.split(",")) if graph.start else set()
    lines = ["flowchart LR"] + ([f"  %% {left}"] if left else [])
    for s in screens:
        kinds = [k for k, on in (("out", s.scope is not Scope.IN), ("start", s.name in starts))
                 if on]
        lines.append(f"  {ids[s.name]}[{_label(s.name)}]"
                     + (f":::{kinds[0]}" if kinds else ""))
        lines += [f"  class {ids[s.name]} {kind}" for kind in kinds[1:]]
    grey = []
    for i, p in enumerate(drawn):
        dotted = p.scope is not Scope.IN or p.certainty is Certainty.REFERENCE
        arrow = "-.->" if dotted else "-->"
        lines.append(f"  {ids[p.src]} {arrow}" + (f"|{_label(p.how)}|" if p.how else "")
                     + f" {ids[p.dst]}")
        if p.scope is not Scope.IN:
            grey.append(str(i))
    lines += ["  classDef out stroke-dasharray:4 4,color:#888,stroke:#888",
              "  classDef start stroke-width:3px"]
    if grey:
        lines.append(f"  linkStyle {','.join(grey)} stroke:#888")
    return "\n".join(lines) + "\n", left


def _names(label: str, names: list[str], most: int | None) -> list[str]:
    if not names:
        return []
    shown = names if most is None else names[:most]
    more = f" ...and {len(names) - len(shown)} more (use --all)" if len(names) > len(shown) else ""
    return [f"{label} ({len(names)}): " + ", ".join(shown) + more]


def coverage_text(c: Coverage, most: int | None = ROWS) -> str:
    """Coverage as a person reads it: the two shares, then who was reached and missed."""
    lines = [f"screens: {c.screens_reached} of {c.screens_in_scope} in scope reached "
             f"({c.screen_share:.0%})",
             f"paths: {c.paths_covered} of {c.paths_in_scope} in scope covered "
             f"({c.path_share:.0%})",
             f"walks: {c.walks}"]
    for label, names in (("reached", c.reached), ("missed", c.missed),
                         ("covered paths", c.covered_paths),
                         ("reached but out of scope", c.out_of_scope_reached),
                         ("reached but not in the graph", c.unknown_reached)):
        lines += _names(label, names, most)
    return "\n".join(lines)
