# 🛡️ What leaves your machine

Short answer: for a folder, nothing. For a git address, only git's own fetch.

```mermaid
flowchart LR
  F["a folder on disk"] --> T["screen-graph"]
  A["a git address"] -->|git clone / ls-remote| H["that git host"]
  H --> C["~/.cache/mobile-screen-graph"]
  C --> T
  T --> O["the screen, or files you name"]
```

## 📡 What is sent

| What | Where to | When |
|---|---|---|
| nothing | nowhere | you give a folder |
| git's requests (`ls-remote`, `clone`, `fetch`) | the git host in the address you gave | you give a git address |

No model, no telemetry, no update check. The code imports no network library; its only
outside program is `git`, with password prompts off. A token in a URL is shown as `***`.
For a folder, git may run locally (`git rev-parse`) to read the commit.

## 💾 What is written to disk

| What | Where |
|---|---|
| clones of git addresses | `~/.cache/mobile-screen-graph`, or `--cache FOLDER`. Kept until you delete them |
| the graph, picture or coverage | only the files you name with `--json`, `--mermaid`, `--dot` |

Nothing else is written. The source is never built or run. The JSON holds no path from
your machine.
