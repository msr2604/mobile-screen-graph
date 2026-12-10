"""Fixes from a review of the shared parts: reading code (comments, strings, brackets),
which lines count as paths and how sure they are, scope rules, and the command."""

import json
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from mobile_screen_graph import (
    App,
    Framework,
    Platform,
    Scope,
    ScopeRule,
    SetupError,
    analyze,
    scan,
)
from mobile_screen_graph.cli import guess_platform, main
from mobile_screen_graph.code import (
    blank_strings,
    close_of,
    lines_of,
    split_top,
    strip_comments,
)
from mobile_screen_graph.lang import objc
from mobile_screen_graph.model import SCHEMA, Certainty, SourcePath
from mobile_screen_graph.scan import find_references, read_inside, source_files
from mobile_screen_graph.triggers import label


# ---- reading code ----------------------------------------------------------------------
@pytest.mark.parametrize("code", [
    "const trim = s => s.replace(/\\/*$/, '');\nnavigation.navigate('B');\n",   # JS regex
    'val help = """ see /* here """\nstartActivity(B.newIntent(this))\n',      # Kotlin
    'let doc = """\n  a /* b\n"""\npresent(B(), animated: true)\n',                # Swift
    "final u = '''http://x.org''';\nNavigator.push(B());\n",                       # Dart
    'val s = "${f("x")} /* no"\nstartActivity(B.newIntent(this))\n',              # template
    'let s = "\\(f("a")) // no"\npresent(B(), animated: true)\n',                  # Swift \()
])
def test_a_comment_marker_inside_a_string_or_regex_erases_nothing(code: str) -> None:
    stripped = strip_comments(code)
    assert "B" in stripped.splitlines()[-1]
    assert len(stripped) == len(code)


def test_real_comments_are_still_blanked_and_division_is_not_a_regex() -> None:
    code = "x = a / b / c // half\n/* gone */ y = 1\n"
    assert strip_comments(code) == "x = a / b / c        \n           y = 1\n"


def test_brackets_and_commas_inside_strings_are_not_counted() -> None:
    code = 'Column { Text("}") ; Button { Text("{") } }'
    assert close_of(code, code.index("{"), "{", "}") == len(code) - 1
    assert split_top('a("x,y"), b') == ['a("x,y")', " b"]
    assert blank_strings('f("a}b", \'c\')') == 'f("   ", \' \')'


def test_lines_are_split_on_line_breaks_only() -> None:
    assert lines_of("a\fb\nc") == ["a\fb", "c"]          # str.splitlines gives 3


# ---- which lines are paths ---------------------------------------------------------------
def refs(tmp_path: Path, code: str) -> set[tuple[str, str]]:
    (tmp_path / "A.kt").write_text(code)
    return set(find_references(tmp_path, {"A.kt": [("A", 1)]}, {"B"}, [".kt"]))


@pytest.mark.parametrize("line", [
    "val id = intent.getStringExtra(B.EXTRA_ID)",
    "if (code == B.RESULT_OK) finish()",
    "val k = B.Companion.KEY_TITLE",
    "tableView.register(Cell.self, forCellReuseIdentifier: B.reuseIdentifier)",
])
def test_reading_a_screens_constant_is_not_a_path(tmp_path: Path, line: str) -> None:
    assert refs(tmp_path, f"class A {{\n  fun f() {{ {line} }}\n}}") == set()


@pytest.mark.parametrize("line", [
    "startActivity(B.newIntent(this))",
    "startActivity(Intent(this, B::class.java))",
    "B.Builder(this).show()",
])
def test_opening_a_screen_is_still_a_path(tmp_path: Path, line: str) -> None:
    assert refs(tmp_path, f"class A {{\n  fun f() {{ {line} }}\n}}") == {("A", "B")}


def labelled(tmp_path: Path, code: str, line: int, dst: str = "B",
             others: tuple[str, ...] = ("C",)) -> SourcePath:
    (tmp_path / "A.kt").write_text(code)
    path = SourcePath("A", dst, [f"A.kt:{line}"])
    label([path, *(SourcePath("A", o, []) for o in others)], tmp_path)
    return path


def test_a_call_that_opens_another_screen_does_not_make_a_path_a_call(tmp_path: Path) -> None:
    code = """fun f() {
        val title = B.TITLE_FOR(x)
        startActivity(C.newIntent(this))
    }"""
    assert labelled(tmp_path, code, 2).certainty is Certainty.REFERENCE


def test_a_call_in_the_next_function_does_not_count(tmp_path: Path) -> None:
    code = "fun f() { val b = B.from(x) }\nfun g() {\n  navController.navigate(1)\n}"
    assert labelled(tmp_path, code, 1).certainty is Certainty.REFERENCE


