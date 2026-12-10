import SwiftUI
import UIKit

struct SettingsView: View {
    var body: some View {
        NavigationStack {
            Form {
                Row(title: "Version 2.1")
                NavigationLink("Help") { HelpScreen() }
            }
        }
    }
}

private struct Row: View {
    let title: String

    var body: some View {
        Text(title)
    }
}

struct HelpScreen: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> HelpViewController {
        HelpViewController()
    }

    func updateUIViewController(_ controller: HelpViewController, context: Context) {}
}
