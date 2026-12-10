"""React Native navigators and what is not one: an `export *` loop, `{ screen: x }` outside a
navigator, static navigator configs and navigators taken apart, Expo Router URLs written
with their group, `push`/`replace` on things that are not navigation, and the start of an
object navigator. Each is read from a small made-up app; then a hand-counted app is read
whole."""

import json
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, SourceMap, analyze
from mobile_screen_graph.lang import js
from mobile_screen_graph.react_native import modules

LABELLED = Path(__file__).parent / "labelled" / "react_native"


def rn_app() -> App:
    return App(id="demo", framework=Framework.REACT_NATIVE)


def write(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return root


def read(root: Path, files: dict[str, str]) -> tuple[SourceMap, set[tuple[str, str]]]:
    """The source map of the app made of `files`, and its paths as (from, to)."""
    source = analyze(rn_app(), Platform.ANDROID, write(root, files))
    return source, {(p.src, p.dst) for p in source.paths}


# 1. an `export *` loop -----------------------------------------------------------------

def test_two_files_passing_each_other_on_whole_end_the_search(tmp_path: Path) -> None:
    files = {
        "a.ts": "export * from './b';\n",
        "b.ts": "export * from './a';\nexport { Home as Start } from './a';\n",
        "Home.tsx": "export default function Home() { return <Text>Hi</Text>; }\n",
        "App.tsx": """
import { Missing } from './a';
import Home from './Home';
const Stack = createNativeStackNavigator();
export default () => (
  <Stack.Navigator>
    <Stack.Screen name="Home" component={Home} />
    <Stack.Screen name="Gone" component={Missing} />
  </Stack.Navigator>
);
""",
    }
    source, _ = read(tmp_path, files)
    assert {s.name for s in source.screens} == {"Home", "Gone"}
    code = modules.read(tmp_path)
    assert code.exported("a.ts", "Missing") is None
    assert code.exported("b.ts", "Start") is None


# 2. `{ screen: x }` outside a navigator ------------------------------------------------

SCREEN_PARAM_APP = {
    "types.ts": """
export type RootParams = {
  Root: { screen: keyof TabParams };
  Home: undefined;
};
export interface Shortcut { Admin: { screen: string } }
""",
    "App.tsx": """
const Stack = createNativeStackNavigator();
const Tab = createBottomTabNavigator();
function Home({ navigation }) {
  const open = () => navigation.navigate('Root', { screen: 'Feed' });
  const deep = () => navigation.navigate('Root', { Inbox: { screen: Inbox } });
  return <Button title="Feed" onPress={open} />;
}
function Tabs() {
  return <Tab.Navigator><Tab.Screen name="Feed" component={Feed} /></Tab.Navigator>;
}
function Feed() { return <Text>Feed</Text>; }
function Inbox() { return <Text>Inbox</Text>; }
export default () => (
  <Stack.Navigator>
    <Stack.Screen name="Home" component={Home} />
    <Stack.Screen name="Root" component={Tabs} />
  </Stack.Navigator>
);
""",
}


def test_screen_in_a_type_or_navigate_params_is_not_a_screen(tmp_path: Path) -> None:
    source, paths = read(tmp_path, SCREEN_PARAM_APP)
    assert {s.name for s in source.screens} == {"Home", "Root", "Feed"}
    assert source.start == "Home"                          # no `Admin` beside it
    # a nested navigate opens the screen it names
    assert {("Home", "Root"), ("Home", "Feed")} <= paths


def test_type_spans_cover_type_aliases_and_interfaces() -> None:
    masked = js.mask_strings(SCREEN_PARAM_APP["types.ts"])
    spans = js.type_spans(masked)
    assert len(spans) == 2
    assert all(masked[a:b].lstrip().startswith("export") for a, b in spans)
    assert masked.index("Admin") < spans[1][1]


def test_an_apps_own_table_with_an_unread_component_is_not_a_screen(tmp_path: Path) -> None:
    files = {"App.tsx": """
const config = { Help: { screen: 'help-page' }, Other: { screen: undefinedThing } };
const Stack = createNativeStackNavigator();
export default () => (
  <Stack.Navigator><Stack.Screen name="Home" component={Home} /></Stack.Navigator>
);
function Home() { return <Text>Home</Text>; }
"""}
    source, _ = read(tmp_path, files)
    assert {s.name for s in source.screens} == {"Home"}


# 3. static configs and navigators taken apart -----------------------------------------

def test_a_static_config_lists_its_screens_in_order(tmp_path: Path) -> None:
    files = {"App.tsx": """
function Home({ navigation }) {
  return <Button title="More" onPress={() => navigation.navigate('Details')} />;
}
function Details() { return <Text>Details</Text>; }
function Profile() { return <Text>You</Text>; }
function Feed() { return <Text>Feed</Text>; }
const Tabs = createBottomTabNavigator({
  screenOptions: { headerShown: false },
  screens: { Feed: { screen: Feed, options: { title: 'Feed' } }, Profile },
});
const RootStack = createNativeStackNavigator({
  screens: { Home, Details, Tabs: { screen: Tabs } },
  groups: { Modal: { screenOptions: { presentation: 'modal' }, screens: { Help: Profile } } },
});
export default createStaticNavigation(RootStack);
"""}
    source, paths = read(tmp_path, files)
    assert {s.name for s in source.screens} == {"Home", "Details", "Tabs", "Feed", "Profile",
                                                 "Help"}
    assert source.start == "Home"
    assert {("Home", "Details"), ("Tabs", "Feed"), ("Tabs", "Profile")} <= paths
    assert not any("screenOptions" in s.name for s in source.screens)


def test_a_navigator_taken_apart_is_read_like_a_dotted_one(tmp_path: Path) -> None:
    files = {"App.tsx": """
const { Navigator, Screen } = createNativeStackNavigator();
const { Navigator: TabNav, Screen: Tab } = createBottomTabNavigator();
function Home({ navigation }) {
  return <Button title="Go" onPress={() => navigation.navigate('Details')} />;
}
function Details() {
  return (
    <TabNav><Tab name="Feed" component={Feed} /><Tab name="Inbox" component={Inbox} /></TabNav>
  );
}
function Feed() { return <Text>Feed</Text>; }
function Inbox() { return <Text>Inbox</Text>; }
export default () => (
  <Navigator initialRouteName="Home">
    <Screen name="Details" component={Details} />
    <Screen name="Home" component={Home} />
  </Navigator>
);
"""}
    source, paths = read(tmp_path, files)
    assert {s.name for s in source.screens} == {"Home", "Details", "Feed", "Inbox"}
    assert source.start == "Home"
    assert paths == {("Home", "Details"), ("Details", "Feed"), ("Details", "Inbox")}


# 4. Expo Router URLs with a group ------------------------------------------------------

def test_expo_urls_written_with_a_group_match_their_route(tmp_path: Path) -> None:
    files = {
        "package.json": json.dumps({"dependencies": {"expo-router": "^3.0.0"}}),
        "app/_layout.tsx": "export default function Root() { return <Stack />; }\n",
        "app/index.tsx": """
export default function Home() {
  return (
    <View>
      <Link href="/(tabs)/items/7">Item</Link>
      <Button title="Settings" onPress={() => router.push('/(tabs)/(more)/settings?from=home')} />
    </View>
  );
}
""",
        "app/(tabs)/items/[id].tsx": "export default function Item() { return null; }\n",
        "app/(tabs)/(more)/settings.tsx": "export default function Settings() { return null; }\n",
    }
    _, paths = read(tmp_path, files)
    assert paths == {("/", "/(tabs)/items/[id]"), ("/", "/(tabs)/(more)/settings")}


# 5. push and replace on things that are not navigation ---------------------------------

def test_push_and_replace_count_only_on_navigation(tmp_path: Path) -> None:
    files = {"App.tsx": """
import { StackActions, useNavigation } from '@react-navigation/native';
const Stack = createNativeStackNavigator();
function Home(props) {
  const list = [];
  list.push('Feed');
  const label = 'x'.replace('Details', '');
  const name = label.replace('Details', '');
  const items = [{ name: 'Feed' }];
  items.push({ name: 'Details' });
  return <Button title="Go" onPress={() => props.navigation.push('More')} />;
}
function More() {
  const go = () => useNavigation().replace('Feed');
  return <Button title="Go" onPress={() => go()} />;
}
function Feed({ navigation }) {
  return <Button onPress={() => navigation.dispatch(StackActions.replace('Details'))} />;
}
function Details() { return <Text>Details</Text>; }
export default () => (
  <Stack.Navigator>
    <Stack.Screen name="Home" component={Home} />
    <Stack.Screen name="More" component={More} />
    <Stack.Screen name="Feed" component={Feed} />
    <Stack.Screen name="Details" component={Details} />
  </Stack.Navigator>
);
"""}
    _, paths = read(tmp_path, files)
    assert paths == {("Home", "More"), ("More", "Feed"), ("Feed", "Details")}


def test_a_string_replace_is_not_an_expo_url(tmp_path: Path) -> None:
    files = {
        "package.json": json.dumps({"dependencies": {"expo-router": "^3.0.0"}}),
        "app/_layout.tsx": "export default function Root() { return <Stack />; }\n",
        "app/index.tsx": """
export default function Home() {
  const path = location.replace('/about', '');
  return <Text>{path}</Text>;
}
""",
        "app/about.tsx": "export default function About() { return null; }\n",
    }
    _, paths = read(tmp_path, files)
    assert paths == set()


# 6. the start of an object navigator ---------------------------------------------------

def test_an_object_navigator_starts_on_its_initial_route_else_its_first_key(
        tmp_path: Path) -> None:
    first = {"App.tsx": """
const RootStack = createNativeStackNavigator({
  screens: { Details: DetailsScreen, Home: { screen: HomeScreen } },
});
function DetailsScreen() { return <Text>Details</Text>; }
function HomeScreen() { return <Text>Home</Text>; }
"""}
    assert read(tmp_path / "first", first)[0].start == "Details"
    nested = {"App.tsx": """
const RootStack = createNativeStackNavigator({
  screens: {
    Tabs: createBottomTabNavigator({
      initialRouteName: 'Feed',
      screens: { Profile: ProfileScreen, Feed: FeedScreen },
    }),
    Details: DetailsScreen,
  },
  initialRouteName: 'Details',
});
function DetailsScreen() { return <Text>Details</Text>; }
function FeedScreen() { return <Text>Feed</Text>; }
function ProfileScreen() { return <Text>You</Text>; }
"""}
    source, paths = read(tmp_path / "nested", nested)
    assert source.start == "Details"            # not the nested navigator's own start
    assert {("Tabs", "Feed"), ("Tabs", "Profile")} <= paths
    assert not any("Tabs" in n for n in source.notes)   # written in place, not unread


# a hand-counted app ---------------------------------------------------------------------

def test_the_hand_counted_recipes_app_is_read_as_counted() -> None:
    root = LABELLED / "recipes"
    expected = json.loads((root / "expected.json").read_text())
    source = analyze(rn_app(), Platform.ANDROID, root)
    assert sorted(s.name for s in source.screens) == expected["screens"]
    assert source.start == expected["start"]
    assert sorted([p.src, p.dst] for p in source.paths) == expected["paths"]