def test_a_result_launcher_is_a_navigation_call(tmp_path: Path) -> None:
    code = "fun f() {\n  launcher.launch(B.newIntent(this))\n}"
    path = labelled(tmp_path, code, 2)
    assert (path.certainty, path.how) == (Certainty.CALL, "push")


def test_a_string_replace_is_not_a_replace(tmp_path: Path) -> None:
    code = 'fun f() {\n  val t = "x".replace("a", "b"); startActivity(B.newIntent(this))\n}'
    assert labelled(tmp_path, code, 2).how == "push"


def test_text_overflow_is_not_a_menu(tmp_path: Path) -> None:
    code = ("@Composable fun Row() {\n  Text(t, overflow = TextOverflow.Ellipsis)\n"
            "  LaunchedEffect(Unit) { B.open(ctx) }\n}")
    assert labelled(tmp_path, code, 3).trigger == "automatic"


def test_the_overflow_menu_is_still_a_menu(tmp_path: Path) -> None:
    code = "fun onOverflowMenuClick() {\n  startActivity(B.newIntent(this))\n}"
    assert labelled(tmp_path, code, 2).trigger in {"menu", "tap"}


# ---- files read --------------------------------------------------------------------------
def test_a_linked_folder_is_not_followed(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Secret.kt").write_text("class Secret")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "A.kt").write_text("class A")
    os.symlink(outside, repo / "linked")
    assert [p.name for p in source_files(repo, [".kt"])] == ["A.kt"]


def test_a_linked_file_or_one_too_large_is_not_read(tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    outside = tmp_path / "outside.kt"
    outside.write_text("class Secret")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "A.kt").write_text("class A")
    (repo / "Big.kt").write_text("class Big" + " " * 100)
    os.symlink(outside, repo / "Linked.kt")
    monkeypatch.setattr(scan, "MAX_FILE_BYTES", 50)
    assert [p.name for p in source_files(repo, [".kt"])] == ["A.kt"]
    assert read_inside(repo / "A.kt", repo) == "class A"
    assert read_inside(repo / "Big.kt", repo) == ""
    assert read_inside(repo / "Linked.kt", repo) == ""
    assert read_inside(repo / "missing.kt", repo) == ""
    assert read_inside(repo, repo) == ""                    # a folder is not a file


def test_a_file_outside_the_folder_is_not_read(tmp_path: Path) -> None:
    """A path that leaves the folder is refused: with `..`, written in full, or through a
    linked folder."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.json").write_text('{"token": "abc"}')
    repo = tmp_path / "repo"
    (repo / "config").mkdir(parents=True)
    (repo / "config" / "own.json").write_text("{}")
    os.symlink(outside, repo / "linked")
    assert read_inside(repo / "config" / ".." / "config" / "own.json", repo) == "{}"
    assert read_inside(repo / ".." / "outside" / "secret.json", repo) == ""
    assert read_inside(repo / str(outside / "secret.json"), repo) == ""
    assert read_inside(repo / "linked" / "secret.json", repo) == ""


def test_folders_that_are_never_the_apps_code_are_not_walked(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dependencies and build output can hold far more files than the app: they are not
    entered at all. A `build` folder inside the app's code is still read."""
    left_out = ["node_modules/pkg/deep/N.kt", ".git/objects/G.kt", "Pods/Lib/P.kt",
                ".gradle/8.0/C.kt", "DerivedData/Build/D.kt", "app/build/generated/deep/B.kt"]
    for rel in ["app/src/main/java/com/acme/A.kt", "lib/features/build/B.kt", *left_out]:
        (tmp_path / rel).parent.mkdir(parents=True)
        (tmp_path / rel).write_text("class X")
    walked: list[str] = []
    walk = os.walk

    def spy(top: Path, followlinks: bool = False) -> Iterator[tuple[str, list[str], list[str]]]:
        for folder, dirs, names in walk(top, followlinks=followlinks):
            walked.append(Path(folder).relative_to(tmp_path).as_posix())
            yield folder, dirs, names

    monkeypatch.setattr(scan.os, "walk", spy)
    found = [p.relative_to(tmp_path).as_posix() for p in source_files(tmp_path, [".kt"])]
    assert found == ["app/src/main/java/com/acme/A.kt", "lib/features/build/B.kt"]
    tops = {rel.split("/")[0] for rel in left_out} - {"app"}
    assert not [w for w in walked if w.split("/")[0] in tops or w.startswith("app/build")]


# ---- scope rules -------------------------------------------------------------------------
MANIFEST = """<manifest><application>
  <activity android:name=".HomeActivity"><intent-filter>
    <category android:name="android.intent.category.LAUNCHER" /></intent-filter></activity>
  <activity android:name=".CheckoutActivity" />
  <activity android:name=".ArticleActivity" />
</application></manifest>"""
CODE = {
    "HomeActivity.kt": """class HomeActivity : AppCompatActivity() {
        fun a() { startActivity(CheckoutActivity.newIntent(this)) }
        fun b() { startActivity(ArticleActivity.newIntent(this)) }
    }""",
    "CheckoutActivity.kt": "class CheckoutActivity : AppCompatActivity()",
    "ArticleActivity.kt": "class ArticleActivity : AppCompatActivity()",
}


@pytest.fixture
def app(tmp_path: Path) -> Path:
    src = tmp_path / "news" / "app/src/main"
    (src / "java").mkdir(parents=True)
    (src / "AndroidManifest.xml").write_text(MANIFEST)
    for name, code in CODE.items():
        (src / "java" / name).write_text(code)
    return tmp_path / "news"


def demo(*rules: ScopeRule) -> App:
    return App(id="demo", framework=Framework.parse("native"), scope_rule=rules)


def test_an_app_rule_can_put_back_a_screen_a_name_rule_took_out(app: Path) -> None:
    """A library app's CheckoutActivity lends books: nothing to pay."""
    source = analyze(demo(ScopeRule("^Checkout", "in", "lending, not paying")),
                     Platform.ANDROID, app)
    checkout = next(s for s in source.screens if s.name == "CheckoutActivity")
    assert (checkout.scope, checkout.why) == (Scope.IN, "app rule: lending, not paying")
    path = next(p for p in source.paths if p.dst == "CheckoutActivity")
    assert path.scope is Scope.IN


def test_an_app_rule_applies_to_paths_by_source_and_destination(app: Path) -> None:
    source = analyze(demo(ScopeRule("^HomeActivity -> Article", "sign_in", "needs an account")),
                     Platform.ANDROID, app)
    path = next(p for p in source.paths if p.dst == "ArticleActivity")
    assert (path.scope, path.why) == (Scope.SIGN_IN, "app rule: needs an account")


@pytest.mark.parametrize(("rule", "said"), [
    (ScopeRule("x", "maybe", "?"), "scope 'maybe' is not one of"),
    (ScopeRule("(", "in", "?"), "not a valid pattern"),
])
def test_a_bad_app_rule_is_a_setup_error(app: Path, rule: ScopeRule, said: str) -> None:
    with pytest.raises(SetupError, match=said):
        analyze(demo(rule), Platform.ANDROID, app)


# ---- the graph file and the command ------------------------------------------------------
def test_the_graph_names_no_local_folder_and_has_a_new_schema(app: Path, tmp_path: Path) -> None:
    assert main([str(app), "--json", str(tmp_path / "g.json")]) == 0
    graph = json.loads((tmp_path / "g.json").read_text())
    assert graph["schema"] == SCHEMA == 2
    assert graph["root"] == "."
    assert str(tmp_path) not in json.dumps(graph)


def test_a_missing_subdir_is_said_plainly(app: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--subdir", "nope"]) == 2
    assert "'nope' is not a folder" in capsys.readouterr().err


def test_a_bad_output_path_is_said_before_the_work(app: Path, tmp_path: Path,
                                                   capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(app), "--json", str(tmp_path / "no" / "g.json")]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""                       # no summary printed first
    assert "cannot write" in captured.err


def test_an_ios_folder_is_read_as_ios_without_the_flag(tmp_path: Path,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "Demo.xcodeproj").mkdir()
    (tmp_path / "Demo").mkdir()
    (tmp_path / "Demo" / "HomeViewController.swift").write_text(
        "class HomeViewController: UIViewController {}")
    assert guess_platform(tmp_path) is Platform.IOS
    assert main([str(tmp_path)]) == 0
    assert capsys.readouterr().out.startswith("1 screens")


def test_finding_no_screens_is_not_a_success(tmp_path: Path,
                                            capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "README.md").write_text("hi")
    assert main([str(tmp_path)]) == 1
    said = capsys.readouterr().err
    assert f"no screens found in {tmp_path}. Looked for Android screens (views, compose:" in said
    assert "and iOS screens (uikit, swiftui:" in said


def test_a_folder_with_an_android_app_stays_android(app: Path) -> None:
    (app / "ios" / "Runner.xcodeproj").mkdir(parents=True)        # Flutter, React Native
    assert guess_platform(app) is Platform.ANDROID


def test_an_objective_c_generic_interface_is_read() -> None:
    found = objc.classes("@interface Foo<ObjectType> : UIViewController\n@end\n", "Foo.h")
    assert [(c.name, c.supers) for c in found] == [("Foo", ("UIViewController",))]


def test_a_screen_named_inside_a_string_is_not_a_path(tmp_path: Path) -> None:
    assert refs(tmp_path, 'class A {\n  fun f() { Text("Tap B() later") }\n}') == set()


def test_a_dart_raw_string_ending_in_a_backslash_closes() -> None:
    code = "final p = r'\\'; // note\nNavigator.push(B());\n"
    assert "note" not in strip_comments(code)
