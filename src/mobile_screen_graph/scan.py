"""Reading a repository without building it: which files are the app's own code, the
classes declared across them, and which code refers to which class.

This is deliberately a light, regex-level reader, not a compiler front end: it needs no
toolchain, runs in seconds on a large repository, and its known blind spots (navigation
routed through helpers, a reference that is not navigation) are stated in the README.
One file is read by `code.py`; each language's declarations by `lang/`.
"""

import os
import re
from collections.abc import Collection, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from mobile_screen_graph.code import ClassDef, blank_strings, lines_of, read_code, read_text
from mobile_screen_graph.lang import parse_classes
from mobile_screen_graph.scope import name_words

# folders that are never the app's code, wherever they are: version control, build output,
# and the libraries a package manager downloads (CocoaPods, Carthage, npm, and the Swift
# Package Manager's `.build/checkouts` and `SourcePackages`)
SKIP_DIRS = re.compile(
    r"(^|/)(\.git|\.gradle|Pods|Carthage|node_modules|DerivedData|\.build|SourcePackages|"
    r"Preview Content|fastlane)(/|$)")
# A folder of tests is told by its whole name, read as words (`name_words`): every word is
# one of these and one of them is "test" or "tests" ("Tests", "__tests__", "androidTest",
# "testShared", "UITests", "SnapshotTests"). One other word ("LabTests", "speedTest",
# "abTest") makes it a feature of the app, which is read.
TEST_WORDS = frozenset({
    "test", "tests", "ui", "unit", "integration", "instrumented", "instrumentation",
    "snapshot", "screenshot", "functional", "performance", "benchmark", "e2e", "shared",
    "common", "android", "ios", "apple", "macos", "tvos", "watchos", "jvm", "js", "wasm",
    "native", "desktop", "linux", "mingw", "simulator", "arm64", "x64", "host", "device",
    "debug", "release"})
# how Xcode names the tests of a target: "AcmeTests", "AcmeUITests" beside "Acme"
_TESTS_OF = re.compile(r"(.+?)[ _-]?(?:UI|Unit|Snapshot|Integration)*Tests")
_PROJECT_MARKS = (".xcodeproj", ".xcworkspace", "Package.swift", "project.yml")
# folders that are tooling, tests or build output near the top of a repository ("docs/",
# "app/build/", "src/test/"), but a feature of the app inside its code ("lib/docs/",
# "lib/features/test/", "src/screens/scripts/")
TOOLING = frozenset({"build", "test", "tests", "scripts", "docs"})
CODE_ROOTS = frozenset({"lib", "src", "Sources", "app"})
# where a Java or Kotlin package starts: below it, a folder is part of the app's own
# package names, so "docs" or "test" there is the app's code, not a folder to skip
_PACKAGE_ROOT = re.compile(r"(^|/)(java|kotlin)/")
# A top folder whose name ends in one of these words holds another target of the same
# repository, not the phone app: a watch, TV or car app, a widget, an App Clip, an app
# extension ("wear", "Acme TV App", "AcmeWatch", "WidgetExtension", "App Clip"). The name
# is read as words (`name_words`). Only the top folder counts: `lib/widgets` is the app.
OTHER_TARGET = re.compile(
    r"\b(?:watch|wear|tv|automotive|car|car play|widgets?|extensions?|clip)"
    r"(?: kit)?(?: os)?(?: app| extension)?$")
MAX_FILE_BYTES = 2_000_000       # a code file larger than this is made by a tool: not read
# A table of data may be larger and still the app's own: one `.xcstrings` file holds every
# language's words. Tables are parsed, not searched with patterns.
MAX_TABLE_BYTES = 20_000_000
TABLES = frozenset({".xcstrings", ".strings", ".arb"})
TESTS = "tests"                  # why a folder of tests is left out (`noting`)
# the two files at the top of an app's folder that say how it is built (`detect`)
FRAMEWORK_FILES = ("pubspec.yaml", "package.json")


def other_target(relative: str) -> str:
    """The top folder of `relative` (a path from the source root) when its name says it
    holds another target (`OTHER_TARGET`), else ""."""
    top, below, _ = relative.partition("/")
    words = name_words(top)
    if words in {"extensions", "widgets"}:   # Swift extensions, UI widgets: the app's code
        return ""
    return top if below and OTHER_TARGET.search(words) else ""


def skipped(relative: str) -> bool:
    """A file (by its path from the source root) that is not the phone app's own code:
    build output, tests, tooling, another target. Only the folders above the package count:
    the package `com.acme.docs` is code."""
    found = _PACKAGE_ROOT.search(relative)
    above = relative[:found.end()] if found else relative
    folders = above.split("/")[:-1]
    return (SKIP_DIRS.search(above) is not None or any(map(tests_by_name, folders))
            or (found is not None and _test_source_set(folders))
            or _tooling(folders) or other_target(relative) != "")


