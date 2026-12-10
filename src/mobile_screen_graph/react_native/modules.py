"""The app's JavaScript and TypeScript as a React Native reader needs it: each file's
top-level declarations, what its names mean, and what code a screen runs.

A name used in a file means the file's own top-level declaration of that name, else what
the file imports under it (`import X from './x'`, `import { a } from '../y'`,
`const z = require('./z')`), followed through the files that pass it on (`export { a }
from`, `export * from`, `export default X`). Only the app's own files are followed: a
module path starting with `.` or `..`, tried with each extension and as a folder's
`index` (`./Note` is `Note.tsx`, `Note.android.tsx`, `Note/index.ts`...; `./a.js` is also
`a.ts`, as TypeScript writes it). An import alias is the app's own code too: a
tsconfig.json or jsconfig.json `compilerOptions.paths` pattern (`"@/*": ["src/*"]`) or
`baseUrl`, and babel-plugin-module-resolver's `alias` and `root` in babel.config.js or
.babelrc (`'~': './src'`), read from the root's own files. A package (`react-native`,
`@scope/lib`) is not read.

What a screen runs is its component and every top-level declaration its code names, and
so on through what those name: the components it draws, the hooks and helpers it calls.
Other screens are not entered.
"""

import bisect
import json
import posixpath
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from mobile_screen_graph import scan
from mobile_screen_graph.code import close_of, read_code, strip_comments
from mobile_screen_graph.lang import js

EXTS = (".tsx", ".ts", ".jsx", ".js")
_VARIANTS = ("", ".native", ".android", ".ios")       # React Native's per-platform files
# not the app's running code: tests, mocks, type declarations, bundles, web-only files
_SKIP = re.compile(r"(^|/)(__tests__|__mocks__|__fixtures__|e2e)/|^(android|ios|web)/|"
                   r"\.(test|spec|stories|d|min|bundle|web)\.[jt]sx?$")
_USE = re.compile(rf"(?<![\w$.])({js.NAME})(?:\s*\??\.\s*({js.NAME}))?")
MAX_BYTES = 1_000_000          # a file this large is generated or bundled, not written

Key = tuple[str, str]          # (file, top-level name)
Piece = tuple[str, int, int]   # (file, start, end) of some code


@dataclass(slots=True)
class JsFile:
    """One file: its text with comments blanked, the same with strings blanked too, and
    what it declares, imports and exports."""

    text: str
    masked: str
    lines: list[int]
    decls: dict[str, js.Span]
    imports: dict[str, js.Import]
    exports: js.Exports

    def line(self, at: int) -> int:
        return bisect.bisect_right(self.lines, at) + 1

    def in_string(self, at: int) -> bool:
        """Is position `at` inside a string literal?"""
        return self.masked[at] != self.text[at]


@dataclass(frozen=True, slots=True)
class Aliases:
    """Module paths that mean the app's own folders, as its tsconfig, jsconfig or babel
    config sets them; every folder is a path from the app's root."""

    patterns: tuple[tuple[str, tuple[str, ...]], ...] = ()   # `@/*` -> (`src/*`, ...)
    prefixes: tuple[tuple[str, str], ...] = ()                # babel: `~` -> `src`
    bases: tuple[str, ...] = ()                               # baseUrl, babel `root`

    def bases_for(self, spec: str) -> Iterator[str]:
        """The paths from the root that module path `spec` may mean, most likely first."""
        for pattern, targets in self.patterns:
            head, star, tail = pattern.partition("*")
            if star and spec.startswith(head) and spec.endswith(tail) \
                    and len(spec) >= len(head) + len(tail):
                middle = spec[len(head):len(spec) - len(tail)]
                yield from (t.replace("*", middle, 1) for t in targets)
            elif not star and spec == pattern:
                yield from targets
        for key, folder in self.prefixes:
            if spec == key or spec.startswith(key + "/"):
                yield folder + spec[len(key):]
        for base in self.bases:
            yield posixpath.join(base, spec)


