"""Objective-C class declarations: `@interface Name : Base`."""

import re

from mobile_screen_graph.code import ClassDef, line_of

# `@interface Foo : Base`, and a generic one, `@interface Foo<ObjectType> : Base`
INTERFACE = re.compile(r"@interface[ \t]+(\w+)[ \t]*(?:<[^>]*>)?[ \t]*:[ \t]*(\w+)")


def classes(text: str, rel: str) -> list[ClassDef]:
    """The classes declared in an Objective-C header or implementation `text`."""
    return [ClassDef(m.group(1), (m.group(2),), rel, line_of(text, m.start(1)))
            for m in INTERFACE.finditer(text)]
