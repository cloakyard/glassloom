// Compile twice into a private directory, once as the driver and once as the
// destination. Only the driver uses Accessibility. Neither has a send action.
import AppKit
import ApplicationServices

#if LOCAL_DRAFT
final class Draft: NSObject {
    let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
    let kind = CommandLine.arguments[2]
    let field = NSTextField(string: CommandLine.arguments[3])
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 125),
                          styleMask: [.titled], backing: .buffered, defer: false)

    func show() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        app.finishLaunching()
        window.title = "Glassloom Local Draft"
        field.frame = NSRect(x: 18, y: 72, width: 524, height: 26)
        window.contentView!.addSubview(field)
        for (i, title) in ["Discard", "Keep"].enumerated() {
            let button = NSButton(title: title, target: self, action: #selector(finish(_:)))
            button.frame = NSRect(x: 320 + i * 110, y: 14, width: 106, height: 32)
            window.contentView!.addSubview(button)
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate()
        DispatchQueue.main.asyncAfter(deadline: .now() + 12) { NSApp.terminate(nil) }
        app.run()
    }

    @objc func finish(_ sender: NSButton) {
        let keep = sender.title == "Keep"
        let receipt = ["kind": kind, "action": sender.title, "saved": keep ? field.stringValue : ""]
        let file = folder.appendingPathComponent("receipt-" + UUID().uuidString + ".json")
        do {
            try JSONSerialization.data(withJSONObject: receipt).write(to: file, options: .atomic)
        } catch {
            NSLog("Draft receipt failed: %@", error.localizedDescription)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { NSApp.terminate(nil) }
    }
}
Draft().show()
#else
private enum Failure: Error { case missing(String), inactive, noAccess, mismatch(String) }

private func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var value: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &value)
    return value
}

private func text(_ node: AXUIElement, _ key: String) -> String {
    attr(node, key) as? String ?? ""
}

private func elements(_ root: AXUIElement) -> [AXUIElement] {
    [root] + (attr(root, "AXChildren") as? [AXUIElement] ?? []).flatMap(elements)
}

private func nodes(_ app: AXUIElement) -> [AXUIElement] {
    (attr(app, "AXWindows") as? [AXUIElement] ?? []).flatMap(elements)
}

private func button(_ tree: [AXUIElement], _ title: String) -> AXUIElement? {
    tree.first { text($0, "AXRole") == "AXButton" &&
        (text($0, "AXTitle") == title || text($0, "AXDescription") == title) }
}

private func press(_ element: AXUIElement?, _ title: String) throws {
    guard let element, AXUIElementPerformAction(element, kAXPressAction as CFString) == .success
    else { throw Failure.missing(title) }
}

