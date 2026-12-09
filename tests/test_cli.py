"""The `screen-graph` command: a summary on screen, the graph as JSON and for Graphviz,
and a clear message (exit code 2) for a source it cannot read."""

import json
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
