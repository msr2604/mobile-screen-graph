# What mobile-screen-graph gives back

Three files make up the package's contract: the graph it writes, the walks you give it,
and the coverage it writes. This page lists every field. `mobile-screen-graph` is the
command; `screen-graph` is the same command under a shorter name.

## The graph (`--json`)

```bash
mobile-screen-graph ~/code/my-app --json graph.json    # or --json - to print it
```

This is **schema 2** (`"schema": 2`). A new field may be added under the same number, so
skip fields you do not know. A field that changes or goes away gets a new number.

| Field | What it holds |
|---|---|
| `schema` | `2` |
| `app` | the app's name (the folder's name, from the command) |
| `platform` | `android` or `ios` |
| `root` | where the app sits inside the source; `.` is the top. Never a folder on your machine |
| `commit` | the commit that was read, when the source is a git clone; else `""` |
| `start` | the screen the app opens on; `""` when it could not be told; several are written `A,B` |
| `summary` | the counts (below) |
| `screens` | a list of screens (below) |
| `paths` | a list of paths (below) |
| `notes` | what a person should know about the count, in words |
| `left_out` | what was not read (below); added in 0.4.0 |

`summary`: `screens`, `paths`, `screens_in_scope`, `paths_in_scope`, and one count for each
out-of-scope reason: `screens_sign_in`, `screens_internal`, `screens_unlinked`,
`screens_safety`, `screens_unseen`.

A **screen**:

| Field | What it holds |
|---|---|
| `name` | the class, view or route name |
| `kind` | `activity`, `fragment`, `dialog`, `compose`, `view_controller`, `swiftui`, `flutter`, `react_native` |
| `file`, `line` | where it is declared, from the app's folder |
| `scope` | `in`, or why it is out (below) |
| `why` | the reason it is out of scope, in words; `""` when in |
| `texts` | words only this screen draws, for a screen the phone does not name |

A **path** (screen `src` can open screen `dst`):

| Field | What it holds |
|---|---|
| `src`, `dst` | the two screens' names |
| `sites` | each `file:line` that opens it, so any count can be checked by hand |
| `scope`, `why` | as for a screen |
| `certainty` | `call`: a navigation call shows the screen right there. `reference`: the code only makes or names the screen. `seen`: a tool that ran the app watched it happen (`graph.mark_seen("A", "B")`); never set by the reader |
| `how` | `push`, `replace`, `modal` (a sheet or dialog), `tab`, `embed` (drawn inside the screen), `start`; `""` when it cannot tell |
| `trigger` | `tap`, `menu`, `automatic` (when a screen loads), `link` (a deep link or notification); `""` when it cannot tell |

A label it cannot tell is left empty, never guessed.

**Scope** says whether a signed-out user can get there:

| Value | Meaning |
|---|---|
| `in` | counts for coverage |
| `sign_in` | needs an account, or is a sign-in screen (a walk that never signs in goes no further). The app's start screen is never put out this way |
| `internal` | a developer or debug screen |
| `unlinked` | the code shows no way in from the start screen |
| `safety` | behind paying, donating or publishing, which a safe test never does |
| `unseen` | a screen the phone does not name that draws no words of its own, so a tester cannot tell it apart |

