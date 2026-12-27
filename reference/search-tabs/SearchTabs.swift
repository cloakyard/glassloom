import SwiftUI

@main
struct SearchTabsApp: App {
    @State private var selection = 0
    @State private var text = ""

    var body: some Scene {
        WindowGroup {
            TabView(selection: $selection) {
                Tab("Listen", systemImage: "headphones", value: 0) { page("Listen") }
                Tab("Saved", systemImage: "bookmark", value: 1) { page("Saved") }
                Tab("Places", systemImage: "map", value: 2) { page("Places") }
                Tab(value: 3, role: .search) {
                    NavigationStack { page("Explore") }
                }
            }
            .searchable(text: $text, prompt: "Find places")
            .tabViewSearchActivation(.searchTabSelection)
        }
    }

    func page(_ name: String) -> some View {
        ZStack {
            Color(red: 0.1, green: 0.35, blue: 0.5).ignoresSafeArea()
            Text(name).foregroundStyle(.white)
        }
    }
}
