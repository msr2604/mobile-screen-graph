# mobile-screen-graph

[![ci](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/CONTRIBUTING.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25038411.svg)](https://doi.org/10.5281/zenodo.25038411)

**Point it at a mobile app's source code. It lists the screens it finds, the ways it can
see to get from one to another, and which screens a signed-out user can reach. Tell it
what a test saw, and it says how much of the app the test covered.** It reads code without
running it, so the counts are a careful estimate, not a guarantee that nothing is missed.

It reads code only: no phone, no build, no AI model, and nothing to install besides
Python. It is free and open source, made by Mayuresh Raut.

![How it works: the app's source code goes to the reader for how the app is built (Android, iOS, Flutter or React Native), which finds screens and paths; each is marked in scope or out of scope; the result is a screen graph as a summary, JSON, Graphviz or Python objects](https://raw.githubusercontent.com/msr2604/mobile-screen-graph/main/docs/images/how-it-works.svg)

## 🚀 Try it

```bash
pip install mobile-screen-graph
mobile-screen-graph wikimedia/apps-android-wikipedia
```

It clones the Wikipedia Android app and prints the counts (157 screens, 137 of them in
scope; 311 paths, 269 in scope), then the screens and the paths. `screen-graph` is the
same command under a shorter name, and the examples below use it:

```bash
screen-graph ~/code/my-app                                   # a folder on your machine
screen-graph owner/app --platform ios                        # only the iOS app
screen-graph owner/app --framework flutter --subdir mobile   # the app sits in a subfolder
screen-graph owner/app --all                                 # every screen and path, not the first 25
screen-graph owner/app --json graph.json --mermaid graph.mmd # save the graph, and a picture of it
screen-graph owner/app --json - | jq .summary                # print the JSON instead
screen-graph owner/app --rule in:SuccessStories              # override a scope rule
```

You do not have to say what the app is: the folder is read as Android and as iOS, and the
one with screens is shown (both, when both have some). Flutter and React Native are told
from `pubspec.yaml` and `package.json`. This page describes `main`; `pip` installs the
newest release, which can be a little behind ([CHANGELOG](https://github.com/msr2604/mobile-screen-graph/blob/main/CHANGELOG.md)).

## 📋 What you get back

A small app from this repository's tests:

```text
$ screen-graph tests/labelled/android/notes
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

**Scope** is `in` when a signed-out user can get there, else why not (`sign_in`,
`internal`, `unlinked`, `safety`, `unseen`). **How sure** is `call` when a navigation call
opens the screen right there, `reference` when the code only names it. What it could not
read is said in `note:` lines.

The same graph from `--mermaid`: dashed screens are out of scope, the thick border is the
start screen, a dotted arrow is a path that is out of scope or only names its screen.

```mermaid
flowchart LR
  s0["AboutActivity"]
  s1["DeleteDialog"]
  s2["MainActivity"]:::start
  s3["NoteActivity"]
  s4["SearchActivity"]
  s5["SettingsActivity"]
  s6["DebugActivity"]:::out
  s7["LoginActivity"]:::out
  s2 -->|"push"| s3
  s2 -->|"push"| s4
  s2 -->|"push"| s5
  s3 -->|"modal"| s1
  s5 -->|"push"| s0
  s2 -.->|"push"| s6
  s5 -.->|"push"| s7
  classDef out stroke-dasharray:4 4,color:#888,stroke:#888
  classDef start stroke-width:3px
  linkStyle 5,6 stroke:#888
```

## 📏 Coverage

Write down which screens were showing at each step of a test (by hand, a script or an AI
agent), and `cover` says how much of the graph it reached. Two walks, in
[`docs/examples/seen.json`](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/examples/seen.json):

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

Only in-scope screens and paths count. A path A -> B is covered when B showed up right
after a step where A was showing, or inside A at the same step (the first screen named in
a step hosts the ones after it). `--json cover.json` (or `--json -`) gives the same
numbers as JSON, and `--graph graph.json` measures against a graph saved earlier.

## 🧾 The files

The package's contract. The graph JSON is **schema 2**: fields may be added under that
number; a changed field gets a new one. Every field and value: [docs/output.md](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/output.md).

| In the graph JSON | What it holds |
|---|---|
| `schema`, `app`, `platform`, `root`, `commit` | `2`, the app's name, `android` or `ios`, where the app sits in the source (`.` is the top), the commit read |
| `start` | the screen the app opens on (`""` when it could not be told) |
| `summary` | the counts: `screens`, `paths`, `screens_in_scope`, `paths_in_scope`, and one per out-of-scope reason |
| `screens[]` | `name`, `kind`, `file`, `line`, `scope`, `why` (when out of scope), `texts` (words only this screen draws) |
| `paths[]` | `src`, `dst`, `sites` (each `file:line` that opens it), `scope`, `why`, `certainty`, `how`, `trigger` |
| `notes[]` | what a person should know about the count, in words |
| `left_out[]` | `file`, `why`: what was not read (a link, too large, a folder of tests) |

| In SEEN.json | What it holds |
|---|---|
| the file | a list of walks; each walk starts the app afresh |
| a walk | a list of steps, in order |
| a step's `screens` | the names of the screens showing, outermost first (an activity, then the fragment inside it) |
| a step's `reopened` | `true` when the app had just been reopened: no path is counted from the screen before. Optional, `false` when left out |

## What it understands

| App built with | It reads |
|---|---|
| Android | activities, fragments and dialogs; Jetpack Compose destinations and route types |
| iOS | UIKit view controllers; SwiftUI views, sheets and route enums |
| Flutter | GoRouter (typed routes too), auto_route, GetX, page routes and named routes |
| React Native | React Navigation, react-native-navigation, Expo Router (file routes), an app's own route switch |
| Compose Multiplatform | the Android and iOS readers together |

Each folder under [`src/mobile_screen_graph/`](https://github.com/msr2604/mobile-screen-graph/tree/main/src/mobile_screen_graph) has a README with the details and what it cannot read yet.

## 🐍 Use it from Python

```python
from pathlib import Path
from mobile_screen_graph import App, Framework, Platform, analyze, cover

graph = analyze(App("notes", Framework.NATIVE), Platform.ANDROID, Path("tests/labelled/android/notes"))
walks = [[{"screens": ["MainActivity"]}, {"screens": ["SettingsActivity"]}]]
result = cover(graph, walks)
print(result.screens_reached, "of", result.screens_in_scope, "missed:", result.missed)
print(graph.to_dict()["summary"])          # the JSON above; SourceMap.from_dict reads it back
```

## Good to know

- It reads code with patterns, not a compiler. It is fast (seconds for a large app), and
  it can be wrong. Small hand-counted apps (`tests/labelled/`) and the pinned Wikipedia
  numbers check it against a person's count.
- It only reads files inside the folder you give it. Links, very large files, tests and
  downloaded libraries are left out, and it says which (`left_out`).
- Exit codes: 0 when screens were found, 1 when none were (it says what it looked for),
  2 when the source, an option or a file is wrong.
- Nothing is sent anywhere, and the JSON never names a folder on your machine. A git
  address needs git and is cloned once into `~/.cache/mobile-screen-graph`. More on all
  of this: [docs/output.md](https://github.com/msr2604/mobile-screen-graph/blob/main/docs/output.md).

> **About the name.** This project is **mobile-screen-graph**. It is not affiliated with, or
> endorsed by, any other tool or product called "ScreenGraph" or "Screen Graph".

## 👋 Using it? Tell us

If mobile-screen-graph helped you, even once, please
[say so with this short form](https://github.com/msr2604/mobile-screen-graph/issues/new?template=using-this.yml).
It takes a minute. Knowing who uses it, and what for, decides what gets built next. Tick
the box and you are added to [ADOPTERS.md](https://github.com/msr2604/mobile-screen-graph/blob/main/ADOPTERS.md).

## 📚 How to cite

If it helps your work, please cite it. GitHub's **Cite this repository** button gives the
entry from [CITATION.cff](https://github.com/msr2604/mobile-screen-graph/blob/main/CITATION.cff).
DOI (all versions): [10.5281/zenodo.25038411](https://doi.org/10.5281/zenodo.25038411).
Author: Mayuresh Raut ([ORCID 0009-0009-4209-4029](https://orcid.org/0009-0009-4209-4029)).

## License

[Apache License 2.0](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE). You can use, change and share it freely.
Copies must keep the [NOTICE](https://github.com/msr2604/mobile-screen-graph/blob/main/NOTICE) file.
