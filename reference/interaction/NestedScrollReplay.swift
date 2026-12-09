import AppKit

@available(macOS 26, *)
@MainActor func recordNestedScroll(window: NSWindow, directory: URL) async throws {
    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
    struct Step: Decodable {
        let stage: String
        let x: Int
        let dx, dy: Int32
    }
    let plan = ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_NOTCHES"] == "1" ? "notches" : "precise"
    let path = URL(fileURLWithPath: "reference/interaction/nested-scroll-input.json")
    let inputs = try JSONDecoder().decode([String: [Step]].self, from: Data(contentsOf: path))
    let page = ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_PAGE"]
    let horizontalPage = page == "horizontal"
    let extra = page == nil || plan == "notches" ? [] : inputs["diagonals"]
    guard let base = inputs[plan], !base.isEmpty, let extra else { throw ReplayError(message: "Missing nested wheel inputs") }
    var events = [[String: Any]]()
    func requireFocus() throws {
        guard window.isKeyWindow && NSApp.isActive && window.backingScaleFactor == 2 else {
            throw ReplayError(message: "Expected active nested scroll fixture at 2×")
        }
    }
    let system = ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_SYSTEM"] == "1"
    let originalPointer = CGEvent(source: nil)?.location
    var received = [NSEvent]()
    let monitor = system ? NSEvent.addLocalMonitorForEvents(matching: .scrollWheel) { event in
        received.append(event)
        return event
    } : nil
    defer {
        if let monitor { NSEvent.removeMonitor(monitor) }
        if system, let originalPointer { CGWarpMouseCursorPosition(originalPointer) }
    }
    try requireFocus()
    try await recorder.capture(to: directory.appendingPathComponent("start.png"))
    for step in base + extra {
        let name = step.stage
        // Preserve the input relative to the parent axis and the target child.
        let x = horizontalPage ? ([100: 330, 330: 100][step.x] ?? step.x) : step.x
        let (dx, dy) = horizontalPage ? (step.dy, step.dx) : (step.dx, step.dy)
        try requireFocus()
        let (target, event) = try wheelTarget(window, x: CGFloat(x), y: 163, dx: dx, dy: dy)
        if system {
            let screen = window.convertPoint(toScreen: NSPoint(x: x, y: 352 - 163))
            let point = CGPoint(x: screen.x, y: NSScreen.screens[0].frame.maxY - screen.y)
            guard CGPreflightPostEventAccess(), originalPointer != nil,
                  NSWindow.windowNumber(at: screen, belowWindowWithWindowNumber: 0) == window.windowNumber,
                  let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2,
                                      wheel1: dy, wheel2: dx, wheel3: 0) else {
                throw ReplayError(message: "System wheel target unavailable")
            }
            CGWarpMouseCursorPosition(point)
            try await Task.sleep(for: .milliseconds(45))
            received.removeAll()
            wheel.location = point
            wheel.post(tap: .cghidEventTap)
        } else {
            target.scrollWheel(with: event)
        }
        try await Task.sleep(for: .milliseconds(250))
        var entry: [String: Any] = ["stage": name, "x": x, "y": 163, "dx": dx, "dy": dy,
            "receiver": NSStringFromClass(type(of: target))]
        if system {
            guard received.count == 1, let delivered = received.first,
                  delivered.window === window, delivered.hasPreciseScrollingDeltas,
                  abs(delivered.locationInWindow.x - CGFloat(x)) < 1,
                  abs(delivered.locationInWindow.y - (352 - 163)) < 1,
                  delivered.scrollingDeltaX == CGFloat(dx), delivered.scrollingDeltaY == CGFloat(dy) else {
                throw ReplayError(message: "Unmatched system delivery at " + name + ": " + received.description)
            }
            entry["delivered"] = ["count": received.count, "x": delivered.locationInWindow.x,
                "y": 352 - delivered.locationInWindow.y, "dx": delivered.scrollingDeltaX,
                "dy": delivered.scrollingDeltaY, "phase": delivered.phase.rawValue,
                "momentum_phase": delivered.momentumPhase.rawValue]
        }
        try await recorder.capture(to: directory.appendingPathComponent(name + ".png"))
        events.append(entry)
    }
    try requireFocus()
    let ws = NSWorkspace.shared
    let info: [String: Any] = ["events": events, "page": horizontalPage ? "horizontal" : "vertical", "dispatch": system ? "system" : "view", "key": window.isKeyWindow, "active": NSApp.isActive,
        "scale": window.backingScaleFactor, "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": window.effectiveAppearance.name.rawValue,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast, "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}
