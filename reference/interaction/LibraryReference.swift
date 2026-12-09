import SwiftUI

private let places = ["Lake", "Lagoon", "Larch", "Pine"]

private struct LibraryWindow: View {
    @Environment(\.openWindow) private var openWindow
    @State private var selected: String? = places[0]
    @State private var query = ""
    @FocusState private var searching: Bool
    @State private var target = ""
    @State private var showReview = false
    @State private var showRemoval = false
    @State private var reviewed = [String]()
    @State private var removed = Set<String>()
    private var matches: [String] { places.filter { !removed.contains($0) && (query.isEmpty || $0.localizedCaseInsensitiveContains(query)) } }
    private func neighbor(_ forward: Bool) -> String? {
        guard let index = matches.firstIndex(where: { $0 == selected }) else { return forward ? matches.first : nil }
        let next = index + (forward ? 1 : -1)
        return matches.indices.contains(next) ? matches[next] : nil
    }

    var body: some View {
        HStack(spacing: 0) {
            VStack(spacing: 0) {
                TextField("Find places", text: $query).focused($searching).padding(8)
                List(selection: $selected) {
                    Section("Places") {
                        ForEach(matches, id: \.self) { place in
                            Text(place).tag(place).contextMenu {
                                Button("Mark for review…") { target = place; showReview = true }
                                Button("Remove place…") { target = place; showRemoval = true }
                            }
                        }
                    }
                }.listStyle(.sidebar)
            }.frame(width: 190)
            VStack(alignment: .leading) {
                Text("Selected: " + (selected.flatMap { matches.contains($0) ? $0 : nil } ?? "No selection"))
                    .font(.system(size: 20))
                Text(matches.count == 1 ? "1 place" : "\(matches.count) places").font(.system(size: 13))
                Text("Reviews: " + String(reviewed.count) + " · Removed: " + String(removed.count))
                    .font(.system(size: 13))
                Spacer()
            }.padding(24).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        }
        .frame(minWidth: 450, minHeight: 220)
        .background(Button("Find places") { searching = true }.keyboardShortcut("f").hidden())
        .alert("Review " + target + "?", isPresented: $showReview) {
            Button("Mark reviewed") { reviewed.append(target) }.keyboardShortcut(.defaultAction)
            Button("Cancel", role: .cancel) {}
        } message: { Text("Mark this place for review.") }
        .confirmationDialog("Remove " + target + "?", isPresented: $showRemoval, titleVisibility: .visible) {
            Button("Remove", role: .destructive) {
                removed.insert(target)
                if selected == target { selected = nil }
            }
            Button("Cancel", role: .cancel) {}
        } message: { Text("Remove this place from this window.") }
        .toolbar {
            ToolbarItemGroup(placement: .primaryAction) {
                Button("Previous", systemImage: "chevron.left") { selected = neighbor(false) }
                    .disabled(neighbor(false) == nil)
                Button("Next", systemImage: "chevron.right") { selected = neighbor(true) }
                    .disabled(neighbor(true) == nil)
            }
            ToolbarItem(placement: .primaryAction) {
                Button("New Window") { openWindow(id: "library") }
            }
        }
    }
}

@main private struct LibraryReference: App {
    init() {
        NSApplication.shared.setActivationPolicy(.regular)
        NSApp.appearance = NSAppearance(named: ProcessInfo.processInfo.environment["STUDY_THEME"] == "dark" ? .darkAqua : .aqua)
    }
    var body: some Scene {
        WindowGroup("Place Library", id: "library") {
            LibraryWindow().onAppear {
                NSApp.activate(ignoringOtherApps: true)
            }
        }
            .defaultSize(width: 680, height: 400)
            .restorationBehavior(.disabled)
    }
}
