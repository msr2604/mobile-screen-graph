"""What a source folder holds, told from its files: how the app's screens are built (its
framework) and which platforms it has an app for. Used when the caller does not say.
"""

import json
import os
import re
from pathlib import Path

from mobile_screen_graph import registry, scan
from mobile_screen_graph.kinds import Framework, Platform

_NOT_APP = {".git", "node_modules", "build", "Pods", ".gradle", "DerivedData", ".build",
            "Carthage", ".dart_tool", ".venv"}


def guess_framework(folder: Path) -> tuple[str, str]:
    """(framework, why) from the files at the top of the app's folder: Flutter when its
    pubspec.yaml uses Flutter, React Native when its package.json needs react-native or
    expo, else native (with no why: that is the default). The two files are read like any
    other (`scan.read_inside`): not through a link, not when too large."""
    pubspec, package = scan.FRAMEWORK_FILES
    if re.search(r"(?m)^\s+(?:sdk:\s*)?flutter\b", scan.read_inside(folder / pubspec, folder)):
        return Framework.FLUTTER.value, "its pubspec.yaml uses Flutter"
    try:
        data = json.loads(scan.read_inside(folder / package, folder) or "{}")
    except ValueError:
        data = {}
    needs = {**(data.get("dependencies") or {}), **(data.get("devDependencies") or {})} \
        if isinstance(data, dict) else {}
    for name in ("react-native", "expo"):
        if name in needs:
            return Framework.REACT_NATIVE.value, f"its package.json needs {name}"
    return Framework.NATIVE.value, ""


def guess_platform(folder: Path, top: Path | None = None) -> Platform:
    """Android, unless the folder holds no Android app (no AndroidManifest.xml) but does
    hold an iOS one (an Xcode project or Swift package). With a sub-folder, the Xcode
    project usually sits above the app's folder (`top`), so the folders up to `top` count
    too. Only names are looked at; no file is read."""
    if top is not None and folder != top and not _has_android(folder):
        above = folder
        while above.resolve().is_relative_to(top.resolve()):
            if _ios_marks(above):
                return Platform.IOS
            if above.resolve() == top.resolve():
                break
            above = above.parent
    ios = False
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in _NOT_APP and not d.endswith(".xcodeproj")]
        if "AndroidManifest.xml" in files:
            return Platform.ANDROID
        ios = ios or _ios_marks(Path(here))
    return Platform.IOS if ios else Platform.ANDROID


def platforms(framework: Framework, folder: Path, top: Path | None = None) -> list[Platform]:
    """The platforms worth reading `folder` for, when the caller names none. A toolkit of
    its own per platform (native code): each platform the framework has a reader for,
    Android first; the caller reads each and keeps the ones with screens. One toolkit for
    both (Flutter, React Native): the screens are the same code on either, so one
    platform, the one the folder has an app for (`guess_platform`)."""
    readers = {p: registry.readers_for(framework, p) for p in Platform}
    if any(r.platform is None for found in readers.values() for r in found):
        return [guess_platform(folder, top)]
    return [p for p in Platform if readers[p]]


def looked_for(framework: Framework, wanted: list[Platform]) -> str:
    """In words, what was looked for in a folder where no screen was found: each
    platform's toolkits and the kinds of file their code is in."""
    said = []
    for platform in wanted:
        readers = registry.readers_for(framework, platform)
        exts = sorted({e for r in readers for e in r.code_exts})
        said.append(f"{platform.label} screens ({', '.join(r.toolkit for r in readers)}: "
                    f"{' '.join(exts)} files)")
    return " and ".join(said) or f"{framework.value} screens"


def _ios_marks(folder: Path) -> bool:
    try:
        names = os.listdir(folder)
    except OSError:
        return False
    return "Package.swift" in names or any(
        d.endswith((".xcodeproj", ".xcworkspace")) for d in names)


def _has_android(folder: Path) -> bool:
    for _, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in _NOT_APP]
        if "AndroidManifest.xml" in files:
            return True
    return False
