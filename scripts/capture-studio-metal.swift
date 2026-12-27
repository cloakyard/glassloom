// Capture only a running Glass Studio window configured as in the Metal study.
// Uses the system pointer. Stop if the window moves or another window covers the target.
import AppKit
import CoreGraphics
import Foundation

struct Failure: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}

struct StudioWindow {
    let app: NSRunningApplication
    let id: CGWindowID
    let origin: CGPoint

    init() throws {
        let apps = NSRunningApplication.runningApplications(withBundleIdentifier: "com.cloakyard.glassloom.studio")
        guard apps.count == 1, let app = apps.first,
            let windows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]],
            let frame = windows.first(where: {
                ($0["kCGWindowOwnerPID"] as? Int32) == app.processIdentifier
                    && ($0["kCGWindowName"] as? String) == "Glass Studio — Glassloom 0.3"
            }),
            let id = frame["kCGWindowNumber"] as? CGWindowID,
            let bounds = frame["kCGWindowBounds"] as? [String: Double],
            bounds["Width"] == 980, bounds["Height"] == 672,
            let x = bounds["X"], let y = bounds["Y"]
        else { throw Failure("Expected one visible 980 × 672 pt Glass Studio 0.3 app window") }
        self.app = app
        self.id = id
        origin = CGPoint(x: x, y: y + 32)
    }

    func check() throws {
        let current = try StudioWindow()
        guard app.isActive, current.id == id, current.origin == origin else {
            throw Failure("Glass Studio lost focus or moved")
        }
    }

    func send(_ type: CGEventType, _ x: Int, _ y: Int) throws {
        if type != .leftMouseUp { try check() }
        let point = CGPoint(x: origin.x + CGFloat(x), y: origin.y + CGFloat(y))
        if type != .leftMouseUp {
            guard let primary = NSScreen.screens.first,
                NSWindow.windowNumber(at: CGPoint(x: point.x, y: primary.frame.maxY - point.y),
                                      belowWindowWithWindowNumber: 0) == Int(id)
            else { throw Failure("Glass Studio target is covered") }
        }
        guard let event = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: point,
                                  mouseButton: .left) else { throw Failure("Failed to construct mouse event") }
        event.setIntegerValueField(.mouseEventClickState, value: 1)
        event.post(tap: .cghidEventTap)
    }

    func capture(_ folder: URL, _ stage: String) throws {
        Thread.sleep(forTimeInterval: 0.7)
        try check()
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        process.arguments = ["-x", "-l\(id)", "-o", folder.appendingPathComponent(stage + ".png").path]
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw Failure("Capture failed at \(stage)") }
        try check()
    }

    func press(_ x: Int, _ y: Int, path: [(Int, Int)] = [], hold: URL? = nil) throws {
        try send(.mouseMoved, x, y)
        Thread.sleep(forTimeInterval: 0.08)
        try send(.leftMouseDown, x, y)
        var end = (x, y)
        defer { try? send(.leftMouseUp, end.0, end.1) }
        if let folder = hold { try capture(folder, "hold") }
        Thread.sleep(forTimeInterval: 0.1)
        for (px, py) in path {
            try send(.leftMouseDragged, px, py)
            end = (px, py)
            Thread.sleep(forTimeInterval: 0.15)
        }
    }

    func run(_ directory: URL) throws {
        let files = FileManager.default
        guard !files.fileExists(atPath: directory.path) else { throw Failure("Choose a new output directory") }
        guard let cursor = CGEvent(source: nil)?.location else { throw Failure("Cannot locate pointer") }
        defer { CGWarpMouseCursorPosition(cursor) }
        app.activate(options: [])
        Thread.sleep(forTimeInterval: 0.8)
        try check()
        for scenario in ["river-circle", "river-tile"] {
            let folder = directory.appendingPathComponent(scenario)
            try files.createDirectory(at: folder, withIntermediateDirectories: true)
            try press(scenario == "river-circle" ? 778 : 871, 168)
            Thread.sleep(forTimeInterval: 0.5)
            // Two disjoint photo presses place the lens independently of its original position.
            try press(503, 393)
            Thread.sleep(forTimeInterval: 0.3)
            try press(248, 213)
            Thread.sleep(forTimeInterval: 0.7)
            try press(248, 213, path: [(479, 137), (350, 321), (133, 246), (371, 235)], hold: folder)
            try capture(folder, "rest")
            try press(371, 235, path: [(486, 407), (165, 313), (248, 213)])
            try capture(folder, "settled")
            try press(905, 374)
            try capture(folder, "flat")
            try press(905, 374)
            try capture(folder, "final")
        }
        try press(778, 168)
    }
}

do {
    guard CommandLine.arguments.count == 2 else {
        throw Failure("Usage: swift scripts/capture-studio-metal.swift OUTPUT_DIRECTORY")
    }
    _ = NSApplication.shared
    try StudioWindow().run(URL(fileURLWithPath: CommandLine.arguments[1]))
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
