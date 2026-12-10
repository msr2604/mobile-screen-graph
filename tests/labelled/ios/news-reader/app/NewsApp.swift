import SwiftUI

@main
struct NewsApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}

// only wraps the home screen in a stack: not a screen of its own
struct ContentView: View {
    var body: some View {
        NavigationStack {
            HomeView()
        }
    }
}
