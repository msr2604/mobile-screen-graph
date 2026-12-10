"""How much of an app a test reached, against its screen graph.

The input is plain: for each walk through the app, the screens that were showing at each
step, by name (`Step`). The same rules whoever watched the app:

- A screen is *reached* when it was showing at any step.
- A path A -> B is *covered* when B came on screen right after a step where A was
  showing, or when B appeared inside A at the same step (A hosts B: an activity and its
  fragment). A step lists the outermost screen first, and only a screen listed before
  another hosts it. Reopening the app starts over: the screen it opens on was not reached
  from the one before.
- Several walks of one app are covered together: a screen any walk reached is reached,
  and so is a path. Each walk starts over, so no path runs from the end of one walk into
  the start of the next.

Only in-scope screens and paths count: the rest are left out of both the top and the
bottom of each share. A screen that was reached but is out of scope, or is not in the
graph at all (built in a way the source reader cannot read), is listed, not counted.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field
from typing import Any, NamedTuple

from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.model import Scope, SourceMap


class Step(NamedTuple):
    """What was showing at one step of a walk."""

    screens: tuple[str, ...]     # the screens in front, outermost first
    reopened: bool = False       # the app had just been (re)opened: nothing led here


@dataclass(slots=True)
class Coverage:
    screens_in_scope: int = 0
    screens_reached: int = 0
    paths_in_scope: int = 0
    paths_covered: int = 0
    reached: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    covered_paths: list[str] = field(default_factory=list)       # "From -> To"
    out_of_scope_reached: list[str] = field(default_factory=list)
    unknown_reached: list[str] = field(default_factory=list)     # not in the graph
    walks: int = 1               # how many walks this is of, all together

    @property
    def screen_share(self) -> float:
        return self.screens_reached / self.screens_in_scope if self.screens_in_scope else 0.0

    @property
    def path_share(self) -> float:
        return self.paths_covered / self.paths_in_scope if self.paths_in_scope else 0.0

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "screen_share": round(self.screen_share, 4),
                "path_share": round(self.path_share, 4)}


def cover(graph: SourceMap, walks: Iterable[Iterable[Step | Mapping[str, Any]]]) -> Coverage:
    """Coverage of `graph` by several walks of the same app, all together. `walks`: what
    was showing at each step of each walk, in order; a step is a `Step`, or written plainly
    as `{"screens": ["Main", "Home"], "reopened": False}`. A walk that saw nothing still
    counts as a walk."""
    read = walks_from(list(map(list, walks)))
    coverage = measure(graph, _one_after_another(read))
    coverage.walks = len(read)
    return coverage


def walks_from(raw: object, where: str = "the walks") -> list[list[Step]]:
    """Walks written as plain data (a list of walks, each a list of steps, each step
    `{"screens": [names, outermost first], "reopened": false}`), checked. `where` names
    the data in the error when its shape is wrong."""
    if not isinstance(raw, list):
        raise SetupError(f"{where}: must be a list of walks, each a list of steps")
    walks = []
    for w, walk in enumerate(raw, 1):
        if not isinstance(walk, list):
            raise SetupError(f"{where}: walk {w} must be a list of steps")
        walks.append([_step(step, f"{where}: walk {w}, step {s}")
                      for s, step in enumerate(walk, 1)])
    return walks


def _step(raw: object, where: str) -> Step:
    if isinstance(raw, Step):
        return raw
    if not isinstance(raw, Mapping):
        raise SetupError(f'{where} must be written as {{"screens": [...]}}')
    screens = raw.get("screens", [])
    if not isinstance(screens, list | tuple) or not all(isinstance(n, str) for n in screens):
        raise SetupError(f'{where}: "screens" must be a list of screen names')
    reopened = raw.get("reopened", False)
    if not isinstance(reopened, bool):
        raise SetupError(f'{where}: "reopened" must be true or false')
    return Step(tuple(screens), reopened)


def _one_after_another(walks: Iterable[Iterable[Step]]) -> Iterator[Step]:
    for walk in walks:
        for position, step in enumerate(walk):
            # every walk starts the app afresh: nothing in the walk before led to its start
            yield step._replace(reopened=True) if position == 0 else step


def measure(graph: SourceMap, steps: Iterable[Step]) -> Coverage:
    """Coverage of `graph` by one walk: `steps` is what was showing at each step, in
    order."""
    in_scope = {s.name for s in graph.screens if s.scope is Scope.IN}
    known = {s.name: s.scope for s in graph.screens}
    paths = {(p.src, p.dst) for p in graph.paths if p.scope is Scope.IN}
    seen: set[str] = set()
    covered: set[tuple[str, str]] = set()
    before: set[str] = set()
    for showing, reopened in steps:
        if reopened:
            before = set()               # reopening the app is not a path from the last screen
        now = set(showing)
        for position, new in enumerate(showing):
            if new in before:
                continue
            # from a screen that was showing before the step, or from a screen that hosts
            # the new one (`showing` lists the outermost screen first)
            origins = (before | set(showing[:position])) - {new}
            covered |= {(old, new) for old in origins if (old, new) in paths}
        seen |= now
        before = now
    reached = sorted(seen & in_scope)
    return Coverage(
        screens_in_scope=len(in_scope), screens_reached=len(reached),
        paths_in_scope=len(paths), paths_covered=len(covered),
        reached=reached, missed=sorted(in_scope - seen),
        covered_paths=sorted(f"{a} -> {b}" for a, b in covered),
        out_of_scope_reached=sorted(n for n in seen if n in known and known[n] is not Scope.IN),
        unknown_reached=sorted(n for n in seen if n not in known))
