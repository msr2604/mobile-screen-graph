"""The `mobile-screen-graph` command: the counts, the screens and the paths on screen, the
graph as JSON, for Graphviz and for Mermaid, coverage from a list of walks, and a clear
message (exit code 2) for a source or a file it cannot read."""

import json
import re
import runpy
from pathlib import Path

import pytest

from mobile_screen_graph.cli import main, source_folder
from mobile_screen_graph.errors import SetupError

MANIFEST = """<manifest><application>
  <activity android:name=".HomeActivity"><intent-filter>
    <category android:name="android.intent.category.LAUNCHER" /></intent-filter></activity>
  <activity android:name=".ArticleActivity" />
  <activity android:name=".LoginActivity" />
</application></manifest>"""
CODE = {
    "HomeActivity.kt": """class HomeActivity : AppCompatActivity() {
        fun open() { startActivity(ArticleActivity.newIntent(this)) }
        fun signIn() { startActivity(LoginActivity.newIntent(this)) }
    }""",
    "ArticleActivity.kt": "class ArticleActivity : AppCompatActivity()",
    "LoginActivity.kt": "class LoginActivity : AppCompatActivity()",
}


@pytest.fixture
def app(tmp_path: Path) -> Path:
    src = tmp_path / "news" / "app/src/main"
    (src / "java").mkdir(parents=True)
    (src / "AndroidManifest.xml").write_text(MANIFEST)
    for name, code in CODE.items():
        (src / "java" / name).write_text(code)
    return tmp_path / "news"


def test_the_summary_says_screens_paths_and_the_start(app: Path,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("3 screens (2 in scope), 2 paths (1 in scope)")
    assert "start: HomeActivity" in out
    assert "out of scope: 1 sign in" in out
    assert "how sure: 2 paths are navigation calls, 0 only name the screen" in out
    assert "opens as: 2 push" in out


def test_json_and_dot_files_hold_the_whole_graph(app: Path, tmp_path: Path) -> None:
    assert main([str(app), "--json", str(tmp_path / "g.json"),
                 "--dot", str(tmp_path / "g.dot")]) == 0
    graph = json.loads((tmp_path / "g.json").read_text())
    assert {s["name"] for s in graph["screens"]} == {"HomeActivity", "ArticleActivity",
                                                     "LoginActivity"}
    dot = (tmp_path / "g.dot").read_text()
    assert '"HomeActivity" -> "ArticleActivity" [label="push"];' in dot
    assert '"LoginActivity" [style=dashed' in dot          # out of scope: drawn grey
    assert '"HomeActivity" [penwidth=2];' in dot           # the start screen stands out


@pytest.mark.parametrize(("args", "says"), [
    (["--framework", "cobol"], "allowed: native"),
    (["--subdir", "../elsewhere"], "leads out"),
])
def test_a_bad_setup_is_a_message_not_a_crash(app: Path, args: list[str], says: str,
                                             capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), *args]) == 2
    assert says in capsys.readouterr().err


def test_a_file_is_not_a_source(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("hi")
    with pytest.raises(SetupError, match="is not a folder"):
        source_folder(str(tmp_path / "notes.txt"), tmp_path / "cache")


def test_something_that_is_neither_a_folder_nor_an_address_is_refused(tmp_path: Path) -> None:
    with pytest.raises(SetupError, match="cannot tell where to get the source"):
        source_folder("not an address", tmp_path / "cache")
    with pytest.raises(SetupError, match="not a repository address"):
        source_folder("-uhack", tmp_path / "cache")
    assert not (tmp_path / "cache").exists()


def test_a_rule_given_on_the_command_line_wins_over_the_name_rules(
        app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app)]) == 0
    assert "1 sign in" in capsys.readouterr().out
    assert main([str(app), "--rule", "in:^Login"]) == 0
    assert "out of scope" not in capsys.readouterr().out
    assert main([str(app), "--rule", "internal:Article", "--rule", "in:Article"]) == 0
    assert "1 internal" in capsys.readouterr().out          # the first match wins


@pytest.mark.parametrize(("rule", "says"), [("Login", "SCOPE:PATTERN"),
                                            ("maybe:Login", "is not one of"),
                                            ("in:(", "not a valid pattern")])