When a built-in rule gets your app wrong (a library app's `CheckoutActivity` lends books),
give your own: `--rule SCOPE:PATTERN`, or `ScopeRule(pattern, scope, why)` from Python.
A rule matches a screen's name, or a path's `"Source -> Destination"`, and wins over the
built-in rules, so scope `in` puts a screen back.

A **left-out** entry: `file` (its place from the app's folder; a folder ends in `/`) and
`why`: `a link`, `over 2 MB` (code), `over 20 MB` (a string table: `.xcstrings`,
`.strings`, `.arb`), `over 1 MB` (a React Native code file), `not a regular file`,
`outside the folder` (a setting that points out of the source), or `tests` (a folder of
tests). The same things are said in the `notes`.

## The picture (`--mermaid`, `--dot`)

`--mermaid graph.mmd` writes a Mermaid flowchart; paste it into a ```` ```mermaid ```` block on
GitHub or in a document. `--dot graph.dot` writes the same for Graphviz
(`dot -Tsvg graph.dot > graph.svg`). Screens out of scope are dashed and grey, the start
screen has a thick border, a path that only names its screen is dotted, and each path is
labelled with how it opens. The Mermaid picture is cut to 80 screens and 200 paths, those
in scope first, and says so in its first comment line; `--all` draws everything.

When one folder holds both an Android and an iOS app and no `--platform` is given, each
file gets the platform in its name: `graph.android.json`, `graph.ios.json`. Printing with
`-` needs `--platform`.

## The walks (`SEEN.json`)

What a test saw, for `mobile-screen-graph cover SOURCE --seen SEEN.json`. Screens are
named as in the graph.

```json
[
 [{"screens": ["MainActivity"], "reopened": true}, {"screens": ["NoteActivity", "DeleteDialog"]}],
 [{"screens": ["MainActivity"]}, {"screens": ["SettingsActivity"]}]
]
```

| Part | What it holds |
|---|---|
| the file | a list of walks. Each walk starts the app afresh: no path runs from the end of one walk into the start of the next |
| a walk | a list of steps, in the order they happened |
| `screens` | the screens showing at that step, outermost first (an activity, then the fragment inside it). May be empty |
| `reopened` | `true` when the app had just been reopened at this step: no path is counted from the screen before. Optional; `false` when left out |

## The coverage (`cover --json`)

```bash
mobile-screen-graph cover ~/code/my-app --seen seen.json --json cover.json
mobile-screen-graph cover --graph graph.json --seen seen.json --json -
```

| Field | What it holds |
|---|---|
| `screens_in_scope`, `screens_reached`, `screen_share` | how many in-scope screens there are, how many were showing at some step, and the share (0 to 1) |
| `paths_in_scope`, `paths_covered`, `path_share` | the same for paths |
| `reached`, `missed` | the in-scope screens that were and were not reached |
| `covered_paths` | the in-scope paths covered, each written `From -> To` |
| `out_of_scope_reached` | screens that were reached but are out of scope: listed, not counted |
| `unknown_reached` | screens that were reached but are not in the graph (built in a way the reader cannot read, or named differently): listed, not counted |
| `walks` | how many walks were measured together |

The rules:

- A screen is **reached** when it was showing at any step of any walk.
- A path A -> B is **covered** when B came on screen right after a step where A was
  showing, or when B appeared inside A at the same step. Only a screen named before
  another in a step hosts it: `["Main", "Home"]` covers Main -> Home, not Home -> Main.
- Reopening the app, and starting a new walk, start over: the first screen was not reached
  from the one before.
- Only in-scope screens and paths count, on both sides of each share. With nothing in
  scope the share is 0.

From Python, `cover(graph, walks)` takes the same walks (plain lists and dicts, or
`Step` objects) and gives a `Coverage` with these fields; `.to_dict()` is the JSON.

## More to know

- Without `--platform`, native code is read for Android and for iOS, and the one that
  has screens is shown. Flutter and React Native are read once, since both platforms run
  the same screens. Without `--framework`, a folder whose `pubspec.yaml` uses Flutter, or
  whose `package.json` needs `react-native` or `expo`, is read as that, and it says so.
- Folders named `docs`, `scripts`, `test`, `tests` or `build` are left out near the top of
  the repository (`docs/`, `app/build/`, `src/test/`), not inside the app's code
  (`lib/features/test/` is read). A folder is tests when its whole name says so
  (`UITests`, `androidTest`), or when it is an Xcode test target (`AcmeTests` beside
  `Acme`, or beside the Xcode project); `LabTests/` inside the app is read.
- Scope rules read names word by word, so some guesses are wrong: `SuccessStoriesActivity`
  is kept, but a screen called `TesterActivity` is taken as internal.
- A code file over 2 MB is taken as made by a tool and not read; a string table
  (`.xcstrings`, `.strings`, `.arb`) may be up to 20 MB. A link is never followed, so
  nothing outside the folder you give is read.
- A git address is cloned once and read as it was then; the counts say which commit. Add
  `--update` to move it to the newest commit first. Clones stay in
  `~/.cache/mobile-screen-graph` (or `--cache`) until you delete that folder. Private
  repositories use your own git sign-in; it never asks for or stores a password.
- From Python, `analyze` takes any object with `id`, `framework`, `source_subdir` and
  `scope_rule` attributes, so your own app records work as they are.
- Exit codes: 0 when screens were found, 1 when none were, 2 when the source, an option,
  an input file or an output file is wrong (the message says which).
