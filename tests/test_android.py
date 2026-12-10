"""Android reading, each case kept from going wrong again: string routes in Compose, a
slow @Preview pattern, manifest comments, `when` branches on two lines, route names that
are not routes, and class headers with nested generics."""

import os
import time
from pathlib import Path

from mobile_screen_graph.android import compose_routes, compose_texts, views
from mobile_screen_graph.android.compose import compose
from mobile_screen_graph.android.resources import Resources, elements
from mobile_screen_graph.lang import java, kotlin


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def graph(root: Path) -> tuple[list[str], set[tuple[str, str]], str]:
    dests, paths, start = compose(root)
    return [d.name for d in dests], {(p.src, p.dst) for p in paths}, start


# 1. string routes


def test_string_routes_give_a_start_and_paths(tmp_path: Path) -> None:
    """Most Compose apps name routes with strings. The start must come from the string
    startDestination, and a navigate("detail/1") must reach the destination declared as
    "detail/{id}": a `{arg}` piece matches any value."""
    write(tmp_path, {"App.kt": """
@Composable
fun App(nav: NavHostController) {
    NavHost(nav, startDestination = "home") {
        composable("home") { HomeScreen(onOpen = { nav.navigate("detail/1") }) }
        composable("detail/{id}") { DetailScreen() }
    }
}"""})
    names, paths, start = graph(tmp_path)
    assert names == ["detail", "home"]
    assert start == "home"
    assert paths == {("home", "detail")}


def test_templates_in_a_navigate_string_match_a_route_piece(tmp_path: Path) -> None:
    """`"detail/$id"` and `"detail/${item.id}"` fill the piece in at run time: each matches
    the `{id}` piece. A `?query` is optional arguments and does not change the route."""
    write(tmp_path, {"App.kt": """
@Composable
fun App(nav: NavHostController) {
    NavHost(nav, startDestination = "home") {
        composable("home") {
            HomeScreen(onOpen = { id -> nav.navigate("detail/$id") },
                       onEdit = { nav.navigate("edit/${item.id}?mode=full") })
        }
        composable("detail/{id}") { DetailScreen() }
        composable("edit/{id}?mode={mode}") { EditScreen() }
    }
}"""})
    _, paths, _ = graph(tmp_path)
    assert paths == {("home", "detail"), ("home", "edit")}


def test_route_constants_name_the_start_and_the_targets(tmp_path: Path) -> None:
    """Routes kept in constants (`const val DETAIL = "detail/{id}"`, `Routes.SETTINGS`) are
    read through their values: a navigate() with a string fits the constant's route, and a
    constant fits a destination declared with the string itself."""
    write(tmp_path, {
        "Routes.kt": """
const val DETAIL = "detail/{id}"
object Routes {
    const val HOME = "home"
    const val SETTINGS = "settings"
}""",
        "App.kt": """
@Composable
fun App(nav: NavHostController) {
    NavHost(nav, startDestination = Routes.HOME) {
        composable("home") { HomeScreen(onOpen = { nav.navigate("detail/7") }) }
        composable(DETAIL) { DetailScreen(onMore = { nav.navigate(Routes.SETTINGS) }) }
        composable("settings") { SettingsScreen() }
    }
}"""})
    names, paths, start = graph(tmp_path)
    assert names == ["DETAIL", "home", "settings"]
    assert start == "home"
    assert paths == {("home", "DETAIL"), ("DETAIL", "settings")}


def test_a_navigate_string_that_fits_no_route_is_not_a_path(tmp_path: Path) -> None:
    """A route that only matches by placeholders, or not at all, names no destination:
    guessing would invent paths."""
    write(tmp_path, {"App.kt": """
@Composable
fun App(nav: NavHostController) {
    NavHost(nav, startDestination = "home") {
        composable("home") { HomeScreen(onA = { nav.navigate("$somewhere") },
                                        onB = { nav.navigate("other/1") }) }
        composable("detail/{id}") { DetailScreen() }
    }
}"""})
    assert graph(tmp_path)[1] == set()


def test_string_route_pieces_match_as_documented() -> None:
    """The matcher itself: placeholders on either side, the query dropped, more written-out
    pieces winning over fewer, a run-time piece preferring a `{arg}` piece."""
    routes = compose_routes.StringRoutes({"BASE": "shop"})
    routes.add('"shop/{id}"', "item")
    routes.add('"shop/cart"', "cart")
    routes.add('"$BASE/list"', "list")
    assert routes.match('"shop/cart"') == {"cart"}
    assert routes.match('"shop/42?ref=x"') == {"item"}
    assert routes.match('"shop/" + id') == {"item"}
    assert routes.match('"shop/list"') == {"list"}
    assert routes.match('"$x"') == set()


# 2. @Preview


