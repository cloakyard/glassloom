// This process exercises its own windows and reads only its own Accessibility tree.
import SwiftUI

private struct PanelCommands: View {
    @Binding var ready: Bool
    var body: some View {
        if ready {
            WindowVisibilityToggle(windowID: "desk")
            WindowVisibilityToggle(windowID: "tools")
        } else {
            Text("Waiting for scenes")
        }
    }
}

@main private struct WindowVisibility: App {
    @State private var ready = false
    var body: some Scene {
        WindowGroup("Catalog", id: "catalog") { Replay(ready: $ready) }
            .commands { CommandMenu("Panels") { PanelCommands(ready: $ready) } }
        Window("Writing Desk", id: "desk") {
            Text("Writing Desk").frame(width: 360, height: 190)
        }
        .defaultLaunchBehavior(.suppressed)
        UtilityWindow("Desk Tools", id: "tools") {
            Text("Desk Tools").frame(width: 240, height: 80)
        }
    }
}

private struct Replay: View {
    @Environment(\.openWindow) private var open
    @Binding var ready: Bool

    var body: some View {
        VStack {
            // These two controls stay mounted across target creation.
            WindowVisibilityToggle(windowID: "desk").accessibilityIdentifier("early-desk")
            WindowVisibilityToggle(windowID: "tools").accessibilityIdentifier("early-tools")
            if ready {
                WindowVisibilityToggle(windowID: "desk").accessibilityIdentifier("late-desk")
                WindowVisibilityToggle(windowID: "tools").accessibilityIdentifier("late-tools")
            }
        }
        .padding().frame(width: 390, height: 245)
        .task {
            let mode = ProcessInfo.processInfo.environment["STUDY_THEME"] ?? ""
            guard ["light", "dark"].contains(mode) else { exit(2) }
            NSApp.setActivationPolicy(.regular)
            NSApp.appearance = NSAppearance(named: mode == "dark" ? .darkAqua : .aqua)
            NSApp.activate(ignoringOtherApps: true)
            do {
                try await replay(mode)
                exit(0)
            } catch {
                FileHandle.standardError.write(Data("\(error)\n".utf8))
                exit(1)
            }
        }
    }

