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

private func guide(_ app: AXUIElement, _ pid: pid_t, _ host: String, _ log: URL,
                   _ active: () -> Bool) throws -> [String: Any] {
    let label = "Field notes"
    func control() -> AXUIElement? {
        (attr(app, "AXWindows") as? [AXUIElement] ?? []).flatMap(tree).first { name($0) == label }
    }
    for _ in 0..<80 {
        wait(0.1)
        if active(), control() != nil { break }
    }
    guard active(), let window = (attr(app, "AXWindows") as? [AXUIElement])?.first
        else { throw Failure.inactive }
    // Keep the test away from system banners and other centered windows.
    var origin = CGPoint(x: 68, y: 112)
    AXUIElementSetAttributeValue(window, "AXPosition" as CFString, AXValueCreate(.cgPoint, &origin)!)
    wait(0.4)
    guard let field = control() else { throw Failure.missing(label) }
    let bounds = try frame(field)
    let center = CGPoint(x: bounds.midX, y: bounds.midY)
    let role = text(field, "AXRole")
    func pointCheck() throws {
        var hit: AXUIElement?
        var owner: pid_t = -1
        AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(center.x), Float(center.y), &hit)
        guard active(), let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
              text(hit, "AXRole") == role, name(hit) == label else { throw Failure.obstructed }
    }
    func mouse(_ kind: CGEventType) {
        let e = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: center, mouseButton: .left)!
        e.setIntegerValueField(.mouseEventClickState, value: 1)
        e.post(tap: .cghidEventTap)
        wait(0.16)
    }
    func key(_ key: CGKeyCode) throws {
        guard active() else { throw Failure.inactive }
        for down in [true, false] {
            CGEvent(keyboardEventSource: nil, virtualKey: key, keyDown: down)!.postToPid(pid)
            wait(0.09)
        }
    }
    var steps: [[String: Any]] = []
    func record(_ step: String) throws {
        guard active(), let target = control(), try frame(target) == bounds,
              text(target, "AXRole") == role else { throw Failure.missing(step) }
        let trace = try String(contentsOf: log, encoding: .utf8).split(separator: "\n")
        let url = (attr(target, "AXURL") as? URL)?.absoluteString
        steps.append(["step": step, "enabled": attr(target, "AXEnabled") as? Bool as Any,
                      "url": url ?? "", "opens": trace.filter { $0.hasPrefix("link opened ") }.count,
                      "samples": trace.filter { $0.hasPrefix("link sample ") }.count])
    }
    func press() throws {
        guard let target = control(), AXUIElementPerformAction(target, kAXPressAction as CFString) == .success
        else { throw Failure.missing("AXPress") }
        wait(0.18)
    }
    func click(_ step: String, _ changes: [(CGKeyCode, String)] = [], ax: Bool = false) throws {
        try pointCheck()
        mouse(.leftMouseDown)
        do {
            defer { mouse(.leftMouseUp) }
            for (code, name) in changes {
                try key(code)
                try record(name)
            }
            if ax { try press(); try record("press-during-hold") }
            try pointCheck()
        }
        try record(step)
    }
    try pointCheck()
    try record("start")
    // The SwiftUI destination is inspected only. Every request below goes
    // through the locally intercepted Glassloom example.
    if host != "guide-swiftui" {
        try click("changed-release", [(26, "second")])       // 7
        try click("second-click")
        try click("restored-release", [(18, "first"), (26, "restored")]) // 1, 7
        try click("enabled-release", [(28, "disabled"), (26, "enabled")]) // 8, 7
        try click("repaint-release", [(26, "repaint")])
        try click("press-release", ax: true)
        try key(18)
        try press()
        try record("first-press")
        // Keyboard Navigation may be off. Focus just our own target.
        guard let target = control(),
              AXUIElementSetAttributeValue(target, "AXFocused" as CFString, kCFBooleanTrue) == .success
        else { throw Failure.missing("AXFocused") }
        wait(0.2)
        guard attr(target, "AXFocused") as? Bool == true else { throw Failure.missing("keyboard focus") }
        func space(_ down: Bool, repeating: Bool = false) {
            let event = CGEvent(keyboardEventSource: nil, virtualKey: 49, keyDown: down)!
            event.setIntegerValueField(.keyboardEventAutorepeat, value: repeating ? 1 : 0)
            event.postToPid(pid)
            wait(0.15)
        }
        space(true)
        try record("space")
        space(true, repeating: true)
        try record("repeat")
        try key(26)
        space(true, repeating: true)
        space(false)
        try record("replaced-repeat")
        try key(49)
        try record("fresh-space")
    }
    return ["name": label, "role": role, "size": [bounds.width, bounds.height], "steps": steps]
}