def test_many_annotations_after_preview_are_read_in_linear_time() -> None:
    """The old pattern put two `\\s*` side by side around each line break, so the ways to
    read blank lines multiplied with every annotation: 12 of them took minutes. With 50 it
    must still be instant, and the preview still found."""
    text = ("@Preview\n" + "".join(f"    @Annotation{i}(x = 1)\n    \n\n" for i in range(50))
            + "val notAFunction = 1\n")
    began = time.monotonic()
    assert compose_texts._PREVIEW.findall(text) == []
    found = compose_texts._PREVIEW.findall(text.replace("val notAFunction = 1",
                                                        "private fun Shown() {}"))
    assert time.monotonic() - began < 0.5
    assert found == ["Shown"]


def test_preview_annotations_on_one_line_are_read() -> None:
    """`@Preview @Composable fun X()` on one line is a preview too."""
    text = '@Preview(name = "a (b)") @PreviewLightDark\n\n@Composable\nfun P() {}\n' \
           "@Preview @Composable fun Q() {}"
    assert compose_texts._PREVIEW.findall(text) == ["P", "Q"]


# 3. manifest comments


def test_an_activity_commented_out_in_the_manifest_is_not_a_screen(tmp_path: Path) -> None:
    """A commented-out `<activity>` is not part of the app: it must not count, nor become
    the launcher activity because it comes first."""
    write(tmp_path, {
        "app/src/main/AndroidManifest.xml": """<manifest><application>
<!-- <activity android:name=".OldActivity">
  <intent-filter><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
</activity> -->
<activity android:name=".MainActivity">
  <intent-filter><category android:name="android.intent.category.LAUNCHER"/></intent-filter>
</activity>
</application></manifest>""",
        "app/src/main/java/Main.kt": "class MainActivity : AppCompatActivity()\n"
                                     "class OldActivity : AppCompatActivity()\n",
    })
    assert views.manifest_activities(tmp_path) == {"MainActivity"}
    assert views.launcher(tmp_path) == "MainActivity"
    assert [s.name for s in views.screens(tmp_path)] == ["MainActivity"]


def test_a_string_commented_out_in_values_is_not_read(tmp_path: Path) -> None:
    """The same for string resources: a commented-out one draws nothing."""
    write(tmp_path, {"res/values/strings.xml": """<resources>
<!-- <string name="old">Old words</string> -->
<string name="kept">Kept</string>
</resources>"""})
    resources = Resources(tmp_path)
    assert resources.shown("string:old") == set()
    assert resources.shown("string:kept") == {"Kept"}


# 4. when branches


def test_a_when_branch_whose_body_is_on_the_next_line_is_read(tmp_path: Path) -> None:
    """Kotlin lets a branch's body start on the line after its arrow. It was read as empty,
    so the branch drew nothing and was no screen."""
    write(tmp_path, {"App.kt": """
sealed interface Screen {
    data object A : Screen
    data object B : Screen
}
@Composable
fun App() {
    val backStack = remember { mutableStateListOf<Screen>(Screen.A) }
    when (backStack.last()) {
        Screen.A ->
            AScreen(onB = { backStack.add(Screen.B) })
        Screen.B ->

            BScreen(title = "-> {")
    }
}"""})
    names, paths, start = graph(tmp_path)
    assert names == ["A", "B"]
    assert start == "A"
    assert paths == {("A", "B")}


# 5. names that are not routes


def test_route_arguments_that_name_nothing_are_not_screens(tmp_path: Path) -> None:
    """A route made only of run-time pieces (`"$base"`, `"${prefix}"`, `"{id}"`), an empty
    one, a bare type, or a local value handed in names no screen; nor does a property that
    reads the route out (`Route.Home.value` is Home, not "value"). A string that has a real
    piece after a template is named by that piece; a constant in a template by the
    constant."""
    write(tmp_path, {"App.kt": """
@Composable
fun App(nav: NavHostController, id: String) {
    NavHost(nav, startDestination = "home") {
        composable("home") { }
        composable("$base") { }
        composable("${prefix}") { }
        composable("{id}") { }
        composable("") { }
        composable(String) { }
        composable(id) { }
        composable(route = "$base/item/{id}") { }
        composable("${Routes.DETAIL}/{id}") { }
        composable(Screen.Profile.route + "/{id}") { }
        composable(SettingsRoute.Podcasts.value) { }
        composable(Screen.About.name) { }
    }
}"""})
    assert graph(tmp_path)[0] == ["About", "DETAIL", "Podcasts", "Profile", "home", "item"]


# 6. class headers


def test_a_java_class_with_nested_generics_has_its_superclass_read() -> None:
    """`<T extends Comparable<T>>` holds a `>` before the end of the type parameters."""
    found = java.classes("public class Foo<T extends Comparable<T>> extends Bar<T> {\n}", "F")
    assert [(c.name, c.supers) for c in found] == [("Foo", ("Bar",))]


def test_a_kotlin_class_with_nested_generics_has_its_superclass_read() -> None:
    """The Kotlin form, and a constructor default holding a bracket in a string."""
    text = 'class Foo<T : Comparable<T>>(val s: String = "(") : Bar() {\n}'
    assert [(c.name, c.supers) for c in kotlin.classes(text, "F")] == [("Foo", ("Bar",))]


# 7. files read


