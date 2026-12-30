import AppKit
import ApplicationServices

struct Failure: Error {
    let reason: String
    init(_ reason: String) { self.reason = reason }
}

func wait(_ seconds: Double) {
    RunLoop.current.run(until: Date(timeIntervalSinceNow: seconds))
}

func attr(_ node: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    AXUIElementCopyAttributeValue(node, key as CFString, &result)
    return result
}

func role(_ node: AXUIElement) -> String { attr(node, "AXRole") as? String ?? "" }

func name(_ node: AXUIElement) -> String {
    [kAXTitleAttribute, kAXDescriptionAttribute].compactMap { attr(node, $0) as? String }
        .first { !$0.isEmpty } ?? ""
}

func frame(_ node: AXUIElement) -> CGRect {
    guard let p = attr(node, "AXPosition"), let s = attr(node, "AXSize") else { return .zero }
    var point = CGPoint.zero, size = CGSize.zero
    guard AXValueGetValue(p as! AXValue, .cgPoint, &point), AXValueGetValue(s as! AXValue, .cgSize, &size)
    else { return .zero }
    return CGRect(origin: point, size: size)
}

func rect(_ node: AXUIElement) -> [Double] {
    let f = frame(node)
    return [f.minX, f.minY, f.width, f.height]
}

func tree(_ node: AXUIElement) -> [AXUIElement] {
    [node] + (attr(node, "AXChildren") as? [AXUIElement] ?? []).flatMap(tree)
}

// Always resolve the destination relative to one of our own processes. A
// hidden item on a notched display or another window under the point must
// abort the run before any input can reach an unrelated application.
struct Host {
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
            "GLASS_LIGHTBOX_REPORT": out.appendingPathComponent(kind == "panel-owner" ? "panel-owner.tsv" : "actions.tsv").path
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

    func checkedPoint(_ node: AXUIElement?, titleBar: Bool = false) throws -> CGPoint {
        guard let node, !frame(node).isEmpty else { throw Failure("Missing target") }
        let bounds = frame(node)
        let p = CGPoint(x: bounds.midX, y: titleBar ? bounds.minY + 14 : bounds.midY)
        var hit: AXUIElement?
        var owner: pid_t = -1
        AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(p.x), Float(p.y), &hit)
        guard process.isRunning, let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid,
              role(node) != "AXMenuBarItem" || CFEqual(node, hit)
        else { throw Failure("Pointer target obstructed \(role(node)) at \(p) for \(pid) hit \(owner)") }
        return p
    }

    func bringForward() throws {
        guard let app = NSRunningApplication(processIdentifier: pid),
              front || app.activate(options: []) else { throw Failure("Host unavailable") }
        for _ in 0..<20 where !front { wait(0.05) }
        guard front else { throw Failure("Inactive host") }
        wait(0.25)
    }

    func activatePeer() throws {
        guard let window = windows.first(where: { name($0) == "Reference" })
        else { throw Failure("Missing peer window") }
        if !front {
            _ = NSRunningApplication(processIdentifier: pid)?.activate(options: [])
            AXUIElementPerformAction(window, kAXRaiseAction as CFString)
            wait(0.35)
        }
        try click(window)
    }

    func click(_ node: AXUIElement?, right: Bool = false, titleBar: Bool = false) throws {
        let p = try checkedPoint(node, titleBar: titleBar)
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
