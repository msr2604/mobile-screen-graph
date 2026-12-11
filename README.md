# mobile-screen-graph

[![ci](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/CONTRIBUTING.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25038411.svg)](https://doi.org/10.5281/zenodo.25038411)

Read a mobile app's source code. Get its screens, the paths between them, and how much of
them a test covered. No phone, no build, no AI model. Only Python.

## 🚀 Start

```bash
pip install mobile-screen-graph
git clone https://github.com/msr2604/mobile-screen-graph && cd mobile-screen-graph
screen-graph tests/labelled/android/notes     # a small app from the tests
```

```text
8 screens (6 in scope), 7 paths (5 in scope)
start: MainActivity
out of scope: 1 sign in, 1 internal
how sure: 7 paths are navigation calls, 0 only name the screen
opened by: 3 menu, 1 tap
opens as: 6 push, 1 modal
screens (8): name, kind, file:line, scope
  AboutActivity     activity  app/src/main/java/com/example/notes/AboutActivity.kt:3     in
  DeleteDialog      dialog    app/src/main/java/com/example/notes/DeleteDialog.kt:3      in
  MainActivity      activity  app/src/main/java/com/example/notes/MainActivity.kt:3      in
  NoteActivity      activity  app/src/main/java/com/example/notes/NoteActivity.kt:3      in
  SearchActivity    activity  app/src/main/java/com/example/notes/SearchActivity.kt:3    in
  SettingsActivity  activity  app/src/main/java/com/example/notes/SettingsActivity.kt:3  in
  DebugActivity     activity  app/src/main/java/com/example/notes/DebugActivity.kt:3     internal
  LoginActivity     activity  app/src/main/java/com/example/notes/LoginActivity.kt:3     sign_in
paths (7): from -> to, how sure
  MainActivity -> NoteActivity       call
  MainActivity -> SearchActivity     call
  MainActivity -> SettingsActivity   call
  NoteActivity -> DeleteDialog       call
  SettingsActivity -> AboutActivity  call
  MainActivity -> DebugActivity      call  out: internal
  SettingsActivity -> LoginActivity  call  out: sign_in
```

Now say what a test saw, one walk per list. This is `docs/examples/seen.json`:

```json
[
 [{"screens": ["MainActivity"], "reopened": true}, {"screens": ["SettingsActivity"]},
  {"screens": ["AboutActivity"]}, {"screens": ["LoginActivity"]}],
 [{"screens": ["MainActivity"]}, {"screens": ["NoteActivity", "DeleteDialog"]},
  {"screens": ["HelpActivity"]}]
]
```

```text
$ screen-graph cover tests/labelled/android/notes --seen docs/examples/seen.json
screens: 5 of 6 in scope reached (83%)
paths: 4 of 5 in scope covered (80%)
walks: 2
reached (5): AboutActivity, DeleteDialog, MainActivity, NoteActivity, SettingsActivity
missed (1): SearchActivity
covered paths (4): MainActivity -> NoteActivity, MainActivity -> SettingsActivity, NoteActivity -> DeleteDialog, SettingsActivity -> AboutActivity
reached but out of scope (1): LoginActivity
reached but not in the graph (1): HelpActivity
```

`mobile-screen-graph` is the same command under its full name. Inside a git checkout it
also prints `read at commit …`. The source can be a folder or a git address (`owner/app`).

![How it works: source code goes to the reader for Android, iOS, Flutter or React Native; it finds screens and paths, marks each in or out of scope, and gives a summary, JSON, Graphviz or Python objects](https://raw.githubusercontent.com/msr2604/mobile-screen-graph/main/docs/images/how-it-works.svg)

## 📥 Input → 📤 Output

| | |
|---|---|
| **You give** | a folder or git address of an Android, iOS, Flutter or React Native app (found for you; `--platform`, `--framework`, `--subdir` to choose) |
| **For coverage** | a `SEEN.json`: walks, each a list of steps with the `screens` showing |
| **You get** | the lists above; `--json` graph (**schema 2**), `--mermaid`, `--dot`; `cover --json` numbers |
| **Exit code** | 0 screens found, 1 none found, 2 a bad source, option or file |
| **Needs** | Python 3.12+. git only for a git address. No model, no phone, no network for a folder |

## 🧩 Use it in code

```python
from pathlib import Path
from mobile_screen_graph import App, Framework, Platform, analyze, cover

graph = analyze(App("notes", Framework.NATIVE), Platform.ANDROID, Path("tests/labelled/android/notes"))
result = cover(graph, [[{"screens": ["MainActivity"]}, {"screens": ["SettingsActivity"]}]])
print(result.screens_reached, "of", result.screens_in_scope)   # 2 of 6
```

## 📚 More

[The example, drawn](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/example.md) · [Graph JSON](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/output.md) · [Scope](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/scope.md) · [Coverage](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/coverage.md) · [How it reads](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/how-it-reads.md)
· [What leaves your machine](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/what-leaves-your-machine.md) · [Responsible use](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/responsible-use.md) · [CHANGELOG](https://github.com/msr2604/mobile-screen-graph/blob/main/CHANGELOG.md) (`pip` gets the newest release, which can be behind `main`).
Per platform: [Android](https://github.com/msr2604/mobile-screen-graph/blob/main/src/mobile_screen_graph/android/README.md) · [iOS](https://github.com/msr2604/mobile-screen-graph/blob/main/src/mobile_screen_graph/ios/README.md) · [Flutter](https://github.com/msr2604/mobile-screen-graph/blob/main/src/mobile_screen_graph/flutter/README.md) · [React Native](https://github.com/msr2604/mobile-screen-graph/blob/main/src/mobile_screen_graph/react_native/README.md).

## 🤝 Help

[Contributing](https://github.com/msr2604/mobile-screen-graph/blob/main/CONTRIBUTING.md) · [Security](https://github.com/msr2604/mobile-screen-graph/blob/main/SECURITY.md) · Using it? [Tell us with this short form](https://github.com/msr2604/mobile-screen-graph/issues/new?template=using-this.yml) and join [ADOPTERS.md](https://github.com/msr2604/mobile-screen-graph/blob/main/ADOPTERS.md).
Cite it with GitHub's **Cite this repository** button ([CITATION.cff](https://github.com/msr2604/mobile-screen-graph/blob/main/CITATION.cff)), DOI [10.5281/zenodo.25038411](https://doi.org/10.5281/zenodo.25038411). Author: Mayuresh Raut ([ORCID 0009-0009-4209-4029](https://orcid.org/0009-0009-4209-4029)).
Not affiliated with, or endorsed by, any other tool or product called "ScreenGraph" or "Screen Graph".

## 📜 Licence

[Apache License 2.0](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE). Copies must keep the [NOTICE](https://github.com/msr2604/mobile-screen-graph/blob/main/NOTICE) file.