def _test_source_set(folders: list[str]) -> bool:
    """A Gradle source set of tests, whatever it is called: the folder that holds the
    `java/` or `kotlin/` folder (the last of `folders`) has "test" among the words of its
    name ("robolectricTest", "androidTestProd", "testPlay")."""
    return len(folders) > 1 and bool(
        {"test", "tests"} & set(name_words(folders[-2]).split()))


def tests_by_name(name: str) -> bool:
    """A folder of tests, by its whole name (`TEST_WORDS`). Plain "test" and "tests" are
    judged by where they are instead (`TOOLING`)."""
    words = name_words(name).split()
    return (name not in TOOLING and any(w in ("test", "tests") for w in words)
            and all(w in TEST_WORDS for w in words))


def tests_of(name: str, beside: Collection[str]) -> bool:
    """An Xcode test target, told by its name and what is `beside` it (the names in the
    same folder): "AcmeTests" or "AcmeUITests" next to "Acme", or any "...Tests" next to
    an Xcode project or a Swift package, where targets sit."""
    found = _TESTS_OF.fullmatch(name)
    return found is not None and (
        found.group(1) in beside or any(b.endswith(_PROJECT_MARKS) for b in beside))


def _tooling(folders: list[str]) -> bool:
    """A `TOOLING` folder that is not inside the app's code: at the top, in a module
    ("app/build"), or right inside a code root ("src/test", Android's unit tests). One
    deeper inside a code root ("lib/docs", "lib/features/test") is a feature of the app."""
    for i, name in enumerate(folders):
        if name not in TOOLING:
            continue
        inside = [j for j in range(i) if folders[j] in CODE_ROOTS]
        if not inside or (folders[inside[-1]] in {"src", "app"} and inside[-1] == i - 1):
            return True
        if name == "build" and any(f == "build" for f in folders[:i]):
            return True
    return False


_DECLARATION = re.compile(r"(.*\s)?(class|struct|interface|protocol|extension|object)\s")


_noted: ContextVar[dict[str, str] | None] = ContextVar("left_out", default=None)


@contextmanager
def noting() -> Iterator[dict[str, str]]:
    """While the block runs, collect what the guard leaves out: the place of each file or
    folder -> why ("a link", "over 2 MB", `TESTS`...). Nothing is collected outside one."""
    found: dict[str, str] = {}
    token = _noted.set(found)
    try:
        yield found
    finally:
        _noted.reset(token)


def leave_out(path: Path | str, why: str) -> None:
    """Note (`noting`) that a file or folder was not read, and why."""
    found = _noted.get()
    if found is not None:
        found.setdefault(os.path.abspath(path), why)


def unread(path: Path) -> str:
    """Why a file is not safe to read whole, or "" when it is: it must be a regular file
    (no device or pipe), not a link (it may point outside the repository), and not too
    large to be the app's own (`MAX_FILE_BYTES`; `MAX_TABLE_BYTES` for a table of data)."""
    if path.is_symlink():
        return "a link"
    if not path.is_file():
        return "not a regular file"
    limit = MAX_TABLE_BYTES if path.suffix in TABLES else MAX_FILE_BYTES
    return f"over {limit // 1_000_000} MB" if path.stat().st_size > limit else ""


def small_file(path: Path) -> bool:
    """A file that is safe to read whole (see `unread`)."""
    return not unread(path)


def readable(path: Path, root: Path) -> bool:
    """May a file the repository names itself (a config file at a fixed place, a path
    written in a setting, the `.m` beside a `.h`) be read? Not when it is missing, is not
    a `small_file`, or is outside `root` once the links on the way to it are followed. One
    that is there and is refused is noted (`noting`)."""
    try:
        why = unread(path)
        if not why and not path.resolve().is_relative_to(root.resolve()):
            why = "outside the folder"
        if why and os.path.lexists(path):
            leave_out(path, why)
        return not why
    except OSError:
        return False


def read_inside(path: Path, root: Path) -> str:
    """The text of a file the repository names itself, or "" when it must not be read
    (`readable`)."""
    try:
        return read_text(path) if readable(path, root) else ""
    except OSError:
        return ""


def other_target_folders(root: Path) -> list[Path]:
    """The folders right inside `root` whose name says they hold another target
    (`other_target`), in a fixed order. A linked one is left out (it may point outside the
    repository) and noted."""
    found = []
    for p in sorted(root.iterdir()):
        if not p.is_dir() or not other_target(f"{p.name}/"):
            continue
        if p.is_symlink():
            leave_out(p, "a link")
        else:
            found.append(p)
    return found


