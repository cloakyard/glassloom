import AppKit
import ApplicationServices
import ScreenCaptureKit

@MainActor
func replayToolbarDrag(window: AXUIElement, running: NSRunningApplication, directory: URL) async throws {
    try resize(window, 680)
    try await pause()
    let bounds = try frame(window)
    guard let next = tree(window).first(where: {role($0) == "AXButton" && names($0).contains("Next")})
    else { throw Failure("Next toolbar button is missing") }
    let target = try frame(next)
    let center = CGPoint(x: target.midX, y: target.midY)
    let inside = CGPoint(x: center.x + 8, y: center.y)
    let outside = CGPoint(x: center.x, y: center.y + 60)
    let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
    guard let scWindow = content.windows.first(where: {
        $0.owningApplication?.processID == running.processIdentifier && $0.title == "Place Library"
    }) else { throw Failure("Library window is unavailable") }
    let filter = SCContentFilter(desktopIndependentWindow: scWindow)
    let scale = CGFloat(filter.pointPixelScale)
    let config = SCStreamConfiguration()
    config.width = Int(bounds.width * scale)
    config.height = Int(bounds.height * scale)
    config.ignoreShadowsSingleWindow = true
    config.showsCursor = false

    // Query WindowServer, since AppKit can track a held button in a modal loop.
    func ownsPoint(_ pt: CGPoint) -> Bool {
        let info = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID)
        guard let rows = info as? [[String: Any]] else { return false }
        for row in rows {
            guard let rect = row[kCGWindowBounds as String] as? [String: CGFloat],
                  let x = rect["X"], let y = rect["Y"], let w = rect["Width"], let h = rect["Height"],
                  CGRect(x: x, y: y, width: w, height: h).contains(pt)
            else { continue }
            return row[kCGWindowOwnerPID as String] as? pid_t == running.processIdentifier
        }
        return false
    }
    func displacement() throws -> CGPoint {
        let info = CGWindowListCopyWindowInfo(.optionIncludingWindow, scWindow.windowID) as? [[String: Any]]
        guard let rect = info?.first?[kCGWindowBounds as String] as? [String: CGFloat],
              let x = rect["X"], let y = rect["Y"] else { throw Failure("Library frame is unavailable") }
        return CGPoint(x: x - bounds.minX, y: y - bounds.minY)
    }
    var held = false
    let cursor = CGEvent(source: nil)?.location
    defer {
        if held, let e = CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp,
                                  mouseCursorPosition: outside, mouseButton: .left) {
            e.postToPid(running.processIdentifier)
        }
        if let cursor { CGWarpMouseCursorPosition(cursor) }
    }
    func send(_ kind: CGEventType, _ initial: CGPoint) async throws {
        let moved = try displacement()
        let pt = CGPoint(x: initial.x + moved.x, y: initial.y + moved.y)
        for _ in 0..<10 {
            if running.isActive && ownsPoint(pt) { break }
            try await pause(100)
        }
        guard running.isActive && ownsPoint(pt) else { throw Failure("Library does not own the pointer for event " + String(kind.rawValue)) }
        guard let event = CGEvent(mouseEventSource: nil, mouseType: kind, mouseCursorPosition: pt, mouseButton: .left)
        else { throw Failure("Cannot create mouse event") }
        event.setIntegerValueField(.mouseEventClickState, value: 1)
        event.post(tap: .cghidEventTap)
        if kind == .leftMouseDown { held = true }
        if kind == .leftMouseUp { held = false }
    }
    var states = [[String: Any]]()
    func snap(_ state: String) async throws {
        try await pause(400)
        guard running.isActive else { throw Failure("Inactive library during " + state) }
        let im = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        try NSBitmapImageRep(cgImage: im).representation(using: .png, properties: [:])!
            .write(to: directory.appendingPathComponent(state + ".png"))
        let shift = try displacement()
        states.append(["translation_pt": [shift.x, shift.y], "state": state, "window": scWindow.windowID, "size": [bounds.width, bounds.height], "scale": scale])
    }
    try await send(.mouseMoved, center)
    try await snap("rest")
    try await send(.leftMouseDown, center)
    try await snap("pressed")
    try await send(.leftMouseDragged, inside)
    try await snap("dragged")
    try await send(.leftMouseDragged, outside)
    try await snap("outside")
    try await send(.leftMouseUp, outside)
    try await snap("cancelled")
    try await send(.mouseMoved, center)
    try await pause(120)
    try await send(.leftMouseDown, center)
    try await pause(400)
    try await send(.leftMouseDragged, outside)
    try await snap("outside-again")
    try await send(.leftMouseDragged, inside)
    try await snap("reentered")
    try await send(.leftMouseUp, inside)
    try await snap("committed")
    // A blank part of the titlebar should still move the window after a button drag.
    let blank = CGPoint(x: bounds.midX, y: bounds.minY + 12)
    let blankEnd = CGPoint(x: blank.x + 24, y: blank.y + 18)
    let before = try displacement()
    try await send(.mouseMoved, blank)
    try await send(.leftMouseDown, blank)
    try await send(.leftMouseDragged, blankEnd)
    try await pause(300)
    let after = try displacement()
    try await send(.leftMouseUp, blank)
    let ws = NSWorkspace.shared
    let report: [String: Any] = ["states": states, "center": [center.x-bounds.minX, center.y-bounds.minY],
        "blank_titlebar_translation_pt": [after.x-before.x, after.y-before.y],
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": ProcessInfo.processInfo.environment["STUDY_THEME"] ?? "",
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast]
    try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("observations.json"))
}
