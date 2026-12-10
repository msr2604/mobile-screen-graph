"""React Native gaps a reviewer found: Expo Router's file routes, import aliases, one
navigator variable drawing two navigators, and a component typed with an arrow inside its
type. Each is read from a small made-up app."""

import json
import os
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, SourceMap, analyze
from mobile_screen_graph.lang import js
from mobile_screen_graph.react_native import expo, modules


def rn_app() -> App:
    return App(id="demo", framework=Framework.REACT_NATIVE)


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def read(root: Path, files: dict[str, str]) -> tuple[SourceMap, dict[tuple[str, str], list[str]]]:
    """The source map of the app made of `files`, and its paths by (from, to)."""
    source = analyze(rn_app(), Platform.ANDROID, write(root, files))
    return source, {(p.src, p.dst): p.sites for p in source.paths}


# Expo Router ---------------------------------------------------------------------------

EXPO_APP = {
    "package.json": json.dumps({"dependencies": {"expo-router": "^3.0.0"}}),
    "app/_layout.tsx": """
import { Stack } from 'expo-router';
export default function RootLayout() {
  return (
    <Stack>
      <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
      <Stack.Screen name="+not-found" />
    </Stack>
  );
}
""",
    "app/(tabs)/_layout.tsx": """
import { Tabs } from 'expo-router';
export default function TabLayout() {
  return (
    <Tabs>
      <Tabs.Screen name="index" options={{ title: 'Home' }} />
      <Tabs.Screen name="explore" />
    </Tabs>
  );
}
""",
    "app/(tabs)/index.tsx": """
import { Link } from 'expo-router';
export default function HomeScreen() {
  return <Link href="/items/42">Open item</Link>;
}
""",
    "app/(tabs)/explore.tsx": """
import { useRouter } from 'expo-router';
export default function Explore() {
  const router = useRouter();
  return <Button title="Settings" onPress={() => router.push('/settings')} />;
}
""",
    "app/items/[id].tsx": """
import { router } from 'expo-router';
export default function Item({ id }) {
  const next = () => router.replace(`/items/${id + 1}`);
  return <Link href={{ pathname: '/items/[id]/reviews', params: { id } }}>Reviews</Link>;
}
""",
    "app/items/new.tsx": "export default function NewItem() { return <Text>New</Text>; }\n",
    "app/items/[id]/reviews.tsx": """
export default function Reviews() {
  return <Button title="Back home" onPress={() => router.navigate('/')} />;
}
""",
    "app/settings.tsx": "export default function Settings() { return <Text>Settings</Text>; }\n",
    "app/+not-found.tsx": "export default function NotFound() { return null; }\n",
    "app/+html.tsx": "export default function Root() { return null; }\n",
    "app/_sitemap.tsx": "export default function Sitemap() { return null; }\n",
    "app/api/hello+api.ts": "export function GET() { return Response.json({}); }\n",
}


def test_expo_router_files_are_screens_and_special_files_are_not(tmp_path: Path) -> None:
    """Every file under app/ is a screen named by its path; layouts, +not-found, +html,
    _sitemap and +api server routes draw no screen of their own."""
    source, _ = read(tmp_path, EXPO_APP)
    screens = {s.name: s.file for s in source.screens}
    assert screens == {
        "/(tabs)": "app/(tabs)/index.tsx",
        "/(tabs)/explore": "app/(tabs)/explore.tsx",
        "/items/[id]": "app/items/[id].tsx",
        "/items/new": "app/items/new.tsx",
        "/items/[id]/reviews": "app/items/[id]/reviews.tsx",
        "/settings": "app/settings.tsx",
    }


def test_expo_router_starts_on_the_screen_slash_opens(tmp_path: Path) -> None:
    """With no app/index, the `/` URL is the index of the (tabs) group: groups are left out
    of URLs."""
    source, _ = read(tmp_path, EXPO_APP)
    assert source.start == "/(tabs)"


def test_expo_router_urls_open_the_screen_they_match(tmp_path: Path) -> None:
    """Link href, router.push/replace/navigate and a pathname object all open screens; a
    [id] segment matches any value and a value built at run time."""
    _, paths = read(tmp_path, EXPO_APP)
    assert paths[("/(tabs)", "/items/[id]")] == ["app/(tabs)/index.tsx:4"]
    assert paths[("/(tabs)/explore", "/settings")] == ["app/(tabs)/explore.tsx:5"]
    assert paths[("/items/[id]", "/items/[id]/reviews")] == ["app/items/[id].tsx:5"]
    assert ("/items/[id]/reviews", "/(tabs)") in paths
    assert ("/(tabs)", "/items/new") not in paths        # `42` is not the plain `new`


def test_a_tabs_layout_puts_its_screens_one_tap_apart(tmp_path: Path) -> None:
    """The (tabs) layout draws a tab bar: each of its screens opens the other."""
    _, paths = read(tmp_path, EXPO_APP)
    assert paths[("/(tabs)", "/(tabs)/explore")] == ["app/(tabs)/_layout.tsx:5"]
    assert ("/(tabs)/explore", "/(tabs)") in paths


