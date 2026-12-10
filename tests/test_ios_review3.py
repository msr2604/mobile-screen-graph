"""iOS reading mistakes from a third review, each kept from coming back: a home screen
taken for a wrapper, `NavigationLink("Title") { View() }`, private views of the same name,
previews, a route switch that only draws icons, modifier arguments taken for routes, test
and watch filters that matched parts of words, and UIKit extensions in their own file. Last,
a small app whose screens and paths were counted by hand."""

import json
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.model import SourceMap

LABELLED = Path(__file__).parent / "labelled" / "ios"


def read(root: Path, files: dict[str, str], framework: Framework = Framework.SWIFTUI,
         ) -> SourceMap:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return analyze(App(id="demo", framework=framework), Platform.IOS, root)


def screens(source: SourceMap) -> set[str]:
    return {s.name for s in source.screens}


def paths(source: SourceMap) -> set[tuple[str, str]]:
    return {(p.src, p.dst) for p in source.paths}


def main_app(root_view: str) -> str:
    return ("@main\nstruct DemoApp: App {\n    var body: some Scene {\n"
            f"        WindowGroup {{ {root_view}() }}\n    }}\n}}\n")


# --- 1. a home screen with one link is not a wrapper ----------------------------------------

def test_a_home_screen_with_one_link_is_still_the_start(tmp_path: Path) -> None:
    """The home screen draws its own words and a link; it is the screen the app opens on,
    not a wrapper around the one screen it links to."""
    source = read(tmp_path, {"DemoApp.swift": main_app("HomeView"), "Home.swift": """
struct HomeView: View {
    var body: some View {
        NavigationStack {
            Text("Welcome")
            NavigationLink { DetailView() } label: { Text("Open") }
        }
    }
}
struct DetailView: View { var body: some View { Text("Detail") } }
"""})
    assert source.start == "HomeView"
    assert screens(source) == {"HomeView", "DetailView"}
    assert paths(source) == {("HomeView", "DetailView")}


def test_a_view_that_only_wraps_another_is_still_skipped(tmp_path: Path) -> None:
    """A root that draws nothing but one other view (in a stack) is followed down."""
    source = read(tmp_path, {"DemoApp.swift": main_app("ContentView"), "Content.swift": """
struct ContentView: View {
    var body: some View { NavigationStack { HomeView() } }
}
struct HomeView: View { var body: some View { Text("Home") } }
"""})
    assert source.start == "HomeView"


# --- 2. NavigationLink("Title") { View() } ---------------------------------------------------

def test_every_form_of_navigation_link_opens_its_destination(tmp_path: Path) -> None:
    """A title and a trailing destination, a destination then a label, and a destination
    argument all open the view; a value link's trailing closure is only its label."""
    source = read(tmp_path, {"DemoApp.swift": main_app("HomeView"), "Home.swift": """
struct HomeView: View {
    var body: some View {
        List {
            NavigationLink("Trailing") { TrailingView() }
            NavigationLink { LabelledView() } label: { Text("Labelled") }
            NavigationLink(destination: ArgumentView()) { Text("Argument") }
            NavigationLink(value: 3) { RowView() }
        }
    }
}
struct TrailingView: View { var body: some View { Text("A") } }
struct LabelledView: View { var body: some View { Text("B") } }
struct ArgumentView: View { var body: some View { Text("C") } }
struct RowView: View { var body: some View { Text("Row") } }
"""})
    assert screens(source) == {"HomeView", "TrailingView", "LabelledView", "ArgumentView"}
    assert paths(source) == {("HomeView", "TrailingView"), ("HomeView", "LabelledView"),
                             ("HomeView", "ArgumentView")}


# --- 3. private views of the same name -------------------------------------------------------

def test_private_views_of_the_same_name_in_two_files_stay_apart(tmp_path: Path) -> None:
    """Each file's private `Row` is its own: the feed's row opens the post, the inbox's
    row opens the message, and neither screen gets the other's path."""
    source = read(tmp_path, {"DemoApp.swift": main_app("TabsView"), "Tabs.swift": """
struct TabsView: View {
    var body: some View {
        List {
            NavigationLink("Feed") { FeedView() }
            NavigationLink("Inbox") { InboxView() }
        }
    }
}
""", "Feed.swift": """
struct FeedView: View {
    var body: some View { NavigationStack { Row() } }
}
private struct Row: View {
    var body: some View { NavigationLink("Post") { PostView() } }
}
struct PostView: View { var body: some View { Text("Post") } }
""", "Inbox.swift": """
struct InboxView: View {
    var body: some View { NavigationStack { Row() } }
}
private struct Row: View {
    var body: some View { NavigationLink("Message") { MessageView() } }
}
struct MessageView: View { var body: some View { Text("Message") } }
"""})
    assert ("FeedView", "PostView") in paths(source)
    assert ("InboxView", "MessageView") in paths(source)
    assert ("FeedView", "MessageView") not in paths(source)
    assert ("InboxView", "PostView") not in paths(source)


