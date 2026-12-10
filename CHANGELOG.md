# Changelog

## 0.3.1 (2026-12-09)

Fixes from a second review. The Wikipedia counts are unchanged.

- A golden test pins the Wikipedia Android app's counts, every screen's scope and every
  path at commit 94243dd. A CI workflow (`golden`) fetches that one commit and runs it
  when the readers change, weekly and by hand.
- `--rule SCOPE:PATTERN` sets the scope of matching screens and paths from the command
  line, as `ScopeRule` does from Python. It can be repeated; the first match wins.
- "success" and "thanks" mark a safety screen only as the name's last word before the kind
  of screen (`EditSuccessActivity`, `ThankYouFragment`), so `SuccessStoriesActivity` and
  `ThanksgivingActivity` are kept.
- A source like `app/scr`, where `app` is a folder here, is said to be a missing folder
  instead of being cloned from GitHub. The clone message names the cache folder.
- The exit codes are in `--help` and the README. Platform guessing skips `.build`,
  `Carthage`, `.dart_tool` and `.venv`.
- `python -m mobile_screen_graph` is tested. The checkout docstring says the tag matching
  is for callers that pass a version; the command line never does.

Fixes from a third review. The Wikipedia counts are still unchanged.

- Small hand-counted apps, one per platform, in `tests/labelled/`: the screens, paths,
  start and scopes a person counted must come out exactly.
- No git installed: a folder on disk is read as before, and a git address says to install
  git instead of crashing.
- Without `--framework`, a folder whose `pubspec.yaml` uses Flutter, or whose
  `package.json` needs `react-native` or `expo`, is read as that, and it says so.
- `docs`, `scripts`, `test`, `tests` and `build` folders are left out only near the top of
  the repository or right under `src`/`app`, not inside the app's code
  (`lib/features/test/`). `Extensions/` and `Widgets/` folders are read as the app's code.
- With `--subdir`, an Xcode project or `Package.swift` above the subfolder makes it iOS.
- Scope: an app that opens on its sign-in screen keeps that screen and what it opens
  without signing in in scope. A screen that a router class opens from an in-scope screen
  is not ruled out by its other paths. A `--rule in:X` also brings back the screens X
  leads to. Sign-in screens now say a signed-out user can open them.
- A name like `InfoBottomSheet` or `DeleteDialogFragment` on its own is a reference, not a
  call; it still marks the path as a modal.
- Comments after JSX (`</Text> // ...`, `{x}</View> // ...`) and after text with an
  apostrophe (`Don't`) are blanked.
- iOS: a home screen with a link or words of its own is the start screen; only a view that
  just wraps one other view is skipped.
- iOS: `NavigationLink("Title") { Detail() }` opens Detail.
- iOS: private views with the same name in two files are kept apart (`Feed.Row`).
- iOS: `#Preview` blocks and `PreviewProvider` previews make no paths, in SwiftUI or UIKit.
- iOS: a route `switch` that only draws an icon or a title adds no screens, and a modifier
  argument like `.submitLabel(.search)` does not open the `search` route.
- iOS: test, preview and watch/widget/extension filters match whole words, so
  `LatestNewsView` and a `Watchlist/` folder are kept.
- iOS: a UIKit `extension HomeViewController` in its own file counts as Home's code.
- Flutter: GetX pages (`GetView<C>`, `GetWidget<C>`) are screens.
- Flutter: a page's `static const routeName` is that page's own route, so
  `HomePage.routeName` no longer matches every page.
- Flutter: a path with a value in it (`'/user/$id'`) opens `/user/:id`, and a route
  written out in full (`/user/new`) wins over one with a parameter.
- Flutter: a `>` comparison inside a route's arguments no longer hides the rest of it.
- Flutter: only the app's own `home:` sets the start screen, not `case X.home:`.
- Flutter: route paths kept in constants are read: top-level, class constants (even the
  same name in two classes) and enum values with a `path` field.
- React Native: two files that re-export each other (`export * from`) no longer crash.
- React Native: `{ screen: X }` in a TypeScript type or in navigate params is no screen
  and does not change the start.
- React Native: static configs (`createNativeStackNavigator({ screens: { Home } })`, with
  `groups`) and `const { Navigator, Screen } = create...Navigator()` are read.
- React Native: `push`, `replace`, `go` and `reset` count only on navigation objects, not
  on lists or strings.
- React Native: object navigators start on their own `initialRouteName`, else their first
  listed screen, even when a nested navigator sets its own.
- Expo Router: URLs written with a group (`/(tabs)/items/7`) match their screen.

Files read, the start screen and slow patterns.

- Files read: every toolkit reader now lists and reads files the same guarded way. A
  link is not followed, a file over 2 MB is not read, and a path that leaves the folder
  given is not read. Before, Android manifests and `res/values` files, iOS `.strings`
  and `.xcstrings` tables, and the React Native `tsconfig.json`, `jsconfig.json`, Babel
  config and `package.json` were read without these checks.
