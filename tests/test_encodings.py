"""Files saved with a byte order mark, or as UTF-16, are read like any other."""

import codecs
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.code import read_text
from mobile_screen_graph.ios import swiftui_texts

LABELLED = Path(__file__).parent / "labelled"


def test_a_byte_order_mark_is_not_part_of_the_text(tmp_path: Path) -> None:
    (tmp_path / "a.kt").write_bytes(codecs.BOM_UTF8 + b"class A")
    (tmp_path / "b.strings").write_bytes('"k" = "v";\n'.encode("utf-16"))
    (tmp_path / "c.strings").write_bytes(codecs.BOM_UTF16_BE + '"k" = "v";'.encode("utf-16-be"))
    (tmp_path / "d.kt").write_bytes("class D // \xe9".encode("latin-1"))   # not UTF-8: no crash
    assert read_text(tmp_path / "a.kt") == "class A"
    assert read_text(tmp_path / "b.strings") == '"k" = "v";\n'
    assert read_text(tmp_path / "c.strings") == '"k" = "v";'
    assert read_text(tmp_path / "d.kt") == "class D // "


def test_a_utf16_strings_file_gives_its_words(tmp_path: Path) -> None:
    """Xcode wrote `.strings` files as UTF-16 for years; read as UTF-8 they gave nothing."""
    folder = tmp_path / "App" / "en.lproj"
    folder.mkdir(parents=True)
    text = '/* title */\n"home_title" = "Welcome home";\n\n"open" = "Open settings";\n'
    (folder / "Localizable.strings").write_bytes(text.encode("utf-16"))
    assert swiftui_texts.table(tmp_path) == {"home_title": "Welcome home",
                                             "open": "Open settings"}


def marked(tmp_path: Path, app: str, file: str) -> Path:
    """A copy of a labelled app with a UTF-8 byte order mark put on one file."""
    for path in (LABELLED / app).rglob("*"):
        if path.is_file():
            copy = tmp_path / path.relative_to(LABELLED / app)
            copy.parent.mkdir(parents=True, exist_ok=True)
            data = path.read_bytes()
            copy.write_bytes(codecs.BOM_UTF8 + data if path.name == file else data)
    return tmp_path


def paths(root: Path, framework: Framework, subdir: str = "") -> list[tuple[str, str, str]]:
    graph = analyze(App("demo", framework, source_subdir=subdir), Platform.ANDROID, root)
    return [(p.src, p.dst, p.scope.value) for p in graph.paths]


def test_a_mark_on_a_file_does_not_lose_its_first_declaration(tmp_path: Path) -> None:
    """A mark before `class Routes {` on the first line hid the class: 3 of the Flutter
    app's 7 paths went with it (Windows editors write the mark)."""
    plain = paths(LABELLED / "flutter" / "notes_app", Framework.FLUTTER, "app")
    assert len(plain) == 7
    assert paths(marked(tmp_path / "f", "flutter/notes_app", "routes.dart"),
                 Framework.FLUTTER, "app") == plain
    plain = paths(LABELLED / "react_native" / "recipes", Framework.REACT_NATIVE)
    assert len(plain) == 8
    assert paths(marked(tmp_path / "r", "react_native/recipes", "index.ts"),
                 Framework.REACT_NATIVE) == plain