def test_a_linked_manifest_or_strings_file_is_not_read(tmp_path: Path) -> None:
    """A link in the repository may point at any file on the machine: it is not read, as
    for code files."""
    outside = write(tmp_path / "outside", {
        "AndroidManifest.xml": '<manifest><activity android:name=".SecretActivity" /></manifest>',
        "strings.xml": '<resources><string name="secret">abc123</string></resources>'})
    root = write(tmp_path / "repo", {
        "app/src/main/res/values/own.xml":
            '<resources><string name="own">Mine</string></resources>'})
    main = root / "app" / "src" / "main"
    os.symlink(outside / "AndroidManifest.xml", main / "AndroidManifest.xml")
    os.symlink(outside / "strings.xml", main / "res" / "values" / "strings.xml")
    assert views.manifest_activities(root) == set()
    assert views.launcher(root) == ""
    assert Resources(root).texts == {"string:own": {"Mine"}}


# 8. the start of a graph with nested graphs

NESTED_AUTH = """fun NavGraphBuilder.authGraph(nav: NavController) {
    navigation(startDestination = "login", route = "auth") {
        composable("login") { Login(onDone = { nav.navigate("home") }) }
        composable("signup") { }
    }
}"""


def test_the_top_graphs_start_wins_over_a_nested_graphs(tmp_path: Path) -> None:
    """`auth/AuthGraph.kt` is read before `nav/AppNavHost.kt`, but its graph is nested: the
    app starts where the NavHost says."""
    write(tmp_path, {"auth/AuthGraph.kt": NESTED_AUTH, "nav/AppNavHost.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = "home") {
        composable("home") { Home(onSignIn = { nav.navigate("login") }) }
        authGraph(nav)
    }
}"""})
    assert graph(tmp_path)[2] == "home"


def test_a_graph_that_starts_at_a_nested_graph_starts_where_that_one_does(
        tmp_path: Path) -> None:
    """`startDestination = "auth"` names the nested graph: its own start is the app's. A
    typed graph (`navigation<AuthGraph>`) is named by its route type."""
    write(tmp_path, {"a/Other.kt": NESTED_AUTH.replace("login", "terms").replace(
        "signup", "privacy").replace('"auth"', '"legal"'),
        "auth/AuthGraph.kt": NESTED_AUTH, "nav/AppNavHost.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = "auth") {
        composable("home") { }
        authGraph(nav)
    }
}"""})
    assert graph(tmp_path)[2] == "login"
    typed = write(tmp_path / "typed", {"Nav.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = AuthGraph) {
        composable<Home> { }
        navigation<AuthGraph>(startDestination = Login) {
            composable<Login> { }
        }
    }
}"""})
    assert graph(typed)[2] == "Login"


def test_a_nested_graph_alone_still_gives_the_start(tmp_path: Path) -> None:
    write(tmp_path, {"auth/AuthGraph.kt": NESTED_AUTH})
    assert graph(tmp_path)[2] == "login"


# 9. tags that never close


def test_tags_that_never_close_are_read_in_linear_time(tmp_path: Path) -> None:
    """A values file or a manifest full of opening tags with no closing tag was read again
    from every tag. 20,000 of them took over a minute; now each is passed once."""
    began = time.monotonic()
    root = write(tmp_path, {
        "app/src/main/res/values/strings.xml":
            '<string name="a">\n' * 20_000 + '<string-array name="b">' + "<item>\n" * 20_000
            + "</string-array>",
        "app/src/main/AndroidManifest.xml": '<activity android:name=".A">\n' * 20_000})
    assert Resources(root).texts == {}
    assert views.launcher(root) == ""
    assert time.monotonic() - began < 2


def test_strings_and_activities_are_read_as_before(tmp_path: Path) -> None:
    """What `elements` gives for well-formed files: bodies up to the first closing tag,
    "" for `<a ... />`, and a `>` inside an attribute's quotes does not end the tag."""
    root = write(tmp_path, {"app/src/main/res/values/strings.xml": """<resources>
  <string name="hello" translatable="false" >Hello <b>you</b></string >
  <string name="empty"/>
  <string-array name="days"><item>Mon</item><item >Tue</item><item>@string/hello</item>
  </string-array>
  <array name="sizes"><item>1</item></array>
</resources>""", "app/src/main/AndroidManifest.xml": """<manifest><application>
  <activity android:name=".One" android:label="a > b" />
  <activity android:name=".Two" android:label="c > d"><intent-filter>
    <category android:name="android.intent.category.LAUNCHER" /></intent-filter></activity>
</application></manifest>"""})
    found = Resources(root)
    assert found.texts == {"string:hello": {"Hello you"}, "string:empty": {""},
                           "array:days": {"Mon", "Tue"}, "array:sizes": {"1"}}
    assert found.shown("array:days") == {"Mon", "Tue", "Hello you"}
    assert views.launcher(root) == "Two"
    blocks = [(m.group(2), body) for m, body in elements(
        '<activity android:name=".A"/><activity\nandroid:name=".B">x</activity >',
        views._LAUNCHER_BLOCK)]
    assert blocks == [(' android:name=".A"/', ""), ('\nandroid:name=".B"', "x")]
