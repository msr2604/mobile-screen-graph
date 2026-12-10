"""Android XML: string values as drawn, and files that cost no more than their size."""

import re
import time
from pathlib import Path

from mobile_screen_graph.android import views
from mobile_screen_graph.android.resources import Resources, blank_comments, drawn


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def test_a_cdata_section_is_read_as_its_text(tmp_path: Path) -> None:
    """CDATA is how HTML is put in `strings.xml`. The whole value was lost, or its end
    (`]]>`) was left in the words."""
    assert drawn("<![CDATA[Terms of use]]>") == "Terms of use"
    assert drawn("<![CDATA[Hello <b>World</b>]]>") == "Hello World"
    assert drawn('<![CDATA[<a href="x">Privacy policy</a>]]>') == "Privacy policy"
    assert drawn("Read the <![CDATA[<i>terms</i>]]> and <![CDATA[rules]]>") == (
        "Read the terms and rules")
    assert drawn("<![CDATA[never closed") == "<![CDATA[never closed"
    root = write(tmp_path, {"app/src/main/res/values/strings.xml": """<resources>
  <string name="terms"><![CDATA[Terms of <u>use</u>]]></string>
  <string name="plain">Hello <b>you</b></string>
</resources>"""})
    assert Resources(root).texts == {"string:terms": {"Terms of use"},
                                     "string:plain": {"Hello you"}}


def test_comments_are_blanked_as_the_pattern_did() -> None:
    """The comments are found by a plain search now; what is blanked is what the pattern
    `<!--.*?-->` blanked."""
    old = re.compile(r"<!--.*?-->", re.S)
    for text in ("a <!-- one\ntwo --> b <!----> c <!--> d --> e <!-- never closed",
                 "no comment", "<!-- a --><!-- b -->", "<!--->x-->", "-->  <!-- x -->",
                 '<activity android:name=".A" /> <!-- <activity android:name=".B" /> -->'):
        assert blank_comments(text) == old.sub(
            lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    assert blank_comments("a <!-- b\nc --> d") == "a " + " " * 6 + "\n" + " " * 5 + " d"


def test_hostile_xml_is_read_in_linear_time(tmp_path: Path) -> None:
    """Three patterns read the rest of the file again from every opening they met: comment
    openings that never close, `<activity` tags with no name, and `<` after `<` inside a
    string. 40,000 of each took minutes; now each is passed once."""
    began = time.monotonic()
    many = 40_000
    root = write(tmp_path, {
        "app/src/main/res/values/comments.xml": "<!--\n" * many,
        "app/src/main/res/values/strings.xml":
            '<resources><string name="a">' + "<" * many + "</string>"
            + '<string name="b">' + "<![CDATA[" * many + "</string></resources>",
        "app/src/main/AndroidManifest.xml": "<activity \n" * many})
    assert Resources(root).texts == {"string:a": {"<" * many},
                                     "string:b": {"<![CDATA[" * many}}
    assert views.manifest_activities(root) == set()
    assert time.monotonic() - began < 3
