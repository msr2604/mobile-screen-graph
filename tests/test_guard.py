"""Only small regular files inside the source folder are read, and whatever is left out
for being a link, too large or a folder of tests is said in the notes and in the JSON."""

import json
import os
from pathlib import Path

import pytest

from mobile_screen_graph import App, Framework, LeftOut, Platform, SourceMap, analyze, scan
from mobile_screen_graph.model import SCHEMA

IOS = App("demo", Framework.NATIVE)


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def controller(name: str, opens: str = "") -> str:
    body = f"func go() {{ present({opens}(), animated: true) }}" if opens else ""
    return f"class {name}: UIViewController {{ {body} }}\n"


def test_a_linked_top_folder_named_like_another_target_is_not_walked(tmp_path: Path) -> None:
    """`AcmeWatch -> /somewhere/else` was walked by every reader to count its screens."""
    outside = write(tmp_path / "outside", {"A.swift": controller("OutsideViewController"),
                                           "B.swift": controller("OtherViewController")})
    repo = write(tmp_path / "repo", {"App/Home.swift": controller("HomeViewController")})
    os.symlink(outside, repo / "AcmeWatch")
    write(repo, {"RealWatch/W.swift": controller("WatchViewController")})
    graph = analyze(IOS, Platform.IOS, repo)
    assert [s.name for s in graph.screens] == ["HomeViewController"]
    targets = [n for n in graph.notes if "other targets" in n]
    assert len(targets) == 1
    assert "RealWatch 1" in targets[0]
    assert "AcmeWatch" not in targets[0]
    assert LeftOut("AcmeWatch/", "a link") in graph.left_out
    assert any("AcmeWatch/ (a link)" in n for n in graph.notes)


def test_an_objective_c_file_beside_its_header_is_read_only_through_the_guard(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`X.m` next to `X.h` was read whatever it was: a link to a file outside the folder,
    or a file over the size cap."""
    header = "@interface {0} : UIViewController\n@end\n"
    outside = write(tmp_path / "outside", {
        "elsewhere.m": "\n\n\nvoid f() { [[DetailViewController alloc] init]; }\n"})
    repo = write(tmp_path / "repo", {
        "HomeViewController.h": header.format("HomeViewController"),
        "DetailViewController.h": header.format("DetailViewController"),
        "DetailViewController.m": "@implementation DetailViewController\n@end\n",
        "BigViewController.h": header.format("BigViewController"),
        "BigViewController.m": "void g() { [[DetailViewController alloc] init]; }\n"
                               + " " * 400})
    os.symlink(outside / "elsewhere.m", repo / "HomeViewController.m")
    monkeypatch.setattr(scan, "MAX_FILE_BYTES", 300)
    graph = analyze(IOS, Platform.IOS, repo)
    assert graph.paths == []
    assert graph.left_out == [LeftOut("BigViewController.m", "over 0 MB"),
                              LeftOut("HomeViewController.m", "a link")]


def test_a_large_string_table_is_read_and_a_larger_one_is_said(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """One `.xcstrings` file holds every language: 1,500 keys in 10 languages is over the
    2 MB cap for code. It left every screen without words, and nothing said so."""
    languages = ["en", "de", "fr", "es", "it", "ja", "ko", "pt", "ru", "zh"]
    strings = {f"key_{i}": {"localizations": {lang: {"stringUnit": {
        "state": "translated", "value": f"Some words for key {i} in {lang} " + "x" * 80}}
        for lang in languages}} for i in range(1500)}
    strings["home_title"] = {"localizations": {"en": {"stringUnit": {"value": "Welcome home"}}}}
    table = json.dumps({"sourceLanguage": "en", "strings": strings}, indent=2)
    assert len(table) > scan.MAX_FILE_BYTES
    repo = write(tmp_path, {
        "Demo/Localizable.xcstrings": table,
        "Demo/HomeView.swift": 'struct HomeView: View { var body: some View {\n'
                               '  NavigationLink("Go") { MoreView() }\n'
                               '  Text("home_title") } }\n',
        "Demo/MoreView.swift": 'struct MoreView: View { var body: some View { Text("x") } }\n',
        "Demo/DemoApp.swift": "@main struct DemoApp: App { var body: some Scene {\n"
                              "  WindowGroup { HomeView() } } }\n"})
    graph = analyze(IOS, Platform.IOS, repo)
    assert "Welcome home" in {s.name: s.texts for s in graph.screens}["HomeView"]
    assert graph.left_out == []

    monkeypatch.setattr(scan, "MAX_TABLE_BYTES", 1_000_000)
    graph = analyze(IOS, Platform.IOS, repo)
    assert graph.left_out == [LeftOut("Demo/Localizable.xcstrings", "over 1 MB")]
    said = [n for n in graph.notes if "not read" in n]
    assert said == ["1 files or folders were not read: Demo/Localizable.xcstrings (over 1 MB)"]


def test_what_is_left_out_is_in_the_json_under_the_same_schema(tmp_path: Path) -> None:
    outside = write(tmp_path / "outside", {"Secret.swift": controller("SecretViewController")})
    repo = write(tmp_path / "repo", {"App/Home.swift": controller("HomeViewController"),
                                     "App/Tests/T.swift": controller("FakeViewController")})
    os.symlink(outside / "Secret.swift", repo / "App" / "Linked.swift")
    os.symlink(outside, repo / "App" / "Shared")
    raw = analyze(IOS, Platform.IOS, repo).to_dict()
    assert raw["schema"] == SCHEMA == 2
    assert raw["left_out"] == [{"file": "App/Linked.swift", "why": "a link"},
                               {"file": "App/Shared/", "why": "a link"},
                               {"file": "App/Tests/", "why": "tests"}]
    assert SourceMap.from_dict(raw).left_out == [LeftOut(**x) for x in raw["left_out"]]
    assert str(tmp_path) not in json.dumps(raw)
    del raw["left_out"]                    # a graph saved before the field was added
    assert SourceMap.from_dict(raw).left_out == []


def test_a_setting_that_points_outside_the_folder_is_said(tmp_path: Path) -> None:
    write(tmp_path, {"packages/l10n/app_en.arb": '{"title": "Hello"}',
                     "app/l10n.yaml": "arb-dir: ../packages/l10n\n",
                     "app/lib/main.dart": "void main() {}\n"})
    with scan.noting() as noted:
        assert scan.read_inside(tmp_path / "app" / ".." / "packages" / "l10n" / "app_en.arb",
                                tmp_path / "app") == ""
        assert scan.read_inside(tmp_path / "app" / "missing.arb", tmp_path / "app") == ""
    assert list(noted.values()) == ["outside the folder"]


def test_nothing_is_collected_outside_an_analysis(tmp_path: Path) -> None:
    os.symlink(tmp_path, tmp_path / "loop")
    assert scan.source_files(tmp_path, [".kt"]) == []
    with scan.noting() as noted:
        scan.source_files(tmp_path, [".kt"])
    assert list(noted.values()) == ["a link"]
