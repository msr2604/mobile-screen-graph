"""What source analysis produces: the app's screens and the paths between them."""

from dataclasses import asdict, dataclass, field, fields
from enum import StrEnum
from typing import Any


class Scope(StrEnum):
    IN = "in"                  # a signed-out user can get here: counts for coverage
    SIGN_IN = "sign_in"        # signing in, or only with an account: out of scope. A
                               # sign-in screen opens signed out, but a walk that never
                               # signs in goes no further
    INTERNAL = "internal"      # developer or debug screen: users never see it
    UNLINKED = "unlinked"      # the code shows no way in from the app's start
    SAFETY = "safety"          # opens only after a step a safe automated test never
                               # takes (paying, donating, publishing)
    UNSEEN = "unseen"          # a screen the phone does not name (a Compose destination,
                               # a Flutter route) that draws no words of its own: a test
                               # that reaches it cannot tell it apart


class Certainty(StrEnum):
    """How sure a path is."""

    CALL = "call"              # a navigation call shows the screen, on the line or just after
    REFERENCE = "reference"    # the code makes or names the screen, but no call that shows
    #                            it is seen nearby: it may be handed on, or never shown
    SEEN = "seen"              # watched happening in the running app; never set here, only
    #                            by a caller that ran the app (`SourceMap.mark_seen`)


@dataclass(slots=True)
class SourceScreen:
    name: str
    kind: str                  # activity, fragment, dialog, compose, view_controller,
    #                            swiftui, flutter
    file: str
    line: int
    scope: Scope = Scope.IN
    why: str = ""              # why it is out of scope, in words a person can check
    texts: list[str] = field(default_factory=list)   # words only this screen draws, for a
    #                                                  screen the phone does not name: how
    #                                                  it is told apart


@dataclass(slots=True)
class SourcePath:
    """Screen `src` can open screen `dst`: the code at `sites` does it. `certainty`, `how`
    and `trigger` are read from the surest site (mobile_screen_graph.triggers)."""

    src: str
    dst: str
    sites: list[str] = field(default_factory=list)     # "file:line"
    scope: Scope = Scope.IN
    why: str = ""
    certainty: Certainty = Certainty.REFERENCE
    how: str = ""              # push, replace, modal, tab, start; "" when not seen
    trigger: str = ""          # tap, menu, automatic, link; "" when not seen


@dataclass(slots=True)
class LeftOut:
    """A file or folder of the source that was not read, though its name says it could be
    the app's: the count may be short by what is in it."""

    file: str                  # its place from the app's folder; a folder ends in "/"
    why: str                   # "a link", "over 2 MB", "tests", "outside the folder"...


SCHEMA = 2      # 2: paths carry certainty, how and trigger; root is relative. Fields added
#                 since (`left_out`) do not change it: a reader that does not know them
#                 skips them


@dataclass(slots=True)
class SourceMap:
    app: str
    platform: str
    root: str                                   # the app's folder in the source ("." = top)
    commit: str
    start: str                                  # the screen the app opens on, if known
    screens: list[SourceScreen]
    paths: list[SourcePath]
    notes: list[str] = field(default_factory=list)
    left_out: list[LeftOut] = field(default_factory=list)   # what was not read, and why

    def in_scope_paths(self) -> list[SourcePath]:
        return [p for p in self.paths if p.scope is Scope.IN]

    def summary(self) -> dict[str, int]:
        by_scope = {scope.value: 0 for scope in Scope}
        for s in self.screens:
            by_scope[s.scope.value] += 1
        return {"screens": len(self.screens), "paths": len(self.paths),
                "screens_in_scope": by_scope["in"], "paths_in_scope": len(self.in_scope_paths()),
                "screens_sign_in": by_scope["sign_in"], "screens_internal": by_scope["internal"],
                "screens_unlinked": by_scope["unlinked"], "screens_safety": by_scope["safety"],
                "screens_unseen": by_scope["unseen"]}

    def certainty_counts(self) -> dict[str, int]:
        """How many paths are of each certainty."""
        counts = {c.value: 0 for c in Certainty}
        for p in self.paths:
            counts[p.certainty.value] += 1
        return counts

    def mark_seen(self, src: str, dst: str) -> bool:
        """Record that the path from `src` to `dst` was watched happening in the running
        app. False when the graph has no such path."""
        for p in self.paths:
            if p.src == src and p.dst == dst:
                p.certainty = Certainty.SEEN
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {"schema": SCHEMA, "summary": self.summary(), **asdict(self)}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "SourceMap":
        return cls(
            app=raw["app"], platform=raw["platform"], root=raw.get("root", ""),
            commit=raw.get("commit", ""), start=raw.get("start", ""),
            screens=[SourceScreen(**{**_known(SourceScreen, s), "scope": Scope(s["scope"])})
                     for s in raw["screens"]],
            paths=[SourcePath(**{**_known(SourcePath, p), "scope": Scope(p["scope"]),
                                 "certainty": Certainty(p.get("certainty", "reference"))})
                   for p in raw["paths"]],
            notes=list(raw.get("notes", ())),
            left_out=[LeftOut(**_known(LeftOut, x)) for x in raw.get("left_out", ())])


def _known(kind: type, raw: dict[str, Any]) -> dict[str, Any]:
    """The fields `kind` has, out of a saved entry: a field a newer version added is left
    out, so an older version still reads the file."""
    names = {f.name for f in fields(kind)}
    return {k: v for k, v in raw.items() if k in names}
