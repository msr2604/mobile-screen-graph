"""mobile-screen-graph: list a mobile app's screens and the paths between them from its
source code, and say how much of them a test reached. Android (views, Compose), iOS
(UIKit, SwiftUI), Flutter and React Native. Needs no phone, no emulator and no model: it
only reads files.

    from mobile_screen_graph import App, Framework, Platform, analyze, cover
    graph = analyze(App("demo", Framework.NATIVE), Platform.ANDROID, Path("~/code/app"))
    print(graph.summary())
    walks = [[{"screens": ["MainActivity"]}, {"screens": ["SettingsActivity"]}]]
    print(cover(graph, walks).to_dict())
"""

from mobile_screen_graph.analyzer import AppLike, analyze
from mobile_screen_graph.checkout import (
    changed_files,
    commit_of,
    ensure_checkout,
    local_folder,
    mask,
)
from mobile_screen_graph.coverage import Coverage, Step, cover
from mobile_screen_graph.detect import guess_framework, guess_platform
from mobile_screen_graph.errors import SetupError
from mobile_screen_graph.kinds import App, Framework, Platform, ScopeRule
from mobile_screen_graph.model import (
    Certainty,
    LeftOut,
    Scope,
    SourceMap,
    SourcePath,
    SourceScreen,
)

__version__ = "0.4.0"

__all__ = ["App", "AppLike", "Certainty", "Coverage", "Framework", "LeftOut", "Platform",
           "Scope", "ScopeRule", "SetupError", "SourceMap", "SourcePath", "SourceScreen",
           "Step", "__version__", "analyze", "changed_files", "commit_of", "cover",
           "ensure_checkout", "guess_framework", "guess_platform", "local_folder", "mask"]
