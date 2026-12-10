"""The Compose start screen: found when the code says it for certain, left empty with a
note when it does not."""

from pathlib import Path

from mobile_screen_graph.android.compose import compose


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def start(root: Path) -> tuple[str, list[str]]:
    notes: list[str] = []
    return compose(root, notes)[2], [n for n in notes if "start" in n]


APP = """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = "home") {
        composable("home") { }
        composable("settings") { }
    }
}"""


def test_a_preview_with_its_own_graph_does_not_name_the_start(tmp_path: Path) -> None:
    """`a/Preview.kt` is read before `nav/AppNavHost.kt`; its NavHost is never run."""
    write(tmp_path, {"nav/AppNavHost.kt": APP, "a/Preview.kt": """
@Preview(showBackground = true)
@Composable
private fun SettingsPreview() {
    NavHost(rememberNavController(), startDestination = "settings") {
        composable("settings") { }
    }
}"""})
    assert start(tmp_path) == ("home", [])


def test_two_graphs_that_start_at_different_screens_give_no_start_and_say_so(
        tmp_path: Path) -> None:
    """A checkout flow with its own NavHost: which graph the app opens on is not written
    anywhere this reader looks. It used to be the one in the file read first."""
    write(tmp_path, {"nav/AppNavHost.kt": APP, "checkout/CheckoutHost.kt": """
@Composable fun CheckoutHost(nav: NavHostController) {
    NavHost(nav, startDestination = "cart") {
        composable("cart") { }
        composable("pay") { }
    }
}"""})
    found, notes = start(tmp_path)
    assert found == ""
    assert notes == ["Compose: the start screen could not be told and is left empty: the "
                     "graphs' starts are written as \"cart\", \"home\""]


def test_two_graphs_that_start_at_the_same_screen_agree(tmp_path: Path) -> None:
    write(tmp_path, {"nav/AppNavHost.kt": APP, "a/Tablet.kt": APP.replace("AppNavHost",
                                                                          "TabletNavHost")})
    assert start(tmp_path) == ("home", [])


def test_a_start_given_as_a_parameter_default_is_read(tmp_path: Path) -> None:
    write(tmp_path, {"Nav.kt": """
@Composable
fun AppNavHost(
    nav: NavHostController,
    modifier: Modifier = Modifier,
    startDestination: String = Routes.HOME,
) {
    NavHost(navController = nav, startDestination = startDestination, modifier = modifier) {
        composable(Routes.HOME) { }
        composable(Routes.SETTINGS) { }
    }
}
object Routes { const val HOME = "home"; const val SETTINGS = "settings" }"""})
    assert start(tmp_path) == ("HOME", [])


def test_a_start_handed_in_with_no_default_is_the_callers(tmp_path: Path) -> None:
    host = """
@Composable fun AppNavHost(nav: NavHostController, startDestination: String) {
    NavHost(nav, startDestination = startDestination) {
        composable("home") { }
        composable("settings") { }
    }
}"""
    write(tmp_path / "one", {"Nav.kt": host, "Main.kt": """
class MainActivity : ComponentActivity() {
    fun show() { AppNavHost(nav, startDestination = "settings") }
}"""})
    assert start(tmp_path / "one") == ("settings", [])
    write(tmp_path / "none", {"Nav.kt": host})
    found, notes = start(tmp_path / "none")
    assert found == ""
    assert len(notes) == 1


def test_a_start_held_in_a_variable_is_read_when_it_has_one_value(tmp_path: Path) -> None:
    host = """
@Composable fun AppNavHost(nav: NavHostController, signedIn: Boolean) {
    val start = %s
    NavHost(nav, startDestination = start) {
        composable("home") { }
        composable("login") { }
    }
}"""
    write(tmp_path / "one", {"Nav.kt": host % '"login"'})
    assert start(tmp_path / "one") == ("login", [])
    write(tmp_path / "two", {"Nav.kt": host % 'if (signedIn) "home" else "login"'})
    found, notes = start(tmp_path / "two")
    assert found == ""
    assert notes == ["Compose: the start screen could not be told and is left empty: the "
                     "graphs' starts are written as if"]


def test_a_nested_graph_named_by_its_class_is_followed(tmp_path: Path) -> None:
    write(tmp_path, {"Nav.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = AuthGraph::class) {
        composable<Home> { }
        navigation(startDestination = Login::class, route = AuthGraph::class) {
            composable<Login> { }
            composable<SignUp> { }
        }
    }
}"""})
    assert start(tmp_path) == ("Login", [])


def test_a_nested_graph_written_without_argument_names_is_followed(tmp_path: Path) -> None:
    write(tmp_path, {"Nav.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = "auth") {
        composable("home") { }
        navigation("login", "auth") {
            composable("login") { }
            composable("signup") { }
        }
    }
}"""})
    assert start(tmp_path) == ("login", [])
    typed = write(tmp_path / "typed", {"Nav.kt": """
@Composable fun AppNavHost(nav: NavHostController) {
    NavHost(nav, startDestination = AuthGraph) {
        composable<Home> { }
        navigation<AuthGraph>(Login) { composable<Login> { } }
    }
}"""})
    assert start(typed) == ("Login", [])


def test_a_graph_inside_another_graphs_screen_is_not_the_top_graph(tmp_path: Path) -> None:
    """`pages/MorePage.kt` holds a NavHost of its own, and the top graph's `more`
    destination draws `MorePage`: the app starts where the top graph does. A graph written
    right inside a destination's block is hosted the same way."""
    write(tmp_path, {"ContentView.kt": """
@Composable fun ContentView(nav: NavHostController) {
    NavHost(nav, startDestination = Routes.Map) {
        composable<Routes.Map> { MapPage() }
        composable<Routes.More> { entry ->
            MorePage(onBack = { nav.popBackStack() })
        }
        composable<Routes.Help> {
            NavHost(rememberNavController(), startDestination = "faq") {
                composable("faq") { }
            }
        }
    }
}""", "a/MorePage.kt": """
@Composable
fun MorePage(onBack: () -> Unit) {
    val inner = rememberNavController()
    Column {
        NavHost(inner, startDestination = "more") {
            composable("more") { }
            composable("licenses") { }
        }
    }
}"""})
    assert start(tmp_path) == ("Map", [])