def test_two_private_screens_of_the_same_name_are_two_screens(tmp_path: Path) -> None:
    """A private view each file opens as a screen is counted once per file."""
    source = read(tmp_path, {"DemoApp.swift": main_app("HomeView"), "Home.swift": """
struct HomeView: View {
    var body: some View {
        List {
            NavigationLink("A") { AView() }
            NavigationLink("B") { BView() }
        }
    }
}
""", "A.swift": """
struct AView: View { var body: some View { NavigationLink("More") { Detail() } } }
private struct Detail: View { var body: some View { Text("A detail") } }
""", "B.swift": """
struct BView: View { var body: some View { NavigationLink("More") { Detail() } } }
private struct Detail: View { var body: some View { Text("B detail") } }
"""})
    details = {s.name for s in source.screens if s.name.endswith("Detail")}
    assert len(details) == 2
    found = paths(source)
    assert {src for src, dst in found if dst in details} == {"AView", "BView"}
    assert len({dst for src, dst in found if dst in details}) == 2


# --- 4. previews -----------------------------------------------------------------------------

def test_previews_are_not_paths_or_screens(tmp_path: Path) -> None:
    """`#Preview` blocks and a `PreviewProvider` only show a view in Xcode: the app never
    runs them."""
    source = read(tmp_path, {"DemoApp.swift": main_app("HomeView"), "Home.swift": """
struct HomeView: View {
    var body: some View { NavigationLink("More") { MoreView() } }
}
#Preview("Dark") {
    DetailView()
}
struct HomeView_Previews: PreviewProvider {
    static var previews: some View {
        SettingsView()
    }
}
""", "More.swift": """
struct MoreView: View {
    var body: some View {
        NavigationLink("Detail") { DetailView() }
        NavigationLink("Settings") { SettingsView() }
    }
}
struct DetailView: View { var body: some View { Text("Detail") } }
struct SettingsView: View { var body: some View { Text("Settings") } }
"""})
    assert paths(source) == {("HomeView", "MoreView"), ("MoreView", "DetailView"),
                             ("MoreView", "SettingsView")}


def test_a_uikit_preview_is_not_a_path(tmp_path: Path) -> None:
    """A preview at the end of a view controller's file is not that controller opening
    another."""
    source = read(tmp_path, {"Home.swift": """
class HomeViewController: UIViewController {
}
class DetailViewController: UIViewController {
}
""", "Settings.swift": """
class SettingsViewController: UIViewController {
}
#Preview {
    DetailViewController()
}
"""}, Framework.UIKIT)
    assert paths(source) == set()


# --- 5. a route switch that only draws icons -------------------------------------------------

ROUTED_TABS = """
enum Tab: Hashable { case home, search }
struct RootView: View {
    @State private var path: [Tab] = []
    var body: some View {
        NavigationStack(path: $path) {
            List {
                Button("Go") { path.append(.home) }
            }
            .navigationDestination(for: Tab.self) { tab in
                switch tab {
                case .home: HomeView()
                case .search: SearchView()
                }
            }
        }
    }
}
struct TabIcon: View {
    let tab: Tab
    var body: some View {
        switch tab {
        case .home: Image(systemName: "house")
        case .search: Image(systemName: "magnifyingglass")
        }
    }
}
struct HomeView: View { var body: some View { TabIcon(tab: .home) } }
struct SearchView: View { var body: some View { Text("Search") } }
"""


def test_a_route_switch_that_only_draws_an_icon_makes_no_screen(tmp_path: Path) -> None:
    """The icon switch shows an image per case: no case is a screen of its own."""
    source = read(tmp_path, {"DemoApp.swift": main_app("RootView"), "Root.swift": ROUTED_TABS})
    assert screens(source) == {"RootView", "HomeView", "SearchView"}


# --- 6. a modifier's argument is not a route -------------------------------------------------

