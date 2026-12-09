"""The counts for one real app, at one pinned commit, so a change to a pattern that moves
the published numbers fails a test instead of passing unseen.

The app's source is large, so this runs only when SCREEN_GRAPH_GOLDEN names a folder
holding that commit (CI's `golden` workflow fetches it). Without it, the test is skipped.
After a change that moves the counts on purpose, rewrite the file with
SCREEN_GRAPH_GOLDEN_WRITE=1 and say why in the changelog.
"""

import json
import os
from pathlib import Path
from typing import Any

import pytest

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.model import SourceMap

GOLDEN = Path(__file__).parent / "golden" / "wikipedia-android.json"


def snapshot(graph: SourceMap) -> dict[str, Any]:
    """What the golden file pins: the totals, every screen's scope and every path."""
    return {
        "summary": graph.summary(),
        "certainty": graph.certainty_counts(),
        "start": graph.start,
        "screens": {s.name: s.scope.value for s in sorted(graph.screens, key=lambda s: s.name)},
        "paths": sorted(f"{p.src} -> {p.dst} | {p.scope.value} | {p.certainty.value} | "
                        f"{p.how or '-'} | {p.trigger or '-'}" for p in graph.paths),
    }


def test_the_published_wikipedia_counts_hold() -> None:
    folder = os.environ.get("SCREEN_GRAPH_GOLDEN", "")
    if not folder:
        pytest.skip("SCREEN_GRAPH_GOLDEN is not set (the golden workflow sets it)")
    golden = json.loads(GOLDEN.read_text(encoding="utf-8"))
    graph = analyze(App("wikipedia", Framework.NATIVE), Platform.ANDROID, Path(folder))
    got = snapshot(graph)
    if os.environ.get("SCREEN_GRAPH_GOLDEN_WRITE") == "1":
        GOLDEN.write_text(json.dumps({**{k: golden[k] for k in ("repo", "commit")}, **got},
                                     indent=1) + "\n", encoding="utf-8")
        pytest.skip("golden file rewritten")
    want = {k: golden[k] for k in got}
    gone = sorted(set(want["paths"]) - set(got["paths"]))
    new = sorted(set(got["paths"]) - set(want["paths"]))
    moved = {n: (want["screens"].get(n), s) for n, s in got["screens"].items()
             if want["screens"].get(n) != s}
    moved.update({n: (s, None) for n, s in want["screens"].items() if n not in got["screens"]})
    assert got == want, (f"summary {want['summary']} -> {got['summary']}; screens changed: "
                         f"{moved}; paths gone: {gone[:20]}; paths new: {new[:20]}")