@dataclass(slots=True)
class Code:
    """Every file of the app, by its path from the root."""

    files: dict[str, JsFile]
    aliases: Aliases = field(default_factory=Aliases)
    _modules: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    _names: dict[tuple[str, str, str], Key | None] = field(default_factory=dict)
    _edges: dict[Key, tuple[Key, ...]] = field(default_factory=dict)

    def piece(self, key: Key) -> Piece:
        span = self.files[key[0]].decls[key[1]]
        return key[0], span.start, span.end

    def owner(self, rel: str, at: int) -> Key | None:
        """The top-level declaration whose code holds position `at` of file `rel`."""
        for name, span in self.files[rel].decls.items():
            if span.at <= at <= span.end:
                return rel, name
        return None

    def module(self, rel: str, spec: str) -> list[str]:
        """The app's files a module path written in `rel` means (several when the app has
        a file for each platform); none for a package."""
        if (rel, spec) not in self._modules:
            self._modules[rel, spec] = self._find_module(rel, spec)
        return self._modules[rel, spec]

    def _find_module(self, rel: str, spec: str) -> list[str]:
        if spec.startswith("."):
            return self._file(posixpath.join(posixpath.dirname(rel), spec))
        for path in self.aliases.bases_for(spec):
            hits = self._file(path)
            if hits:
                return hits
        return []

    def _file(self, path: str) -> list[str]:
        """The app's files a path from the root means: the file itself, or it with each
        extension and platform, or its folder's `index`."""
        base = posixpath.normpath(path)
        if base == ".." or base.startswith("../"):
            return []
        bases = [base] + ([base[:-len(ext)] for ext in (".js", ".jsx") if base.endswith(ext)])
        for b in bases:
            if b in self.files:
                return [b]
            for stem in (b, f"{b}/index"):
                hits = [f"{stem}{v}{e}" for v in _VARIANTS for e in EXTS
                        if f"{stem}{v}{e}" in self.files]
                if hits:
                    return hits
        return []

    def resolve(self, rel: str, name: str, member: str = "") -> Key | None:
        """The declaration `name` (or `name.member`, through a namespace import) means
        where file `rel` uses it; None when it is not the app's own."""
        cache = (rel, name, member)
        if cache not in self._names:
            self._names[cache] = None                  # a loop of re-exports ends here
            self._names[cache] = self._resolve(rel, name, member)
        return self._names[cache]

    def _resolve(self, rel: str, name: str, member: str) -> Key | None:
        f = self.files[rel]
        if name in f.decls:
            return rel, name
        bound = f.imports.get(name)
        if bound is None:
            return None
        wanted = member if bound.imported == "*" and member else bound.imported
        for target in self.module(rel, bound.module):
            found = self.exported(target, "default" if wanted == "*" else wanted)
            if found is not None:
                return found
        return None

    def exported(self, rel: str, name: str, _seen: set[Key] | None = None) -> Key | None:
        """The declaration file `rel` exports as `name`. Files that pass each other on in
        a loop (`a.ts`: `export * from './b'`, `b.ts`: `export * from './a'`) are each
        asked once."""
        seen = set() if _seen is None else _seen
        if (rel, name) in seen:
            return None
        seen.add((rel, name))
        f = self.files[rel]
        local = f.exports.own.get(name)
        if local is not None:                      # its own, or a name it imported
            return (rel, local) if local in f.decls else self.resolve(rel, local)
        if name in f.decls and name != "default":
            return rel, name
        passed = [f.exports.passed[name]] if name in f.exports.passed else []
        for module, theirs in passed + [(m, name) for m in f.exports.whole]:
            for target in self.module(rel, module):
                found = self.exported(target, theirs, seen)
                if found is not None:
                    return found
        return None

    def names_in(self, piece: Piece) -> Iterator[tuple[int, Key]]:
        """The app's declarations the code in `piece` names, with where."""
        rel, start, end = piece
        for m in _USE.finditer(self.files[rel].masked, start, end):
            key = self.resolve(rel, m.group(1), m.group(2) or "")
            if key is not None and self.piece(key) != piece:
                yield m.start(), key

    def runs(self, starts: Iterable[Key], stop: set[Key]) -> list[Piece]:
        """All the code that runs from the declarations `starts` (see the module's
        docstring); the declarations in `stop` (other screens) are not entered."""
        todo = list(starts)
        seen: set[Key] = set()
        while todo:
            key = todo.pop()
            if key in seen:
                continue
            seen.add(key)
            todo += [k for k in self._next(key) if k not in seen and k not in stop]
        return sorted(self.piece(k) for k in seen)

    def _next(self, key: Key) -> tuple[Key, ...]:
        if key not in self._edges:
            self._edges[key] = tuple(dict.fromkeys(k for _, k in self.names_in(self.piece(key))))
        return self._edges[key]


