# 🧭 How it reads

It reads code with patterns, not a compiler. It is fast and can be wrong: the counts are
an estimate.

```mermaid
flowchart LR
  A["folder or git address"] --> B{"which app?"}
  B -->|pubspec.yaml uses Flutter| F["Flutter reader"]
  B -->|package.json needs react-native or expo| R["React Native reader"]
  B -->|else| N["Android and iOS readers"]
  F --> G["screens + paths"]
  R --> G
  N --> G
  G --> S["scope: in or out"]
```

## 🔍 Which app

| Case | What it does |
|---|---|
| no `--platform` | native code is read as Android and iOS; each with screens is shown |
| no `--framework` | told from `pubspec.yaml` or `package.json` |
| app in a subfolder | `--subdir mobile` |

## ✅ How it is checked

Hand-counted apps in `tests/labelled/`, and the pinned Wikipedia Android counts
([golden test](../CONTRIBUTING.md#-the-golden-test)).

## 🚫 What it skips

| Skipped | Why |
|---|---|
| `docs`, `scripts`, `test`, `build` near the top | not app code |
| `UITests`, `androidTest`, Xcode test targets | tests |
| links | never followed |
| very large files | see [left out](output.md#-left-out) |

## 📦 Git addresses

Cloned once into `~/.cache/mobile-screen-graph` (or `--cache`) and kept. `--update` moves
it to the newest commit. Private repos use your own git sign-in.

## 🐍 From Python

`analyze` takes any object with `id`, `framework`, `source_subdir`, `scope_rule`.

## ⚠️ Limits

What each reader misses:
[Android](../src/mobile_screen_graph/android/README.md) ·
[iOS](../src/mobile_screen_graph/ios/README.md) ·
[Flutter](../src/mobile_screen_graph/flutter/README.md) ·
[React Native](../src/mobile_screen_graph/react_native/README.md).
Compose Multiplatform uses the Android and iOS readers together.
