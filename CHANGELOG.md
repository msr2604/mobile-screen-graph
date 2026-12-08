# Changelog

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
