import SwiftUI

struct LatestNewsView: View {
    @State private var query = ""

    var body: some View {
        List {
            Row(id: "1", title: "Rain tomorrow")
            Row(id: "2", title: "New bridge opens")
        }
        .searchable(text: $query)
        .submitLabel(.search)
    }
}

private struct Row: View {
    let id: String
    let title: String

    var body: some View {
        NavigationLink(value: Route.article(id: id)) {
            Text(title)
        }
    }
}