private func nested(_ app: AXUIElement, _ pid: pid_t, _ host: String, _ log: URL,
                    _ active: () -> Bool) throws -> [[String: Any]] {
    let names = ["Calendar help", "Session help", "Done", "Back"]
    func controls() -> [AXUIElement] {
        (attr(app, "AXWindows") as? [AXUIElement] ?? []).flatMap(tree).filter {
            text($0, "AXRole") == "AXButton" && names.contains(name($0))
        }
    }
    for _ in 0..<80 {
        wait(0.1)
        if active(), controls().count == 1 { break }
    }
    guard active(), let window = (attr(app, "AXWindows") as? [AXUIElement])?.first
        else { throw Failure.inactive }
    var origin = CGPoint(x: 68, y: 112)
    AXUIElementSetAttributeValue(window, "AXPosition" as CFString, AXValueCreate(.cgPoint, &origin)!)
    var rows = [[String: Any]]()
    func sample(_ step: String) throws {
        wait(0.4)
        guard active(), let focused = attr(app, "AXFocusedUIElement") else { throw Failure.inactive }
        let focus = focused as! AXUIElement
        var visible = [String: [CGFloat]]()
        for item in controls() {
            let rect = try frame(item)
            guard attr(item, "AXEnabled") as? Bool == true, visible[name(item)] == nil else {
                throw Failure.missing(name(item))
            }
            visible[name(item)] = [rect.width, rect.height]
        }
        let trace = try String(contentsOf: log, encoding: .utf8).split(separator: "\n")
        let row: [String: Any] = [
            "step": step, "focus": [text(focus, "AXRole"), name(focus)], "buttons": visible,
            "outer": trace.filter { $0 == "Calendar help" }.count,
            "inner": trace.filter { $0 == "Session help" }.count,
        ]
        rows.append(row)
        print(host, row)
    }
    func press(_ label: String) throws {
        guard active(), let target = controls().first(where: { name($0) == label }),
              AXUIElementPerformAction(target, kAXPressAction as CFString) == .success
        else { throw Failure.missing(label) }
        try sample("AXPress " + label)
    }
    func click(_ label: String) throws {
        guard let target = controls().first(where: { name($0) == label }) else {
            throw Failure.missing(label)
        }
        let frame = try frame(target)
        let point = CGPoint(x: frame.midX, y: frame.midY)
        var hit: AXUIElement?
        var owner: pid_t = -1
        AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(),
                                         Float(point.x), Float(point.y), &hit)
        guard active(), let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
              name(hit) == label else { throw Failure.obstructed }
        for type in [CGEventType.leftMouseDown, .leftMouseUp] {
            let event = CGEvent(mouseEventSource: nil, mouseType: type,
                                mouseCursorPosition: point, mouseButton: .left)!
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            event.post(tap: .cghidEventTap)
            wait(0.05)
        }
        try sample("click " + label)
    }
    func key(_ name: String, _ code: CGKeyCode, shift: Bool = false) throws {
        guard active() else { throw Failure.inactive }
        for down in [true, false] {
            let event = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
            event.flags = shift ? .maskShift : []
            event.postToPid(pid)
            wait(0.04)
        }
        try sample(name)
    }
    try sample("start")
    try click("Calendar help")
    try key("Escape", 53)
    try click("Calendar help")
    try click("Session help")
    // Keep the key down across focus return. A repeat is still part of
    // the same press, even though the parent now owns keyboard focus.
    func escape(_ down: Bool, repeating: Bool = false) throws {
        guard active() else { throw Failure.inactive }
        let event = CGEvent(keyboardEventSource: nil, virtualKey: 53, keyDown: down)!
        event.flags = []
        event.setIntegerValueField(.keyboardEventAutorepeat, value: repeating ? 1 : 0)
        event.postToPid(pid)
        wait(0.04)
    }
    try escape(true)
    try sample("Escape")
    try escape(true, repeating: true)
    try escape(false)
    try sample("held Escape")
    try key("Escape", 53)
    if controls().contains(where: { name($0) == "Back" }) { try press("Back") }
    if controls().contains(where: { name($0) == "Done" }) { try press("Done") }
    try press("Calendar help")
    try press("Session help")
    try press("Back")
    try press("Done")
    if host != "nested-swiftui" {
        try key("Space", 49)
        try key("Tab", 48)
        try key("Shift-Tab", 48, shift: true)
        try key("Space", 49)
        try key("Tab", 48)
        try key("Space", 49)
        try key("Tab", 48)
        try key("Space", 49)
    }
    return rows
}

