"""Swift class and struct declarations: `final class Name: Base, Protocol { ... }`, and the
protocols an `extension Name: Protocol { ... }` adds to them."""

import re
from collections.abc import Iterable
from dataclasses import replace

from mobile_screen_graph.code import ClassDef, blank_strings, line_of, split_top, type_name

# The header may run over several lines (`final class A:\n    UIViewController, B {`), so
# what follows the colon is read up to the `{` that opens the body, line breaks and all.
# Each run that may cross lines has a length limit, far above any header written by hand:
# without one, a file of headers that never close is read again from every line. The
# list after the colon takes its own leading spaces (`_supers` drops them).
CLASS_HEAD = re.compile(
    r"^[ \t]*((?:@\w+(?:\([^)]{0,400}\))?[ \t]+|\w+[ \t]+)*)(class|struct)[ \t]+(\w+)"
    r"(?:<[^>{]{0,400}>)?\s*:([^{};]{1,2000})\{", re.M)
# any class or struct declaration, with or without supertypes (`struct Name {`)
_DECLARED = re.compile(
    r"^[ \t]*(?:(?:@\w+(?:\([^)]{0,400}\))?[ \t]+|\w+[ \t]+)*)(?:class|struct)[ \t]+"
    r"(?!(?:func|var|let|subscript|init|deinit)\b)(\w+)", re.M)
# `extension Name: Protocol, Other where ... {`
EXTENSION_HEAD = re.compile(
    r"^[ \t]*(?:(?:@\w+(?:\([^)]{0,400}\))?[ \t]+|\w+[ \t]+)*)extension[ \t]+([\w.]+)"
    r"(?:<[^>{]{0,400}>)?\s*:([^{};]{1,2000})\{", re.M)
_WHERE = re.compile(r"\bwhere\b")


def _supers(head: str) -> tuple[str, ...]:
    """The types named in a header's list after the colon, its `where` clause left out."""
    return tuple(t for t in (type_name(x) for x in split_top(_WHERE.split(head)[0])) if t)


def extensions(text: str, rel: str) -> list[ClassDef]:
    """The protocols each `extension Name: P, Q` in Swift `text` adds to Name, one entry
    an extension, placed where the extension is written."""
    text = blank_strings(text)
    return [ClassDef(type_name(m.group(1)), _supers(m.group(2)), rel, line_of(text, m.start(1)))
            for m in EXTENSION_HEAD.finditer(text)]


def classes(text: str, rel: str) -> list[ClassDef]:
    """The classes and structs declared in Swift `text` that name a base or a protocol,
    their own header's or one an extension in the same file adds (`struct A { }` with
    `extension A: View { ... }` is a view). An extension in another file is merged by
    `merge_extensions`. Strings are blanked first, so a `"class A: B"` in one is no
    declaration."""
    text = blank_strings(text)
    added: dict[str, list[str]] = {}
    for ext in extensions(text, rel):
        added.setdefault(ext.name, []).extend(ext.supers)
    found: list[ClassDef] = []
    headed: set[int] = set()
    for m in CLASS_HEAD.finditer(text):
        headed.add(m.start(3))
        supers = _supers(m.group(4))
        more = tuple(s for s in added.get(m.group(3), ()) if s not in supers)
        found.append(ClassDef(m.group(3), supers + more, rel, line_of(text, m.start(3))))
    for m in _DECLARED.finditer(text):
        if m.start(1) not in headed and added.get(m.group(1)):
            found.append(ClassDef(m.group(1), tuple(dict.fromkeys(added[m.group(1)])), rel,
                                  line_of(text, m.start(1))))
    return sorted(found, key=lambda c: c.line)


def declared_names(text: str) -> list[tuple[str, int]]:
    """Every class and struct declared in Swift `text`, with or without supertypes:
    (name, line)."""
    text = blank_strings(text)
    return [(m.group(1), line_of(text, m.start(1))) for m in _DECLARED.finditer(text)]


def merge_extensions(found: dict[str, ClassDef], extended: Iterable[ClassDef],
                     declared: dict[str, tuple[str, int]]) -> dict[str, ClassDef]:
    """`found` (classes by name) with what extensions in any file add to each class. A
    type that only an extension gives a supertype is added at its declaration in
    `declared` (name -> (file, line)); one declared nowhere in the app (a system type)
    is not."""
    out = dict(found)
    for ext in extended:
        known = out.get(ext.name)
        if known is not None:
            more = tuple(s for s in ext.supers if s not in known.supers)
            if more:
                out[ext.name] = replace(known, supers=known.supers + more)
        elif ext.name in declared:
            rel, line = declared[ext.name]
            out[ext.name] = ClassDef(ext.name, ext.supers, rel, line)
    return out
