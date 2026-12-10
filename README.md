# mobile-screen-graph

[![ci](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml/badge.svg)](https://github.com/msr2604/mobile-screen-graph/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://github.com/msr2604/mobile-screen-graph/blob/main/CONTRIBUTING.md)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25038411.svg)](https://doi.org/10.5281/zenodo.25038411)

**Point it at a mobile app's source code. It lists every screen, every way to get from
one screen to another, and which screens a signed-out user can actually reach.**

The command is `mobile-screen-graph` (`screen-graph` for short). It reads code only: no phone, no build, no AI model, and
nothing to install besides Python. It is free and open source, made by Mayuresh Raut.

![How it works: the app's source code goes to the reader for how the app is built (Android, iOS, Flutter or React Native), which finds screens and paths; each is marked in scope or out of scope; the result is a screen graph as a summary, JSON, Graphviz or Python objects](https://raw.githubusercontent.com/msr2604/mobile-screen-graph/main/docs/images/how-it-works.svg)

## Why

To know how much of an app a test (by hand, a script or an AI agent) really covered,
you first need the whole map: how many screens there are, and how they link up. This
tool draws that map from the code, so you can say "the test reached 41 of 137 screens"
instead of guessing.

## Try it

```bash
pip install mobile-screen-graph
screen-graph wikimedia/apps-android-wikipedia
```

This page describes the code on `main`; `pip` installs the newest release, which can be a
little behind (see the [CHANGELOG](https://github.com/msr2604/mobile-screen-graph/blob/main/CHANGELOG.md)).
Reading a git address needs git; a folder on disk needs nothing but Python.

It clones the Wikipedia Android app from GitHub and prints:

```text
157 screens (137 in scope), 311 paths (269 in scope)
start: MainActivity
read at commit 94243dd87dd9
out of scope: 7 sign in, 4 internal, 5 unlinked, 4 safety
how sure: 244 paths are navigation calls, 67 only name the screen
opened by: 118 tap, 17 menu, 5 automatic, 4 link
opens as: 198 push, 41 modal, 5 replace
note: ...what it could not read, said plainly
```

More ways to run it:

```bash
screen-graph ~/code/my-app                                   # a folder on your machine
screen-graph owner/app --platform ios --framework swiftui    # an iOS app
screen-graph owner/app --update                             # read the newest commit, not the old clone
screen-graph owner/app --framework flutter --subdir mobile   # the app sits in a subfolder
screen-graph owner/app --json graph.json --dot graph.dot     # save the whole graph
screen-graph owner/app --rule in:SuccessStories              # override a scope rule
dot -Tsvg graph.dot > graph.svg                              # draw it (needs Graphviz)
```

## What it understands

| App built with | It reads |
|---|---|
| Android | activities, fragments and dialogs; Jetpack Compose destinations and route types |
| iOS | UIKit view controllers; SwiftUI views, sheets and route enums |
| Flutter | GoRouter (typed routes too), auto_route, GetX, page routes and named routes |
| React Native | React Navigation, react-native-navigation, Expo Router (file routes), an app's own route switch |
| Compose Multiplatform | the Android and iOS readers together |

Each folder under [`src/mobile_screen_graph/`](https://github.com/msr2604/mobile-screen-graph/tree/main/src/mobile_screen_graph)
has a README with the details, and the list of what it cannot read yet.

## What you get back

Every **screen** has a name, a kind, the file and line it is declared on, and a scope.
Every **path** names the line of code that opens it, so any count can be checked by hand:

```json
{"src": "ArticleEditDetailsFragment", "dst": "LinkPreviewDialog",
 "sites": ["app/src/main/java/org/wikipedia/diff/ArticleEditDetailsFragment.kt:322"],
 "scope": "in", "certainty": "call", "how": "modal", "trigger": "tap"}
```

Each path also says:

- **How sure** it is (`certainty`): `call` when a navigation call shows the screen right
  there, `reference` when the code only makes or names the screen. A tool that runs the
  app can mark a path it watched happen as `seen` (`graph.mark_seen("A", "B")`).
- **How it opens** (`how`): `push`, `replace`, `modal` (a sheet or dialog), `tab`,
  `embed` (drawn inside the screen), or `start`.
- **What sets it off** (`trigger`): `tap`, `menu`, `automatic` (when a screen loads), or
  `link` (a deep link or notification).

A label it cannot tell is left empty, never guessed.

**Scope** says whether a signed-out user can get there. Out of scope are screens that
need an account, and the sign-in screens themselves (`sign_in`: a signed-out user can open
one, but a walk that never signs in goes no further; the app's start screen is never put
out this way), developer screens (`internal`), screens no code opens
(`unlinked`), screens behind paying or publishing (`safety`), and screens a tester
watching the phone cannot tell apart (`unseen`). Each comes with the reason.

When a built-in rule gets your app wrong (a library app's `CheckoutActivity` lends books),
give `analyze` your own rules: `ScopeRule(pattern, scope, why)`. They match a screen's name,
or a path's `"Source -> Destination"`, and win over the built-in rules, so scope `in` puts
a screen back.

## Use it from Python

```python
from pathlib import Path
from mobile_screen_graph import App, Framework, Platform, analyze

app = App(id="wikipedia", framework=Framework.NATIVE)
graph = analyze(app, Platform.ANDROID, Path("~/code/wiki").expanduser())
print(graph.summary()["screens_in_scope"], graph.start)
for path in graph.paths:
    print(path.src, "->", path.dst, path.sites[0])
```

`analyze` takes any object with `id`, `framework`, `source_subdir` and `scope_rule`
attributes, so your own app records work as they are.

## Good to know

- It reads code with patterns, not a compiler. It is fast (seconds for a large app), and
  it can be wrong: code written in a way its patterns do not know is missed or misread,
  and not every such case is noted. Small hand-counted apps for each platform
  (`tests/labelled/`) check it against a person's count.
- Without `--platform`, a folder with no Android app but an Xcode project (there, or above
  `--subdir`) is read as iOS. Without `--framework`, a folder whose `pubspec.yaml` uses
  Flutter, or whose `package.json` needs `react-native` or `expo`, is read as that, and it
  says so.
- Folders named `docs`, `scripts`, `test`, `tests` or `build` are left out near the top of
  the repository (`docs/`, `app/build/`, `src/test/`), not inside the app's code
  (`lib/features/test/` is read).
- Exit codes: 0 when screens were found, 1 when none were (it says what to check), 2 when
  the source, an option or an output file is wrong.
- A git address is cloned once and read as it was then; the summary says which commit.
  Add `--update` to move it to the newest commit first. Clones stay in
  `~/.cache/mobile-screen-graph` (or `--cache`) until you delete that folder.
- Scope rules read names word by word, so some guesses are wrong: `SuccessStoriesActivity`
  is kept, but a screen called `TesterActivity` is taken as internal. `--rule SCOPE:PATTERN`
  (or `ScopeRule` from Python) sets the scope of matching names over the built-in rules.
- The Wikipedia numbers above are checked by a test at that commit
  (`tests/test_golden.py`), so a change that moves them is seen.
- The JSON file names where the app sits inside the repository (`root`), never the folder
  on your machine, so it is safe to share.
- Private repositories use your own git sign-in. It never asks for or stores a password.
- Nothing is sent anywhere. The code stays on your machine.

> **About the name.** This project is **mobile-screen-graph**. It is not affiliated with, or
> endorsed by, any other tool or product called "ScreenGraph" or "Screen Graph".

## 👋 Using it? Tell us

If mobile-screen-graph helped you, even once, please
[say so with this short form](https://github.com/msr2604/mobile-screen-graph/issues/new?template=using-this.yml).
It takes a minute. Knowing who uses it, and what for, decides what gets built next. Tick
the box and you are added to [ADOPTERS.md](https://github.com/msr2604/mobile-screen-graph/blob/main/ADOPTERS.md).

## 📚 How to cite

If it helps your work, please cite it. GitHub's **Cite this repository** button (on the
right of the repository page) gives the entry from
[CITATION.cff](https://github.com/msr2604/mobile-screen-graph/blob/main/CITATION.cff).

DOI (all versions): [10.5281/zenodo.25038411](https://doi.org/10.5281/zenodo.25038411).

Author: Mayuresh Raut ([ORCID 0009-0009-4209-4029](https://orcid.org/0009-0009-4209-4029)).

## License

[Apache License 2.0](https://github.com/msr2604/mobile-screen-graph/blob/main/LICENSE). You can use, change and share it freely.
Copies must keep the [NOTICE](https://github.com/msr2604/mobile-screen-graph/blob/main/NOTICE) file.
