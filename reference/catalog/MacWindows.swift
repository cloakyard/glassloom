// Run only in the Mac test app. The Accessibility client addresses this process.
import SwiftUI

@main private struct MacWindows: App {
    @State private var strength = 50.0
    var body: some Scene {
        Window("Catalog", id: "catalog") { Replay() }
            .commands {
                CommandMenu("Panels") {
                    WindowVisibilityToggle(windowID: "desk")
                    WindowVisibilityToggle(windowID: "tools")
                }
            }
        Window("Writing Desk", id: "desk") {
            Text("Writing Desk").frame(width: 360, height: 190)
        }
        .defaultLaunchBehavior(.suppressed)
        .commandsRemoved()
        UtilityWindow("Desk Tools", id: "tools") {
            Slider(value: $strength, in: 0...100, step: 50) { Text("Strength") }
                .accessibilityIdentifier("strength")
                .frame(width: 240).padding()
        }
        .commandsRemoved()
    }
}

private struct Replay: View {
    @Environment(\.openWindow) private var open
    @Environment(\.dismissWindow) private var dismiss

    var body: some View {
        VStack {
            WindowVisibilityToggle(windowID: "desk").accessibilityIdentifier("desk-toggle")
            WindowVisibilityToggle(windowID: "tools").accessibilityIdentifier("tools-toggle")
        }
        .padding()
        .task {
            NSApp.setActivationPolicy(.regular)
            guard let theme = ProcessInfo.processInfo.environment["STUDY_THEME"],
                  ["light", "dark"].contains(theme) else {
                FileHandle.standardError.write(Data("Set STUDY_THEME to light or dark.\n".utf8))
                exit(2)
            }
            NSApp.appearance = NSAppearance(named: theme == "dark" ? .darkAqua : .aqua)
            NSApp.activate(ignoringOtherApps: true)
            do {
                try await replay(theme: theme)
                exit(0)
            } catch {
                FileHandle.standardError.write(Data("\(error)\n".utf8))
                exit(1)
            }
        }
    }

    struct Failure: Error { let message: String }
    func require(_ condition: Bool, _ message: String) throws {
        if !condition { throw Failure(message: message) }
    }

    func attribute(_ ref: AXUIElement, _ key: String) -> AnyObject? {
        var value: AnyObject?
        AXUIElementCopyAttributeValue(ref, key as CFString, &value)
        return value
    }
    func element(_ name: String) throws -> AXUIElement {
        func find(_ ref: AXUIElement) -> AXUIElement? {
            if attribute(ref, "AXIdentifier") as? String == name { return ref }
            if attribute(ref, "AXRole") as? String == "AXMenuBar" { return nil }
            for child in attribute(ref, "AXChildren") as? [AXUIElement] ?? [] {
                if let found = find(child) { return found }
            }
            return nil
        }
        guard let ref = find(AXUIElementCreateApplication(getpid())) else {
            throw Failure(message: "Missing \(name)")
        }
        return ref
    }

    func windows(_ id: String) -> [NSWindow] {
        NSApp.windows.filter {
            $0.identifier?.rawValue == id && ($0.isVisible || $0.isMiniaturized)
        }
    }
    func button(_ id: String, _ type: NSWindow.ButtonType) throws {
        guard let button = windows(id).first?.standardWindowButton(type), button.isEnabled else {
            throw Failure(message: "Missing title bar button for \(id)")
        }
        button.performClick(nil)
    }

    enum Desk { case visible, minimized, closed }

