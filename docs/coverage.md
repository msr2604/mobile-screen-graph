# 📏 Coverage

Write down which screens showed at each step of a test. `cover` says how much of the
graph was reached.

```mermaid
flowchart LR
  src["app source"] --> graph["screen graph"]
  seen["SEEN.json"] --> cover["cover"]
  graph --> cover
  cover --> out["screens % and paths %"]
```

```bash
screen-graph cover ~/code/my-app --seen seen.json                    # read the source
screen-graph cover --graph graph.json --seen seen.json --json -     # use a saved graph
```

## 📥 SEEN.json

| Part | What it holds |
|---|---|
| the file | a list of walks; each starts the app afresh |
| a walk | a list of steps, in order |
| `screens` | screens showing, outermost first (activity, then fragment) |
| `reopened` | optional; `true` means no path counts from the step before |

Example: [`docs/examples/seen.json`](examples/seen.json).

## 🧮 The rules

- A screen is **reached** when it showed at any step.
- A -> B is **covered** when B showed right after A, or inside A in one step
  (`["Main", "Home"]` covers Main -> Home).
- A new walk, or `reopened`, starts over.
- Only in-scope screens and paths count. With nothing in scope, the share is 0.

## 📤 cover --json

| Field | What it holds |
|---|---|
| `screens_in_scope`, `screens_reached`, `screen_share` | counts and share (0 to 1) |
| `paths_in_scope`, `paths_covered`, `path_share` | the same for paths |
| `reached`, `missed` | in-scope screens reached and not reached |
| `covered_paths` | in-scope paths covered, written `From -> To` |
| `out_of_scope_reached`, `unknown_reached` | listed, not counted |
| `walks` | how many walks were measured |

Exit codes: 0 measured, 1 the graph has no screens, 2 a bad source, option or file.

From Python: `cover(graph, walks).to_dict()`.