def read(root: Path) -> Code:
    """The app's JavaScript and TypeScript under `root`, indexed."""
    files: dict[str, JsFile] = {}
    for path in scan.source_files(root, EXTS):
        rel = path.relative_to(root).as_posix()
        if _SKIP.search(rel):
            continue
        if path.stat().st_size > MAX_BYTES:
            scan.leave_out(path, "over 1 MB")
            continue
        text = read_code(path)
        masked = js.mask_strings(text)
        decls = {s.name: s for s in js.declarations(masked)}
        files[rel] = JsFile(text, masked, [i for i, ch in enumerate(text) if ch == "\n"],
                            decls, {i.local: i for i in js.imports(text)}, js.exports(text))
    return Code(files, aliases(root))


_TRAILING_COMMA = re.compile(r",(\s*[}\]])")
_RESOLVER = re.compile(r"""['"](?:babel-plugin-)?module-resolver['"]""")
_BABEL_KEY = re.compile(r"""(['"]?)\b(alias|root)\1\s*:\s*([{\[])""")
_BABEL_PAIR = re.compile(r"""(['"]?)([^'"\s:,{}]+)\1\s*:\s*(['"])([^'"\n]+)\3""")
_BABEL_ITEM = re.compile(r"""(['"])([^'"\n]+)\1""")


def aliases(root: Path) -> Aliases:
    """The import aliases the app's root config files set (see the module's docstring). A
    config that cannot be read sets none."""
    patterns: list[tuple[str, tuple[str, ...]]] = []
    prefixes: list[tuple[str, str]] = []
    bases: list[str] = []
    for name in ("tsconfig.json", "jsconfig.json"):
        options = _json(root, name).get("compilerOptions")
        if not isinstance(options, dict):
            continue
        base_url = options.get("baseUrl")
        base = posixpath.normpath(base_url) if isinstance(base_url, str) else "."
        paths = options.get("paths")
        if isinstance(paths, dict):
            for pattern, targets in paths.items():
                if isinstance(targets, list):
                    patterns.append((pattern, tuple(
                        posixpath.normpath(posixpath.join(base, t))
                        for t in targets if isinstance(t, str))))
        if isinstance(base_url, str):
            bases.append(base)
    for name in ("babel.config.js", "babel.config.cjs", ".babelrc", ".babelrc.js",
                 "babel.config.json"):
        text = strip_comments(scan.read_inside(root / name, root))
        found = _RESOLVER.search(text)
        if not found:
            continue
        for m in _BABEL_KEY.finditer(text, found.end()):
            closer = "}" if m.group(3) == "{" else "]"
            body = text[m.end() - 1:close_of(text, m.end() - 1, m.group(3), closer) + 1]
            if m.group(2) == "alias":
                prefixes += [(k, posixpath.normpath(v)) for _, k, _, v in
                             _BABEL_PAIR.findall(body) if not k.startswith("^")]
            else:
                bases += [posixpath.normpath(v) for _, v in _BABEL_ITEM.findall(body)
                          if "*" not in v]
        break
    return Aliases(tuple(patterns), tuple(prefixes), tuple(dict.fromkeys(bases)))


def _json(root: Path, name: str) -> dict[str, object]:
    """A JSON config file at the app's root, as written by hand (comments and trailing
    commas allowed); empty when it is missing or unreadable (`scan.read_inside`)."""
    try:
        raw = json.loads(_TRAILING_COMMA.sub(r"\1", strip_comments(
            scan.read_inside(root / name, root))))
    except ValueError:
        return {}
    return raw if isinstance(raw, dict) else {}