- Flutter: `arb-dir` and `template-arb-file` in `l10n.yaml` cannot point outside the
  source folder (`../..`, a full path or a link); such a file is not read.
- Folders that are never the app's code (`node_modules`, `Pods`, `.git`, `.gradle`,
  `DerivedData`, build output and the like) are no longer walked: before, every file in
  them was visited and then left out. The files read are the same.
- Compose: the start screen is the top graph's `startDestination`, not the first one in
  file order, so a nested `navigation(startDestination = ...)` in an earlier file no
  longer wins. A top graph that starts at a nested graph starts where that graph does.
- Android: when the manifest read has no launcher activity but the Compose graph has a
  start, that start is the app's (it was "not found" before).
- Slow patterns: an Android values file or manifest full of tags that never close, and a
  Swift file full of headers that never close, were read again from every tag or line,
  so the time grew with the square of the file's size. Now it grows with the size. In
  Swift, an attribute's arguments and a generic list may be up to 400 characters and a
  base list up to 2,000. In Android XML, an opening tag with a `<` inside it is not read.

## 0.3.0 (2026-12-08)

Fixes from a review, mostly about accuracy. On the Wikipedia app: the same 157 screens;
311 paths instead of 338 (27 were only reading a screen's constant, like
`X.EXTRA_ID`); 244 navigation calls instead of 226.

- Reading code: a `/*` or `//` inside a triple-quoted string, a regex literal, a string
  template (`"${f("x")}"`, `"\(f("x"))"`) or a Dart raw string no longer blanks the rest of
  the file. Brackets and commas inside strings are not counted (`Text("}")`). Line numbers
  split on line breaks only.
- Paths: reading a screen's constant (`B.EXTRA_ID`, `B.Companion.KEY`, `B.reuseIdentifier`)
  or naming it inside a string is not a path.
- How sure: a call only counts for the screen it opens (the look-ahead stops at a line
  naming another screen or a new function). `launcher.launch(X.newIntent())` is a call.
  A string `.replace(` is not `replace`; `TextOverflow` is not `menu`.
- Android: Compose string routes (`startDestination = "home"`, `navigate("detail/1")`,
  templates and constants); a commented-out manifest activity is ignored; a `when`
  branch on the next line; route names like `$`, `id` or `String` are no longer screens;
  Java nested generics; `@Preview` text reading no longer hangs.
- iOS: Swift class headers over several lines; `extension X: View`; Objective-C generic
  interfaces; `.m` files use their own line numbers.
- React Native: Expo Router file routes; import aliases (tsconfig/jsconfig `paths`, babel
  module-resolver); one `Stack` used for two navigators; a `React.FC<{ f: () => void }>`
  type no longer hides the component.
- Flutter: auto_route and go_router typed routes; `initialRoute` sets the start screen;
  an unreadable start or `onGenerateRoute` is said in the notes.
- Scope: an app's own `ScopeRule` wins over the built-in rules (scope `in` puts a screen
  back), applies to paths (`"Source -> Destination"`), and a bad rule is a `SetupError`.
- Command: without `--platform`, a folder with only an iOS app is read as iOS; no
  screens found exits 1 and says what to check; a missing `--subdir` or a bad `--json` /
  `--dot` path is said before any work. The summary names the commit read; `--update`
  moves an old clone to the newest commit.
- The graph file: `root` is where the app sits in the repository (no local path);
  `schema` is 2. Linked folders are never followed, on every Python version.

## 0.2.0 (2026-12-08)

- Every path now says how sure it is (`certainty`: `call` or `reference`), how it opens
  its screen (`how`: push, replace, modal, tab, embed, start) and what sets it off
  (`trigger`: tap, menu, automatic, link). Read from the code around each path, the same
  way for every toolkit; a label it cannot tell is left empty.
- `SourceMap.mark_seen` marks a path watched in the running app as `seen`.
- The summary counts them; the Graphviz file dots the paths that only name their screen
  and labels each path with how it opens.
- Screens and paths are counted exactly as in 0.1.0. Graphs saved by 0.1.0 still read.

## 0.1.0 (2026-12-07)

First public version, created by Mayuresh Raut. It began as the screen-counting part of
[mobile-journeys](https://github.com/msr2604/mobile-journeys) and gives the same counts.

- Reads Android (activities, fragments, dialogs, Jetpack Compose destinations and route
  types), iOS (UIKit view controllers, SwiftUI views and route enums), Flutter and
  React Native apps.
- Every path names the line of code that opens it.
- Marks each screen and path in scope or out (sign-in only, internal, unlinked, behind a
  payment or a publish, or not told apart on the phone), with the reason.
- The `screen-graph` command reads a folder or a git address and writes a summary, JSON
  and a Graphviz file. `analyze` does the same from Python.
- Standard library only.
