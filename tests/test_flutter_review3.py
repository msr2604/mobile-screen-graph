"""Flutter: the third review's gaps. GetX pages, route names held in constants (a class's
`routeName`, a `Routes` class, an enum's `.path`), paths written with a value
(`'/user/$id'`), a `>` inside a route's arguments, and a `case X.home:` read as the app's
`home:`. And a small app counted by hand that the reader must match."""

import json
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.flutter import routes
from mobile_screen_graph.model import SourceMap

LABELLED = Path(__file__).parent / "labelled" / "flutter"


def read(tmp_path: Path, code: str) -> SourceMap:
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "main.dart").write_text(code)
    return analyze(App(id="app", framework=Framework.FLUTTER), Platform.ANDROID, tmp_path)


def names(source: SourceMap) -> list[str]:
    return [s.name for s in source.screens]


def edges(source: SourceMap) -> set[tuple[str, str]]:
    return {(p.src, p.dst) for p in source.paths}


GETX = """
void main() => runApp(GetMaterialApp(initialRoute: '/home', getPages: [
  GetPage(name: '/home', page: () => HomePage()),
  GetPage(name: '/detail', page: () => DetailPage()),
]));

class HomeController extends GetxController {}

class HomePage extends GetView<HomeController> {
  @override
  Widget build(BuildContext context) => Column(children: [
        TextButton(onPressed: () => Get.toNamed('/detail'), child: Text('Detail')),
        TextButton(onPressed: () => Get.to(() => AboutPage()), child: Text('About')),
      ]);
}

class DetailPage extends GetWidget<HomeController> {
  @override
  Widget build(BuildContext context) => Text('Detail');
}

class AboutPage extends GetView<HomeController> {
  @override
  Widget build(BuildContext context) => Text('About');
}
"""


def test_getx_pages_built_on_get_view_and_get_widget_are_screens(tmp_path: Path) -> None:
    """A GetX page is a `GetView<Controller>` or `GetWidget<Controller>`, not a
    StatelessWidget. Its `GetPage` is a route, and `Get.toNamed` and `Get.to(() => X())`
    are paths."""
    source = read(tmp_path, GETX)
    assert names(source) == ["AboutPage", "DetailPage", "HomePage"]
    assert source.start == "HomePage"
    assert edges(source) == {("HomePage", "DetailPage"), ("HomePage", "AboutPage")}


ROUTE_NAMES = """
void main() => runApp(MaterialApp(initialRoute: HomePage.routeName, routes: {
  HomePage.routeName: (_) => HomePage(),
  APage.routeName: (_) => APage(),
  BPage.routeName: (_) => BPage(),
}));

class HomePage extends StatelessWidget {
  static const routeName = '/home';
  Widget build(BuildContext context) => TextButton(
      onPressed: () => Navigator.pushNamed(context, APage.routeName), child: Text('A'));
}

class APage extends StatelessWidget {
  static const routeName = '/a';
  Widget build(BuildContext context) => TextButton(
      onPressed: () => Navigator.pushNamed(context, BPage.routeName), child: Text('B'));
}

class BPage extends StatelessWidget {
  static const String routeName = '/b';
  Widget build(BuildContext context) => Text('B');
}
"""


def test_each_page_s_route_name_is_its_own_constant(tmp_path: Path) -> None:
    """Every page has a `static const routeName`, each with its own value. `APage.routeName`
    is APage's route, not every route whose key is written `routeName`: no invented paths,
    and the app opens on one screen."""
    source = read(tmp_path, ROUTE_NAMES)
    assert source.start == "HomePage"
    assert edges(source) == {("HomePage", "APage"), ("APage", "BPage")}


PATHS_WITH_VALUES = """
final router = GoRouter(routes: [
  GoRoute(path: '/', builder: (c, s) => HomePage()),
  GoRoute(path: '/user/:id', builder: (c, s) => UserPage()),
  GoRoute(path: '/user/new', builder: (c, s) => NewUserPage()),
]);

class HomePage extends StatelessWidget {
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go('/user/$id'), child: Text('User'));
}

class NewUserPage extends StatelessWidget {
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go('/user/${user.id}'), child: Text('Saved'));
}

class UserPage extends StatelessWidget {
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go('/user/new'), child: Text('New'));
}
"""


def test_a_path_written_with_a_value_matches_the_route_s_parameter(tmp_path: Path) -> None:
    """`'/user/$id'` opens the `/user/:id` route, not `/user/new`: a value written in at run
    time can only fill a parameter. `'/user/new'` opens the `/user/new` route, as a route
    written out wins over one with a parameter."""
    source = read(tmp_path, PATHS_WITH_VALUES)
    assert edges(source) == {("HomePage", "UserPage"), ("NewUserPage", "UserPage"),
                             ("UserPage", "NewUserPage")}
    assert not any("cannot resolve" in n for n in source.notes)


