"""The package's parts and the one-way rules between them.

Layers, lowest first. A part may use the parts listed for it and nothing else:

- base: `errors`, `kinds`, `code`, `model`, `words`, `lang` (the shared types and text helpers)
- shared reading: `scope`, `scan`, `reader`, `triggers`
- toolkits: `android`, `ios`, `flutter`, `react_native`; each stands alone, none uses another
- wiring: `registry` (which toolkits read which app), `analyzer` (one app, start to end),
  `detect` (what a folder holds, told through the same guarded reads as the toolkits)
- what a graph is used for: `coverage` (what a test reached), `show` (text and pictures);
  both work on the model alone and read no file
- edges: `checkout` (getting the code with git), `cli`, the package's `__init__`. The
  command reads no source file itself: `cli` may not use `scan`
"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "mobile_screen_graph"
PACKAGE = "mobile_screen_graph"
TOOLKITS = {"android", "ios", "flutter", "react_native"}
BASE = {"errors", "kinds", "code", "model", "words", "lang"}

ALLOWED: dict[str, set[str]] = {
    "errors": set(),
    "kinds": {"errors"},
    "code": set(),
    "model": set(),
    "words": set(),
    "lang": {"code"},
    "scope": {"code", "errors", "model"},
    "scan": {"code", "lang", "scope"},
    "reader": {"kinds", "model"},
    **{t: BASE | {"scan", "reader"} for t in TOOLKITS},
    "registry": TOOLKITS | {"kinds", "reader"},
    "triggers": {"code", "model"},
    "analyzer": {"errors", "kinds", "model", "reader", "registry", "scan", "scope", "triggers"},
    "detect": {"kinds", "registry", "scan"},
    "coverage": {"errors", "model"},
    "show": {"coverage", "model"},
    "checkout": {"errors"},
    "cli": {"__init__", "analyzer", "checkout", "coverage", "detect", "errors", "kinds",
            "model", "show"},
    "__init__": {"analyzer", "checkout", "coverage", "detect", "errors", "kinds", "model"},
    "__main__": {"cli"},
}


def _part(path: Path) -> str:
    rel = path.relative_to(ROOT).with_suffix("").parts
    return rel[0]


def _uses(path: Path) -> set[str]:
    used: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            bits = node.module.split(".")
            if bits[0] != PACKAGE:
                continue
            if len(bits) > 1:
                used.add(bits[1])
            else:  # `from mobile_screen_graph import x`: a part, or a name from __init__
                for alias in node.names:
                    used.add(alias.name if (ROOT / alias.name).exists()
                             or (ROOT / f"{alias.name}.py").exists() else "__init__")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                bits = alias.name.split(".")
                if bits[0] == PACKAGE:
                    used.add(bits[1] if len(bits) > 1 else "__init__")
    return used


def test_every_part_has_a_rule() -> None:
    parts = {_part(p) for p in ROOT.rglob("*.py")}
    assert parts == set(ALLOWED), sorted(parts ^ set(ALLOWED))


def test_parts_use_only_what_their_layer_allows() -> None:
    wrong = []
    for path in sorted(ROOT.rglob("*.py")):
        me = _part(path)
        extra = _uses(path) - ALLOWED[me] - {me}
        if extra:
            wrong.append(f"{path.relative_to(ROOT)} uses {sorted(extra)}")
    assert not wrong, "\n".join(wrong)


def test_no_toolkit_uses_another() -> None:
    for toolkit in TOOLKITS:
        assert not (ALLOWED[toolkit] & TOOLKITS)


def test_the_package_needs_nothing_outside_the_standard_library() -> None:
    outside = set()
    for path in ROOT.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module] if isinstance(node, ast.ImportFrom)
                     and node.module and node.level == 0 else [])
            for name in names:
                top = name.split(".")[0]
                if top != PACKAGE and top not in sys.stdlib_module_names:
                    outside.add(top)
    assert not outside, sorted(outside)


def test_every_toolkit_folder_says_what_it_takes_gives_and_depends_on() -> None:
    for toolkit in TOOLKITS:
        text = (ROOT / toolkit / "README.md").read_text(encoding="utf-8")
        for row in ("**Takes in**", "**Gives back**", "**Depends on**"):
            assert row in text, f"{toolkit}/README.md lacks {row}"


def test_the_command_reads_source_files_only_through_the_package() -> None:
    """`cli` gets the code and prints; what a folder holds is told by `detect`, which
    reads through the guard in `scan`. So the command itself opens no file of the source:
    the only files it opens are the ones the user names (a saved graph, the walks, the
    outputs)."""
    assert "scan" not in ALLOWED["cli"]
    assert "scan" in ALLOWED["detect"]
    text = (ROOT / "cli.py").read_text(encoding="utf-8")
    opened = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Attribute)
              and node.attr in {"read_text", "read_bytes", "open", "walk", "listdir",
                                "iterdir", "glob", "rglob"}]
    assert len(opened) == 1                     # `_json_file`, for the files the user names