def test_a_modifier_argument_named_like_a_route_case_opens_nothing(tmp_path: Path) -> None:
    """`.submitLabel(.search)` names the keyboard's return key, not the search route."""
    icon = "struct HomeView: View { var body: some View { TabIcon(tab: .home) } }"
    code = ROUTED_TABS.replace(icon, 'struct HomeView: View {\n'
                                     '    var body: some View {\n'
                                     '        TextField("Find", text: $q)\n'
                                     '            .submitLabel(.search)\n'
                                     '    }\n'
                                     '}')
    source = read(tmp_path, {"DemoApp.swift": main_app("RootView"), "Root.swift": code})
    assert ("HomeView", "SearchView") not in paths(source)
    assert ("RootView", "HomeView") in paths(source)


def test_a_route_handed_to_a_function_or_a_link_is_still_a_path(tmp_path: Path) -> None:
    """A route passed to the app's own call (`router.push(.search)`) still opens it."""
    code = ROUTED_TABS.replace('TabIcon(tab: .home)',
                               'Button("S") { router.push(.search) }')
    source = read(tmp_path, {"DemoApp.swift": main_app("RootView"), "Root.swift": code})
    assert ("HomeView", "SearchView") in paths(source)


# --- 7. test and watch filters match whole words ---------------------------------------------

def test_a_start_screen_whose_name_holds_test_is_kept(tmp_path: Path) -> None:
    """`LatestNewsView` holds the letters "test" but is no test view."""
    source = read(tmp_path, {"DemoApp.swift": main_app("LatestNewsView"), "News.swift":
                             'struct LatestNewsView: View { var body: some View { '
                             'Text("News") } }\n'})
    assert source.start == "LatestNewsView"


def test_a_test_host_view_is_still_not_the_start(tmp_path: Path) -> None:
    source = read(tmp_path, {"DemoApp.swift": main_app("TestHostView"), "Host.swift":
                             'struct TestHostView: View { var body: some View { '
                             'Text("Host") } }\n'})
    assert source.start != "TestHostView"


def test_an_app_in_a_watchlist_folder_is_the_phone_app(tmp_path: Path) -> None:
    """A folder named `Watchlist` holds the phone app's code, not a watch app."""
    source = read(tmp_path, {"Watchlist/DemoApp.swift": main_app("ListsView"),
                             "Watchlist/Lists.swift": 'struct ListsView: View { var body: '
                                                      'some View { Text("Lists") } }\n'})
    assert source.start == "ListsView"


def test_a_watch_folder_still_holds_another_target(tmp_path: Path) -> None:
    """A `Watch` folder and a `WatchKit Extension` hold the watch app's own `@main`."""
    for folder in ("Watch", "Shared/WatchKit Extension"):
        root = tmp_path / folder.replace("/", "_")
        source = read(root, {
            f"{folder}/WatchApp.swift": main_app("WristView"),
            "App/DemoApp.swift": main_app("PhoneView"),
            "App/Views.swift": 'struct WristView: View { var body: some View { Text("W") } }\n'
                               'struct PhoneView: View { var body: some View { Text("P") } }\n'})
        assert source.start == "PhoneView", folder


# --- 8. a UIKit extension in its own file ----------------------------------------------------

def test_an_extension_in_another_file_belongs_to_the_type_it_extends(tmp_path: Path) -> None:
    """`HomeViewController+Actions.swift` pushes and presents for the home screen."""
    source = read(tmp_path, {"Home.swift": """
class HomeViewController: UIViewController {
}
""", "HomeViewController+Actions.swift": """
import UIKit

extension HomeViewController {
    func openDetail() {
        navigationController?.pushViewController(DetailViewController(), animated: true)
    }
    func openSettings() {
        present(SettingsViewController(), animated: true)
    }
}
""", "Detail.swift": "class DetailViewController: UIViewController {\n}\n",
        "Settings.swift": "class SettingsViewController: UIViewController {\n}\n"},
        Framework.UIKIT)
    assert paths(source) == {("HomeViewController", "DetailViewController"),
                             ("HomeViewController", "SettingsViewController")}


# --- a small app counted by hand -------------------------------------------------------------

def test_the_hand_counted_app_matches_its_count() -> None:
    """Each folder under tests/labelled/ios holds an app and, in expected.json, its
    screens, paths and start screen counted by hand from the code."""
    folders = sorted(p for p in LABELLED.iterdir() if p.is_dir())
    assert folders
    for folder in folders:
        expected = json.loads((folder / "expected.json").read_text())
        source = analyze(App(id=folder.name, framework=expected["framework"]),
                         Platform.IOS, folder / "app")
        assert source.start == expected["start"], folder.name
        assert screens(source) == set(expected["screens"]), folder.name
        assert paths(source) == {tuple(p) for p in expected["paths"]}, folder.name