def source_files(root: Path, exts: Iterable[str]) -> list[Path]:
    """The app's own files under `root` with one of `exts`, in a fixed order. A link is
    not followed (it may point outside the repository), a file too large to be the app's
    own is left out, and a folder whose files are all skipped is not walked. What is left
    out for being a link, too large or a folder of tests is noted (`noting`)."""
    wanted = tuple(exts)
    found = []
    for folder, dirs, names in os.walk(root, followlinks=False):   # the same on every Python
        here = Path(folder).relative_to(root).as_posix()
        below = "" if here == "." else f"{here}/"
        dirs[:] = _walked(folder, below, dirs, names)
        for name in names:
            p = Path(folder) / name
            if p.suffix not in wanted or skipped(f"{below}{name}"):
                continue
            why = unread(p)
            if why:
                leave_out(p, why)
            else:
                found.append(p)
    return sorted(found)


def _walked(folder: str, below: str, dirs: list[str], names: list[str]) -> list[str]:
    """The folders among `dirs` (inside `folder`, which is `below` from the root and also
    holds the files `names`) to walk into: not one whose files are all skipped, not a
    link."""
    beside = {*dirs, *names}
    kept = []
    for d in dirs:
        # no rule in `skipped` is about a file named "_": this asks about the folder alone
        if skipped(f"{below}{d}/_"):
            if (tests_by_name(d) or d in ("test", "tests")
                    or (d in ("java", "kotlin") and _test_source_set([*below.split("/"), d]))):
                leave_out(os.path.join(folder, d), TESTS)
        elif tests_of(d, beside) and not _PACKAGE_ROOT.search(f"{below}{d}/"):
            leave_out(os.path.join(folder, d), TESTS)
        elif os.path.islink(os.path.join(folder, d)):
            leave_out(os.path.join(folder, d), "a link")
        else:
            kept.append(d)
    return kept


def index_classes(root: Path, exts: Iterable[str],
                  twice: set[str] | None = None) -> dict[str, ClassDef]:
    """Every class declared in the app's code, by name (the first declaration wins).
    `twice` collects the names declared in more than one file."""
    classes: dict[str, ClassDef] = {}
    for f in source_files(root, exts):
        for c in parse_classes(f, root):
            first = classes.setdefault(c.name, c)
            if twice is not None and first.file != c.file:
                twice.add(c.name)
    return classes


def twice_note(twice: set[str], screens: Iterable[str]) -> str:
    """What to say about screens whose class name is declared in more than one file: they
    are one screen in the count ("" when there is none)."""
    shared = sorted(twice & set(screens))
    if not shared:
        return ""
    return (f"{len(shared)} screen names are declared in more than one file and counted "
            f"once each (the first file's class): {', '.join(shared[:8])}")


def descendants(classes: dict[str, ClassDef], roots: set[str]) -> set[str]:
    """Classes whose superclass chain (inside the repository) reaches one of `roots`."""
    subs = subclasses(classes)
    found: set[str] = set()
    todo = [s for root in roots for s in subs.get(root, ())]
    while todo:
        name = todo.pop()
        if name not in found:
            found.add(name)
            todo += subs.get(name, ())
    return found