def test_a_bad_rule_is_a_message(app: Path, rule: str, says: str,
                                 capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--rule", rule]) == 2
    assert says in capsys.readouterr().err


def test_a_mistyped_folder_is_not_taken_for_a_github_repository(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "app").mkdir()
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SetupError, match="there is no folder app/scr"):
        source_folder("app/scr", tmp_path / "cache")
    assert not (tmp_path / "cache").exists()


def test_the_help_names_the_exit_codes(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "exit codes: 0" in capsys.readouterr().out


def test_it_runs_as_a_module(monkeypatch: pytest.MonkeyPatch,
                             capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.argv", ["screen-graph", "--version"])
    with pytest.raises(SystemExit) as done:
        runpy.run_module("mobile_screen_graph", run_name="__main__")
    assert done.value.code == 0
    assert capsys.readouterr().out.startswith("screen-graph ")


# ---- the screens and the paths, on screen ------------------------------------------------
LABELLED = Path(__file__).parent / "labelled"
SWIFT = {
    "HomeView.swift": "struct HomeView: View { var body: some View {\n"
                      "  NavigationLink(\"More\") { MoreView() } } }\n",
    "MoreView.swift": "struct MoreView: View { var body: some View { Text(\"x\") } }\n",
    "DemoApp.swift": "@main struct DemoApp: App { var body: some Scene {\n"
                     "  WindowGroup { HomeView() } } }\n",
}


@pytest.fixture
def both(app: Path) -> Path:
    """One folder with an Android app and an iOS app, each in native code."""
    (app / "ios").mkdir()
    for name, code in SWIFT.items():
        (app / "ios" / name).write_text(code)
    return app


def test_the_screens_and_the_paths_are_listed_after_the_counts(
        app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app)]) == 0
    out = capsys.readouterr().out
    assert out.endswith("""\
screens (3): name, kind, file:line, scope
  ArticleActivity  activity  app/src/main/java/ArticleActivity.kt:1  in
  HomeActivity     activity  app/src/main/java/HomeActivity.kt:1     in
  LoginActivity    activity  app/src/main/java/LoginActivity.kt:1    sign_in
paths (2): from -> to, how sure
  HomeActivity -> ArticleActivity  call
  HomeActivity -> LoginActivity    call  out: sign_in
""")


def test_a_long_list_is_cut_unless_all_is_asked_for(app: Path,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    java = app / "app/src/main/java"
    manifest = app / "app/src/main/AndroidManifest.xml"
    names = [f"Page{i:02}Activity" for i in range(30)]
    manifest.write_text(manifest.read_text().replace("</application>", "".join(
        f'<activity android:name=".{n}" />' for n in names) + "</application>"))
    for n in names:
        (java / f"{n}.kt").write_text(f"class {n} : AppCompatActivity()")
    assert main([str(app)]) == 0
    cut = capsys.readouterr().out
    assert "  ...and 8 more (use --all)\n" in cut
    assert main([str(app), "--all"]) == 0
    whole = capsys.readouterr().out
    assert "more (use --all)" not in whole
    assert len(whole.splitlines()) == len(cut.splitlines()) + 7


@pytest.mark.parametrize(("folder", "counts", "said"), [
    ("android/notes", "8 screens (6 in scope), 7 paths (5 in scope)", ""),
    ("ios/news-reader", "6 screens (6 in scope), 5 paths (5 in scope)",
     "reading the iOS app (no Android screens here)"),
    ("flutter/notes_app/app", "6 screens (5 in scope), 7 paths (3 in scope)",
     "reading it as flutter"),
])
def test_a_folder_is_read_with_no_options_at_all(folder: str, counts: str, said: str,
                                                 capsys: pytest.CaptureFixture[str]) -> None:
    """The platform is found from the folder: a folder of Swift files alone is an iOS app,
    with no Xcode project to say so."""
    assert main([str(LABELLED / folder)]) == 0
    captured = capsys.readouterr()
    assert captured.out.startswith(counts)
    assert said in captured.err


def test_a_folder_with_both_apps_gives_both_each_under_its_heading(
        both: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(both), "--json", str(tmp_path / "g.json"),
                 "--mermaid", str(tmp_path / "g.mmd")]) == 0
    captured = capsys.readouterr()
    android, ios = captured.out.split("\n\n")
    assert android.startswith("== Android ==\n3 screens (2 in scope), 2 paths (1 in scope)")
    assert ios.startswith("== iOS ==\n2 screens (2 in scope), 1 paths (1 in scope)")
    assert "HomeView -> MoreView" in ios
    assert "HomeView" not in android
    # each platform's graph in its own file, named for it
    assert not (tmp_path / "g.json").exists()
    assert json.loads((tmp_path / "g.android.json").read_text())["platform"] == "android"
    assert json.loads((tmp_path / "g.ios.json").read_text())["start"] == "HomeView"
    assert (tmp_path / "g.ios.mmd").read_text().startswith("flowchart LR\n")
    assert f"wrote {tmp_path / 'g.android.json'}" in captured.err
    # one platform asked for: one graph, the file as named
    assert main([str(both), "--platform", "ios", "--json", str(tmp_path / "g.json")]) == 0
    assert capsys.readouterr().out.startswith("2 screens")
    assert json.loads((tmp_path / "g.json").read_text())["platform"] == "ios"
    # printing needs one graph
    assert main([str(both), "--json", "-"]) == 2
    assert "give --platform to print one with --json -" in capsys.readouterr().err


