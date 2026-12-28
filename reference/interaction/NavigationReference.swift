import AppKit
import SwiftUI

@MainActor private final class Model: ObservableObject {
    @Published var tab = 0
    @Published var path = [Int]()
    @Published var folder = 0
    @Published var columns = NavigationSplitViewVisibility.all
    var snapshot = [Int]()
    var trace = [String]()
    var status: String {
        "tab=\(tab) path=" + path.map(String.init).joined(separator: "/") + " folder=\(folder) split=\(columns == .detailOnly ? "detail" : "all")"
    }
    func record() { trace.append(status) }
}

private struct NavigationStudy: View {
    @ObservedObject var model: Model
    @Environment(\.colorScheme) var scheme

    private func card(_ index: Int) -> some View {
        let colors = [Color(red: 0.10, green: 0.56, blue: 0.56),
                      Color(red: 0.81, green: 0.34, blue: 0.22),
                      Color(red: 0.41, green: 0.32, blue: 0.79)]
        return VStack(spacing: 12) {
            RoundedRectangle(cornerRadius: 16, style: .circular)
                .fill(colors[index]).frame(width: 100, height: 68)
            Text(["Library", "Landscapes", "Alpine lake"][index]).font(.system(size: 20, weight: .semibold))
                .frame(height: 24)
        }
    }

