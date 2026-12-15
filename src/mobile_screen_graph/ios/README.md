# 🍎 ios

Reads iOS screens from Swift and Objective-C. Nothing is built or run.

| Item | What |
|---|---|
| **Takes in** | a folder with the app's Swift and Objective-C code, and its `Localizable.xcstrings` / `.strings` |
| **Gives back** | screens (`view_controller` or `swiftui`), paths, the start screen, words only each screen draws, and notes |
| **Uses a model** | no |
| **Depends on** | `kinds.py`, `model.py`, `scan.py`, `code.py`, `words.py` |

## ✅ What it reads

| Part | File | Reads |
|---|---|---|
| UIKit | `uikit.py`, `references.py` | `UIViewController` subclasses (not containers); a path is A's code using B |
| SwiftUI screens | `swiftui.py` | what a hosting controller, `NavigationLink`, sheet, cover or popover shows |
| Route enums | `swiftui_code.py` | an enum used in `navigationDestination(for:)`, a `[Route]` stack or `sheet(item:)` |
| SwiftUI paths | `swiftui.py`, `swiftui_code.py` | making a screen, or `path.append(.detail)`, `sheet = .detail` |
| Start | `swiftui.py` | the phone app's `@main` `WindowGroup` (not watch, widget or TV apps) |
| SwiftUI words | `swiftui_texts.py` | `Text`, `Button`, `navigationTitle`, `NSLocalizedString`, `value:` text, in the default language |
| UIKit words | `uikit_texts.py` | `title =`, `.text =`, `setTitle`, `value:` / `fallback:` text, named strings where used (`L10n.done`), xib and storyboard texts |

## ⚠️ What it misses

| Missed | What happens |
|---|---|
| a mixed `NavigationPath`, or a route chosen at run time | not read |
| a route pushed from code no screen uses | not a path |
| words with interpolation, or a helper call split over lines | not read |
| previews | skipped |
| route cases with no view found | in the notes |

A SwiftUI screen with no words of its own is not marked `unseen` on iOS yet.
