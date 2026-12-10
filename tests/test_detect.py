"""What a folder holds, told from its files: the framework and the platforms."""

import json
import os
from pathlib import Path

import pytest

from mobile_screen_graph import (
    App,
    Framework,
    LeftOut,
    Platform,
    analyze,
    detect,
    guess_framework,
    scan,
)

FLUTTER = "name: a\ndependencies:\n  flutter:\n    sdk: flutter\n"


def test_the_framework_is_read_from_the_two_files_at_the_top(tmp_path: Path) -> None:
    flutter, rn, plain = tmp_path / "f", tmp_path / "r", tmp_path / "p"
    for f in (flutter, rn, plain):
        f.mkdir()
    (flutter / "pubspec.yaml").write_text(FLUTTER)
    (rn / "package.json").write_text(json.dumps({"devDependencies": {"react-native": "0.76"}}))
    (plain / "package.json").write_text("not json")
    assert guess_framework(flutter) == ("flutter", "its pubspec.yaml uses Flutter")
    assert guess_framework(rn) == ("react-native", "its package.json needs react-native")
    assert guess_framework(plain) == ("native", "")
    assert guess_framework(tmp_path) == ("native", "")


def test_the_two_files_are_read_through_the_guard(tmp_path: Path,
                                                  monkeypatch: pytest.MonkeyPatch) -> None:
    """`pubspec.yaml -> /outside/file` was followed and decided the framework, and a file
    of any size was read whole."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "pubspec.yaml").write_text(FLUTTER)
    (outside / "package.json").write_text(json.dumps({"dependencies": {"expo": "~52"}}))
    linked = tmp_path / "linked"
    linked.mkdir()
    os.symlink(outside / "pubspec.yaml", linked / "pubspec.yaml")
    os.symlink(outside / "package.json", linked / "package.json")
    with scan.noting() as noted:
        assert guess_framework(linked) == ("native", "")
    assert sorted(noted.values()) == ["a link", "a link"]
    # and the graph read after the guess says the two files were not read
    graph = analyze(App("demo", Framework.NATIVE), Platform.ANDROID, linked)
    assert graph.left_out == [LeftOut("package.json", "a link"), LeftOut("pubspec.yaml", "a link")]
    large = tmp_path / "large"
    large.mkdir()
    (large / "pubspec.yaml").write_text(FLUTTER + "#" * 500)
    assert guess_framework(large)[0] == "flutter"
    monkeypatch.setattr(scan, "MAX_FILE_BYTES", 100)
    assert guess_framework(large) == ("native", "")


def test_native_code_is_read_for_each_platform_it_has_a_reader_for(tmp_path: Path) -> None:
    assert detect.platforms(Framework.NATIVE, tmp_path) == [Platform.ANDROID, Platform.IOS]
    assert detect.platforms(Framework.COMPOSE_MULTIPLATFORM, tmp_path) == [
        Platform.ANDROID, Platform.IOS]
    assert detect.platforms(Framework.NATIVE_COMPOSE, tmp_path) == [Platform.ANDROID]
    assert detect.platforms(Framework.SWIFTUI, tmp_path) == [Platform.IOS]


def test_one_toolkit_for_both_platforms_is_read_once(tmp_path: Path) -> None:
    """A Flutter or React Native app's screens are the same code on both platforms: one
    graph, for the platform the folder has an app for."""
    assert detect.platforms(Framework.FLUTTER, tmp_path) == [Platform.ANDROID]
    (tmp_path / "ios" / "Runner.xcodeproj").mkdir(parents=True)
    assert detect.platforms(Framework.REACT_NATIVE, tmp_path) == [Platform.IOS]
    (tmp_path / "android" / "app").mkdir(parents=True)
    (tmp_path / "android" / "app" / "AndroidManifest.xml").write_text("<manifest/>")
    assert detect.platforms(Framework.FLUTTER, tmp_path) == [Platform.ANDROID]


def test_what_was_looked_for_is_said_in_words() -> None:
    both = detect.looked_for(Framework.NATIVE, [Platform.ANDROID, Platform.IOS])
    assert both == ("Android screens (views, compose: .java .kt files) and "
                    "iOS screens (uikit, swiftui: .m .swift files)")
    assert detect.looked_for(Framework.FLUTTER, [Platform.ANDROID]) == (
        "Android screens (flutter: .dart files)")
