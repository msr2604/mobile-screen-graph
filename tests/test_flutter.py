"""Flutter: screens, paths and each screen's own words read from a small
made-up app's Dart code."""

import json
import os
from pathlib import Path

import pytest

from mobile_screen_graph import App, Framework, Platform, Scope, analyze
from mobile_screen_graph.code import strip_comments
from mobile_screen_graph.flutter import routes, texts
from mobile_screen_graph.lang import dart
from mobile_screen_graph.model import SourceMap

ROUTER = """
import 'package:go_router/go_router.dart';

class _Paths {
  static const String HOME = '/';
  static const String SEARCH = '_search';
  static const String GUIDES = '_guides';
  static const String NOVA = '_nova';
}

class AppRoutes {
  static String SEARCH({bool fast = false}) => '/${_Paths.SEARCH}?fast=$fast';
  static String get NOVA => '/${_Paths.GUIDES}/${_Paths.NOVA}';
}

final GoRouter router = GoRouter(
  routes: <GoRoute>[
    GoRoute(
      path: _Paths.HOME,
      builder: (BuildContext context, GoRouterState state) => const HomePage(),
      routes: <GoRoute>[
        GoRoute(
          path: _Paths.SEARCH,
          builder: (_, __) => Provider<int>(create: (_) => 1, child: const SearchPage()),
        ),
        GoRoute(
          path: _Paths.GUIDES,
          routes: <GoRoute>[
            GoRoute(path: _Paths.NOVA, builder: (_, __) => const NovaGuide()),
          ],
        ),
        GoRoute(path: 'settings', name: 'settings', builder: (_, __) => const SettingsPage()),
      ],
    ),
  ],
);
"""

HOME = """
class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  @override
  Widget build(BuildContext context) {
    final AppLocalizations appLocalizations = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(appLocalizations.home_title)),
      body: Column(children: <Widget>[
        const SearchBox(),
        Text('Scan a barcode'),
        Text(appLocalizations.shared_ok),
        IconButton(tooltip: 'Open the guide', onPressed: () => context.push(AppRoutes.NOVA)),
        TextButton(onPressed: () => _openAbout(context), child: Text('About')),
        TextButton(onPressed: () => context.goNamed('settings'), child: Text('Settings')),
      ]),
    );
  }

  void _openAbout(BuildContext context) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(builder: (BuildContext context) => const AboutPage()),
    );
  }
}

class SearchBox extends StatelessWidget {
  const SearchBox({super.key});

  @override
  Widget build(BuildContext context) =>
      InkWell(onTap: () => AppNavigator.of(context).push(AppRoutes.SEARCH(fast: true)),
              child: Text('Search for a product'));
}
"""

PAGES = """
class SearchPage extends StatelessWidget {
  const SearchPage({super.key});

  @override
  Widget build(BuildContext context) => Column(children: <Widget>[
        Text(AppLocalizations.of(context).search_hint),
        Text(AppLocalizations.of(context).shared_ok),
        Text(AppLocalizations.of(context).greeting),
        TextButton(onPressed: () => context.go('/settings'), child: Text('Go to {place}')),
      ]);
}

class SettingsPage extends StatelessWidget {
  const SettingsPage({super.key});

  @override
  Widget build(BuildContext context) => ListTile(title: Text('Dark theme'),
      onTap: () => showDialog(context: context, builder: (_) => const AboutPage()));
}

class NovaGuide extends StatelessWidget {
  const NovaGuide({super.key});

  @override
  Widget build(BuildContext context) => const Icon(Icons.eco);
}

class AboutPage extends StatelessWidget {
  const AboutPage({super.key});

  @override
  Widget build(BuildContext context) => Text('Made by volunteers');
}

class ForgottenPage extends StatelessWidget {
  const ForgottenPage({super.key});

  @override
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => Navigator.push(context, someRoute), child: Text('Nowhere'));
}

void openForgotten(BuildContext context) => Navigator.of(context).push(
    CupertinoPageRoute<void>(builder: (_) => const ForgottenPage()));
"""

ARB = {"@@locale": "en", "home_title": "Food scanner", "shared_ok": "Okay then",
       "search_hint": "Type a product name", "greeting": "Hello {name}",
       "@greeting": {"placeholders": {"name": {}}}}


def flutter_app() -> App:
    return App(id="food", framework=Framework.FLUTTER)


