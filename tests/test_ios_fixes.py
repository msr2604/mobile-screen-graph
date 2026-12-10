"""iOS reading mistakes a reviewer found, each kept from coming back: class headers that go
on to the next line, a view that is a view only through an extension, Objective-C code
owned by the screen whose `@implementation` holds it, and braces inside strings."""

import os
import time
from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze
from mobile_screen_graph.ios import swiftui_texts
from mobile_screen_graph.lang import swift
from mobile_screen_graph.model import SourceMap


def read(root: Path, files: dict[str, str], framework: Framework) -> SourceMap:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return analyze(App(id="demo", framework=framework), Platform.IOS, root)


def screens(source: SourceMap) -> set[str]:
    return {s.name for s in source.screens}


def paths(source: SourceMap) -> set[tuple[str, str]]:
    return {(p.src, p.dst) for p in source.paths}


# --- 1. class headers over more than one line -------------------------------------------

def test_a_class_header_that_goes_on_to_the_next_line_is_read() -> None:
    """Long conformance lists are often wrapped after the colon; the class's base is on
    the next line and must still be read, or the screen is lost."""
    text = ("final class FooViewController:\n"
            "    UIViewController, UITableViewDelegate {\n}\n")
    (found,) = swift.classes(text, "Foo.swift")
    assert found.name == "FooViewController"
    assert found.supers == ("UIViewController", "UITableViewDelegate")
    assert found.line == 1


def test_a_generic_class_with_its_where_clause_on_the_next_line() -> None:
    """A `where` clause, on whatever line, constrains the type parameters: it names no
    supertype."""
    text = "class Foo<T>: Base<T>\n    where T: Equatable {\n}\n"
    (found,) = swift.classes(text, "Foo.swift")
    assert (found.name, found.supers) == ("Foo", ("Base",))
    text = "class Foo<T>:\n    Base<T>,\n    Other where T: Equatable {\n}\n"
    (found,) = swift.classes(text, "Foo.swift")
    assert found.supers == ("Base", "Other")


def test_a_wrapped_view_controller_header_is_a_screen(tmp_path: Path) -> None:
    """End to end: the controller with a wrapped header is counted as a screen."""
    source = read(tmp_path, {"Foo.swift": "final class FooViewController:\n"
                                          "    UIViewController, UITableViewDelegate {\n}\n"},
                  Framework.UIKIT)
    assert screens(source) == {"FooViewController"}


def test_a_class_named_inside_a_string_is_no_declaration() -> None:
    """Strings are blanked before headers are read, so documentation in a string literal
    declares nothing."""
    assert swift.classes('let doc = "class Fake: UIViewController {"\n', "A.swift") == []


# --- 2. conformance added by an extension --------------------------------------------------

def test_a_struct_made_a_view_by_an_extension_in_the_same_file() -> None:
    """`struct X { }` plus `extension X: View { ... }` is a view, declared where the
    struct is."""
    text = "struct Detail {\n    let id: String\n}\nextension Detail: View {\n}\n"
    (found,) = swift.classes(text, "Detail.swift")
    assert (found.name, found.supers, found.line) == ("Detail", ("View",), 1)


def test_an_extension_adds_its_protocols_to_the_types_own() -> None:
    """A class that names a base itself keeps it and gains the extension's protocols."""
    text = ("class ListViewController: UIViewController {\n}\n"
            "extension ListViewController: UITableViewDataSource, UITableViewDelegate {\n}\n")
    (found,) = swift.classes(text, "List.swift")
    assert found.supers == ("UIViewController", "UITableViewDataSource", "UITableViewDelegate")


def test_a_view_made_by_an_extension_in_another_file_is_a_screen(tmp_path: Path) -> None:
    """The extension that makes a struct a View often lives in its own file; the struct is
    still a view, opened as a screen, and placed where it is declared."""
    source = read(tmp_path, {
        "App.swift": "@main\nstruct DemoApp: App {\n"
                     "    var body: some Scene { WindowGroup { Home() } }\n}\n",
        "Home.swift": "struct Home: View {\n    var body: some View {\n"
                      "        Text(\"Home\")\n"
                      "        NavigationLink { Detail() } label: { Label() }\n    }\n}\n"
                      "struct Label: View { var body: some View { Text(\"go\") } }\n",
        "Detail.swift": "struct Detail {\n    let id = 1\n}\n",
        "Detail+View.swift": "extension Detail: View {\n"
                             "    var body: some View { Text(\"Detail\") }\n}\n"},
        Framework.SWIFTUI)
    assert {"Home", "Detail"} <= screens(source)
    assert ("Home", "Detail") in paths(source)
    detail = next(s for s in source.screens if s.name == "Detail")
    assert (detail.file, detail.line) == ("Detail.swift", 1)


def test_an_extension_of_a_system_type_adds_no_screen(tmp_path: Path) -> None:
    """`extension String: Identifiable` conforms a type the app does not declare: there is
    nothing of the app's to count."""
    source = read(tmp_path, {"Ext.swift": "extension String: View {\n"
                                          "    var body: some View { Text(self) }\n}\n"},
                  Framework.SWIFTUI)
    assert "String" not in screens(source)


# --- 4. Objective-C code owned by its own file's lines ------------------------------------