COMPARISON = """
final router = GoRouter(routes: [
  GoRoute(builder: (c, s) => APage(big: n > 3), path: '/a'),
  GoRoute(path: '/', builder: (c, s) => HomePage(items: <String, int>{'a': 1})),
]);

class HomePage extends StatelessWidget {
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go('/a'), child: Text('A'));
}

class APage extends StatelessWidget {
  Widget build(BuildContext context) => Text('A');
}
"""


def test_a_comparison_in_a_route_s_arguments_keeps_the_route_whole(tmp_path: Path) -> None:
    """`n > 3` in the builder is a comparison, not the end of type arguments, so the
    `path:` after it is still read, and the route can be opened by its path."""
    source = read(tmp_path, COMPARISON)
    assert names(source) == ["APage", "HomePage"]
    assert source.start == "HomePage"
    assert edges(source) == {("HomePage", "APage")}


def test_type_arguments_are_one_argument_and_comparisons_are_none() -> None:
    """The comma inside `Map<String, int>` splits no arguments; `a < b, c > d` is two
    comparisons, so two arguments."""
    masked = "f(Map<String, int>{}, x: a < b, y: c > d)"
    assert [masked[s:e].strip() for s, e in routes.args(masked, 1)] == [
        "Map<String, int>{}", "x: a < b", "y: c > d"]


SWITCH_CASE = """
enum AppTab { home, settings }

void main() => runApp(MaterialApp(home: HomePage()));

class HomePage extends StatelessWidget {
  Widget build(BuildContext context) {
    switch (tab) {
      case AppTab.home:
        return const TabBody();
      default:
        return Text('Home');
    }
  }
}

class TabBody extends StatelessWidget {
  Widget build(BuildContext context) => Text('Body');
}
"""


def test_a_switch_case_named_home_is_not_the_app_s_home(tmp_path: Path) -> None:
    """`case AppTab.home:` is a switch case; only the `home:` argument of MaterialApp (or
    CupertinoApp...) is the app's home. The widget built under the case is part of the
    screen, not a screen or a start of its own."""
    source = read(tmp_path, SWITCH_CASE)
    assert names(source) == ["HomePage"]
    assert source.start == "HomePage"


ROUTE_CONSTANTS = """
const kHome = '/';

class Routes {
  static const settings = '/settings';
}

class AdminRoutes {
  static const settings = '/admin/settings';
}

enum AppRoute {
  profile('/profile'),
  help('/help');

  const AppRoute(this.path);
  final String path;
}

final router = GoRouter(initialLocation: kHome, routes: [
  GoRoute(path: kHome, builder: (c, s) => HomePage()),
  GoRoute(path: Routes.settings, builder: (c, s) => SettingsPage()),
  GoRoute(path: AdminRoutes.settings, builder: (c, s) => AdminPage()),
  GoRoute(path: AppRoute.profile.path, builder: (c, s) => ProfilePage()),
  GoRoute(path: AppRoute.help.path, builder: (c, s) => HelpPage()),
]);

class HomePage extends StatelessWidget {
  Widget build(BuildContext context) => Column(children: [
        TextButton(onPressed: () => context.go(Routes.settings), child: Text('Settings')),
        TextButton(onPressed: () => context.push(AppRoute.profile.path), child: Text('Me')),
      ]);
}

class SettingsPage extends StatelessWidget {
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go(AdminRoutes.settings), child: Text('Admin'));
}

class AdminPage extends StatelessWidget {
  Widget build(BuildContext context) => Text('Admin');
}

class ProfilePage extends StatelessWidget {
  Widget build(BuildContext context) => Text('Profile');
}

class HelpPage extends StatelessWidget {
  Widget build(BuildContext context) => Text('Help');
}
"""


def test_route_paths_held_in_constants_classes_and_enums_are_read(tmp_path: Path) -> None:
    """A path in a top-level constant, in a class's static constant (two classes may use
    the same name for different paths), or in an enum value's `path` field is read as that
    path: each call opens its one route, and the app opens on the `kHome` route."""
    source = read(tmp_path, ROUTE_CONSTANTS)
    assert source.start == "HomePage"
    assert edges(source) == {("HomePage", "SettingsPage"), ("HomePage", "ProfilePage"),
                             ("SettingsPage", "AdminPage")}


def test_the_hand_counted_flutter_apps_match_their_count() -> None:
    """Each folder under tests/labelled/flutter holds an app and, in expected.json, its
    screens, paths and start screen counted by hand from the code."""
    folders = sorted(p for p in LABELLED.iterdir() if p.is_dir())
    assert folders
    for folder in folders:
        expected = json.loads((folder / "expected.json").read_text())
        source = analyze(App(id=folder.name, framework=expected["framework"]),
                         Platform.ANDROID, folder / "app")
        assert source.start == expected["start"], folder.name
        assert names(source) == sorted(expected["screens"]), folder.name
        assert edges(source) == {tuple(p) for p in expected["paths"]}, folder.name
