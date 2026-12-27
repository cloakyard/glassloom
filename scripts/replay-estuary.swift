// Run with macOS Accessibility and Screen Recording permissions. The driver
// launches its own Estuary, verifies the window before each event and stops
// on focus loss. Leave the keyboard and mouse idle during the replay.
import AppKit
import CoreGraphics

struct Failure: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}

func window(_ pid: pid_t) -> (Int, CGRect)? {
    let rows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID) as? [[String: Any]]
    guard let row = rows?.first(where: {
        $0["kCGWindowOwnerPID"] as? pid_t == pid && $0["kCGWindowName"] as? String == "Estuary"
    }), let number = row["kCGWindowNumber"] as? Int,
        let frame = row["kCGWindowBounds"] as? [String: CGFloat],
        let x = frame["X"], let y = frame["Y"], let w = frame["Width"], let h = frame["Height"]
    else { return nil }
    return (number, CGRect(x: x, y: y, width: w, height: h))
}

func replay(binary: URL, folder: URL, wide: Bool, reduced: Bool, repeats: Int, csv: FileHandle) throws {
    let mode = (wide ? "wide" : "compact") + (reduced ? "-reduced" : "")
    let log = folder.appendingPathComponent(mode + ".log")
    try Data().write(to: log)
    let writer = try FileHandle(forWritingTo: log)
    defer { try? writer.close() }
    let process = Process()
    process.executableURL = binary
    process.arguments = (wide ? ["--wide"] : []) + (reduced ? ["--reduce-motion"] : [])
    process.environment = ProcessInfo.processInfo.environment.merging(["GLASS_TRACE_FIXTURE": "1"]) { _, b in b }
    process.standardOutput = writer
    try process.run()
    defer {
        if process.isRunning { process.terminate() }
        process.waitUntilExit()
    }
    let pid = process.processIdentifier
    let width: CGFloat = wide ? 820 : 402
    for _ in 0..<100 {
        if !process.isRunning { break }
        if let (_, bounds) = window(pid), bounds.width == width, bounds.height >= 700 { break }
        usleep(100_000)
    }
    guard let app = NSRunningApplication(processIdentifier: pid), let display = NSScreen.screens.first
    else { throw Failure("Cannot activate " + mode) }
    app.activate(options: [])
    usleep(400_000)
    guard let (number, frame) = window(pid), frame.width == width, frame.height >= 700
    else { throw Failure("Missing Estuary window for \(mode), got \(String(describing: window(pid)))") }

    let (library, river, coast, y, outside) = wide ? (305, 380, 466, 54, 182) : (75, 169, 265, 648, 535)
    var point = CGPoint.zero
    var pressed = false
    var heldKey: CGKeyCode?
    let cursor = CGEvent(source: nil)?.location
    defer {
        if pressed {
            CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: point,
                    mouseButton: .left)?.postToPid(pid)
        }
        if let code = heldKey {
            CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: false)?.postToPid(pid)
        }
        if let cursor { CGWarpMouseCursorPosition(cursor) }
    }
    @discardableResult
    func post(_ event: CGEvent?) throws -> UInt64 {
        let screen = CGPoint(x: point.x, y: display.frame.maxY - point.y)
        guard process.isRunning, app.isActive, NSWindow.windowNumber(at: screen, belowWindowWithWindowNumber: 0) == number,
              let event else { throw Failure("Lost Estuary input at \(point)") }
        event.flags = []
        let now = DispatchTime.now().uptimeNanoseconds
        event.post(tap: .cghidEventTap)
        return now
    }
    @discardableResult
    func mouse(_ kind: CGEventType, _ x: Int, _ row: Int? = nil) throws -> UInt64 {
        point = CGPoint(x: frame.minX + CGFloat(x), y: frame.maxY - 700 + CGFloat(row ?? y))
        let event = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: point, mouseButton: .left)
        event?.setIntegerValueField(.mouseEventClickState, value: 1)
        let now = try post(event)
        if kind == .leftMouseDown { pressed = true }
        if kind == .leftMouseUp { pressed = false }
        return now
    }
    @discardableResult
    func key(_ code: CGKeyCode, _ down: Bool) throws -> UInt64 {
        let now = try post(CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down))
        heldKey = down ? code : nil
        return now
    }
    // GPUI can repeat the last drag point while the button remains held.
    // Check every different delivered point and allow a one-point client
    // origin difference at the bottom of the decorated AppKit window.
    let reader = try FileHandle(forReadingFrom: log)
    defer { try? reader.close() }
    var trace = ""
    // WindowServer can coalesce consecutive moves. Require the app to
    // acknowledge each intended stop before sending the next. No such
    // wait separates Escape, the extra move after cancellation and lift.
    func drag(_ x: Int, _ pace: UInt32) throws {
        trace += String(decoding: reader.availableData, as: UTF8.self)
        let start = trace.endIndex
        try mouse(.leftMouseDragged, x)
        usleep(pace)
        for _ in 0..<200 {
            trace += String(decoding: reader.availableData, as: UTF8.self)
            if trace[start...].contains("tab Moved Consume \(x) ") { return }
            usleep(1_000)
        }
        throw Failure("Unacknowledged move to \(x) in \(log.path)\n\(trace)")
    }
    func verify(_ expected: [String]) throws {
        defer { trace = "" }
        for _ in 0..<100 {
            usleep(5_000)
            trace += String(decoding: reader.availableData, as: UTF8.self)
            if trace.hasSuffix("destination Coast\n") { break }
        }
        var events = [String]()
        for line in trace.split(separator: "\n").map(String.init) {
            if line.hasPrefix("tab Moved ") && line == events.last { continue }
            events.append(line)
        }
        guard events.count == expected.count else {
            throw Failure("\(mode) expected \(expected.count) events, got \(events.count) in \(log.path)\n\(trace)")
        }
        for (got, want) in zip(events, expected) where got != want {
            let parts = got.split(separator: " ")
            guard want.hasPrefix("tab "), let last = parts.last, let actual = Int(last),
                  want == parts.dropLast().joined(separator: " ") + " \(actual - 1)"
            else { throw Failure("\(mode) expected '\(want)', got '\(got)' in \(log.path)\n\(trace)") }
        }
    }
    let start = "tab Started Consume", move = "tab Moved Consume", finish = "tab Ended Select(2)"
    try mouse(.mouseMoved, coast)
    usleep(40_000)
    try mouse(.leftMouseDown, coast)
    usleep(60_000)
    try mouse(.leftMouseUp, coast)
    try verify(["\(start) \(coast) \(y)", "\(finish) \(coast) \(y)", "destination Coast"])
    // The first timing repeats the original rapid drag. The last releases
    // before Escape key-up, with no deliberate delay after key-down.
    let profiles: [(String, UInt32, UInt32, UInt32)] = [
        ("original", 60_000, 18_000, 45_000), ("reverse", 12_000, 12_000, 4_000),
        ("late-move", 8_000, 8_000, 1_000), ("immediate", 8_000, 8_000, 0)
    ]
    for trial in 1...repeats {
        for (name, hold, pace, gap) in profiles {
            try mouse(.mouseMoved, coast)
            usleep(hold)
            let down = try mouse(.leftMouseDown, coast)
            usleep(hold)
            let sweep = name == "reverse" ? [river, library, river] : [river, library]
            for x in sweep { try drag(x, pace) }
            let escape = try key(53, true)
            if gap > 0 {
                usleep(gap)
                try key(53, false)
                usleep(gap)
            }
            let target = name == "late-move" ? river : sweep.last!
            if name == "late-move" { try mouse(.leftMouseDragged, target) }
            let up = try mouse(.leftMouseUp, target)
            if gap == 0 { try key(53, false) }
            usleep(pace)
            let left = try key(123, true)
            try key(123, false)
            usleep(pace)
            // An outside lift must leave River selected. The next reversal
            // must commit Coast once, without another press on the page.
            for end in [outside, y] {
                try mouse(.mouseMoved, river)
                usleep(8_000)
                try mouse(.leftMouseDown, river)
                usleep(12_000)
                try drag(library, 12_000)
                if end == y { try drag(coast, 12_000) }
                try mouse(.leftMouseUp, end == y ? coast : library, end)
                usleep(8_000)
            }
            let expected = ["\(start) \(coast) \(y)"] + sweep.map { "\(move) \($0) \(y)" } + [
                "key escape Coast held=true", "cancel Escape", "tab Ended Pass \(target) \(y)",
                "key left Coast held=false", "destination River",
                "\(start) \(river) \(y)", "\(move) \(library) \(y)", "tab Ended Consume \(library) \(outside)",
                "\(start) \(river) \(y)", "\(move) \(library) \(y)", "\(move) \(coast) \(y)",
                "\(finish) \(coast) \(y)", "destination Coast"
            ]
            try verify(expected)
            let row = "\(mode),\(trial),\(name),\((escape-down)/1000),\((up-escape)/1000),\((left-up)/1000)\n"
            try csv.write(contentsOf: Data(row.utf8))
        }
    }
    usleep(150_000)
    guard reader.availableData.isEmpty else { throw Failure("Trailing events in \(log.path)") }
    print("\(mode) passed \(profiles.count * repeats) sequences")
}

func run() throws {
    let args = CommandLine.arguments
    guard args.count == 4, let repeats = Int(args[3]), (1...100).contains(repeats),
          URL(fileURLWithPath: args[1]).lastPathComponent == "tab_search", FileManager.default.isExecutableFile(atPath: args[1])
    else { throw Failure("usage: swift scripts/replay-estuary.swift path/to/tab_search new-output-folder repeats") }
    let binary = URL(fileURLWithPath: args[1]).standardizedFileURL
    let folder = URL(fileURLWithPath: args[2])
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
    let report = folder.appendingPathComponent("trials.csv")
    try Data("mode,trial,profile,press_to_escape_us,escape_to_release_us,release_to_left_us\n".utf8).write(to: report)
    let csv = try FileHandle(forWritingTo: report)
    try csv.seekToEnd()
    defer { try? csv.close() }
    _ = NSApplication.shared
    for wide in [false, true] {
        for reduced in [false, true] {
            try replay(binary: binary, folder: folder, wide: wide, reduced: reduced, repeats: repeats, csv: csv)
        }
    }
}

do {
    try run()
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
