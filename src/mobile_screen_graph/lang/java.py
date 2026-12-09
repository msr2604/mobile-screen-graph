"""Java class declarations: `class Name extends Base implements I { ... }`."""

import re

from mobile_screen_graph.code import (
    ClassDef,
    blank_strings,
    close_of,
    line_of,
    split_top,
    type_name,
)

# modifiers and annotations in any order, then `class Name`; written as for Kotlin, whose
# declarations start the same way
CLASS_HEAD = re.compile(
    r"^[ \t]*((?:@[\w.:]+(?:\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\))?[ \t]+|\w+[ \t]+)*)"
    r"(?:class|object)[ \t]+(\w+)", re.M)
ABSTRACT = re.compile(r"(?:^|[ \t])(?:abstract|sealed)[ \t]")
EXTENDS = re.compile(r"\s*extends\s+([\w.<>,? ]+?)(?:\s+implements|\s*\{)")


def _after_generics(text: str, at: int) -> int:
    """Past the type parameters that may follow a class's name, which can nest
    (`class Foo<T extends Comparable<T>>`): where `extends` may start."""
    opened = re.match(r"\s*<", text[at:at + 200])
    return close_of(text, at + opened.end() - 1, "<", ">") + 1 if opened else at


def classes(text: str, rel: str) -> list[ClassDef]:
    """The classes declared in Java `text` (comments already blanked)."""
    found = []
    masked = blank_strings(text)
    for m in CLASS_HEAD.finditer(masked):
        at = _after_generics(masked, m.end())
        ext = EXTENDS.match(masked, at, at + 300)
        supers = tuple(type_name(x) for x in split_top(ext.group(1))) if ext else ()
        found.append(ClassDef(m.group(2), supers, rel, line_of(text, m.start(2)),
                              abstract=ABSTRACT.search(m.group(1)) is not None))
    return found