def test_expo_layout_screen_tags_are_not_react_navigation_screens(tmp_path: Path) -> None:
    """`<Stack.Screen name="(tabs)" />` in a layout only styles a file route."""
    source, _ = read(tmp_path, EXPO_APP)
    assert not any(s.name in {"(tabs)", "index", "explore", "+not-found"}
                   for s in source.screens)
    assert not any("not the app's own code" in n for n in source.notes)
    assert any("Expo Router: 6 file routes read from app/" in n for n in source.notes)


def test_a_url_built_at_run_time_is_matched_not_counted_as_unknown(tmp_path: Path) -> None:
    """`` router.replace(`/items/${id + 1}`) `` opens /items/[id] (the screen itself, so no
    path), and is not reported as a route named at run time."""
    source, _ = read(tmp_path, EXPO_APP)
    assert not any("name their route at run time" in n for n in source.notes)


def test_expo_router_under_src_app_with_a_ts_layout_is_read(tmp_path: Path) -> None:
    """The route folder may be src/app/, and its layout a .ts file."""
    files = {
        "src/app/_layout.ts": "export default function Layout() { return null; }\n",
        "src/app/index.tsx": "export default () => <Link href='/about'>About</Link>;\n",
        "src/app/about.tsx": "export default function About() { return null; }\n",
    }
    source, paths = read(tmp_path, files)
    assert {s.name for s in source.screens} == {"/", "/about"}
    assert source.start == "/"
    assert ("/", "/about") in paths


def test_an_app_folder_without_expo_router_is_not_read_as_routes(tmp_path: Path) -> None:
    """Many apps keep their own code in app/ (Ignite's app/screens): with no Expo Router
    there, its files are not screens."""
    files = {"app/index.tsx": "export default function Main() { return null; }\n",
             "app/screens/Home.tsx": "export default function Home() { return null; }\n"}
    source, _ = read(tmp_path, files)
    assert source.screens == []


def test_url_matching_prefers_plain_then_dynamic_then_catch_all(tmp_path: Path) -> None:
    files = {
        "app/_layout.tsx": "export default function L() { return null; }\n",
        "app/index.tsx": "export default function I() { return null; }\n",
        "app/items/new.tsx": "export default function N() { return null; }\n",
        "app/items/[id].tsx": "export default function D() { return null; }\n",
        "app/guide/[...path].tsx": "export default function C() { return null; }\n",
    }
    code = modules.read(write(tmp_path, files))
    routes = expo.read(tmp_path, code)
    assert routes is not None
    assert routes.match("/items/new") == "/items/new"
    assert routes.match("/items/7?tab=1") == "/items/[id]"
    assert routes.match("/items/[id]") == "/items/[id]"
    assert routes.match("/guide/a/b/c") == "/guide/[...path]"
    assert routes.match("/guide") is None
    assert routes.match("/nowhere") is None


# import aliases ------------------------------------------------------------------------

ALIAS_NAVIGATOR = """
import Home from '@/screens/Home';
import Other from '~/screens/Other';
const Stack = createNativeStackNavigator();
export default function App() {
  return (
    <Stack.Navigator>
      <Stack.Screen name="Home" component={Home} />
      <Stack.Screen name="Other" component={Other} />
    </Stack.Navigator>
  );
}
"""
ALIAS_SCREENS = {
    "src/screens/Home.tsx": """
export default function Home({ navigation }) {
  return <Button title="Go" onPress={() => navigation.navigate('Other')} />;
}
""",
    "src/screens/Other.tsx": "export default function Other() { return null; }\n",
}


def test_tsconfig_path_aliases_are_the_apps_own_code(tmp_path: Path) -> None:
    """`@/screens/Home` and `~/screens/Home` via compilerOptions.paths, in a tsconfig with
    comments and trailing commas, as people write them."""
    files = {
        "tsconfig.json": """{
  // the app's own folders
  "compilerOptions": {
    "baseUrl": ".",
    "paths": { "@/*": ["src/*"], "~/*": ["./src/*"], },
  },
}""",
        "App.tsx": ALIAS_NAVIGATOR,
        **ALIAS_SCREENS,
    }
    source, paths = read(tmp_path, files)
    assert {s.name: s.file for s in source.screens} == {
        "Home": "src/screens/Home.tsx", "Other": "src/screens/Other.tsx"}
    assert paths[("Home", "Other")] == ["src/screens/Home.tsx:3"]
    assert not any("not the app's own code" in n for n in source.notes)


def test_jsconfig_base_url_resolves_bare_module_paths(tmp_path: Path) -> None:
    files = {
        "jsconfig.json": json.dumps({"compilerOptions": {"baseUrl": "src"}}),
        "App.tsx": ALIAS_NAVIGATOR.replace("@/screens", "screens").replace("~/screens",
                                                                             "screens"),
        **ALIAS_SCREENS,
    }
    source, _ = read(tmp_path, files)
    assert {s.file for s in source.screens} == set(ALIAS_SCREENS)