@pytest.fixture
def dart_root(tmp_path: Path) -> Path:
    lib = tmp_path / "lib"
    (lib / "l10n").mkdir(parents=True)
    (lib / "router.dart").write_text(ROUTER)
    (lib / "home.dart").write_text(HOME)
    (lib / "pages.dart").write_text(PAGES)
    (lib / "l10n" / "app_en.arb").write_text(json.dumps(ARB))
    (tmp_path / "l10n.yaml").write_text("arb-dir: lib/l10n\ntemplate-arb-file: app_en.arb\n")
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "fake_page.dart").write_text(
        "class FakePage extends StatelessWidget {}\nfinal r = MaterialPageRoute("
        "builder: (_) => FakePage());")
    return tmp_path


def test_widgets_shown_as_routes_are_the_screens(dart_root: Path) -> None:
    source = analyze(flutter_app(), Platform.ANDROID, dart_root)
    # GoRoutes (a provider around SearchPage is a frame, not the screen), a page route
    # pushed from a function, and one pushed from code no screen runs; not test code, and
    # not a dialog
    assert [s.name for s in source.screens] == [
        "AboutPage", "ForgottenPage", "HomePage", "NovaGuide", "SearchPage", "SettingsPage"]
    assert {s.kind for s in source.screens} == {"flutter"}
    assert source.start == "HomePage"                   # the "/" route


def test_navigation_in_a_screens_code_is_a_path(dart_root: Path) -> None:
    source = analyze(flutter_app(), Platform.ANDROID, dart_root)
    paths = {(p.src, p.dst) for p in source.paths}
    assert paths == {
        ("HomePage", "NovaGuide"),       # a getter naming the route's path constants
        ("HomePage", "AboutPage"),       # a page route in a method of the State class
        ("HomePage", "SettingsPage"),    # by the route's name
        ("HomePage", "SearchPage"),      # from a widget the screen builds, by a function
        ("SearchPage", "SettingsPage"),  # by the route's path
    }
    sites = {(p.src, p.dst): p.sites for p in source.paths}
    assert sites["HomePage", "SearchPage"] == ["lib/home.dart:38"]


def test_what_the_reader_cannot_read_is_said(dart_root: Path) -> None:
    notes = analyze(flutter_app(), Platform.ANDROID, dart_root).notes
    assert any(n.startswith("1 calls in flutter screens' code") for n in notes)
    assert any(n.startswith("1 flutter dialogs") for n in notes)


def test_each_flutter_screen_keeps_the_words_only_it_draws(dart_root: Path) -> None:
    source = analyze(flutter_app(), Platform.ANDROID, dart_root)
    texts = {s.name: s.texts for s in source.screens}
    # "Okay then" is drawn by two screens; "Hello {name}" and "Go to {place}" have a
    # placeholder; the search box's words belong to the home screen that builds it
    assert texts["HomePage"] == ["About", "Food scanner", "Open the guide", "Scan a barcode",
                                 "Search for a product", "Settings"]
    assert texts["SearchPage"] == ["Type a product name"]
    assert texts["SettingsPage"] == ["Dark theme"]
    scopes = {s.name: s.scope for s in source.screens}
    assert scopes["NovaGuide"] is Scope.UNSEEN          # it draws no words of its own
    assert scopes["ForgottenPage"] is Scope.UNLINKED     # nothing leads to it


def test_a_flutter_app_reads_the_same_for_both_platforms(dart_root: Path) -> None:
    android = analyze(flutter_app(), Platform.ANDROID, dart_root)
    ios = analyze(flutter_app(), Platform.IOS, dart_root)
    assert android.screens == ios.screens
    assert android.paths == ios.paths


def test_a_named_route_table_and_home_are_read(tmp_path: Path) -> None:
    (tmp_path / "main.dart").write_text("""
void main() => runApp(MaterialApp(
      home: const ListPage(),
      routes: <String, WidgetBuilder>{
        '/detail': (BuildContext context) => const DetailPage(),
        Routes.about: (_) => const AboutPage(),
      },
    ));

class Routes { static const String about = '/about'; }

class ListPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Column(children: [
        TextButton(onPressed: () => Navigator.pushNamed(context, '/detail'), child: Text('More')),
        TextButton(onPressed: () => Navigator.of(context).pushNamed(Routes.about),
                   child: Text('About us')),
      ]);
}

class DetailPage extends StatelessWidget {}
class AboutPage extends StatelessWidget {}
""")
    source = analyze(flutter_app(), Platform.ANDROID, tmp_path)
    assert source.start == "ListPage"
    assert {(p.src, p.dst) for p in source.paths} == {("ListPage", "DetailPage"),
                                                       ("ListPage", "AboutPage")}