def test_a_folder_with_neither_says_what_was_looked_for(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "App.tsx").write_text("export default function App() {}")
    assert main([str(tmp_path)]) == 1
    said = capsys.readouterr().err
    assert "Looked for Android screens (views, compose: .java .kt files) and iOS screens" in said
    assert "as native code: no pubspec.yaml that uses Flutter and no package.json" in said
    assert main([str(tmp_path), "--platform", "ios", "--framework", "swiftui"]) == 1
    said = capsys.readouterr().err
    assert "Looked for iOS screens (swiftui: .swift files). Check" in said
    assert "Flutter" not in said


def test_the_json_can_be_printed_instead_of_the_lists(app: Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--json", "-"]) == 0
    captured = capsys.readouterr()
    graph = json.loads(captured.out)               # nothing else is on the output
    assert graph["schema"] == 2
    assert [s["name"] for s in graph["screens"]] == ["ArticleActivity", "HomeActivity",
                                                     "LoginActivity"]
    assert graph["left_out"] == []
    assert captured.err.startswith("3 screens (2 in scope)")
    assert not Path("-").exists()
    assert main([str(app), "--json", "-", "--mermaid", "-"]) == 2
    assert "only one of --json and --mermaid can be printed" in capsys.readouterr().err


def test_the_graph_is_written_for_mermaid(app: Path, tmp_path: Path,
                                          capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--mermaid", str(tmp_path / "g.mmd")]) == 0
    assert (tmp_path / "g.mmd").read_text() == """\
flowchart LR
  s0["ArticleActivity"]
  s1["HomeActivity"]:::start
  s2["LoginActivity"]:::out
  s1 -->|"push"| s0
  s1 -.->|"push"| s2
  classDef out stroke-dasharray:4 4,color:#888,stroke:#888
  classDef start stroke-width:3px
  linkStyle 1 stroke:#888
"""
    capsys.readouterr()
    assert main([str(app), "--mermaid", "-"]) == 0
    assert capsys.readouterr().out == (tmp_path / "g.mmd").read_text()
    assert main([str(app), "--mermaid", str(tmp_path / "no" / "g.mmd")]) == 2


# ---- coverage ----------------------------------------------------------------------------
SEEN = [[{"screens": ["HomeActivity"], "reopened": True}, {"screens": ["LoginActivity"]},
         {"screens": ["HelpActivity"]}],
        [{"screens": ["HomeActivity"]}, {"screens": ["ArticleActivity"]}]]


@pytest.fixture
def seen(tmp_path: Path) -> Path:
    (tmp_path / "seen.json").write_text(json.dumps(SEEN))
    return tmp_path / "seen.json"


def test_cover_measures_the_walks_against_the_source(app: Path, seen: Path,
                                                     capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["cover", str(app), "--seen", str(seen)]) == 0
    assert capsys.readouterr().out == """\
screens: 2 of 2 in scope reached (100%)
paths: 1 of 1 in scope covered (100%)
walks: 2
reached (2): ArticleActivity, HomeActivity
covered paths (1): HomeActivity -> ArticleActivity
reached but out of scope (1): LoginActivity
reached but not in the graph (1): HelpActivity
"""


def test_cover_reads_a_saved_graph_and_gives_json(app: Path, seen: Path, tmp_path: Path,
                                                  capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--json", str(tmp_path / "graph.json")]) == 0
    capsys.readouterr()
    assert main(["cover", "--graph", str(tmp_path / "graph.json"), "--seen", str(seen),
                 "--json", "-"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {
        "screens_in_scope": 2, "screens_reached": 2, "screen_share": 1.0,
        "paths_in_scope": 1, "paths_covered": 1, "path_share": 1.0, "walks": 2,
        "reached": ["ArticleActivity", "HomeActivity"], "missed": [],
        "covered_paths": ["HomeActivity -> ArticleActivity"],
        "out_of_scope_reached": ["LoginActivity"], "unknown_reached": ["HelpActivity"]}
    assert captured.err.startswith("screens: 2 of 2 in scope reached")
    assert main(["cover", "--graph", str(tmp_path / "graph.json"), "--seen", str(seen),
                 "--json", str(tmp_path / "cover.json")]) == 0
    assert json.loads((tmp_path / "cover.json").read_text())["walks"] == 2


def test_cover_says_what_is_wrong_with_what_it_was_given(
        app: Path, both: Path, seen: Path, tmp_path: Path,
        capsys: pytest.CaptureFixture[str]) -> None:
    def refused(*args: str) -> str:
        assert main(["cover", *args]) == 2
        return capsys.readouterr().err

    (tmp_path / "bad.json").write_text("{not json")
    (tmp_path / "shape.json").write_text(json.dumps([[{"screens": "Home"}]]))
    (tmp_path / "other.json").write_text(json.dumps({"screens": 3}))
    assert "one of the two" in refused("--seen", str(seen))
    assert "one of the two" in refused(str(app), "--graph", str(seen), "--seen", str(seen))
    assert "cannot read" in refused(str(app), "--seen", str(tmp_path / "missing.json"))
    assert "bad.json is not JSON" in refused(str(app), "--seen", str(tmp_path / "bad.json"))
    assert 'shape.json: walk 1, step 1: "screens" must be a list' in refused(
        str(app), "--seen", str(tmp_path / "shape.json"))
    assert "other.json is not a graph written by --json" in refused(
        "--graph", str(tmp_path / "other.json"), "--seen", str(seen))
    assert "give --platform to say which one the walks are of" in refused(
        str(both), "--seen", str(seen))
    assert main(["cover", str(both), "--platform", "ios", "--seen", str(seen)]) == 0
    assert "screens: 0 of 2 in scope reached (0%)" in capsys.readouterr().out
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["cover", str(empty), "--seen", str(seen)]) == 1
    assert "the graph has no screens" in capsys.readouterr().err


# ---- the command's name ------------------------------------------------------------------
@pytest.mark.parametrize("typed", ["mobile-screen-graph", "screen-graph"])
def test_the_help_the_version_and_the_messages_name_the_command_typed(
        typed: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr("sys.argv", [f"/usr/local/bin/{typed}"])
    with pytest.raises(SystemExit):
        main(["--version"])
    assert re.fullmatch(rf"{typed} \d+\.\d+\.\d+\n", capsys.readouterr().out)
    with pytest.raises(SystemExit):
        main(["--help"])
    text = capsys.readouterr().out
    assert text.startswith(f"usage: {typed} [-h]")
    assert f"To measure coverage: {typed} cover --help" in " ".join(text.split())
    with pytest.raises(SystemExit):
        main(["cover", "--help"])
    assert capsys.readouterr().out.startswith(f"usage: {typed} cover [-h]")
    assert main([str(tmp_path), "--subdir", "nope"]) == 2
    assert capsys.readouterr().err.startswith(f"{typed}: ")
    assert main(["cover", str(tmp_path), "--seen", str(tmp_path / "none.json")]) == 2
    assert capsys.readouterr().err.startswith(f"{typed} cover: cannot read")
