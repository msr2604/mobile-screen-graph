"""Fixes from a third review of the shared parts: no git, folders that are features, the
framework and platform guessed from the folder, scope rules (a sign-in start, helper
links, rules that put a screen back), how sure a path is, and comments in JSX."""

import json
import subprocess
from pathlib import Path

import pytest

from mobile_screen_graph import App, Framework, Platform, Scope, ScopeRule, analyze, checkout
from mobile_screen_graph.cli import guess_framework, guess_platform, main
from mobile_screen_graph.code import strip_comments
from mobile_screen_graph.model import SourcePath
from mobile_screen_graph.scan import skipped
from mobile_screen_graph.triggers import label

LABELLED = Path(__file__).parent / "labelled"


# ---- no git ----------------------------------------------------------------------------
def test_a_folder_is_read_without_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                      capsys: pytest.CaptureFixture[str]) -> None:
    def no_git(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError(2, "No such file or directory", "git")

    monkeypatch.setattr(subprocess, "run", no_git)
    assert checkout.commit_of(tmp_path) == ""
    (tmp_path / "Demo.xcodeproj").mkdir()
    (tmp_path / "Home.swift").write_text("class HomeViewController: UIViewController {}")
    assert main([str(tmp_path)]) == 0
    assert main(["someone/app", "--cache", str(tmp_path / "c")]) == 2
    assert "install git" in capsys.readouterr().err


# ---- folders ---------------------------------------------------------------------------
@pytest.mark.parametrize(("path", "left_out"), [
    ("docs/a.dart", True), ("scripts/x.js", True), ("test/a_test.dart", True),
    ("app/build/gen/A.kt", True), ("app/src/test/java/a/B.kt", True), ("src/test/a.ts", True),
    ("lib/docs/help_page.dart", False), ("lib/features/test/quiz_page.dart", False),
    ("src/screens/scripts/Scripts.tsx", False), ("lib/build/build_page.dart", False),
    ("app/src/main/java/com/x/docs/DocsActivity.kt", False), ("App/Tests/A.swift", True),
])
def test_tooling_folders_are_left_out_only_outside_the_apps_code(path: str,
                                                                 left_out: bool) -> None:
    assert skipped(path) is left_out


def test_extensions_and_widgets_folders_are_the_apps_code(tmp_path: Path) -> None:
    (tmp_path / "Demo.xcodeproj").mkdir()
    for folder, name in (("Extensions", "Help"), ("Widgets", "Card"), ("Screens", "Home")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / f"{name}.swift").write_text(
            f"class {name}ViewController: UIViewController {{}}")
    names = {s.name for s in analyze(App("demo", Framework.NATIVE), Platform.IOS,
                                     tmp_path).screens}
    assert names == {"HelpViewController", "CardViewController", "HomeViewController"}


# ---- what the folder is ----------------------------------------------------------------
def test_flutter_and_react_native_are_told_from_the_folder(tmp_path: Path) -> None:
    flutter, rn, plain = tmp_path / "f", tmp_path / "r", tmp_path / "p"
    for f in (flutter, rn, plain):
        f.mkdir()
    (flutter / "pubspec.yaml").write_text("name: a\ndependencies:\n  flutter:\n    sdk: flutter\n")
    (rn / "package.json").write_text(json.dumps({"dependencies": {"expo": "~52"}}))
    (plain / "package.json").write_text(json.dumps({"dependencies": {"react": "19"}}))
    assert guess_framework(flutter)[0] == "flutter"
    assert guess_framework(rn) == ("react-native", "its package.json needs expo")
    assert guess_framework(plain) == ("native", "")


def test_a_flutter_repo_without_the_flag_is_read_as_flutter(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "pubspec.yaml").write_text("dependencies:\n  flutter:\n    sdk: flutter\n")
    (tmp_path / "android/app/src/main").mkdir(parents=True)
    (tmp_path / "android/app/src/main/AndroidManifest.xml").write_text(
        '<manifest><application><activity android:name=".MainActivity"/></application>'
        "</manifest>")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib/main.dart").write_text(
        "void main() => runApp(MaterialApp(home: HomePage(), routes: {"
        "'/a': (c) => APage(), '/b': (c) => BPage()}));\n"
        "class HomePage extends StatelessWidget {}\nclass APage extends StatelessWidget {}\n"
        "class BPage extends StatelessWidget {}\n")
    main([str(tmp_path)])
    captured = capsys.readouterr()
    assert "reading it as flutter" in captured.err
    assert not captured.out.startswith("1 screens")