    struct Failure: Error { let reason: String }
    func check(_ value: Bool, _ reason: String) throws {
        if !value { throw Failure(reason: reason) }
    }
    func read(_ node: AXUIElement, _ name: String) -> AnyObject? {
        var value: AnyObject?
        AXUIElementCopyAttributeValue(node, name as CFString, &value)
        return value
    }
    func control(_ id: String) throws -> AXUIElement {
        func find(_ node: AXUIElement) -> AXUIElement? {
            if read(node, "AXIdentifier") as? String == id { return node }
            if read(node, "AXRole") as? String == "AXMenuBar" { return nil }
            for child in read(node, "AXChildren") as? [AXUIElement] ?? [] {
                if let match = find(child) { return match }
            }
            return nil
        }
        guard let ref = find(AXUIElementCreateApplication(getpid())) else {
            throw Failure(reason: "Missing control \(id)")
        }
        return ref
    }
    func windows(_ id: String) -> [NSWindow] {
        NSApp.windows.filter { $0.identifier?.rawValue == id && ($0.isVisible || $0.isMiniaturized) }
    }
    func titleButton(_ id: String, _ kind: NSWindow.ButtonType) throws {
        guard let button = windows(id).first?.standardWindowButton(kind), button.isEnabled else {
            throw Failure(reason: "Missing title button on \(id)")
        }
        button.performClick(nil)
    }
    func panels() throws -> NSMenu {
        guard let menu = NSApp.mainMenu?.item(withTitle: "Panels")?.submenu else {
            throw Failure(reason: "Missing Panels menu")
        }
        return menu
    }
    func press(_ id: String) throws {
        let node = try control("late-" + id)
        try check(read(node, "AXEnabled") as? Bool == true, "Disabled button \(id)")
        try check(AXUIElementPerformAction(node, "AXPress" as CFString) == .success, "Press \(id) failed")
    }
    func choose(_ index: Int) throws {
        let menu = try panels()
        try check(menu.items.count == 2 && menu.items[index].isEnabled, "Disabled command")
        menu.performActionForItem(at: index)
    }
    func replay(_ mode: String) async throws {
        let wait = Duration.milliseconds(550)
        try await Task.sleep(for: wait)
        try check(windows("desk").isEmpty && windows("tools").isEmpty, "Unexpected launch windows")
        open(id: "desk")
        try await Task.sleep(for: wait)
        open(id: "tools")
        try await Task.sleep(for: wait)
        // Only these first two opens use openWindow. Subsequent shows use
        // the same two mounted buttons or the SwiftUI menu commands.
        ready = true
        var steps: [[String: Any]] = []
        var minimizedWindow: NSWindow?
        func sample(_ action: String, desk: String = "shown", tools: Bool = true) async throws {
            try await Task.sleep(for: wait)
            guard let key = NSApp.keyWindow, let content = key.contentView else {
                throw Failure(reason: "No key window at \(action)")
            }
            let dark = key.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
            try check(dark == (mode == "dark"), "Wrong appearance")
            // SwiftUI updates dynamically inserted commands during menu tracking.
            let menu = try panels()
            let timer = Timer(timeInterval: 0.12, repeats: false) { _ in
                MainActor.assumeIsolated {
                    NSApp.mainMenu?.item(withTitle: "Panels")?.submenu?.cancelTracking()
                }
            }
            RunLoop.main.add(timer, forMode: .eventTracking)
            menu.popUp(positioning: nil, at: NSPoint(x: 24, y: 24), in: content)
            timer.invalidate()
            try check(menu.items.count == 2, "Expected two commands at \(action)")
            var row: [String: Any] = ["action": action, "key": key.title, "scale": key.backingScaleFactor]
            for (i, id) in ["desk", "tools"].enumerated() {
                let state = i == 0 ? desk : (tools ? "shown" : "closed")
                let matches = windows(id)
                try check(matches.count == (state == "closed" ? 0 : 1), "Wrong count for \(id) at \(action)")
                if let w = matches.first {
                    try check(w.isVisible == (state == "shown") && w.isMiniaturized == (state == "minimized"),
                              "Wrong visibility for \(id) at \(action)")
                    if state == "minimized" { minimizedWindow = w }
                    if id == "desk" && action == "menu restore desk" {
                        try check(minimizedWindow === w, "Replaced minimized desk")
                        row["restoredSameWindow"] = true
                    }
                }
                let early = try control("early-" + id)
                let button = try control("late-" + id)
                let item = menu.items[i]
                let expected = (state == "shown" ? "Hide " : "Show ") + (i == 0 ? "Writing Desk" : "Desk Tools")
                guard let label = read(button, "AXDescription") as? String,
                      let enabled = read(button, "AXEnabled") as? Bool,
                      let original = read(early, "AXDescription") as? String,
                      let initial = read(early, "AXEnabled") as? Bool else {
                    throw Failure(reason: "Incomplete metadata")
                }
                try check(enabled && item.isEnabled && label == expected && item.title == expected,
                          "Unexpected control at \(action) for \(id): \(label), \(item.title)")
                row[id] = ["state": state, "button": label, "enabled": enabled, "menu": item.title,
                           "menuEnabled": item.isEnabled, "earlyLabel": original, "earlyEnabled": initial] as [String: Any]
            }
            steps.append(row)
        }
        try await sample("insert controls")
        try press("tools")
        try await sample("button hide tools", tools: false)
        try choose(1)
        try await sample("menu show tools")
        try choose(1)
        try await sample("menu hide tools", tools: false)
        try press("tools")
        try await sample("button show tools")
        try press("desk")
        try await sample("button hide desk", desk: "closed")
        try choose(0)
        try await sample("menu show desk")
        try titleButton("desk", .miniaturizeButton)
        try await sample("minimize desk", desk: "minimized")
        try choose(0)
        try await sample("menu restore desk")
        try choose(0)
        try await sample("menu hide desk", desk: "closed")
        try press("desk")
        try await sample("button show desk")
        try titleButton("tools", .closeButton)
        try await sample("close tools", tools: false)
        try titleButton("desk", .closeButton)
        try await sample("close desk", desk: "closed", tools: false)
        try press("tools")
        try await sample("button reopen tools", desk: "closed")
        try choose(0)
        try await sample("menu reopen desk")
        let ws = NSWorkspace.shared
        let result: [String: Any] = [
            "appearance": mode, "os": ProcessInfo.processInfo.operatingSystemVersionString, "steps": steps,
            "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency
        ]
        let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