def test_babel_module_resolver_aliases_are_the_apps_own_code(tmp_path: Path) -> None:
    files = {
        "babel.config.js": """
module.exports = {
  presets: ['module:metro-react-native-babel-preset'],
  plugins: [['module-resolver', { root: ['./'], alias: { '@': './src', '~': './src' } }]],
};
""",
        "App.tsx": ALIAS_NAVIGATOR,
        **ALIAS_SCREENS,
    }
    source, paths = read(tmp_path, files)
    assert {s.file for s in source.screens} == set(ALIAS_SCREENS)
    assert ("Home", "Other") in paths


def test_a_package_name_is_still_not_the_apps_code(tmp_path: Path) -> None:
    """An alias that names no file of the app leaves the import a package's."""
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.ts").write_text("export const a = 1;\n")
    (tmp_path / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"]}}}))
    code = modules.read(tmp_path)
    assert code.module("x.ts", "@/a") == ["src/a.ts"]
    assert code.module("x.ts", "react-native") == []
    assert code.module("x.ts", "@scope/lib") == []


def test_a_linked_config_file_is_not_read(tmp_path: Path) -> None:
    """A `tsconfig.json` or `package.json` that is a link may point at any file on the
    machine: it is not read."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": {"baseUrl": ".", "paths": {"@/*": ["src/*"]}}}))
    (outside / "package.json").write_text(json.dumps({"dependencies": {"expo-router": "3"}}))
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "a.ts").write_text("export const a = 1;\n")
    os.symlink(outside / "tsconfig.json", root / "tsconfig.json")
    os.symlink(outside / "package.json", root / "package.json")
    code = modules.read(root)
    assert modules.aliases(root) == modules.Aliases((), (), ())
    assert code.module("x.ts", "@/a") == []
    assert not expo.uses_router(root, code)


# one navigator variable, two navigators ------------------------------------------------

def test_one_stack_variable_drawing_two_navigators_keeps_them_apart(tmp_path: Path) -> None:
    """`const Stack = createNativeStackNavigator()` used for an outer and an inner
    navigator: the outer's start is its own first screen, and the inner one is opened from
    the screen that draws it, at its own initialRouteName."""
    files = {"App.tsx": """
const Stack = createNativeStackNavigator();
function Inner() {
  return (
    <Stack.Navigator initialRouteName="D">
      <Stack.Screen name="C" component={C} />
      <Stack.Screen name="D" component={D} />
    </Stack.Navigator>
  );
}
export default function App() {
  return (
    <Stack.Navigator>
      <Stack.Screen name="A" component={A} />
      <Stack.Screen name="B" component={Inner} />
    </Stack.Navigator>
  );
}
const A = ({ navigation }) => <Button title="b" onPress={() => navigation.navigate('B')} />;
const C = () => null;
const D = () => null;
"""}
    source, paths = read(tmp_path, files)
    assert source.start == "A"
    assert set(paths) == {("A", "B"), ("B", "D")}
    assert paths[("B", "D")] == ["App.tsx:5"]


# a component typed with an arrow -------------------------------------------------------

def test_an_arrow_inside_a_components_type_is_not_its_arrow(tmp_path: Path) -> None:
    """`React.FC<{ onPress: () => void }>`: the `=>` in the type is not where the value
    starts, so the component's code (and its navigate call) is read."""
    files = {"App.tsx": """
const Stack = createNativeStackNavigator();
export default function App() {
  return (
    <Stack.Navigator>
      <Stack.Screen name="A" component={A} />
      <Stack.Screen name="B" component={B} />
    </Stack.Navigator>
  );
}
const A: React.FC<{ onPress: () => void }> = ({ navigation }) => {
  return <Button title="b" onPress={() => navigation.navigate('B')} />;
};
const B: React.FC<{
  label: string;
  onPress: (id: number) => void;
}> = () => null;
"""}
    source, paths = read(tmp_path, files)
    assert paths == {("A", "B"): ["App.tsx:12"]}
    assert {s.name: s.line for s in source.screens} == {"A": 11, "B": 14}


def test_variable_values_start_after_the_types_equals_sign() -> None:
    text = ("const A: React.FC<{ f: () => void }> = () => 1;\n"
            "let b: number;\n"
            "const c: Map<string, (x: number) => string> = new Map();\n")
    found = {s.name: text[s.start:s.end].strip() for s in js.declarations(js.mask_strings(text))}
    assert found == {"A": "() => 1", "c": "new Map()"}


# brackets inside strings ---------------------------------------------------------------

def test_brackets_and_line_breaks_inside_strings_end_nothing() -> None:
    """A template literal over two lines, with a `}` and a nested template inside its
    `${...}`, is one value; the declaration after it is still a top-level one."""
    text = ("const label = `a ${`}`} b\n"
            "c`;\n"
            "const next = { title: '}' };\n")
    masked = js.mask_strings(text)
    found = {s.name: text[s.start:s.end].strip() for s in js.declarations(masked)}
    assert found == {"label": "`a ${`}`} b\nc`", "next": "{ title: '}' }"}
    assert js.statement_end(text, text.index("`")) == text.index(";")
    assert js.tag_end('<A title="a > b" onPress={() => x}>', 2) == 34