def subclasses(classes: dict[str, ClassDef]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for c in classes.values():
        for s in c.supers:
            out.setdefault(s, set()).add(c.name)
    return out


def is_base_class(c: ClassDef, subs: dict[str, set[str]], screens: set[str],
                  used: set[str] | frozenset[str] = frozenset()) -> bool:
    """Abstract, named Base*/Abstract*, or only ever used as another screen's superclass.
    `used`: the classes some code uses as a thing of their own (`used_directly`). A screen
    that others extend and that is also opened itself is a screen."""
    return (c.abstract or re.match(r"(Base|Abstract)[A-Z]", c.name) is not None
            or (bool(subs.get(c.name, set()) & screens) and c.name not in used))


def used_directly(root: Path, exts: Iterable[str], names: set[str]) -> set[str]:
    """The classes among `names` that code somewhere makes itself: `Name(...)`,
    `new Name(...)`, `Name::class`, `Name.newInstance`, `Name.self`, `[Name alloc]`. Naming
    it as a superclass (`class B : Name()`) or declaring it (`class Name(...)`) is not
    making it."""
    if not names:
        return set()
    alt = "|".join(map(re.escape, sorted(names, key=len, reverse=True)))
    java = re.compile(rf"\bnew\s+({alt})\s*[(<]|\b({alt})\.(?:class|newInstance)\b")
    objc = re.compile(rf"\[\s*({alt})\s+(?:alloc|new)\b()")
    other = re.compile(rf"\b({alt})(?:\s*\(|::class\b|\.newInstance\b|\.self\b)")
    found: set[str] = set()
    for path in source_files(root, exts):
        text = read_code(path)
        if path.suffix in (".java", ".m", ".h"):
            rx = java if path.suffix == ".java" else objc
            found |= {m.group(1) or m.group(2) for m in rx.finditer(text)}
            continue
        for m in other.finditer(text):
            if m.group(0).endswith("(") and (_declared_at(text, m.start())
                                             or _in_supertypes(text, m.start())):
                continue
            found.add(m.group(1))
    return found


def _declared_at(text: str, at: int) -> bool:
    return re.search(r"\b(?:class|object|struct|fun|func|constructor)\s+$",
                     text[max(0, at - 40):at]) is not None


def _in_supertypes(text: str, at: int) -> bool:
    """Is the name at `at` in a class's list of supertypes (`class A(x: Int) : B(), Name()`)?"""
    head = text[max(0, at - 400):at]
    head = head[max(head.rfind("{"), head.rfind("}"), head.rfind(";")) + 1:]
    declared = re.search(r"\b(?:class|object)\s+\w+", head)
    if declared is None:
        return False
    rest = head[declared.end():]
    return ":" in rest and rest.count("(") == rest.count(")")


_IDENT = re.compile(r"\b[A-Z]\w+\b")


def helper_links(root: Path, exts: Iterable[str], screen_files: dict[str, str],
                 hops: int = 2, direct: bool = True) -> set[tuple[str, str]]:
    """(screen A, screen B) where A's file reaches B through up to `hops` classes that are
    not screens (an adapter, a router, an enum of tabs).

    Apps often open a screen from a helper rather than from the screen's own code, so the
    direct references alone make reachable screens look cut off. These links are coarse
    (file level) and are used only to decide whether a screen has a way in, never as paths
    to cover. `direct`: also A's file naming B itself (without it, only the links that go
    through a helper, which no path stands for)."""
    classes = index_classes(root, exts)
    home = {name: c.file for name, c in classes.items()}
    uses: dict[str, set[str]] = {}
    for f in source_files(root, exts):
        rel = f.relative_to(root).as_posix()
        uses[rel] = {n for n in set(_IDENT.findall(read_code(f)))
                     if n in home and home[n] != rel}
    links: set[tuple[str, str]] = set()
    for screen, start in screen_files.items():
        visited, frontier = {start}, {start}
        for hop in range(hops + 1):
            reached: set[str] = set()
            for rel in frontier:
                for name in uses.get(rel, ()):
                    if name in screen_files:
                        if name != screen and (direct or hop > 0):
                            links.add((screen, name))
                    elif home[name] not in visited:
                        visited.add(home[name])
                        reached.add(home[name])
            frontier = reached
    return links


# `.NAME` read off a screen's class: a constant (all capitals, not called), or the cell id
# of a list row; reading one is not opening the screen
_CONSTANT = re.compile(r"\s*\.\s*(?:Companion\s*\.\s*)?(?:[A-Z][A-Z0-9_]+\b(?!\s*\()|"
                       r"reuseIdentifier\b)")


def find_references(root: Path, owners_by_file: dict[str, list[tuple[str, int]]],
                    names: set[str], exts: Iterable[str]) -> dict[tuple[str, str], list[str]]:
    """(owner screen, referenced screen) -> ["file:line", ...].

    A line inside screen A's file that uses screen B as code (`B(`, `B.`, `B::`, `B.self`)
    outside imports and declarations is taken as "A can open B". Reading one of B's
    constants (`B.EXTRA_ID`, `B.Companion.RESULT_OK`, `B.reuseIdentifier`) is not: it
    opens nothing. `owners_by_file` maps a file to the screens declared in it as (name,
    line)."""
    if not names:
        return {}
    wanted = tuple(exts)
    ref = re.compile(r"\b(" + "|".join(sorted(map(re.escape, names), key=len, reverse=True))
                     + r")\b\s*(\(|\.|::|\.self|\s+alloc\]|\s*\*)")
    found: dict[tuple[str, str], list[str]] = {}
    for rel, owners in owners_by_file.items():
        path = root / rel
        if path.suffix not in wanted or not readable(path, root):
            continue
        ordered = sorted(owners, key=lambda o: o[1])
        # names inside strings (`Text("Tap MoreView() later")`) are words, not code
        for number, line in enumerate(lines_of(blank_strings(read_code(path))), 1):
            stripped = line.strip()
            if (not stripped or stripped.startswith(("import ", "#import", "@class", "package "))
                    or _DECLARATION.match(stripped)):
                continue
            for m in ref.finditer(line):
                if _CONSTANT.match(line, m.end(1)):
                    continue
                owner = ordered[0][0]
                for name, declared_at in ordered:      # nearest declaration above the line
                    if declared_at <= number:
                        owner = name
                dst = m.group(1)
                if dst != owner:
                    found.setdefault((owner, dst), []).append(f"{rel}:{number}")
    return found
