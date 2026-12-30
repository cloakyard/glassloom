import AppKit
import ApplicationServices

private struct Failure: Error {
    let reason: String
    init(_ reason: String) { self.reason = reason }
}

private func wait(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

private func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &result)
    return result
}

private func role(_ node: AXUIElement) -> String { attr(node, "AXRole") as? String ?? "" }

private func name(_ node: AXUIElement) -> String {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { attr(node, $0) as? String }
        .first { !$0.isEmpty } ?? ""
}

private func frame(_ node: AXUIElement) -> CGRect {
    guard let p = attr(node, "AXPosition"), let s = attr(node, "AXSize") else { return .zero }
    var point = CGPoint.zero, size = CGSize.zero
    guard AXValueGetValue(p as! AXValue, .cgPoint, &point), AXValueGetValue(s as! AXValue, .cgSize, &size)
    else { return .zero }
    return CGRect(origin: point, size: size)
}

private func rect(_ node: AXUIElement) -> [Double] {
    let f = frame(node)
    return [f.minX, f.minY, f.width, f.height]
}

private func tree(_ node: AXUIElement) -> [AXUIElement] {
    [node] + (attr(node, "AXChildren") as? [AXUIElement] ?? []).flatMap(tree)
}

// Always resolve the destination relative to one of our own processes. A
// hidden item on a notched display or another window under the point must
// abort the run before any input can reach an unrelated application.
private struct Host {
    let process: Process
    var pid: pid_t { process.processIdentifier }
    var app: AXUIElement { AXUIElementCreateApplication(pid) }
    var front: Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
    var windows: [AXUIElement] { attr(app, "AXWindows") as? [AXUIElement] ?? [] }
    var extras: [AXUIElement] {
        guard let menu = attr(app, "AXExtrasMenuBar") else { return [] }
        return tree(menu as! AXUIElement)
    }
    var item: AXUIElement? { extras.first { role($0) == "AXMenuBarItem" && name($0) == "Capture" } }

    init(_ path: String, _ args: [String], _ out: URL, _ kind: String) throws {
        process = Process()
        process.executableURL = URL(fileURLWithPath: path)
        process.arguments = args
        process.environment = ProcessInfo.processInfo.environment.merging([
            "GLASS_LIGHTBOX_REPORT": out.appendingPathComponent("actions.tsv").path
        ]) { _, new in new }
        let log = out.appendingPathComponent("\(kind).log")
        FileManager.default.createFile(atPath: log.path, contents: nil)
        process.standardOutput = try FileHandle(forWritingTo: log)
        try process.run()
    }

    func stop() {
        if process.isRunning { process.terminate() }
        process.waitUntilExit()
        wait(0.25)
    }

    func click(_ node: AXUIElement?, right: Bool = false) throws {
        guard let node, !frame(node).isEmpty else { throw Failure("Missing target") }
        let p = CGPoint(x: frame(node).midX, y: frame(node).midY)
        var hit: AXUIElement?
        var owner: pid_t = -1
        AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(p.x), Float(p.y), &hit)
        guard process.isRunning, let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
              role(node) != "AXMenuBarItem" || CFEqual(node, hit)
        else { throw Failure("Pointer target obstructed") }
        let types: [CGEventType] = right ? [.rightMouseDown, .rightMouseUp] : [.leftMouseDown, .leftMouseUp]
        for type in types {
            let e = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: p,
                            mouseButton: right ? .right : .left)!
            e.flags = []
            e.setIntegerValueField(.mouseEventClickState, value: 1)
            e.post(tap: .cghidEventTap)
            wait(0.05)
        }
    }

    func key(_ code: CGKeyCode, direct: Bool) throws {
        guard process.isRunning, direct || front else { throw Failure("Inactive keyboard destination") }
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down)!
            e.flags = []
            if direct { e.postToPid(pid) }
            else { e.post(tap: .cghidEventTap) }
            wait(0.04)
        }
    }
}

