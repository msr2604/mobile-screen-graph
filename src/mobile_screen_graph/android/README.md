# 🤖 android

Reads Android screens from source. Nothing is built or run.

| Item | What |
|---|---|
| **Takes in** | a folder with the app's Kotlin, Java, manifests and `res/values` |
| **Gives back** | screens (`activity`, `fragment`, `dialog`, `compose`), paths, the start screen, words only each Compose screen draws, and notes |
| **Uses a model** | no |
| **Depends on** | `kinds.py`, `model.py`, `scan.py`, `code.py`, `lang/kotlin.py`, `words.py` |

## ✅ What it reads

| Part | File | Reads |
|---|---|---|
| Views | `views.py` | activities, fragments, dialogs, and calls that open them |
| Compose | `compose.py` | `NavHost` destinations and calls between them |
| Route types | `compose_routes.py` | sealed classes, enums or `NavKey`s used as routes; `when` branches; `navigate(Route.X)`, `backStack.add(Route.X)` |
| Start | `compose.py`, `compose_routes.py` | the top graph's `startDestination`, else the back stack's first route |
| Words | `compose_texts.py`, `resources.py` | each destination's own strings |

Comparing a route (`is Route.Home`) opens nothing.

## ⚠️ What it misses

| Missed | What happens |
|---|---|
| a route sent from outside any screen (a view model, a deep link) | counted in the notes |
| a start set by an `if` or a call, or two different starts | start left empty, never guessed |
| a graph in a `@Preview` or inside a screen | never the start |
