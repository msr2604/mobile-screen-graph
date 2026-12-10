# Contributing

## Setup

```bash
make setup        # a virtual environment with the package and its dev tools
make check        # lint (ruff), types (mypy --strict), tests (pytest)
```

`make check` is exactly what CI runs, on Python 3.12, 3.13 and 3.14. A change is ready
when it passes. The package uses the standard library only; keep it that way.

## How the code is organised

Lowest layer first. A part uses only the layers below it:

| Layer | Parts | What |
|---|---|---|
| Base | `errors`, `kinds`, `model`, `code`, `words`, `lang/` | the shared types and text helpers |
| Shared reading | `scan`, `scope`, `reader`, `triggers` | finding code that uses a screen; scope rules; the reader interface; how sure each path is and what sets it off |
| Toolkits | `android/`, `ios/`, `flutter/`, `react_native/` | one reader each; none uses another |
| Wiring | `registry`, `analyzer`, `detect` | which readers read an app; one app start to end; what a folder holds when the caller does not say |
| Using a graph | `coverage`, `show` | what a test reached; the graph as text, Graphviz and Mermaid. Both work on the model alone and read no file |
| Edges | `checkout`, `cli`, `__init__` | getting the code with git; the command (it reads no source file itself); the public API |

These rules are tests, not only words: `tests/test_architecture.py` reads every import and
fails when a part uses something its layer does not allow. If a change trips it, move the
code rather than loosen the rule.

## Adding a toolkit

1. A new folder next to `flutter/` with a reader that has the `ToolkitReader` shape
   (`reader.py`): `screens`, `paths`, `start`, `texts` (the words each screen draws,
   when the phone does not name its screens) and `same_screens`.
2. One line in `registry.py`, and the framework's name in `kinds.Framework`.
3. A `README.md` in the folder with **Takes in**, **Gives back**, **Depends on**, what it
   reads and what it cannot read.
4. Tests on a small made-up app, like `tests/test_flutter.py`.

## Tests

- No test needs the network: apps are a few made-up files in a temporary folder. The one
  exception, the golden test below, is skipped unless its source is given.
- Name a test for the behaviour it protects: `test_a_file_is_not_a_source`.
- A wrong count fixed comes with the small app that showed it (`tests/test_counts.py`).

## The golden test

`tests/test_golden.py` counts the Wikipedia Android app at the commit pinned in
`tests/golden/wikipedia-android.json` and checks every screen and path. It runs in CI
(`golden.yml`) when the readers change, and locally with the source at that commit:

```bash
SCREEN_GRAPH_GOLDEN=/path/to/apps-android-wikipedia make test
```

When a change moves the counts on purpose, rewrite the file with
`SCREEN_GRAPH_GOLDEN_WRITE=1` added, check the diff, update the README's example and say
why in the changelog.

## Releasing

One-time setup, by a maintainer:

1. On <https://pypi.org>, under *Publishing*, add a pending publisher for GitHub:
   project `mobile-screen-graph`, owner `msr2604`, repository `mobile-screen-graph`,
   workflow `release.yml`, environment `pypi`. No password or token is stored anywhere.
2. In the repository's *Settings → Environments*, create `pypi` with yourself as a
   required reviewer, so nothing is published without your approval.
3. Optional: switch the repository on at <https://zenodo.org> for a DOI per release.

Each release:

1. Set the version in `src/mobile_screen_graph/__init__.py` and `CITATION.cff`
   (`version`, `date-released`), and give `CHANGELOG.md` a section for it. A test fails
   when they disagree.
2. `make check`, commit, push.
3. On GitHub, publish a release with the tag `v` plus the version (`v0.1.0`). The
   `release` workflow checks the tag, tests, builds and, once approved, publishes to PyPI.
