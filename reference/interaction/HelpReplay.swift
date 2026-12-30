import AppKit
import ApplicationServices

private enum Failure: Error { case missing(String), obstructed, inactive, noAccess }

private func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &result)
    return result
}

private func text(_ node: AXUIElement, _ key: String) -> String {
    attr(node, key) as? String ?? ""
}

private func name(_ node: AXUIElement) -> String {
    let title = text(node, "AXTitle")
    return title.isEmpty ? text(node, "AXDescription") : title
}

private func frame(_ node: AXUIElement) throws -> CGRect {
    var point = CGPoint.zero, size = CGSize.zero
    guard let p = attr(node, "AXPosition"), let s = attr(node, "AXSize"),
          AXValueGetValue(p as! AXValue, .cgPoint, &point), AXValueGetValue(s as! AXValue, .cgSize, &size),
          size.width > 0, size.height > 0 else { throw Failure.missing(name(node)) }
    return CGRect(origin: point, size: size)
}

private func tree(_ node: AXUIElement) -> [AXUIElement] {
    [node] + (attr(node, "AXChildren") as? [AXUIElement] ?? []).flatMap(tree)
}

private func wait(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

private func replay(_ path: String, _ host: String, _ out: URL) throws {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: path)
    if host == "glassloom-touch" { process.arguments = ["--touch"] }
    if host == "glassloom-covered" { process.arguments = ["--covered-help"] }
    process.environment = ProcessInfo.processInfo.environment.merging(["GLASS_TRACE_FIXTURE": "1"]) { _, value in value }
    let log = out.appendingPathComponent(host + ".log")
    FileManager.default.createFile(atPath: log.path, contents: nil)
    process.standardOutput = try FileHandle(forWritingTo: log)
    try process.run()
    defer { if process.isRunning { process.terminate() }; process.waitUntilExit() }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    func active() -> Bool { process.isRunning && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
    func controls() -> [AXUIElement] {
        (attr(app, "AXWindows") as? [AXUIElement] ?? []).flatMap(tree).filter {
            text($0, "AXRole") == "AXButton" && ["Calendar help", "Done"].contains(name($0))
        }
    }
    for _ in 0..<80 {
        wait(0.1)
        if active(), controls().count == 1 { break }
    }
    func probe(_ p: CGPoint, local: Bool = false) throws -> [String] {
        var hit: AXUIElement?
        var owner: pid_t = -1
        AXUIElementCopyElementAtPosition(local ? app : AXUIElementCreateSystemWide(), Float(p.x), Float(p.y), &hit)
        guard let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid
        else { throw Failure.obstructed }
        return [text(hit, "AXRole"), name(hit)]
    }
    func step(_ action: String, _ target: String = "Calendar help", leading: Bool = false) throws -> [String: Any] {
        guard active() else { throw Failure.inactive }
        var pointer: [String]?
        var rowX: CGFloat?
        if action == "escape" {
            for down in [true, false] {
                CGEvent(keyboardEventSource: nil, virtualKey: 53, keyDown: down)!.post(tap: .cghidEventTap)
                wait(0.04)
            }
        } else if action != "start" {
            guard let button = controls().first(where: { name($0) == target }) else { throw Failure.missing(target) }
            if action == "press" {
                guard AXUIElementPerformAction(button, kAXPressAction as CFString) == .success
                else { throw Failure.missing("AXPress") }
            } else {
                let f = try frame(button)
                // Exercise the label and padding separately. Only post to
                // a point the system identifies as the intended button.
                let x = target == "Done" ? f.minX + 0.75 * f.width : (leading ? f.minX + 3 : f.midX)
                let p = CGPoint(x: x, y: f.midY)
                rowX = x - f.minX
                pointer = try probe(p)
                guard pointer == ["AXButton", target] else { throw Failure.obstructed }
                for type in [CGEventType.leftMouseDown, .leftMouseUp] {
                    let e = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: p, mouseButton: .left)!
                    e.setIntegerValueField(.mouseEventClickState, value: 1)
                    e.post(tap: .cghidEventTap)
                    wait(0.05)
                }
            }
        }
        wait(0.36)
        guard active(), let focus = attr(app, "AXFocusedUIElement") else { throw Failure.inactive }
        let focused = focus as! AXUIElement
        var row: [String: Any] = ["step": action + (target == "Done" ? "-done" : ""),
                                  "focus": [text(focused, "AXRole"), name(focused)]]
        let trace = try String(contentsOf: log, encoding: .utf8)
        row["activations"] = trace.split(separator: "\n").filter { $0 == "Calendar help" }.count
        row["hit"] = pointer
        row["hitX"] = rowX
        for button in controls() {
            let f = try frame(button)
            guard attr(button, "AXEnabled") as? Bool == true, row[name(button)] == nil
            else { throw Failure.missing(name(button)) }
            if name(button) == "Calendar help", host == "glassloom-covered" {
                row["leading"] = try probe(CGPoint(x: f.minX + 3, y: f.midY))
                row["trailing"] = try probe(CGPoint(x: f.maxX - 3, y: f.midY))
            } else if name(button) == "Calendar help" {
                row["helpCenter"] = try probe(CGPoint(x: f.midX, y: f.midY))
                // Probe the four cardinal edges without sending clicks outside the control.
                for inset: CGFloat in [1, -1] {
                    let points = [CGPoint(x: f.minX + inset, y: f.midY), CGPoint(x: f.maxX - inset, y: f.midY),
                                  CGPoint(x: f.midX, y: f.minY + inset), CGPoint(x: f.midX, y: f.maxY - inset)]
                    row[inset > 0 ? "inside" : "outside"] = try points.map {
                        try probe($0, local: true) == ["AXButton", "Calendar help"]
                    }
                }
            }
            if name(button) == "Done" {
                row["doneCenterInApp"] = try probe(CGPoint(x: f.midX, y: f.midY), local: true)
            }
            row[name(button)] = [f.minX, f.minY, f.width, f.height]
        }
        // The backdrop must still hide a sibling even though the opener is exposed.
        if host != "swiftui" {
            let siblings = (attr(app, "AXWindows") as? [AXUIElement] ?? []).flatMap(tree)
            guard let sibling = siblings.first(where: { name($0) == "Desktop" })
            else { throw Failure.missing("Desktop") }
            let f = try frame(sibling)
            row["siblingHit"] = try probe(CGPoint(x: f.midX, y: f.midY), local: true)
        }
        print(host, row)
        return row
    }
    let rows: [[String: Any]]
    if host == "glassloom-covered" {
        rows = try [step("start"), step("press"), step("press", "Done")]
    } else {
        rows = try [step("start"), step("press"), step("press"), step("press", "Done"),
                    step("click"), step("escape"), step("click", leading: true),
                    step("click", "Done"), step("click"), step("click")]
    }
    try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
        .write(to: out.appendingPathComponent(host + ".json"))
}

private func run() throws {
    let args = CommandLine.arguments
    guard args.count == 4, AXIsProcessTrusted(), CGPreflightPostEventAccess() else { throw Failure.noAccess }
    let out = URL(fileURLWithPath: args[3])
    try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
    try replay(args[1], "swiftui", out)
    try replay(args[2], "glassloom", out)
    try replay(args[2], "glassloom-touch", out)
    try replay(args[2], "glassloom-covered", out)
}

do { try run() }
catch { print(error); exit(1) }