private func replay(_ path: String, _ host: String, _ out: URL) throws {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: path)
    if host.hasPrefix("nested-") {
        process.arguments = ["--nested-help"] + (host == "nested-touch" ? ["--touch"] : [])
    }
    if host == "glassloom-touch" { process.arguments = ["--touch"] }
    if host == "glassloom-covered" { process.arguments = ["--covered-help"] }
    if host == "guide-link" { process.arguments = ["--links"] }
    if host == "guide-desktop" { process.arguments = ["--links", "--guide"] }
    if host == "guide-touch" { process.arguments = ["--links", "--guide", "--touch"] }
    process.environment = ProcessInfo.processInfo.environment.merging(["GLASS_TRACE_FIXTURE": "1"]) { _, value in value }
    let log = out.appendingPathComponent(host + ".log")
    FileManager.default.createFile(atPath: log.path, contents: nil)
    process.standardOutput = try FileHandle(forWritingTo: log)
    try process.run()
    defer { if process.isRunning { process.terminate() }; process.waitUntilExit() }
    let pid = process.processIdentifier
    let app = AXUIElementCreateApplication(pid)
    func active() -> Bool { process.isRunning && NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
    if host.hasPrefix("nested-") {
        let report = try nested(app, pid, host, log, active)
        let lines = try report.map {
            String(decoding: try JSONSerialization.data(withJSONObject: $0, options: [.sortedKeys]),
                   as: UTF8.self)
        }
        let json = "[\n  " + lines.joined(separator: ",\n  ") + "\n]\n"
        try json.write(to: out.appendingPathComponent(host + ".json"), atomically: true, encoding: .utf8)
        return
    }
    if host.hasPrefix("guide-") {
        let report = try guide(app, pid, host, log, active)
        try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent(host + ".json"))
        return
    }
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
                let event = CGEvent(keyboardEventSource: nil, virtualKey: 53, keyDown: down)!
                event.flags = []
                event.postToPid(pid)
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
    guard (args.count == 4 || (args.count == 5 && ["--guides", "--nested"].contains(args[4]))), AXIsProcessTrusted(), CGPreflightPostEventAccess() else { throw Failure.noAccess }
    let out = URL(fileURLWithPath: args[3])
    try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
    if args.count == 5 && args[4] == "--nested" {
        try replay(args[1], "nested-swiftui", out)
        try replay(args[2], "nested-desktop", out)
        try replay(args[2], "nested-touch", out)
        return
    }
    if args.count == 5 {
        try replay(args[1], "guide-swiftui", out)
        for host in ["guide-link", "guide-desktop", "guide-touch"] {
            try replay(args[2], host, out)
        }
        return
    }
    try replay(args[1], "swiftui", out)
    try replay(args[2], "glassloom", out)
    try replay(args[2], "glassloom-touch", out)
    try replay(args[2], "glassloom-covered", out)
}

do { try run() }
catch { print(error); exit(1) }