def test_dart_strings_never_open_a_block() -> None:
    text = strip_comments("""
class A extends B with C implements D {
  String f() => 'a { b ${x.y} c';   // { not a block
  void g() { if (x) { h(); } }
}
abstract class E<T extends F> extends G<T> {}
""")
    masked = dart.mask_strings(text)
    assert len(masked) == len(text)
    assert "{ b" not in masked
    assert {c.name: c.supers for c in dart.classes(text, "a.dart")} == {
        "A": ("B", "C"), "E": ("G",)}
    assert {c.name: c.abstract for c in dart.classes(text, "a.dart")}["E"]
    bodies = {s.name: masked[s.start:s.end + 1].strip() for s in dart.functions(text)}
    assert bodies["g"] == "{ if (x) { h(); } }"
    assert bodies["f"].startswith("=>")
    assert "h" not in bodies                            # a call, not a declaration
    (a, _) = dart.class_bodies(text)
    assert masked[a.end] == "}"
    assert "void g()" in masked[a.start:a.end]


def test_two_classes_of_one_name_are_two_screens(tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    for folder, words in (("onboarding", "Pick your diet"), ("settings", "Dark theme")):
        (lib / folder).mkdir(parents=True)
        (lib / folder / "preferences_page.dart").write_text(f"""
class PreferencesPage extends StatelessWidget {{
  @override
  Widget build(BuildContext context) => Text('{words}');
}}
""")
    (lib / "main.dart").write_text("""
import 'package:food/onboarding/preferences_page.dart';

void main() => runApp(MaterialApp(home: const StartPage()));

class StartPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => TextButton(child: Text('Start'),
      onPressed: () => Navigator.push(context,
          MaterialPageRoute<void>(builder: (_) => PreferencesPage())));
}
""")
    (lib / "tabs.dart").write_text("export 'settings/preferences_page.dart';\n")
    (lib / "menu.dart").write_text("""
import 'tabs.dart';

class MenuPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => TextButton(child: Text('Open the menu'),
      onPressed: () => Navigator.push(context,
          MaterialPageRoute<void>(builder: (_) => PreferencesPage())));
}

void openMenu(BuildContext context) =>
    Navigator.push(context, MaterialPageRoute<void>(builder: (_) => MenuPage()));
""")
    (lib / "lost.dart").write_text("""
class LostPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Column(children: [PreferencesPage()]);
}
""")
    source = analyze(flutter_app(), Platform.ANDROID, tmp_path)
    screens = {s.name: s for s in source.screens}
    # each class is a screen of its own, named after the folder that tells them apart; a
    # use means the class of the same file, an imported one, or one an import exports
    assert {"onboarding/PreferencesPage", "settings/PreferencesPage"} <= set(screens)
    assert screens["onboarding/PreferencesPage"].file == "lib/onboarding/preferences_page.dart"
    assert screens["onboarding/PreferencesPage"].texts == ["Pick your diet"]
    assert screens["settings/PreferencesPage"].texts == ["Dark theme"]
    assert {(p.src, p.dst) for p in source.paths} == {
        ("StartPage", "onboarding/PreferencesPage"), ("MenuPage", "settings/PreferencesPage")}
    # a file that imports neither cannot say which one it means: said, not guessed
    assert any("cannot tell which one is meant (PreferencesPage)" in n for n in source.notes)


def test_a_page_handed_to_a_navigation_wrapper_is_a_screen(tmp_path: Path) -> None:
    (tmp_path / "main.dart").write_text("""
void main() => runApp(MaterialApp(home: const SettingsPage()));

class NavTile extends StatelessWidget {
  const NavTile({required this.title, this.target, this.page});

  final String title;
  final Widget? target;
  final Widget? page;

  @override
  Widget build(BuildContext context) => ListTile(title: Text(title),
      onTap: () => Navigator.of(context).push(MaterialPageRoute<void>(
          builder: (BuildContext context) => target ?? page!)));
}

class SettingsPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) {
    final Widget later = HelpPage();
    return Column(children: <Widget>[
      Text('All settings'),
      NavTile(title: 'About', target: AboutPage(version: 2)),
      NavTile(title: 'Help', page: later),
    ]);
  }
}

class AboutPage extends StatelessWidget {
  const AboutPage({required this.version});
  final int version;

  @override
  Widget build(BuildContext context) => Text('Made by volunteers');
}

class HelpPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Text('Ask a question');
}
""")
    source = analyze(flutter_app(), Platform.ANDROID, tmp_path)
    texts = {s.name: s.texts for s in source.screens}
    # the page handed to the tile is a screen of its own, with its own words, and the
    # screen that builds the tile can open it
    assert texts["AboutPage"] == ["Made by volunteers"]
    assert "Made by volunteers" not in texts["SettingsPage"]
    assert ("SettingsPage", "AboutPage") in {(p.src, p.dst) for p in source.paths}
    assert "NavTile" not in texts
    # a page handed in a variable is not read: counted in the notes
    assert "HelpPage" not in texts
    assert any(n.startswith("1 flutter widgets open the page they are handed (NavTile)")
               for n in source.notes)
    assert any(n.startswith("1 pages handed to such a widget") for n in source.notes)


def test_an_arb_file_outside_the_source_folder_is_not_read(tmp_path: Path) -> None:
    """`l10n.yaml` is the repository's own file: where it points must stay inside the
    folder that is read, and a linked file is not followed out of it."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.json").write_text(json.dumps({"token": "abc123"}))
    root = tmp_path / "repo"
    (root / "lib" / "l10n").mkdir(parents=True)
    for folder in ("../outside", str(outside)):
        (root / "l10n.yaml").write_text(f"arb-dir: {folder}\ntemplate-arb-file: secret.json\n")
        assert texts.arb(root) == ("AppLocalizations", {})
    (root / "l10n.yaml").unlink()
    os.symlink(outside / "secret.json", root / "lib" / "l10n" / "app_en.arb")
    assert texts.arb(root) == ("AppLocalizations", {})
    (root / "lib" / "l10n" / "app_en.arb").unlink()
    (root / "lib" / "l10n" / "app_en.arb").write_text(json.dumps({"title": "Home"}))
    assert texts.arb(root) == ("AppLocalizations", {"title": "Home"})


# ---- auto_route, typed go_router routes, initialRoute, strings ------------------------
def read(tmp_path: Path, code: str) -> SourceMap:
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "main.dart").write_text(code)
    return analyze(App(id="app", framework=Framework.FLUTTER), Platform.ANDROID, tmp_path)


def edges(source: SourceMap) -> set[tuple[str, str]]:
    return {(p.src, p.dst) for p in source.paths}


AUTO_ROUTE = """
@AutoRouterConfig()
class AppRouter extends _$AppRouter {
  @override
  List<AutoRoute> get routes => [
        AutoRoute(page: HomeRoute.page, initial: true),
        AutoRoute(page: ShopRoute.page, path: '/shop', children: [
          AutoRoute(page: ItemRoute.page, path: 'item/:id'),
        ]),
        CustomRoute(page: AboutUs.page, path: '/about'),
      ];
}

@RoutePage()
class HomeScreen extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Column(children: [
        TextButton(onPressed: () => context.router.push(ShopRoute()), child: Text('Shop')),
        TextButton(onPressed: () => context.pushRoute(const AboutUs()), child: Text('About')),
      ]);
}

