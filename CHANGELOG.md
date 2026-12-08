# Changelog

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