def test_objective_c_sites_belong_to_the_implementation_that_holds_them(tmp_path: Path,
                                                                         ) -> None:
    """A `.m` file's lines are owned by the `@implementation` above them, at the `.m`'s own
    line numbers. The header's line numbers say nothing about the `.m`: here C.h declares
    CViewController on line 13, so going by it would hand DViewController's code (C.m
    line 4) to CViewController."""
    files = {
        "A.h": "@interface AViewController : UIViewController\n@end\n",
        "A.m": "@implementation AViewController\n@end\n",
        "C.h": "\n" * 12 + "@interface CViewController : UIViewController\n@end\n",
        "C.m": ("@implementation CViewController\n@end\n"
                "@implementation DViewController\n"
                "- (void)go { [[AViewController alloc] init]; }\n@end\n"),
        "D.h": "@interface DViewController : UIViewController\n@end\n",
    }
    source = read(tmp_path, files, Framework.UIKIT)
    assert paths(source) == {("DViewController", "AViewController")}
    (path,) = source.paths
    assert path.sites == ["C.m:4"]


def test_a_header_declared_screen_without_an_implementation_still_owns_its_m(
        tmp_path: Path) -> None:
    """When the `.m` holds no `@implementation` line the reader can see, its code still
    belongs to the screen its header declares."""
    files = {
        "A.h": "\n\n\n\n@interface AViewController : UIViewController\n@end\n",
        "A.m": "- (void)go { [[BViewController alloc] init]; }\n",
        "B.h": "@interface BViewController : UIViewController\n@end\n",
    }
    source = read(tmp_path, files, Framework.UIKIT)
    assert paths(source) == {("AViewController", "BViewController")}


# --- 5. braces inside strings ---------------------------------------------------------------

ROUTED = '''
enum Route: Hashable { case first, second }
struct RootView: View {
    @State var path: [Route] = []
    var body: some View {
        NavigationStack(path: $path) {
            Text("Start").navigationDestination(for: Route.self) { route in
                switch route {
                case .first:
                    FirstView(title: "}")
                case .second:
                    SecondView()
                }
            }
        }
    }
}
struct FirstView: View { let title: String; var body: some View { Text("one") } }
struct SecondView: View { var body: some View { Text("two") } }
'''


def test_a_brace_in_a_string_does_not_end_a_switch_case(tmp_path: Path) -> None:
    """A `"}"` in one route case's code must not close the switch for the reader, or every
    case after it (here `.second`) shows no screen."""
    source = read(tmp_path, {"Root.swift": ROUTED}, Framework.SWIFTUI)
    assert {"FirstView", "SecondView"} <= screens(source)


SHEET = '''
@main
struct DemoApp: App {
    var body: some Scene { WindowGroup { RootView() } }
}
struct RootView: View {
    @State var shown = false
    var body: some View {
        Header()
        Text("{ open")
        Button("Open") { shown = true }
            .sheet(isPresented: $shown) { DetailView() }
        Text("struct Fake: View {")
    }
}
struct DetailView: View {
    var body: some View {
        Text("} close")
        NavigationLink { MoreView() } label: { Text("More") }
    }
}
struct MoreView: View { var body: some View { Text("more") } }
struct Header: View { var body: some View { Text("Header") } }
'''


def test_braces_in_strings_keep_each_view_its_own_paths(tmp_path: Path) -> None:
    """Brackets and declarations written inside strings are text, not code: the root view
    stays the start screen and each path is attached to the screen whose code it is in."""
    source = read(tmp_path, {"App.swift": SHEET}, Framework.SWIFTUI)
    assert source.start == "RootView"
    assert "Fake" not in screens(source)
    assert paths(source) == {("RootView", "DetailView"), ("DetailView", "MoreView")}


def test_the_words_of_a_screen_are_still_read_from_its_strings(tmp_path: Path) -> None:
    """Strings are blanked only for reading structure: the words a screen draws are still
    read from them."""
    source = read(tmp_path, {"App.swift": SHEET}, Framework.SWIFTUI)
    detail = next(s for s in source.screens if s.name == "DetailView")
    assert "} close" in detail.texts


# --- 6. files read -------------------------------------------------------------------------

def test_a_linked_strings_file_is_not_read(tmp_path: Path) -> None:
    """A link in the repository may point at any file on the machine: only the app's own
    string tables are read."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Secret.strings").write_text('"secret" = "abc123";\n')
    (outside / "Secret.xcstrings").write_text(
        '{"strings": {"token": {"localizations": {"en": {"stringUnit": {"value": "abc"}}}}}}')
    root = tmp_path / "repo"
    (root / "App" / "en.lproj").mkdir(parents=True)
    (root / "App" / "en.lproj" / "Localizable.strings").write_text('"title" = "Home";\n')
    os.symlink(outside / "Secret.strings", root / "App" / "en.lproj" / "Linked.strings")
    os.symlink(outside / "Secret.xcstrings", root / "App" / "Linked.xcstrings")
    assert swiftui_texts.table(root) == {"title": "Home"}


# --- 7. headers that never close -----------------------------------------------------------

def test_headers_that_never_close_are_read_in_linear_time() -> None:
    """An attribute with no `)`, a generic list with no `>` and a base list with no `{`
    were each read to the end of the file from every line. Now each stops after a length no
    header written by hand reaches, and a long header on several lines is still read."""
    began = time.monotonic()
    for line in ("@a(\n", "class A: b\n", "class A<\n", "extension A: b\n"):
        text = line * 10_000
        assert swift.classes(text, "A.swift") == []
        assert swift.extensions(text, "A.swift") == []
    assert time.monotonic() - began < 4
    bases = ",\n    ".join(f"Protocol{i}" for i in range(60))
    text = ("@available(iOS 13,\n           *)\nfinal class Long<T: A,\n    U: B> :\n"
            f"    {bases} {{\n}}")
    found = swift.classes(text, "A.swift")
    assert [(c.name, len(c.supers), c.line) for c in found] == [("Long", 60, 3)]
