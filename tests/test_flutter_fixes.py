"""Flutter: the gaps a reviewer found. Routers the reader used to skip without a word
(auto_route, go_router's typed routes), the start screen an app names with `initialRoute:`,
and brackets or quotes inside strings that moved which code a class owns."""

from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.code import strip_comments
from mobile_screen_graph.flutter import routes
from mobile_screen_graph.lang import dart
from mobile_screen_graph.model import SourceMap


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
