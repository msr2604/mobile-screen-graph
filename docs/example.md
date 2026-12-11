# 🗺️ The example, drawn

The small notes app in `tests/labelled/android/notes`, drawn by the tool itself.

```bash
screen-graph tests/labelled/android/notes --mermaid graph.mmd
```

This is the file it wrote. GitHub draws it.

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

## 🔎 How to read it

| Mark | Means |
|---|---|
| thick border | the start screen |
| dashed, grey box | out of scope (here: `DebugActivity` is internal, `LoginActivity` needs sign-in) |
| dotted arrow | a path that is out of scope, or that only names its screen |
| arrow label | how the screen opens: `push`, `modal`, `tab`, `replace`, `embed`, `start` |

## 🖼️ Other pictures

- `--dot graph.dot` writes the same graph for Graphviz: `dot -Tsvg graph.dot > graph.svg`.
- `--mermaid -` or `--dot -` prints it. The lists then go to stderr.
- A Mermaid picture holds at most 80 screens and 200 paths, in-scope first. A comment at its top
  says when it was cut. `--all` draws everything.
- When a folder has both an Android and an iOS app, and no `--platform` is given, each
  file gets the platform in its name: `graph.android.mmd`, `graph.ios.mmd`.
