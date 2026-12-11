# 🐦 flutter

Reads Flutter screens from Dart code. Nothing is built or run.

| Item | What |
|---|---|
| **Takes in** | a folder with the app's Dart code (`lib/`) and its `l10n.yaml` / ARB files |
| **Gives back** | Flutter screens (`kind = "flutter"`), paths, the start screen, words only each screen draws, and notes |
| **Uses a model** | no |
| **Depends on** | `kinds.py`, `model.py`, `scan.py`, `code.py`, `lang/dart.py`, `words.py` |

## ✅ What it reads

| Part | File | Reads |
|---|---|---|
| Routes | `routes.py` | `GoRoute`, GetX `GetPage`, page routes, named-route tables, `home:` |
| Typed routes | `routes.py` | go_router `@TypedGoRoute`; auto_route `@RoutePage()` and `AutoRoute(page:)` |
| Names | `widgets.py` | which class a name means, by imports; twins become `folder/Name` |
| Paths | `widgets.py`, `routes.py` | `Navigator.push`, `go`, `pushNamed`, `goNamed`, typed `.go(context)`, auto_route `router.push` |
| Start | `routes.py` | `initialRoute:` or `initialLocation:`, else `home:` or `initial: true`, else `/` |
| Words | `texts.py` | `Text('...')`, `tooltip:`, ARB keys |

## ⚠️ What it misses

| Missed | What happens |
|---|---|
| a route built at run time | in the notes |
| dialogs, bottom sheets, tab pages | part of the screen they sit on |
| `onGenerateRoute`, Beamer, `AutoTabsRouter` | not read |
| a class name the imports do not settle | in the notes |