private func replay(_ kind: String, _ host: Host, _ peer: Host, _ out: URL) throws {
    let native = kind != "glassloom"
    for _ in 0..<80 {
        wait(0.10)
        if host.item != nil && (!host.windows.isEmpty || native) { break }
    }
    guard host.item != nil else { throw Failure("No visible status item for \(kind)") }
    var steps = [[String: Any]]()
    func record(_ step: String, _ action: String) throws {
        print(kind, step, action)
        fflush(stdout)
        switch action {
        case "click": try host.click(host.item)
        case "right": try host.click(host.item, right: true)
        case "peer": try peer.click(peer.windows.first { name($0) == "Reference" })
        case "escape": try host.key(53, direct: native || !host.front)
        case "down": try host.key(125, direct: native)
        case "enter": try host.key(36, direct: native)
        case "tab": try host.key(48, direct: native || !host.front)
        case "v": try host.key(9, direct: native)
        case "space": try host.key(49, direct: false)
        case "cycle": try host.click(host.windows.flatMap(tree).first { name($0) == "Next device" })
        case "done": try host.click(host.windows.flatMap(tree).first { name($0) == "Done" })
        default: throw Failure("Unknown action")
        }
        wait(0.40)
        guard host.process.isRunning, let item = host.item else { throw Failure("Lost status item") }
        let nodes = host.extras + host.windows.flatMap(tree)
        var row: [String: Any] = ["step": step, "input": action, "status": rect(item),
            "front": host.front ? "owner" : peer.front ? "peer" : "other"]
        if let focus = attr(host.app, "AXFocusedUIElement") {
            let el = focus as! AXUIElement
            row["focus"] = [role(el), name(el)]
        }
        if native {
            if let window = host.windows.first { row["window"] = rect(window) }
        } else {
            for window in host.windows {
                let key = name(window) == "Lightbox" ? "window" : "detached"
                guard row[key] == nil else { throw Failure("Duplicate window") }
                row[key] = rect(window)
            }
        }
        if let menu = nodes.first(where: { role($0) == "AXMenu" && !frame($0).isEmpty }) {
            row["menu"] = rect(menu)
            let items = tree(menu).filter { role($0) == "AXMenuItem" }
            row["commands"] = items.map { name($0) }
            row["enabled"] = items.map { attr($0, "AXEnabled") as? Bool ?? false }
            row["selected"] = items.filter { attr($0, "AXSelected") as? Bool == true }.map(name)
        }
        for el in nodes where role(el) == "AXButton" && ["Capture", "Next device", "Done"].contains(name(el)) {
            row[name(el)] = rect(el)
        }
        steps.append(row)
        try JSONSerialization.data(withJSONObject: steps, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("\(kind).json"))
    }
    wait(0.75)
    try record("initial", "peer")
    if kind != "panel" {
        try record("menu", "click")
        try record("skip", "down")
        try record("cancel", "escape")
        try record("again", "click")
        try record("scan", "down")
        try record("import", "enter")
        try record("toggle", "click")
        try record("close", "click")
    }
    if !native {
        try record("right-menu", "right")
        try record("deactivate-menu", "peer")
        try record("return-menu", "click")
        try record("leave-menu", "escape")
        try record("panel-mode", "v")
        try record("active-panel", "click")
        try record("active-cancel", "escape")
        try record("inline-panel", "space")
        try record("inline-advance", "tab")
        try record("inline-wrap", "tab")
        try record("inline-cancel", "escape")
        try record("switch", "peer")
    }
    if kind != "menu" {
        try record("panel", "click")
        try record("advance", "tab")
        if !native { try record("wrap", "tab") }
        try record("cancel-panel", "escape")
        try record("reopen", "click")
        if !native { try record("refreshed", "cycle") }
        try record("done", "done")
        try record("toggle-panel", "click")
        try record("close-panel", "click")
        try record("outside", "click")
        try record("deactivate-panel", "peer")
    }
}

private func run() throws {
    let args = CommandLine.arguments
    guard args.count == 4, AXIsProcessTrusted(), CGPreflightPostEventAccess() else {
        throw Failure("Pass reference, Lightbox and a new report directory. Requires Accessibility access.")
    }
    let out = URL(fileURLWithPath: args[3])
    try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
    let peer = try Host(args[1], ["peer"], out, "peer")
    defer { peer.stop() }
    for kind in ["menu", "panel", "glassloom"] {
        let host = try Host(kind == "glassloom" ? args[2] : args[1], [kind], out, kind)
        defer { host.stop() }
        try replay(kind, host, peer, out)
    }
}

do { try run() }
catch { print(error); exit(1) }
