import SwiftUI

private let places = ["Lake", "Lagoon", "Larch", "Pine"]

@Observable private final class Preferences {
    var profile = "Home"
    var previews = true
    var labelSize = 1
    var strength = 0.5
    static let sizes = ["Small", "Medium", "Large"]
    var summary: String {
        "\(profile) · \(previews ? "Previews on" : "Previews off") · \(Self.sizes[labelSize]) · \(Int((strength * 100).rounded()))%"
    }
}

private struct SettingsContent: View {
    @Bindable var prefs: Preferences
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("Profile")
            TextField("Profile", text: $prefs.profile)
            Toggle("Show previews", isOn: $prefs.previews).toggleStyle(.switch)
            Picker("Label size", selection: $prefs.labelSize) {
                ForEach(Preferences.sizes.indices, id: \.self) { Text(Preferences.sizes[$0]).tag($0) }
            }.pickerStyle(.segmented).labelsHidden()
            Text("Glass strength")
            Slider(value: $prefs.strength, in: 0...1, step: 0.05) { Text("Glass strength") }.labelsHidden()
            Text(prefs.summary)
        }.padding(16).frame(width: 440, alignment: .leading)
    }
}

private let previews = ["Lake": "Still water", "Lagoon": "Sheltered coast", "Larch": "Deciduous conifer", "Pine": "Evergreen conifer"]

private struct LibraryWindow: View {
    let prefs: Preferences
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
                    .font(.system(size: [16, 20, 24][prefs.labelSize]))
                Text(matches.count == 1 ? "1 place" : "\(matches.count) places").font(.system(size: 13))
                Text("Reviews: " + String(reviewed.count) + " · Removed: " + String(removed.count))
                    .font(.system(size: 13))
                Text(prefs.summary).font(.system(size: 13)).padding(.top, 8)
                SettingsLink { Text("Open Settings") }
                if prefs.previews, let selected, matches.contains(selected), let preview = previews[selected] {
                    Text(preview).font(.system(size: 13))
                }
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
    @State private var prefs = Preferences()
    init() {
        NSApplication.shared.setActivationPolicy(.regular)
        NSApp.appearance = NSAppearance(named: ProcessInfo.processInfo.environment["STUDY_THEME"] == "dark" ? .darkAqua : .aqua)
    }
    var body: some Scene {
        WindowGroup("Place Library", id: "library") {
            LibraryWindow(prefs: prefs).onAppear {
                NSApp.activate(ignoringOtherApps: true)
            }
        }
            .defaultSize(width: 680, height: 400)
            .restorationBehavior(.disabled)
        Settings { SettingsContent(prefs: prefs) }
    }
}