    private func page(_ depth: Int) -> some View {
        VStack(spacing: 20) {
            card(depth)
            NavigationLink(value: depth + 1) {
                Text(["Open album", "View photo", "End of album"][depth])
            }.buttonStyle(.glass).disabled(depth == 2)
        }.frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    var body: some View {
        TabView(selection: $model.tab) {
            Tab(value: 0) {
                VStack(spacing: 0) {
                    NavigationStack(path: $model.path) {
                        page(0).navigationDestination(for: Int.self) { value in page(value) }
                    }
                    HStack(spacing: 16) {
                        Button("Back") { model.path.removeLast() }.disabled(model.path.isEmpty).frame(width: 96)
                        Button("Home") {
                            model.snapshot = model.path
                            model.path = []
                        }.disabled(model.path.isEmpty).frame(width: 96)
                        Button("Restore") { model.path = model.snapshot }
                            .disabled(model.snapshot.isEmpty || model.path == model.snapshot).frame(width: 96)
                    }.buttonStyle(.glass).frame(height: 64)
                }
            } label: { Text("Library") }
            Tab(value: 1) {
                NavigationSplitView(columnVisibility: $model.columns) {
                    VStack(spacing: 16) {
                        Button("Landscapes") { model.folder = 0 }.disabled(model.folder == 0)
                        Button("Favorites") { model.folder = 1 }.disabled(model.folder == 1)
                    }.buttonStyle(.glass)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .navigationSplitViewColumnWidth(min: 176, ideal: 176, max: 176)
                } detail: {
                    card(model.folder + 1).frame(maxWidth: .infinity, maxHeight: .infinity)
                        .overlay(alignment: .bottom) {
                            Button(model.columns == .detailOnly ? "Show sidebar" : "Hide sidebar") {
                                model.columns = model.columns == .detailOnly ? .all : .detailOnly
                            }.buttonStyle(.glass).frame(height: 52)
                        }
                }
            } label: { Text("Folders") }
        }
        .frame(width: 620, height: 400)
        .background(scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
        .onChange(of: model.tab) { model.record() }
        .onChange(of: model.columns) { model.record() }
        .onChange(of: model.folder) { model.record() }
        .onChange(of: model.path) { model.record() }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

private func inspectNavigation(_ tool: String, _ action: String, _ name: String, _ file: URL) async throws {
    let pid = ProcessInfo.processInfo.processIdentifier
    let status = try await Task.detached {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: tool)
        process.arguments = [String(pid), action, name, file.path]
        try process.run()
        process.waitUntilExit()
        return process.terminationStatus
    }.value
    guard status == 0 else { throw ReplayError(message: "Navigation AX helper exited with code \(status)") }
}

@main private enum NavigationReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 620, height: 400),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let model = Model()
        window.contentView = NSHostingView(rootView: NavigationStudy(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(500))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                let steps = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
                let focusHelper = CommandLine.arguments.count == 5 ? CommandLine.arguments[4] : nil
                var states = [String]()
                let sampling = ProcessInfo.processInfo.environment["GLASS_NAVIGATION_MOTION"] == "1"
                let tabs = ProcessInfo.processInfo.environment["GLASS_TAB_SAMPLING"] == "1"
                var samples = [String]()
                for line in steps.split(separator: "\n") {
                    let args = line.split(separator: " ")
                    let observation = out.appendingPathComponent(String(args[0]) + ".json")
                    if let focusHelper, args.count > 1, ["focus", "select"].contains(args[1]) {
                        try await inspectNavigation(focusHelper, String(args[1]), args.dropFirst(2).joined(separator: " "), observation)
                    } else if args.count > 1 && args[1] == "key" {
                        guard args.dropFirst(2) == ["space"] else { throw ReplayError(message: "Unknown key") }
                        recorder.key(true, " ", 49)
                        try await Task.sleep(for: .milliseconds(80))
                        recorder.key(false, " ", 49)
                    } else if args.count > 1 {
                        let start = args[1] == "click" ? 2 : 1
                        let x = CGFloat(Int(args[start])!), y = CGFloat(Int(args[start+1])!)
                        recorder.mouse(.leftMouseDown, x, y)
                        try await Task.sleep(for: .milliseconds(80))
                        if args.count == 5 {
                            let endX = CGFloat(Int(args[3])!), endY = CGFloat(Int(args[4])!)
                            recorder.mouse(.leftMouseDragged, endX, endY)
                            try await Task.sleep(for: .milliseconds(80))
                            recorder.mouse(.leftMouseUp, endX, endY)
                        } else {
                            recorder.mouse(.leftMouseUp, x, y)
                        }
                    }
                    if (sampling && ["album", "back", "collapsed", "expanded"].contains(args[0])) ||
                        (tabs && ["folders", "reselect", "library", "retained"].contains(args[0])) {
                        let start = ProcessInfo.processInfo.systemUptime
                        for delay in [20, 100, 200, 350] {
                            let wait = Double(delay) / 1000 - (ProcessInfo.processInfo.systemUptime - start)
                            if wait > 0 { try await Task.sleep(for: .seconds(wait)) }
                            let name = "\(args[0])-\(delay)"
                            let requested = (ProcessInfo.processInfo.systemUptime - start) * 1000
                            try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                            samples.append("\(name) \(requested) \((ProcessInfo.processInfo.systemUptime - start) * 1000)")
                        }
                    }
                    try await Task.sleep(for: .milliseconds(600))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive navigation reference") }
                    try await recorder.capture(to: out.appendingPathComponent(String(args[0]) + ".png"))
                    if let focusHelper { try await inspectNavigation(focusHelper, "read", "", observation) }
                    states.append(String(args[0]) + " " + model.status)
                    print(states.last!)
                }
                if sampling || tabs {
                    try (samples.joined(separator: "\n") + "\n").write(
                        to: out.appendingPathComponent("samples.txt"), atomically: true, encoding: .utf8)
                }
                try (states.joined(separator: "\n") + "\n").write(
                    to: out.appendingPathComponent("states.txt"), atomically: true, encoding: .utf8)
                try (model.trace.joined(separator: "\n") + "\n").write(
                    to: out.appendingPathComponent("events.txt"), atomically: true, encoding: .utf8)
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
                var conditions = details
                if focusHelper != nil {
                    conditions["keyboardNavigation"] = UserDefaults.standard.integer(forKey: "AppleKeyboardUIMode") & 2 != 0
                }
                try JSONSerialization.data(withJSONObject: conditions, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
