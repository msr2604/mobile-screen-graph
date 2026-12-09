"""Kotlin class declarations: `class Name(...) : Base(), Other` and `object Name : Base`."""

import re

from mobile_screen_graph.code import ClassDef, blank_strings, line_of, nesting, split_top, type_name

# modifiers and annotations in any order, then `class Name` (`@AndroidEntryPoint class X`,
# `@OptIn(Foo::class) internal class Y`); an annotation's arguments may hold one level of
# brackets
CLASS_HEAD = re.compile(
    r"^[ \t]*((?:@[\w.:]+(?:\([^()\n]*(?:\([^()\n]*\)[^()\n]*)*\))?[ \t]+|\w+[ \t]+)*)"
    r"(?:class|object)[ \t]+(\w+)", re.M)
ABSTRACT = re.compile(r"(?:^|[ \t])(?:abstract|sealed)[ \t]")
# a constructor written on the lines after the name: `class A\n  @Inject\n  constructor(...)`
_CONSTRUCTOR = re.compile(r"\s*(?:@[\w.:]+(?:\([^()\n]*\))?\s+)*"
                          r"(?:(?:private|internal|protected|public)\s+)?constructor\b")


def classes(text: str, rel: str) -> list[ClassDef]:
    """The classes and objects declared in Kotlin `text` (comments already blanked).
    Brackets are counted with strings blanked: a default value such as `"("` in a
    constructor does not throw the header off."""
    masked = blank_strings(text)
    return [ClassDef(m.group(2), supers(masked, m.end()), rel, line_of(text, m.start(2)),
                     abstract=ABSTRACT.search(m.group(1)) is not None)
            for m in CLASS_HEAD.finditer(masked)]


def supers(text: str, start: int) -> tuple[str, ...]:
    """From just after `class Name`: skip generics (nested too, `<T : Comparable<T>>`) and
    the constructor, read `: A(), B`. Strings in `text` should be blanked
    (code.blank_strings)."""
    i, depth = start, 0
    while i < len(text):
        ch = text[i]
        step = nesting(text, i)
        if step:
            depth += step
        elif depth == 0 and ch in "{\n" and not text[start:i].strip().endswith((",", ":")):
            if ch == "\n" and (text[i + 1:].lstrip().startswith(":")
                               or _CONSTRUCTOR.match(text, i + 1)):
                i += 1                           # the header goes on on the next line
                continue
            return ()
        elif depth == 0 and ch == ":":
            return _listed(text, i)
        i += 1
    return ()


def _listed(text: str, colon: int) -> tuple[str, ...]:
    """The supertypes listed after the `:` at `colon`, up to the body or the line's end."""
    j, inner = colon + 1, 0
    while j < len(text):
        c = text[j]
        step = nesting(text, j)
        if step:
            inner += step
        elif inner == 0 and (c == "{" or (     # `:` may end a line: read on
                c == "\n" and text[colon + 1:j].strip()
                and not text[colon + 1:j].rstrip().endswith(","))):
            break
        j += 1
    return tuple(type_name(x) for x in split_top(text[colon + 1:j]) if x.strip())