@RoutePage()
class ShopPage extends StatelessWidget {
  @override
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.router.pushNamed('/shop/item/7'), child: Text('7'));
}

@RoutePage()
class ItemScreen extends StatelessWidget {
  const ItemScreen({@PathParam('id') required this.id});
  final int id;
}

@RoutePage(name: 'AboutUs')
class AboutView extends StatelessWidget {}
"""


def test_auto_route_pages_are_screens_and_their_routes_are_paths(tmp_path: Path) -> None:
    """A `@RoutePage()` class is a screen, known by the route auto_route names after it
    (`HomeScreen` -> `HomeRoute`, or the `name:` given). `initial: true` is the start, and
    pushing a route object or a path is a path."""
    source = read(tmp_path, AUTO_ROUTE)
    assert [s.name for s in source.screens] == ["AboutView", "HomeScreen", "ItemScreen",
                                                "ShopPage"]
    assert source.start == "HomeScreen"
    assert edges(source) == {("HomeScreen", "ShopPage"), ("HomeScreen", "AboutView"),
                             ("ShopPage", "ItemScreen")}    # by the nested path
    assert not any("not read" in n for n in source.notes)


TYPED = """
@TypedGoRoute<HomeRoute>(
  path: '/',
  routes: [
    TypedGoRoute<DetailRoute>(path: 'detail/:id'),
    TypedGoRoute<HelpRoute>(path: 'help'),
  ],
)
class HomeRoute extends GoRouteData {
  const HomeRoute();
  @override
  Widget build(BuildContext context, GoRouterState state) => const HomeScreen();
}