    func replay(theme: String) async throws {
        var rows: [[String: Any]] = []
        var ids: [Int] = []
        var controls: [[String: Any]] = []
        var roles: [String: [String: Any]] = [:]
        var sawDisabled = false
        func mark(_ name: String, desk: Desk = .visible, strength: Int? = nil) async throws {
            try await Task.sleep(for: .milliseconds(550))
            guard let menu = NSApp.mainMenu?.item(withTitle: "Panels")?.submenu,
                  let host = windows("catalog").first else {
                throw Failure(message: "Missing host or Panels menu")
            }
            let dark = host.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            try require(dark == (theme == "dark"), "Wrong appearance")
            menu.update()
            try require(menu.items.count == 2, "Missing visibility commands")
            var state: [String: Any] = [:]
            for (index, id) in ["desk", "tools"].enumerated() {
                let ref = try element(id + "-toggle")
                guard let enabled = attribute(ref, "AXEnabled") as? Bool,
                      let label = attribute(ref, "AXDescription") as? String else {
                    throw Failure(message: "Missing visibility metadata for \(id)")
                }
                let item = menu.items[index]
                sawDisabled = sawDisabled || !enabled || !item.isEnabled
                state[id] = ["button": label, "enabled": enabled,
                             "menu": item.title, "menuEnabled": item.isEnabled] as [String: Any]
            }
            if controls.last.map({ ($0 as NSDictionary).isEqual(to: state) }) != true {
                controls.append(state)
            }
            let key = NSApp.keyWindow?.identifier?.rawValue ?? "-"
            try require(key == (desk == .visible ? "desk" : "catalog"), "Unexpected key window at \(name)")
            var row: [String: Any] = ["step": name, "key": key, "controls": controls.count - 1]
            for id in ["desk", "tools"] {
                let matches = windows(id)
                let panel = id == "tools"
                let expected = panel ? strength != nil : desk != .closed
                try require(matches.count == (expected ? 1 : 0), "Window count for \(id) at \(name)")
                guard let w = matches.first else { continue }
                let minimized = !panel && desk == .minimized
                try require(w.isVisible == !minimized && w.isMiniaturized == minimized,
                            "Visibility for \(id) at \(name)")
                try require(w.level == (panel ? .floating : .normal) && (w is NSPanel) == panel &&
                            w.hidesOnDeactivate == panel, "Window role for \(id) at \(name)")
                roles[id] = ["level": w.level.rawValue, "panel": w is NSPanel,
                             "hidesOnDeactivate": w.hidesOnDeactivate, "scale": w.backingScaleFactor]
                if !ids.contains(w.windowNumber) { ids.append(w.windowNumber) }
                let number = ids.firstIndex(of: w.windowNumber)! + 1
                row[id] = number
                if name != "reopen desk" && name != "reopen tools" {
                    try require(number == (panel ? 2 : 1), "Unexpected replacement at \(name)")
                }
                if minimized { row["minimized"] = true }
            }
            if let strength {
                let slider = try element("strength")
                let value = attribute(slider, "AXValue") as? Int
                try require(value == strength, "Wrong strength at \(name)")
                row["strength"] = value
            }
            rows.append(row)
        }

        try await mark("launch", desk: .closed)
        open(id: "desk")
        try await mark("open")
        open(id: "desk")
        try await mark("again")
        try button("desk", .miniaturizeButton)
        try await mark("minimize", desk: .minimized)
        open(id: "desk")
        try await mark("restore")
        open(id: "tools")
        try await mark("tools", strength: 50)
        open(id: "tools")
        try await mark("tools again", strength: 50)
        let err = AXUIElementPerformAction(try element("strength"), "AXIncrement" as CFString)
        try require(err == .success, "Cannot raise strength")
        try await mark("tune", strength: 100)
        try button("tools", .closeButton)
        try await mark("close tools")
        open(id: "tools")
        try await mark("reopen tools", strength: 100)
        dismiss(id: "tools")
        try await mark("dismiss tools")
        try button("desk", .closeButton)
        try await mark("close desk", desk: .closed)
        open(id: "desk")
        try await mark("reopen desk")

        // A disabled action is an observation, never a successful toggle.
        if sawDisabled {
            FileHandle.standardError.write(Data("WindowVisibilityToggle disabled. Activation remains open.\n".utf8))
        }
        let workspace = NSWorkspace.shared
        let report: [String: Any] = [
            "appearance": theme, "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "scale": NSApp.keyWindow?.backingScaleFactor ?? 0,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
            "roles": roles, "controls": controls, "steps": rows,
        ]
        let json = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        FileHandle.standardOutput.write(json + Data([10]))
    }
}
