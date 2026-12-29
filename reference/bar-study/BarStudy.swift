import SwiftUI

@main struct BarStudy: App {
    var body: some Scene {
        WindowGroup {
            Sample()
                .preferredColorScheme(ProcessInfo.processInfo.arguments.contains("dark") ? .dark : .light)
                .environment(\.layoutDirection, ProcessInfo.processInfo.arguments.contains("rtl")
                             ? .rightToLeft : .leftToRight)
        }
    }
}

private struct Sample: View {
    @State private var changed = false
    @State private var tools = false
    @State private var selected = 0
    @State private var action = "None"
    @State private var separate = true
    @Environment(\.colorSchemeContrast) private var contrast
    @Environment(\.colorScheme) private var scheme
    @Environment(\.layoutDirection) private var direction
    @Environment(\.accessibilityReduceTransparency) private var solid
    @Environment(\.accessibilityReduceMotion) private var reduced

    var body: some View {
        if tools {
            NavigationStack {
                VStack(spacing: 32) {
                    Text("Last action " + action)
                    Button(separate ? "Join" : "Split") { separate.toggle() }
                }
                .toolbar {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Write", systemImage: "pencil") { action = "Write" }
                    }
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Flag", systemImage: "flag") { action = "Flag" }
                    }
                    if separate {
                        ToolbarSpacer(.fixed, placement: .topBarTrailing)
                    }
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Add", systemImage: "plus") { action = "Add" }
                    }
                    ToolbarItem(placement: .bottomBar) {
                        Button("Begin", systemImage: "play") { action = "Begin" }
                    }
                    ToolbarSpacer(.flexible, placement: .bottomBar)
                    ToolbarItem(placement: .bottomBar) {
                        Button("Pause", systemImage: "pause") { action = "Pause" }
                    }
                    ToolbarSpacer(.flexible, placement: .bottomBar)
                    ToolbarItem(placement: .bottomBar) {
                        Button("Finish", systemImage: "stop") { action = "Finish" }
                    }
                }
            }
        } else {
            TabView(selection: $selected) {
                Tab("Inbox", systemImage: "tray", value: 0) { panel("Inbox") }.badge(changed ? 7 : 0)
                Tab("Saved", systemImage: "bookmark", value: 1) { panel("Saved") }
                    .badge(changed ? nil : Text("New"))
                Tab("Explore", systemImage: "map", value: 2) { panel("Explore") }.badge(changed ? 128 : 12)
            }
        }
    }

    func panel(_ name: String) -> some View {
        VStack(spacing: 32) {
            Text(name + " panel")
            Button(changed ? "Restore" : "Update") { changed.toggle() }
            Button("Show commands") { tools = true }
        }
        .onAppear {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) {
                guard let scene = UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene })
                        .first(where: { $0.activationState == .foregroundActive }),
                      let window = scene.keyWindow else { return }
                let info: [String: Any] = [
                    "scale": window.screen.scale, "key": window.isKeyWindow,
                    "os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "increasedContrast": contrast == .increased,
                    "reduceTransparency": solid, "reduceMotion": reduced,
                    "dark": scheme == .dark, "rtl": direction == .rightToLeft
                ]
                let path = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
                let file = ProcessInfo.processInfo.environment["BAR_CONDITIONS"]!
                try! JSONSerialization.data(withJSONObject: info).write(to: path.appendingPathComponent(file))
            }
        }
    }
}
