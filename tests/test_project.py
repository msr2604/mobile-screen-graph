"""The project's own files agree with each other: one version everywhere, every link in
the docs to a file of this repository points at a file that exists, and the README shows
what the command really prints."""

import json
import re
from pathlib import Path

import mobile_screen_graph
from mobile_screen_graph import App, Framework, Platform, analyze, cover, show
from mobile_screen_graph.model import SCHEMA

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/msr2604/mobile-screen-graph"


def test_the_version_is_the_same_everywhere() -> None:
    version = mobile_screen_graph.__version__
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert f"\nversion: {version}\n" in citation
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    top = re.search(r"^## (\S+) \((\d{4}-\d\d-\d\d|unreleased)\)", changelog, re.M)
    assert top is not None
    assert top.group(1) == version
    # the date in the citation is the newest release's: a version still being worked on
    # ("unreleased") has none yet
    released = re.search(r"^## \S+ \((\d{4}-\d\d-\d\d)\)", changelog, re.M)
    assert released is not None
    assert f"\ndate-released: {released.group(1)}\n" in citation


def test_links_into_the_repository_point_at_files_that_exist() -> None:
    docs = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", *ROOT.glob("docs/*.md"),
            *ROOT.glob("src/mobile_screen_graph/*/README.md")]
    pattern = re.compile(re.escape(REPO) + r"/(?:blob|tree)/main/([^)\s#]+)"
                         r"|raw\.githubusercontent\.com/msr2604/mobile-screen-graph/main/([^)\s]+)")
    missing = []
    for doc in docs:
        for match in pattern.finditer(doc.read_text(encoding="utf-8")):
            target = match.group(1) or match.group(2)
            if not (ROOT / target).exists():
                missing.append(f"{doc.name}: {target}")
    assert not missing, missing


def test_every_folder_readme_names_only_files_that_exist() -> None:
    package = ROOT / "src" / "mobile_screen_graph"
    for readme in package.glob("*/README.md"):
        for name in re.findall(r"`([\w/]+\.py)`", readme.read_text(encoding="utf-8")):
            assert (readme.parent / name).exists() or (package / name).exists(), (readme, name)


def test_the_readme_shows_what_the_command_really_prints() -> None:
    """The lists and the coverage in the README, and the Mermaid picture in the example
    page, are the command's own output for the small app in
    `tests/labelled/android/notes`, and the walks shown are the example file. (The README
    is also the PyPI page, which draws no Mermaid, so the picture lives in docs.)"""
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    example = (ROOT / "docs" / "example.md").read_text(encoding="utf-8")
    graph = analyze(App("notes", Framework.NATIVE), Platform.ANDROID,
                    ROOT / "tests" / "labelled" / "android" / "notes")
    assert show.listing_text(graph) in readme
    assert "```mermaid\n" + show.to_mermaid(graph)[0] + "```" in example
    seen = (ROOT / "docs" / "examples" / "seen.json").read_text(encoding="utf-8")
    assert "```json\n" + seen + "```" in readme
    assert show.coverage_text(cover(graph, json.loads(seen))) in readme
    assert f'"schema": {SCHEMA}' in (ROOT / "docs" / "output.md").read_text(encoding="utf-8")
    assert f"**schema {SCHEMA}**" in readme
