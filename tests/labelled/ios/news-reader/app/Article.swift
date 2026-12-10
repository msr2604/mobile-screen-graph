import SwiftUI

struct ArticleView: View {
    let id: String

    var body: some View {
        ScrollView {
            RouteIcon(route: .article(id: id))
            Text("Story")
        }
    }
}

// draws an icon for a route: no screen
struct RouteIcon: View {
    let route: Route

    var body: some View {
        switch route {
        case .article:
            Image(systemName: "doc.text")
        }
    }
}

struct ArticleView_Previews: PreviewProvider {
    static var previews: some View {
        LatestNewsView()
    }
}
