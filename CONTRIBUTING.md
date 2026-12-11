# 🤝 Contributing

## 🚀 Start

```bash
make setup        # a virtual environment with the package and its dev tools
make check        # lint (ruff), types (mypy --strict), tests (pytest)
```

CI runs `make check` on Python 3.12 to 3.14. The package uses the standard library only.

## 🧱 How the code is organised

Lowest layer first. A part uses only the layers below it.

| Layer | Parts | What |
|---|---|---|
| Base | `errors`, `kinds`, `model`, `code`, `words`, `lang/` | types, text helpers |
| Shared reading | `scan`, `scope`, `reader`, `triggers` | file guard, scope, reader shape |
| Toolkits | `android/`, `ios/`, `flutter/`, `react_native/` | one reader each, independent |
| Wiring | `registry`, `analyzer`, `detect` | which readers run on a folder |
| Using a graph | `coverage`, `show` | coverage and pictures; no file reads |
| Edges | `checkout`, `cli`, `__init__` | git, the command, the public API |

`tests/test_architecture.py` enforces this. Move code; do not loosen the rule.

## 🧩 Adding a toolkit

1. A folder next to `flutter/` with a `ToolkitReader` (`reader.py`).
2. One line in `registry.py`; the name in `kinds.Framework`.
3. A `README.md` with **Takes in**, **Gives back**, **Depends on**.
4. Tests on a small made-up app, like `tests/test_flutter.py`.

## 🧪 Tests

- No test needs the network.
- Name a test for what it protects: `test_a_file_is_not_a_source`.
- A fixed count comes with the small app that showed it (`tests/test_counts.py`).

## 🥇 The golden test

`tests/test_golden.py` checks the Wikipedia Android app at the commit pinned in
`tests/golden/wikipedia-android.json`. CI runs it (`golden.yml`). Locally it needs the source:

```bash
SCREEN_GRAPH_GOLDEN=/path/to/apps-android-wikipedia make test
```

To move the counts on purpose, add `SCREEN_GRAPH_GOLDEN_WRITE=1`, check the diff, note it
in the changelog.

## 📦 Releasing

One-time setup:

1. On PyPI, add a trusted GitHub publisher: workflow `release.yml`, environment `pypi`.
2. In GitHub *Settings → Environments*, create `pypi` with yourself as required reviewer.
3. Optional: Zenodo for a DOI per release.

Each release:

1. Set the version in `__init__.py`, `CITATION.cff` and `CHANGELOG.md` (a test checks).
2. `make check`, commit, push.
3. Publish a GitHub release tagged `v0.1.0` style. The workflow tests and builds, then waits for your approval in the Actions tab before it publishes.
