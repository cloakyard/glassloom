import AppKit
import SwiftUI

private struct Folder: Identifiable {
    let id: Int
    let title: String
    let count: Int
    var children: [Folder]? = nil
}

private final class Library: ObservableObject {
    @Published var selection: Int? = 1
    @Published var expanded = false
    @Published var favorites = [Folder(id: 1, title: "Inbox", count: 12), Folder(id: 2, title: "Saved", count: 0)]
    let folders = [Folder(id: 6, title: "Projects", count: 0, children: [
        Folder(id: 7, title: "Design", count: 0, children: [Folder(id: 8, title: "Icons", count: 3)]),
        Folder(id: 9, title: "Notes", count: 0)])]
}

private struct Sidebar: View {
    @ObservedObject var model: Library
    let height: CGFloat
    private func row(_ folder: Folder) -> some View {
        HStack(spacing: 8) {
            Color(.sRGB, red: 0.95, green: 0.16, blue: Double(folder.id) * 0.09)
                .frame(width: 12, height: 12).cornerRadius(3)
            Text(folder.title)
        }.badge(folder.count).tag(folder.id)
    }
    private var deepFolders: [Folder] {
        var result = [Folder(id: 7, title:"Leaf", count:0)]
        for id in (1...6).reversed() {
            result = [Folder(id:id, title:"Level \(id)", count:0, children:result)]
        }
        return result + [Folder(id:8, title:"Notes", count:0)]
    }
    var body: some View {
        HStack(spacing: 0) {
            List(selection: $model.selection) {
                if CommandLine.arguments.contains("--deep") {
                    Section("Library") {
                        OutlineGroup(deepFolders, children: \.children) { folder in row(folder) }
                    }
                } else {
                    Section("Favorites") {
                        ForEach(model.favorites) { folder in row(folder) }
                    }
                    Section("Library") {
                        DisclosureGroup(isExpanded: $model.expanded) {
                            row(Folder(id: 4, title: "Recent", count: 5))
                            row(Folder(id: 5, title: "Archive", count: 0))
                        } label: { row(Folder(id: 3, title: "Local", count: 0)) }
                        OutlineGroup(model.folders, children: \.children) { folder in row(folder) }
                    }
                }
            }.listStyle(.sidebar).frame(width: 248)
            Color(.sRGB, red: 0.10, green: 0.22, blue: 0.32)
        }.frame(width: 520, height: height)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum SidebarReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let height = CommandLine.arguments.first(where: { $0.hasPrefix("--height=") })
            .flatMap { Int($0.dropFirst("--height=".count)) }.map { CGFloat($0) } ?? 352
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: height),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let model = Library()
        let view = NSHostingView(rootView: Sidebar(model: model, height: height))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                var log = [String]()
                let steps = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
                for step in steps.split(separator: "\n") {
                    let parts = step.split(separator: ":")
                    let name = String(parts[0])
                    if parts.count == 3 {
                        let x = CGFloat(Int(parts[1])!), y = CGFloat(Int(parts[2])!)
                        recorder.mouse(.leftMouseDown, x, y)
                        try await Task.sleep(for: .milliseconds(70))
                        recorder.mouse(.leftMouseUp, x, y)
                    } else if parts.count == 2 {
                        switch parts[1] {
                        case "m": model.favorites.reverse()
                        case "i": model.favorites.insert(Folder(id: 10, title: "Shared", count: 103), at: 0)
                        case "d": model.favorites.removeAll { $0.id == 10 }
                        default:
                            let code: UInt16 = ["left": 123, "right": 124, "down": 125, "up": 126][parts[1]]!
                            let character = String(UnicodeScalar([123: 0xf702, 124: 0xf703, 125: 0xf701, 126: 0xf700][code]!)!)
                            recorder.key(true, character, code, modifiers: [.function, .numericPad])
                            recorder.key(false, character, code, modifiers: [.function, .numericPad])
                        }
                    }
                    try await Task.sleep(for: .milliseconds(360))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive sidebar") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    let result = "\(name) \(model.selection ?? 0) \(model.expanded ? 1 : 0)"
                    print(result)
                    log.append(result)
                }
                try (log.joined(separator: "\n") + "\n").write(to: out.appendingPathComponent("state.txt"), atomically: true, encoding: .utf8)
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
