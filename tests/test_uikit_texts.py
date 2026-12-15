"""The words each view controller draws, read from its code and interface files: helper
text, keys from the strings table, direct titles, named strings used where they are drawn,
xib and storyboard texts. A word two screens draw, or code outside the screens draws, is
nobody's."""

from pathlib import Path

from mobile_screen_graph import App, Framework, Platform, analyze

CONTROLLERS = {
    "App/AboutViewController.swift": """
import UIKit
class AboutViewController: UIViewController {
    override func viewDidLoad() {
        title = "About this app"
        label.text = Loc("about.body", value: "Made by volunteers", comment: "")
        button.setTitle(Strings.shared, for: .normal)
        let done = Strings.closeAll
    }
}
""",
    "App/SettingsViewController.swift": """
import UIKit
class SettingsViewController: UIViewController {
    override func viewDidLoad() {
        navigationItem.title = NSLocalizedString("settings.title", comment: "")
        field.placeholder = "Search settings"
        let all = L10n.closeAll
        let both = Strings.shared
        let mine = Strings.onlyHere
    }
}
extension SettingsViewController {
    func more() { label.text = "Advanced options" }
}
""",
    "App/Strings.swift": """
enum Strings {
    static let shared = Loc("shared", value: "Share this", comment: "")
    static let onlyHere = Loc("only", value: "Only in settings", comment: "")
    static var closeAll: String { L10n.tr("Localizable", "close_all", fallback: "Close all") }
}
""",
    "App/Cell.swift": """
import UIKit
class Cell: UITableViewCell {
    func setUp() { label.text = "Advanced options" }
}
""",
    "App/en.lproj/Localizable.strings": '"settings.title" = "App settings";\n',
    "App/Help.xib": """<?xml version="1.0" encoding="UTF-8"?>
<document><objects>
<placeholder placeholderIdentifier="IBFilesOwner" id="-1" customClass="HelpViewController"/>
<label text="Frequently asked questions" id="a"/>
<button title="Contact &amp; support" id="b"/>
</objects></document>
""",
    "App/HelpViewController.swift": """
import UIKit
class HelpViewController: UIViewController {}
""",
    "App/Main.storyboard": """<?xml version="1.0" encoding="UTF-8"?>
<document><scenes>
<scene sceneID="1"><objects>
<viewController id="x" customClass="NewsViewController">
<label text="Latest headlines"/></viewController>
</objects></scene>
<scene sceneID="2"><objects>
<viewController id="y"><label text="Nobody's scene"/></viewController>
</objects></scene>
</scenes></document>
""",
    "App/NewsViewController.swift": """
import UIKit
class NewsViewController: UIViewController {}
""",
}


def test_each_view_controller_keeps_the_words_only_it_draws(tmp_path: Path) -> None:
    for rel, text in CONTROLLERS.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    source = analyze(App(id="demo", framework=Framework.UIKIT), Platform.IOS, tmp_path)
    texts = {s.name: s.texts for s in source.screens}
    # helper text, a direct title; "Share this" is drawn by both screens: nobody's
    assert texts["AboutViewController"] == ["About this app", "Made by volunteers"]
    # a key from the table, a placeholder, a named string used only here. "Close all" is
    # used here and in About (`.closeAll` both times): nobody's. "Advanced options"
    # is drawn by a cell too: nobody's
    assert texts["SettingsViewController"] == ["App settings", "Only in settings",
                                               "Search settings"]
    assert texts["HelpViewController"] == ["Contact & support", "Frequently asked questions"]
    assert texts["NewsViewController"] == ["Latest headlines"]