def test_an_xcode_project_above_the_subfolder_makes_it_ios(tmp_path: Path) -> None:
    (tmp_path / "Demo.xcodeproj").mkdir()
    (tmp_path / "Demo/Sources").mkdir(parents=True)
    assert guess_platform(tmp_path / "Demo/Sources", tmp_path) is Platform.IOS
    android = tmp_path / "other"
    (android / "app/src/main").mkdir(parents=True)
    (android / "app/src/main/AndroidManifest.xml").write_text("<manifest/>")
    assert guess_platform(android, tmp_path) is Platform.ANDROID


# ---- scope -----------------------------------------------------------------------------
MANIFEST = """<manifest><application>
  <activity android:name=".LoginActivity"><intent-filter>
    <action android:name="android.intent.action.MAIN" />
    <category android:name="android.intent.category.LAUNCHER" /></intent-filter></activity>
  <activity android:name=".HomeActivity" />
  <activity android:name=".SettingsActivity" />
  <activity android:name=".AccountActivity" />
  <activity android:name=".HelpActivity" />
</application></manifest>"""
CODE = {
    "LoginActivity.kt": """
        class LoginActivity : AppCompatActivity() {
            fun skip() { startActivity(HomeActivity.newIntent(this)) }
            fun account() {
                if (isLoggedIn) {
                    startActivity(AccountActivity.newIntent(this))
                }
            }
        }""",
    "HomeActivity.kt": """
        class HomeActivity : AppCompatActivity() {
            fun menu() = Router.open(this)
        }""",
    "Router.kt": """
        object Router {
            fun open(a: Any) = HelpActivity.newIntent(a)
        }""",
    "AccountActivity.kt": """
        class AccountActivity : AppCompatActivity() {
            fun help() { startActivity(HelpActivity.newIntent(this)) }
            fun settings() { startActivity(SettingsActivity.newIntent(this)) }
        }""",
    "SettingsActivity.kt": "class SettingsActivity : AppCompatActivity()",
    "HelpActivity.kt": "class HelpActivity : AppCompatActivity()",
}


@pytest.fixture
def login_first(tmp_path: Path) -> Path:
    src = tmp_path / "app/src/main"
    (src / "java").mkdir(parents=True)
    (src / "AndroidManifest.xml").write_text(MANIFEST)
    for name, code in CODE.items():
        (src / "java" / name).write_text(code)
    return tmp_path


def scopes(root: Path, *rules: ScopeRule) -> dict[str, Scope]:
    app = App("demo", Framework.NATIVE, scope_rule=rules)
    return {s.name: s.scope for s in analyze(app, Platform.ANDROID, root).screens}


def test_an_app_that_opens_on_its_sign_in_screen_is_not_all_out_of_scope(
        login_first: Path) -> None:
    found = scopes(login_first)
    assert found["LoginActivity"] is Scope.IN           # the app opens on it, signed out
    assert found["HomeActivity"] is Scope.IN            # "Skip"
    assert found["AccountActivity"] is Scope.SIGN_IN


def test_a_screen_a_router_opens_from_an_in_scope_screen_stays_in(login_first: Path) -> None:
    """HelpActivity: opened from the sign-in-only AccountActivity, and through Router from
    HomeActivity. The router is a way in."""
    assert scopes(login_first)["HelpActivity"] is Scope.IN


