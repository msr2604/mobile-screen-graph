"""Which folders are the app's own code: tests and downloaded libraries are not, a feature
whose name only sounds like tests is."""

from pathlib import Path

import pytest

from mobile_screen_graph import App, Framework, LeftOut, Platform, analyze, scan

IOS = App("demo", Framework.NATIVE)


def controller(name: str) -> str:
    return f"class {name}: UIViewController {{}}\n"


def app(root: Path, files: dict[str, str]) -> Path:
    for rel, name in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(controller(name))
    return root


@pytest.mark.parametrize("path", [
    "Features/LabTests/LabTestsViewController.swift", "App/Screens/PracticeTests/P.swift",
    "lib/features/speedTest/speed_page.dart", "src/screens/abTest/AbTest.tsx",
    "Sources/Contests/ContestsView.swift", "app/src/main/java/com/acme/LabTests/A.kt",
])
def test_a_feature_named_like_tests_is_the_apps_code(path: str) -> None:
    assert not scan.skipped(path)


@pytest.mark.parametrize("path", [
    "Tests/A.swift", "UITests/A.swift", "UnitTests/A.swift", "Integration_Tests/A.swift",
    "App/SnapshotTests/A.swift", "app/src/androidTest/java/a/A.kt",
    "app/src/testShared/java/a/A.kt", "shared/src/commonTest/kotlin/a/A.kt",
    "shared/src/iosTest/kotlin/a/A.kt", "app/src/androidUnitTest/kotlin/a/A.kt",
    "app/src/testDebug/java/a/A.kt", "src/__tests__/a.tsx", "app/src/test/java/a/A.kt",
    # a Gradle source set of tests under any name: the folder that holds java/ or kotlin/
    "app/src/robolectricTest/java/a/A.kt", "app/src/androidTestProd/kotlin/a/A.kt",
    "app/src/testPlay/java/a/A.kt",
])
def test_a_folder_whose_whole_name_says_tests_is_left_out(path: str) -> None:
    assert scan.skipped(path)


def test_the_tests_of_the_folder_beside_them_are_left_out_and_said(tmp_path: Path) -> None:
    """Xcode names a target's tests after it: `Acme` and `AcmeTests`, `AcmeUITests`. A
    feature folder with no such folder beside it (`LabTests`) is read."""
    root = app(tmp_path, {
        "Acme/Home.swift": "HomeViewController",
        "Acme/Features/LabTests/LabTests.swift": "LabTestsViewController",
        "Acme/Features/speedTest/Speed.swift": "SpeedViewController",
        "AcmeTests/Mock.swift": "MockViewController",
        "AcmeUITests/Fake.swift": "FakeViewController",
        "Tests/Other.swift": "OtherViewController"})
    graph = analyze(IOS, Platform.IOS, root)
    assert [s.name for s in graph.screens] == [
        "HomeViewController", "LabTestsViewController", "SpeedViewController"]
    assert graph.left_out == [LeftOut("AcmeTests/", "tests"), LeftOut("AcmeUITests/", "tests"),
                              LeftOut("Tests/", "tests")]
    assert ("3 folders named as tests were left out: AcmeTests/, AcmeUITests/, Tests/"
            in graph.notes)


def test_a_tests_folder_beside_an_xcode_project_is_a_test_target(tmp_path: Path) -> None:
    """The app's folder need not share the target's name: `podcasts/` and
    `PocketCastsTests/` beside `podcasts.xcodeproj`."""
    root = app(tmp_path, {
        "podcasts/Home.swift": "HomeViewController",
        "podcasts/Features/LabTests/Lab.swift": "LabTestsViewController",
        "PocketCastsTests/Helpers/Testing.swift": "TestingViewController"})
    (root / "podcasts.xcodeproj").mkdir()
    graph = analyze(IOS, Platform.IOS, root)
    assert [s.name for s in graph.screens] == ["HomeViewController", "LabTestsViewController"]
    assert graph.left_out == [LeftOut("PocketCastsTests/", "tests")]


def test_swift_package_downloads_are_not_the_apps_screens(tmp_path: Path) -> None:
    root = app(tmp_path, {
        "App/Home.swift": "HomeViewController",
        ".build/checkouts/SomeLib/Sources/Picker.swift": "LibPickerViewController",
        "SourcePackages/checkouts/Other/Sources/Sheet.swift": "LibSheetViewController"})
    graph = analyze(IOS, Platform.IOS, root)
    assert [s.name for s in graph.screens] == ["HomeViewController"]
