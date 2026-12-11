# 🎯 Scope

Scope says if a signed-out user can reach a screen or path. Only `in` counts for coverage.

| Value | Meaning |
|---|---|
| `in` | counts for coverage |
| `sign_in` | needs an account, or is a sign-in screen. The start screen is never put out this way |
| `internal` | a developer or debug screen |
| `unlinked` | the code shows no way in from the start screen |
| `safety` | behind paying, donating or publishing |
| `unseen` | a screen the phone does not name that draws no words of its own, so a tester cannot tell it apart |

In the notes example, `LoginActivity` is `sign_in` and `DebugActivity` is `internal`:

```text
out of scope: 1 sign in, 1 internal
```

## 🔧 Your own rules

Built-in rules read names word by word, so some guess wrong (`TesterActivity` looks
internal). Your rules win; the first match wins:

```bash
screen-graph owner/app --rule in:SuccessStories --rule internal:Lab
```

| Part | Means |
|---|---|
| `SCOPE` | one of `in`, `sign_in`, `internal`, `unlinked`, `safety`, `unseen` |
| `PATTERN` | a regular expression for a screen's name, or a path's `From -> To` |

From Python, pass `ScopeRule(pattern, scope, why)`.
