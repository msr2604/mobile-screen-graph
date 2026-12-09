"""mobile-screen-graph: count a mobile app's screens and the paths between them from its
source code. Android (views, Compose), iOS (UIKit, SwiftUI), Flutter and React Native.
Needs no phone, no emulator and no model: it only reads files.

    from mobile_screen_graph import App, Framework, Platform, analyze
    graph = analyze(App("demo", Framework.NATIVE), Platform.ANDROID, Path("~/code/app"))
    print(graph.summary())
"""

from mobile_screen_graph.analyzer import AppLike, analyze
from mobile_screen_graph.checkout import (
    changed_files,
    commit_of,
    ensure_checkout,
    local_folder,
    mask,
)
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import App, Framework, Platform, ScopeRule
from mobile_screen_graph.model import Certainty, Scope, SourceMap, SourcePath, SourceScreen

__version__ = "0.3.1"

__all__ = ["App", "AppLike", "Certainty", "Framework", "Platform", "Scope", "ScopeRule",
           "SetupError", "SourceMap", "SourcePath", "SourceScreen", "__version__", "analyze",
           "changed_files", "commit_of", "ensure_checkout", "local_folder", "mask"]
