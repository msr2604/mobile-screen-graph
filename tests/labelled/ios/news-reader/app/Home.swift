import SwiftUI

enum Route: Hashable {
    case article(id: String)
}

struct HomeView: View {
    @State private var showSettings = false

    var body: some View {
        List {
            Text("Today")
            NavigationLink("Latest") { LatestNewsView() }
        }
        .navigationDestination(for: Route.self) { route in
            switch route {
            case let .article(id):
                ArticleView(id: id)
            }
        }
        .toolbar {
            Button("Settings") { showSettings = true }
        }
        .sheet(isPresented: $showSettings) {
            SettingsView()
        }
    }
}

#Preview {
    SettingsView()
}
