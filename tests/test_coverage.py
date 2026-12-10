"""Coverage: what share of a screen graph a walk reached, from the names of the screens
that were showing at each step."""

import pytest

from mobile_screen_graph import Coverage, Scope, SourceMap, SourcePath, SourceScreen, Step, cover
from mobile_screen_graph.coverage import measure, walks_from
from mobile_screen_graph.errors import SetupError


def graph() -> SourceMap:
    def screen(name: str, scope: Scope = Scope.IN) -> SourceScreen:
        return SourceScreen(name, "activity", f"{name}.kt", 1, scope)

    return SourceMap(
        app="demo", platform="android", root="", commit="", start="Main",
        screens=[screen("Main"), screen("Home"), screen("Article"), screen("Settings"),
                 screen("Login", Scope.SIGN_IN)],
        paths=[SourcePath("Main", "Home"), SourcePath("Home", "Article"),
               SourcePath("Main", "Settings"), SourcePath("Article", "Settings"),
               SourcePath("Main", "Login", scope=Scope.SIGN_IN)])


def test_screens_and_paths_are_counted_against_what_is_in_scope() -> None:
    steps = [Step(("Main", "Home"), reopened=True),   # launch: Main hosts Home
             Step(("Article",)),       # Home -> Article
             Step(("Main", "Home")),   # back: no Article -> Main path exists
             Step(("Login",)),         # out of scope: listed, not counted
             Step(("Mystery",))]       # a screen the source reader does not know
    cov = measure(graph(), steps)
    assert (cov.screens_reached, cov.screens_in_scope) == (3, 4)
    assert cov.reached == ["Article", "Home", "Main"]
    assert cov.missed == ["Settings"]
    assert cov.covered_paths == ["Home -> Article", "Main -> Home"]
    assert (cov.paths_covered, cov.paths_in_scope) == (2, 4)
    assert cov.out_of_scope_reached == ["Login"]
    assert cov.unknown_reached == ["Mystery"]
    assert cov.to_dict()["screen_share"] == 0.75
    assert cov.to_dict()["path_share"] == 0.5


def test_nothing_walked_is_zero_not_an_error() -> None:
    cov = measure(graph(), [])
    assert cov.screen_share == 0.0
    assert cov.path_share == 0.0
    empty = SourceMap("demo", "android", "", "", "", [], [])
    assert cover(empty, [[Step(("Main",))]]).to_dict()["screen_share"] == 0.0


def test_reopening_the_app_is_not_a_path_from_the_last_screen() -> None:
    walked = [Step(("Article",), reopened=True), Step(("Settings",))]
    assert measure(graph(), walked).covered_paths == ["Article -> Settings"]
    restarted = [Step(("Article",), reopened=True), Step(("Settings",), reopened=True)]
    assert measure(graph(), restarted).covered_paths == []


def test_only_a_screen_listed_first_hosts_another() -> None:
    """A step lists the outermost screen first: `Main` hosts `Home`, so Main -> Home is
    covered. Written the other way round, nothing says Main opened Home."""
    assert measure(graph(), [Step(("Main", "Home"), True)]).covered_paths == ["Main -> Home"]
    assert measure(graph(), [Step(("Home", "Main"), True)]).covered_paths == []
    # a screen that stays up across two steps is not reached again from the one beside it
    stays = [Step(("Home",), True), Step(("Main", "Home"))]
    assert measure(graph(), stays).covered_paths == []


def test_walks_of_one_app_are_covered_all_together() -> None:
    source = SourceMap("app", "android", "", "abc", "Main",
                       [SourceScreen(n, "activity", n, 1) for n in ("Main", "Search", "Settings")],
                       [SourcePath("Main", "Search"), SourcePath("Search", "Settings"),
                        SourcePath("Main", "Settings")])
    first = [Step(("Main",), True), Step(("Search",))]
    second = [Step(("Settings",)), Step(("Main",)), Step(("Settings",)), Step((), False)]
    cov = cover(source, [first, second])
    assert cov.walks == 2
    assert cov.reached == ["Main", "Search", "Settings"]
    # the second walk starts over: Search (end of the first) did not lead to Settings
    assert cov.covered_paths == ["Main -> Search", "Main -> Settings"]
    assert measure(source, first).walks == 1
    assert cover(source, [first]).to_dict() == measure(source, first).to_dict()
    assert cover(source, [first, []]).walks == 2        # a walk that saw nothing is a walk


def test_steps_written_as_plain_data_are_read_the_same() -> None:
    """The shape of SEEN.json: a list of walks, each a list of steps."""
    plain = [[{"screens": ["Main", "Home"], "reopened": True}, {"screens": ["Article"]}, {}],
             [{"screens": ["Settings"], "reopened": False}]]
    assert walks_from(plain) == [
        [Step(("Main", "Home"), True), Step(("Article",), False), Step((), False)],
        [Step(("Settings",), False)]]
    cov = cover(graph(), plain)
    assert isinstance(cov, Coverage)
    assert cov.covered_paths == ["Home -> Article", "Main -> Home"]
    assert cov.reached == ["Article", "Home", "Main", "Settings"]
    assert list(cov.to_dict()) == [
        "screens_in_scope", "screens_reached", "paths_in_scope", "paths_covered", "reached",
        "missed", "covered_paths", "out_of_scope_reached", "unknown_reached", "walks",
        "screen_share", "path_share"]


@pytest.mark.parametrize(("raw", "says"), [
    ({"walks": []}, "seen.json: must be a list of walks"),
    ([{"screens": ["Main"]}], "seen.json: walk 1 must be a list of steps"),
    ([[], ["Main"]], "seen.json: walk 2, step 1 must be written as"),
    ([[{"screens": "Main"}]], 'seen.json: walk 1, step 1: "screens" must be a list'),
    ([[{"screens": ["Main", 3]}]], '"screens" must be a list of screen names'),
    ([[{"screens": ["Main"], "reopened": "yes"}]], '"reopened" must be true or false'),
])
def test_walks_of_the_wrong_shape_are_refused_with_the_place(raw: object, says: str) -> None:
    with pytest.raises(SetupError) as refused:
        walks_from(raw, "seen.json")
    assert says in str(refused.value)
