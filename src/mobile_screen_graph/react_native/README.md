# ⚛️ react_native

Reads React Native screens from JS and TS. Android and iOS read the same. Nothing is built or run.

| Item | What |
|---|---|
| **Takes in** | a folder with the app's `.js`, `.jsx`, `.ts`, `.tsx` code and its English locale file |
| **Gives back** | React Native screens (`kind = "react_native"`), paths, the start screen, words only each screen draws, and notes |
| **Uses a model** | no |
| **Depends on** | `kinds.py`, `model.py`, `scan.py`, `code.py`, `lang/js.py`, `words.py` (and `expo.py` for Expo Router) |

## ✅ What it reads

| Part | File | Reads |
|---|---|---|
| Screens | `routes.py` | React Navigation (`<Stack.Screen>`, `create...Navigator`), react-native-navigation, an app's own route `switch` |
| Names | `modules.py` | which code a name means, through imports and aliases. App files only |
| Paths | `routes.py` | `navigate`, `push`, `replace`, `reset`, `jumpTo`, `{ screen: 'X' }` |
| Start | `routes.py` | `initialState`, `setRoot`, else `initialRouteName` or the first screen |
| Expo Router | `expo.py` | files under `app/` are screens; `router.push`, `<Link href>` |
| Words | `texts.py` | `<Text>`, titles, `t('key')` from the English locale |

## ⚠️ What it misses

| Missed | What happens |
|---|---|
| a route name known only at run time | in the notes |
| deep links, web views | not read |
| a screen drawn by a package, not app code | not read |
| modals and dialogs | part of their screen |

Tests, mocks, type files, bundles and web-only files are skipped.