def test_a_rule_that_puts_a_screen_back_brings_back_what_it_leads_to(
        login_first: Path) -> None:
    assert scopes(login_first)["SettingsActivity"] is Scope.SIGN_IN
    found = scopes(login_first, ScopeRule("^AccountActivity$", "in", "guests have it"))
    assert found["AccountActivity"] is Scope.IN
    assert found["SettingsActivity"] is Scope.IN


def test_a_sign_in_screen_says_a_signed_out_user_can_open_it(tmp_path: Path) -> None:
    src = tmp_path / "app/src/main"
    (src / "java").mkdir(parents=True)
    (src / "AndroidManifest.xml").write_text(MANIFEST.replace(".LoginActivity", ".HomeActivity", 1)
                                             .replace('<activity android:name=".HomeActivity" />',
                                                      '<activity android:name=".LoginActivity" />'))
    for name, code in CODE.items():
        (src / "java" / name).write_text(code)
    (src / "java/HomeActivity.kt").write_text(
        "class HomeActivity : AppCompatActivity() {\n"
        "  fun login() { startActivity(LoginActivity.newIntent(this)) }\n}")
    source = analyze(App("demo", Framework.NATIVE), Platform.ANDROID, tmp_path)
    login = next(s for s in source.screens if s.name == "LoginActivity")
    assert login.scope is Scope.SIGN_IN
    assert "a signed-out user can open it" in login.why


# ---- how sure a path is ----------------------------------------------------------------
def labelled(tmp_path: Path, code: str, line: int) -> SourcePath:
    (tmp_path / "A.kt").write_text(code)
    path = SourcePath("A", "B", [f"A.kt:{line}"])
    label([path], tmp_path)
    return path


def test_a_sheet_named_but_not_shown_is_a_reference(tmp_path: Path) -> None:
    held = labelled(tmp_path, "fun f() {\n    val s = InfoBottomSheet.newInstance()\n"
                              "    list.add(s)\n}\n", 2)
    assert (held.certainty, held.how) == ("reference", "modal")
    shown = labelled(tmp_path, "fun f() {\n    InfoBottomSheet.newInstance()"
                               ".show(supportFragmentManager, null)\n}\n", 2)
    assert (shown.certainty, shown.how) == ("call", "modal")


# ---- comments in JSX -------------------------------------------------------------------
@pytest.mark.parametrize("line", [
    "<Text>Back</Text> // navigation.navigate('Old')",
    "<View>{count}</View> // navigation.navigate('Old')",
    "<Text>Don't go</Text> // navigation.navigate('Old')",
    "<Icon/> // navigation.navigate('Old')",
])
def test_a_comment_after_jsx_is_blanked(line: str) -> None:
    first, second = strip_comments(line + "\nnavigation.navigate('New');\n").splitlines()
    assert "navigate" not in first
    assert second == "navigation.navigate('New');"


def test_a_regex_after_an_arrow_is_still_a_regex() -> None:
    code = "const f = s => /\\/\\//.test(s);\nnavigation.navigate('B');\n"
    assert strip_comments(code).splitlines()[1] == "navigation.navigate('B');"


# ---- a hand-counted app ----------------------------------------------------------------
@pytest.mark.parametrize("name", sorted(p.name for p in (LABELLED / "android").iterdir()))
def test_a_hand_counted_android_app_is_counted_as_a_person_counts_it(name: str) -> None:
    root = LABELLED / "android" / name
    want = json.loads((root / "expected.json").read_text(encoding="utf-8"))
    source = analyze(App(name, Framework.NATIVE), Platform.ANDROID, root)
    assert sorted(s.name for s in source.screens) == sorted(want["screens"])
    assert sorted(f"{p.src} -> {p.dst}" for p in source.paths) == sorted(want["paths"])
    assert {s.name: s.scope.value for s in source.screens} == want["scope"]
