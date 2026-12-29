import AppKit
import SwiftUI

@MainActor private final class Model: ObservableObject {
    @Published var query = ""
    // Launch on Water independently of switching scope during an active search.
    @Published var scope = ProcessInfo.processInfo.environment["STUDY_WATER"] == "1" ? 1 : 0
    let withSymbols = ProcessInfo.processInfo.environment["STUDY_SYMBOLS"] == "1"
    @Published var submits = 0
    @Published var presented = false
    let items = ["Lake", "Lagoon", "Larch", "Pine"]
    var matches: [String] {
        items.enumerated().compactMap { index, title in
            (scope == 0 || index < 2) && (query.isEmpty || title.localizedCaseInsensitiveContains(query)) ? title : nil
        }
    }
    var status: String {
        "query=\(query) scope=\(scope) count=\(matches.count) submits=\(submits) presented=\(presented)"
    }
}

private struct SearchStudy: View {
    @ObservedObject var model: Model
    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                if model.matches.isEmpty {
                    ContentUnavailableView.search(text: model.query)
                } else {
                    ForEach(model.matches, id: \.self) { item in
                        HStack(spacing: 14) {
                            RoundedRectangle(cornerRadius: 8)
                                .fill([Color.teal, .orange, .purple, .green][model.items.firstIndex(of: item)!])
                                .frame(width: 40, height: 32)
                            Text(item).font(.system(size: 16, weight: .medium))
                            Spacer()
                        }.frame(height: 52)
                    }
                    Spacer()
                }
            }.padding(24).frame(maxWidth: .infinity, maxHeight: .infinity)
                .navigationTitle("Library")
                .toolbar { ToolbarItem(placement: .primaryAction) { Button("Reset") { model.query = "" } } }
                .searchable(text: $model.query, isPresented: $model.presented, placement: .toolbar, prompt: "Find places")
                .searchScopes($model.scope, activation: .onSearchPresentation) {
                    Text("All").tag(0)
                    Text("Water").tag(1)
                }
                .searchSuggestions {
                    if !model.query.isEmpty {
                        ForEach(model.matches, id: \.self) { item in
                            if model.withSymbols {
                                Label(item, systemImage: "drop").searchCompletion(item)
                            } else {
                                Text(item).searchCompletion(item)
                            }
                        }
                    }
                }
                .onSubmit(of: .search) { model.submits += 1 }
        }
        .frame(width: 600, height: 360)
    }
}

@main private struct SearchReference: App {
    private let model = Model()
    init() {
        Task { @MainActor [self] in
            do { try await run() }
            catch { print(error); exit(1) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 40) { exit(2) }
    }
    var body: some Scene {
        WindowGroup("Library") {
            SearchStudy(model: model).preferredColorScheme(ProcessInfo.processInfo.environment["STUDY_THEME"] == "dark" ? .dark : .light)
        }.windowResizability(.contentSize).defaultLaunchBehavior(.presented)
    }

    @MainActor func run() async throws {
        let out = URL(fileURLWithPath: ProcessInfo.processInfo.environment["STUDY_OUT"]!)
        NSApp.setActivationPolicy(.regular)
        NSApp.activate(ignoringOtherApps: true)
        try await Task.sleep(for: .milliseconds(500))
        guard let window = NSApp.windows.first(where: { $0.isVisible && $0.canBecomeKey }) else { throw ReplayError(message: "No search window") }
        window.appearance = NSAppearance(named: ProcessInfo.processInfo.environment["STUDY_THEME"]! == "dark" ? .darkAqua : .aqua)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        try await Task.sleep(for: .milliseconds(500))
        var recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
        let steps = try String(contentsOfFile: ProcessInfo.processInfo.environment["STUDY_STEPS"]!, encoding: .utf8)
        let keys: [String: (String, UInt16)] = ["l": ("l", 37), "a": ("a", 0), "z": ("z", 6),
            "backspace": ("\u{7f}", 51), "enter": ("\r", 36), "escape": ("\u{1b}", 53),
            "down": ("\u{f701}", 125), "up": ("\u{f700}", 126), "left": ("\u{f702}", 123), "right": ("\u{f703}", 124)]
        var states = [String]()
        var motion = [[String: Any]]()
        for line in steps.split(separator: "\n") {
            let args = line.split(separator: " ").map(String.init)
            if args.count == 3 {
                let x = CGFloat(Int(args[1])!), y = CGFloat(Int(args[2])!)
                recorder.mouse(.leftMouseDown, x, y)
                try await Task.sleep(for: .milliseconds(75))
                recorder.mouse(.leftMouseUp, x, y)
            } else if args.count == 2 {
                let (text, code) = keys[args[1]]!
                recorder.key(true, text, code)
                try await Task.sleep(for: .milliseconds(55))
                recorder.key(false, text, code)
            }
            if ["focus", "cancel", "refocus", "dismiss"].contains(args[0]) {
                let start = ProcessInfo.processInfo.systemUptime
                for _ in 0..<40 {
                    motion.append(["step": args[0], "ms": (ProcessInfo.processInfo.systemUptime-start)*1000,
                                   "height": window.frame.height, "presented": model.presented])
                    try await Task.sleep(for: .milliseconds(10))
                }
                try await Task.sleep(for: .milliseconds(100))
            } else {
                try await Task.sleep(for: .milliseconds(500))
            }
            if recorder.height != window.frame.height { recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor) }
            try await recorder.capture(to: out.appendingPathComponent(args[0] + ".png"))
            states.append(args[0] + " " + model.status)
            guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive search window") }
            print(states.last!)

        }
        try (states.joined(separator: "\n") + "\n").write(to: out.appendingPathComponent("states.txt"), atomically: true, encoding: .utf8)
        try JSONSerialization.data(withJSONObject: motion, options: [.sortedKeys])
            .write(to: out.appendingPathComponent("motion.json"))
        let workspace = NSWorkspace.shared
        let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
        try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("conditions.json"))
        exit(0)
    }
}