class DetailRoute extends GoRouteData {
  const DetailRoute({required this.id});
  final int id;
  @override
  Widget build(BuildContext context, GoRouterState state) => DetailScreen(id: id);
}

class HelpRoute extends GoRouteData {
  @override
  Page<void> buildPage(BuildContext context, GoRouterState state) =>
      const MaterialPage(child: HelpScreen());
}

class HomeScreen extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Column(children: [
        TextButton(onPressed: () => DetailRoute(id: 1).go(context), child: Text('One')),
        TextButton(onPressed: () => context.push(const HelpRoute().location),
                   child: Text('Help')),
      ]);
}

class DetailScreen extends StatelessWidget {
  @override
  Widget build(BuildContext context) =>
      TextButton(onPressed: () => context.go('/help'), child: Text('Help'));
}

class HelpScreen extends StatelessWidget {}
"""


def test_go_router_typed_routes_are_screens_and_paths(tmp_path: Path) -> None:
    """`@TypedGoRoute<X>` names a GoRouteData class; what its `build` or `buildPage`
    builds is the screen. `X(...).go(context)`, `X().location` and the nested path open
    it, and the `/` route is the start."""
    source = read(tmp_path, TYPED)
    assert [s.name for s in source.screens] == ["DetailScreen", "HelpScreen", "HomeScreen"]
    assert source.start == "HomeScreen"
    assert edges(source) == {("HomeScreen", "DetailScreen"), ("HomeScreen", "HelpScreen"),
                             ("DetailScreen", "HelpScreen")}


def test_initial_route_is_the_start_screen_over_home_and_the_slash_route(
        tmp_path: Path) -> None:
    """`MaterialApp(initialRoute: ...)` is where the app opens, even with a `home:`; a
    constant works too. A `Navigator(initialRoute: ...)` inside a screen is not the app's
    start."""
    source = read(tmp_path, """
class Paths { static const String login = '/login'; }
void main() => runApp(MaterialApp(
      home: const HomePage(),
      initialRoute: Paths.login,
      routes: {'/login': (_) => const LoginPage(), '/inner': (_) => const InnerPage()},
    ));
class HomePage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Navigator(initialRoute: '/inner');
}
class LoginPage extends StatelessWidget {}
class InnerPage extends StatelessWidget {}
""")
    assert source.start == "LoginPage"


def test_go_router_initial_location_is_the_start_over_the_slash_route(tmp_path: Path) -> None:
    """GoRouter's `initialLocation:`, written as a constant, wins over its `/` route."""
    source = read(tmp_path, """
const String kWelcome = '/welcome';
final router = GoRouter(initialLocation: kWelcome, routes: [
  GoRoute(path: '/', builder: (_, __) => const HomePage()),
  GoRoute(path: '/welcome', builder: (_, __) => const WelcomePage()),
]);
class HomePage extends StatelessWidget {}
class WelcomePage extends StatelessWidget {}
""")
    assert source.start == "WelcomePage"


def test_a_getx_initial_route_through_constants_is_followed(tmp_path: Path) -> None:
    """GetX apps write `initialRoute: AppPages.INITIAL` where `INITIAL = Routes.HOME` and
    `HOME = _Paths.HOME`: the chain of constants is followed to the GetPage."""
    source = read(tmp_path, """
void main() => runApp(GetMaterialApp(initialRoute: AppPages.INITIAL, getPages: AppPages.routes));
class AppPages {
  static const INITIAL = Routes.HOME;
  static final routes = [
    GetPage(name: _Paths.SPLASH, page: () => const SplashView()),
    GetPage(name: _Paths.HOME, page: () => const HomeView()),
  ];
}
abstract class Routes { static const HOME = _Paths.HOME; }
abstract class _Paths { static const SPLASH = '/'; static const HOME = '/home'; }
class SplashView extends StatelessWidget {}
class HomeView extends StatelessWidget {}
""")
    assert source.start == "HomeView"


