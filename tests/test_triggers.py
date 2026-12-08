"""How sure each path is, how it opens its screen and what sets it off, read from the code
around the path's site, on small pieces of each toolkit's code."""

from pathlib import Path

import pytest

from mobile_screen_graph.model import Certainty, SourceMap, SourcePath
from mobile_screen_graph.triggers import HOST_SITE, label


def labelled(tmp_path: Path, name: str, code: str, line: int) -> SourcePath:
    (tmp_path / name).write_text(code)
    path = SourcePath("A", "B", [f"{name}:{line}"])
    label([path], tmp_path)
    return path


@pytest.mark.parametrize(("name", "code", "line", "expected"), [
    ("A.kt", """
        binding.save.setOnClickListener {
            startActivity(BActivity.newIntent(this))
        }""", 3, ("call", "push", "tap")),
    ("A.kt", """
        override fun onOptionsItemSelected(item: MenuItem): Boolean {
            startActivity(BActivity.newIntent(this))
            return true
        }""", 3, ("call", "push", "menu")),
    ("A.kt", """
        private fun onSaveClick(title: PageTitle) {
            BSheetDialog.show(this, title)
        }""", 3, ("call", "modal", "tap")),
    ("A.kt", """
        override fun onCreate(savedInstanceState: Bundle?) {
            supportFragmentManager.beginTransaction()
                .replace(R.id.container, BFragment())
                .commit()
        }""", 4, ("call", "replace", "automatic")),
    ("A.kt", """
        IconButton(onClick = { navController.navigate(Routes.B) }) { }""", 2,
     ("call", "push", "tap")),
    ("A.swift", """
        @objc func addButtonTapped() {
            let vc = BViewController(theme: theme)
            vc.delegate = self
            vc.title = "B"
            present(vc, animated: true)
        }""", 3, ("call", "modal", "tap")),
    ("A.swift", """
        func showB() {
            let b = BViewController()
            b.title = "B"
            navigationController?.pushViewController(b, animated: true)
        }""", 3, ("call", "push", "")),
    ("A.swift", """
        override func viewDidLoad() {
            let child = BViewController()
            addChild(child)
        }""", 3, ("call", "embed", "automatic")),
    ("A.swift", """
        private lazy var b: BViewController = BViewController()
        """, 2, ("reference", "", "")),
    ("A.swift", """
        Button("Open") { path.append(.b) }""", 2, ("call", "push", "tap")),
    ("A.dart", """
        ListTile(
          onTap: () => Navigator.of(context).push(
            MaterialPageRoute<void>(builder: (_) => const BPage()),
          ),
        )""", 4, ("call", "push", "tap")),
    ("A.dart", """
        Future<void> done(BuildContext context) async {
          GoRouter.of(context).go('/b');
        }""", 3, ("call", "replace", "")),
    ("A.dart", """
        showModalBottomSheet<void>(context: context, builder: (_) => const BSheet());
        """, 2, ("call", "modal", "")),
    ("A.tsx", """
        <Button title="B" onPress={() => navigation.navigate('B')} />""", 2,
     ("call", "push", "tap")),
    ("A.ts", """
        export function handleUrl(url: string) {
          Linking.getInitialURL();
          navigation.navigate('B');
        }""", 4, ("call", "push", "link")),
])
def test_each_toolkits_paths_are_labelled(tmp_path: Path, name: str, code: str, line: int,
                                          expected: tuple[str, str, str]) -> None:
    path = labelled(tmp_path, name, code, line)
    assert (path.certainty.value, path.how, path.trigger) == expected


def test_a_trigger_is_not_taken_from_another_function(tmp_path: Path) -> None:
    path = labelled(tmp_path, "A.kt", """
        binding.save.setOnClickListener { save() }
        fun open() {
            startActivity(BActivity.newIntent(this))
        }""", 4)
    assert path.trigger == ""


def test_the_surest_site_names_the_path(tmp_path: Path) -> None:
    (tmp_path / "A.kt").write_text("val b = BFragment()\n\n\n\n\n\n\n\n\n\n"
                                   "startActivity(BActivity.newIntent(this))\n")
    path = SourcePath("A", "B", ["A.kt:1", "A.kt:11"])
    label([path], tmp_path)
    assert (path.certainty, path.how) == (Certainty.CALL, "push")


def test_a_comment_is_not_a_call(tmp_path: Path) -> None:
    path = labelled(tmp_path, "A.kt", "val b = BFragment()\n// startActivity(b)\n", 1)
    assert path.certainty is Certainty.REFERENCE


@pytest.mark.parametrize("site", [HOST_SITE, "Missing.kt:3", "A.kt:99", "no line"])
def test_a_site_that_cannot_be_read_says_nothing_it_does_not_know(tmp_path: Path,
                                                                 site: str) -> None:
    (tmp_path / "A.kt").write_text("startActivity(BActivity.newIntent(this))\n")
    path = SourcePath("A", "B", [site])
    label([path], tmp_path)
    assert path.certainty is Certainty.REFERENCE
    assert path.trigger == ""
    assert path.how == ("start" if site == HOST_SITE else "")


def test_a_path_watched_in_the_running_app_is_marked_seen() -> None:
    graph = SourceMap("x", "android", "", "", "A", [], [SourcePath("A", "B")])
    assert graph.mark_seen("A", "B")
    assert not graph.mark_seen("B", "A")
    assert graph.certainty_counts() == {"call": 0, "reference": 0, "seen": 1}


def test_older_saved_graphs_still_read_and_new_fields_round_trip() -> None:
    old = {"app": "x", "platform": "android", "screens": [],
           "paths": [{"src": "A", "dst": "B", "sites": [], "scope": "in", "why": ""}]}
    assert SourceMap.from_dict(old).paths[0].certainty is Certainty.REFERENCE
    graph = SourceMap("x", "android", "", "", "A", [],
                      [SourcePath("A", "B", certainty=Certainty.CALL, how="modal",
                                  trigger="tap")])
    again = SourceMap.from_dict(graph.to_dict()).paths[0]
    assert (again.certainty, again.how, again.trigger) == (Certainty.CALL, "modal", "tap")