private func wait(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

private func until(_ label: String, _ ready: () -> Bool) throws {
    for _ in 0..<100 {
        if ready() { return }
        wait(0.06)
    }
    throw Failure.missing(label)
}

private func box(_ node: AXUIElement?) throws -> CGRect {
    guard let node, let origin = attr(node, "AXPosition"),
          let size = attr(node, "AXSize") else { throw Failure.missing("bounds") }
    var point = CGPoint.zero
    var dimensions = CGSize.zero
    guard AXValueGetValue(origin as! AXValue, .cgPoint, &point), AXValueGetValue(size as! AXValue, .cgSize, &dimensions),
          dimensions.width > 0, dimensions.height > 0 else { throw Failure.missing("geometry") }
    return CGRect(origin: point, size: dimensions)
}

// AX coordinates describe the interactive popover. Core Animation can
// composite the visual reveal independently of these accessibility bounds.
private func measure(_ opener: CGRect, _ app: AXUIElement) throws -> [String: CGFloat] {
    var frames: [CGRect] = []
    for i in 0..<13 {
        if i > 0 { wait(1.0 / 24) }
        frames.append(try box(nodes(app).first { text($0, "AXRole") == "AXPopover" }))
    }
    let final = frames.last!
    let drift = frames.map { max(abs($0.midX - final.midX), abs($0.minY - final.minY)) }
    return ["width": opener.width, "height": opener.height, "panelWidth": final.width,
            "dx": final.midX - opener.midX, "dy": final.minY - opener.maxY,
            "samples": CGFloat(frames.count), "maxAnchorDrift": drift.max()!]
}

private func reference(_ dir: URL, link: Bool) throws -> [String: CGFloat] {
    let process = Process()
    process.executableURL = dir.appendingPathComponent("Reference")
    process.arguments = link ? ["--link"] : []
    try process.run()
    defer { if process.isRunning { process.terminate() }; process.waitUntilExit() }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    func front() -> Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
    func popover() -> AXUIElement? { nodes(app).first { text($0, "AXRole") == "AXPopover" } }
    try until("SwiftUI ShareLink") { front() && button(nodes(app), "Share") != nil }
    let opener = button(nodes(app), "Share")
    let bounds = try box(opener)
    try press(opener, "SwiftUI ShareLink")
    try until("SwiftUI popover") { popover() != nil }
    let geometry = try measure(bounds, app)
    guard front() else { throw Failure.inactive }
    try escape(pid)
    try until("SwiftUI dismissal") {
        front() && popover() == nil && button(nodes(app), "Share") != nil
    }
    return geometry
}

private func escape(_ pid: pid_t) throws {
    // The system popover handles Escape through its event monitor.
    guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { throw Failure.inactive }
    for down in [true, false] {
        CGEvent(keyboardEventSource: nil, virtualKey: 53, keyDown: down)!.post(tap: .cghidEventTap)
        wait(0.04)
    }
}

private func run(_ dir: URL, system: Bool) throws {
    guard AXIsProcessTrusted() else { throw Failure.noAccess }
    let process = Process()
    process.executableURL = dir.appendingPathComponent(system ? "SystemPostcard" : "LocalPostcard")
    process.environment = ["GLASS_POSTCARD_TRACE": "1", "HOME": NSHomeDirectory(),
                           "GLASS_DRAFT_DIR": dir.path]
    let log = dir.appendingPathComponent("postcard.log")
    try Data().write(to: log)
    process.standardOutput = try FileHandle(forWritingTo: log)
    try process.run()
    defer { if process.isRunning { process.terminate() }; process.waitUntilExit() }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    func front() -> NSRunningApplication? { NSWorkspace.shared.frontmostApplication }
    func active() -> Bool { process.isRunning && front()?.processIdentifier == pid }
    func key(_ code: CGKeyCode) throws {
        guard active() else { throw Failure.inactive }
        for down in [true, false] {
            let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
            event.postToPid(pid)
            wait(0.04)
        }
    }
    func state() -> [String: Bool] {
        guard let share = button(nodes(app), "Share"),
              let focused = attr(share, "AXFocused") as? Bool,
              let enabled = attr(share, "AXEnabled") as? Bool else { return [:] }
        return ["focused": focused, "enabled": enabled]
    }
    func restored() -> Bool {
        active() && state() == ["focused": true, "enabled": true] &&
            !nodes(app).contains { text($0, "AXRole") == "AXPopover" }
    }
    func receipts() throws -> [URL] {
        try FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
            .filter { $0.lastPathComponent.hasPrefix("receipt-") }
    }
    func events() throws -> [String] {
        try String(contentsOf: log, encoding: .utf8).components(separatedBy: .newlines)
            .filter { $0.hasPrefix("postcard ") }
    }
    try until("focused opener", restored)
    var rows: [[String: Any]] = []
    let service = "Glassloom Local Draft"
    let plan = system ? [("text", "Escape"), ("URL", "Escape")] :
        [("text", "Escape"), ("text", "Discard"), ("text", "Keep"),
         ("URL", "Keep"), ("URL", "Escape"), ("URL", "Discard"), ("URL", "Keep")]
    for (kind, choice) in plan {
        let previous = try Set(receipts())
        let opener = try box(button(nodes(app), "Share"))
        try key(kind == "text" ? 17 : 37) // T, L
        try key(49) // Space must reopen the review without a focus repair.
        try until("review") { button(nodes(app), "Share…") != nil }
        wait(0.4)
        try press(button(nodes(app), "Share…"), "review action")
        func localService() -> AXUIElement? {
            guard let popover = nodes(app).first(where: { text($0, "AXRole") == "AXPopover" })
            else { return nil }
            return button(elements(popover), service)
        }
        try until("AppKit picker") {
            let visible = system ? nodes(app).contains { text($0, "AXRole") == "AXPopover" }
                                 : localService() != nil
            return visible && state()["enabled"] == false
        }
        // Never choose a proposed service. Only our exact local test row can
        // be pressed and only in the independently linked replay executable.
        guard !system || choice == "Escape" else { throw Failure.mismatch("system picker") }
        var row: [String: Any] = ["kind": kind, "choice": choice, "waiting": state()]
        if choice == "Escape" {
            if system {
                row["geometry"] = try measure(opener, app)
            }
            try escape(pid)
        } else {
            try press(localService(), service)
            try until("local receiver") {
                front()?.bundleURL?.standardizedFileURL.path == dir.appendingPathComponent("Draft.app").path
            }
            guard let receiver = front(), receiver.processIdentifier != pid,
                  receiver.bundleURL?.standardizedFileURL.path == dir.appendingPathComponent("Draft.app").path
            else { throw Failure.inactive }
            let target = AXUIElementCreateApplication(receiver.processIdentifier)
            try until("draft actions") { button(nodes(target), choice) != nil }
            guard let field = nodes(target).first(where: { text($0, "AXRole") == "AXTextField" })
            else { throw Failure.missing("draft") }
            row["received"] = text(field, "AXValue")
            try press(button(nodes(target), choice), choice)
            try until("draft exit") { receiver.isTerminated }
        }
        try until("focus return", restored)
        wait(0.15)
        let files = try Set(receipts()).subtracting(previous)
        guard files.count == (choice == "Escape" ? 0 : 1) else { throw Failure.mismatch("receipts") }
        if let file = files.first {
            row["receipt"] = try JSONSerialization.jsonObject(with: Data(contentsOf: file))
        }
        let replies = try events()
        guard replies.count == rows.count + 1 else { throw Failure.mismatch("completion count") }
        row["outcome"] = replies.last
        row["returned"] = state()
        row["active"] = active()
        rows.append(row)
    }
    try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        .write(to: dir.appendingPathComponent(system ? "system.json" : "picker.json"))
}

do {
    let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true).resolvingSymlinksInPath()
    guard AXIsProcessTrusted() else { throw Failure.noAccess }
    let workspace = NSWorkspace.shared
    let host: [String: Any] = [
        "scale": NSScreen.main?.backingScaleFactor ?? 0,
        "contrast": workspace.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
        "appearance": UserDefaults.standard.string(forKey: "AppleInterfaceStyle") ?? "Light",
        "system": ProcessInfo.processInfo.operatingSystemVersionString,
    ]
    try JSONSerialization.data(withJSONObject: host, options: [.prettyPrinted, .sortedKeys])
        .write(to: folder.appendingPathComponent("conditions.json"))
    let native = try ["text": reference(folder, link: false), "URL": reference(folder, link: true)]
    try JSONSerialization.data(withJSONObject: native, options: [.prettyPrinted, .sortedKeys])
        .write(to: folder.appendingPathComponent("native.json"))
    try run(folder, system: true)
    try run(folder, system: false)
} catch {
    fputs("Postcard picker check failed: \(error)\n", stderr)
    exit(1)
}
#endif
