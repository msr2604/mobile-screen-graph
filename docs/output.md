# 📤 The graph JSON

```bash
screen-graph ~/code/my-app --json graph.json    # or --json - to print it
```

For the notes example (copied outside git, so `commit` is empty), the top level is:

```json
{"schema": 2, "summary": {...}, "app": "notes", "platform": "android", "root": ".",
 "commit": "", "start": "MainActivity", "screens": [...], "paths": [...], "notes": [...], "left_out": []}
```

This is **schema 2**. New fields may appear under it; skip ones you do not know. A changed
or removed field gets a new number.

## 🧾 Top level

| Field | What it holds |
|---|---|
| `schema` | `2` |
| `app` | the folder's name |
| `platform` | `android` or `ios` |
| `root` | where the app sits in the source; `.` is the top |
| `commit` | the commit read, for a git clone; else `""` |
| `start` | the first screen; `""` when unknown; `A,B` when several |
| `summary` | the counts (below) |
| `screens`, `paths` | the lists (below) |
| `notes` | what to know about the count, in words |
| `left_out` | what was not read (below) |

`summary` holds `screens`, `paths`, `screens_in_scope`, `paths_in_scope`, and
`screens_<reason>` for each out-of-scope reason.

## 📱 A screen

| Field | What it holds |
|---|---|
| `name` | the class, view or route name |
| `kind` | `activity`, `fragment`, `dialog`, `compose`, `view_controller`, `swiftui`, `flutter`, `react_native` |
| `file`, `line` | where it is declared, from the app's folder |
| `scope`, `why` | `in`, or why it is out ([scope](scope.md)); `why` is `""` when in |
| `texts` | words only this screen draws |

```json
{"name": "AboutActivity", "kind": "activity", "file": "app/src/main/java/com/example/notes/AboutActivity.kt", "line": 3, "scope": "in", "why": "", "texts": []}
```

## ➡️ A path

Screen `src` can open screen `dst`.

| Field | What it holds |
|---|---|
| `src`, `dst` | the two screens' names |
| `sites` | each `file:line` that opens it |
| `scope`, `why` | as for a screen |
| `certainty` | `call` (a navigation call), `reference` (only named), `seen` (set by `graph.mark_seen`, never by the reader) |
| `how` | `push`, `replace`, `modal`, `tab`, `embed`, `start`, or `""` |
| `trigger` | `tap`, `menu`, `automatic`, `link`, or `""` |

```json
{"src": "MainActivity", "dst": "DebugActivity", "sites": ["app/src/main/java/com/example/notes/MainActivity.kt:12"], "scope": "internal", "why": "DebugActivity is out of scope", "certainty": "call", "how": "push", "trigger": "menu"}
```

A label it cannot tell is left empty, never guessed.

## 🚫 Left out

Each entry has `file` (a folder ends in `/`) and `why`:

| `why` | Means |
|---|---|
| `a link` | never followed |
| `over 2 MB` | a code file, taken as generated |
| `over 20 MB` | a string table (`.xcstrings`, `.strings`, `.arb`) |
| `over 1 MB` | a React Native code file |
| `not a regular file`, `outside the folder`, `tests` | as named |

The `notes` say the same in words.