def test_an_initial_route_that_cannot_be_read_is_said(tmp_path: Path) -> None:
    """An `initialRoute:` chosen at run time is not guessed: the start falls back to
    `home:` and the notes say so."""
    source = read(tmp_path, """
void main() => runApp(MaterialApp(
      home: const HomePage(),
      initialRoute: loggedIn ? next : '/x',
    ));
class HomePage extends StatelessWidget {}
""")
    assert source.start == "HomePage"
    assert any(n.startswith("1 flutter initialRoute / initialLocation") for n in source.notes)


def test_on_generate_route_is_still_said_to_be_unread(tmp_path: Path) -> None:
    """Routers the reader does not read are named in the notes, by their own name."""
    source = read(tmp_path, """
void main() => runApp(MaterialApp(home: const HomePage(), onGenerateRoute: makeRoute));
class HomePage extends StatelessWidget {}
""")
    assert "routes made by onGenerateRoute are not read" in source.notes


def test_a_string_inside_an_interpolation_never_opens_or_closes_a_block() -> None:
    """`'${on ? '}' : '{'}'` is one string: the `}` and `{` in the inner strings belong
    to it. Blanking stopped at the first inner quote once, and a stray `}` ended the class
    early."""
    text = strip_comments("""
class A extends StatelessWidget {
  Widget build(BuildContext context) => Text('${on ? '}' : '{'}');
  void open() { push(); }
}
""")
    masked = dart.mask_strings(text)
    assert len(masked) == len(text)
    assert masked.count("{") == masked.count("}") == 2       # the class and open()
    (a,) = dart.class_bodies(text)
    assert "void open()" in masked[a.start:a.end]


def test_a_raw_string_ends_at_its_quote() -> None:
    """In `r'\\'` the backslash escapes nothing: the string ends at the next quote, so
    the `}` after it is code."""
    text = "f() { a = r'\\'; b = '}'; }"
    masked = dart.mask_strings(text)
    assert masked == "f() { a = r' '; b = ' '; }"
    (f,) = dart.functions(text)
    assert f.end == len(text) - 1


def test_triple_quoted_strings_and_escaped_quotes_are_blanked_whole() -> None:
    """A `'''` string may hold a lone quote and brackets; `'\\''` is one string."""
    text = "x = '''it's } (''' ; y = '\\'}' ; z = \"\"\"{\"\"\";"
    assert dart.mask_strings(text) == "x = '''        ''' ; y = '   ' ; z = \"\"\" \"\"\";"


def test_route_constants_are_read_from_the_code_of_a_path_only() -> None:
    """The constants a path is written with are read from its code and its `${...}`;
    quotes and brackets in the words, or in a string inside the `${...}`, change nothing."""
    assert routes._code_of("'/${Paths.HOME}/x'").split() == ["Paths.HOME"]
    assert routes._code_of("'/${m['}']}/${A.B}'").split() == ["m[", "]", "A.B"]
    assert routes._code_of("'a\\'${B.C}'").split() == ["B.C"]
    assert routes._code_of("r'${X.Y}'").split() == []    # raw: no interpolation, no `r`


def test_a_bracket_in_a_string_does_not_move_route_table_entries(tmp_path: Path) -> None:
    """A `}` or `,` in a string inside a named-route entry keeps the next entry its own."""
    source = read(tmp_path, r"""
void main() => runApp(MaterialApp(routes: {
      '/': (_) => const HomePage(),
      '/b': (_) => Wrap(children: [Text('}, ]'), Text('${a ? "}" : '{'}'), BPage()]),
      '/c': (_) => const CPage(),
    }));
class HomePage extends StatelessWidget {
  @override
  Widget build(BuildContext context) => Column(children: [
        Text(')'),
        TextButton(onPressed: () => Navigator.pushNamed(context, '/c'), child: Text('C')),
      ]);
}
class BPage extends StatelessWidget {}
class CPage extends StatelessWidget {}
""")
    assert [s.name for s in source.screens] == ["BPage", "CPage", "HomePage"]
    assert edges(source) == {("HomePage", "CPage")}


# ---- GetX, route constants, paths with a value, a hand-counted app --------------------
LABELLED = Path(__file__).parent / "labelled" / "flutter"


def names(source: SourceMap) -> list[str]:
    return [s.name for s in source.screens]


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
