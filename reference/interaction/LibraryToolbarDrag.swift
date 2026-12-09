import AppKit
import ApplicationServices
import ScreenCaptureKit

@MainActor
func replayToolbarDrag(window: AXUIElement, running: NSRunningApplication, directory: URL) async throws {
    try resize(window, 680)
    try await pause()
    let bounds = try frame(window)
    let buttons = tree(window).filter { role($0) == "AXButton" }
    guard let next = buttons.first(where: { names($0).contains("Next") }),
          let previous = buttons.first(where: { names($0).contains("Previous") })
    else { throw Failure("Navigation toolbar buttons are missing") }
    let previousBounds = try frame(previous)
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
    if CommandLine.arguments.last == "--toolbar-hit" {
        let middle = (previousBounds.midX + center.x) / 2
        let offsets = [-8, -5, -3, -1, 0, 1, 3, 5, 8]
        func nav(_ name: String) throws -> AXUIElement {
            guard let button = tree(window).first(where: { role($0) == "AXButton" && names($0).contains(name) })
            else { throw Failure("Missing toolbar button " + name) }
            return button
        }
        for offset in offsets {
            // Start each independent click on Lagoon, with both actions available.
            for _ in 0..<4 {
                let previous = try nav("Previous")
                if (attribute(previous, kAXEnabledAttribute) as? Bool) == false { break }
                try press(previous)
                try await pause(100)
            }
            guard (attribute(try nav("Previous"), kAXEnabledAttribute) as? Bool) == false
            else { throw Failure("Could not reset toolbar selection") }
            try press(nav("Next"))
            try await snap("start-" + String(offset))
            let point = CGPoint(x: middle + CGFloat(offset), y: center.y)
            try await send(.mouseMoved, point)
            try await send(.leftMouseDown, point)
            try await pause(80)
            try await send(.leftMouseUp, point)
            try await snap("click-" + String(offset))
        }
        let report: [String: Any] = ["states": states, "offsets_pt": offsets,
            "previous_center_x_pt": previousBounds.midX-bounds.minX,
            "next_center_x_pt": center.x-bounds.minX, "center_y_pt": center.y-bounds.minY,
            "appearance": ProcessInfo.processInfo.environment["STUDY_THEME"] ?? "",
            "os": ProcessInfo.processInfo.operatingSystemVersionString]
        try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            .write(to: directory.appendingPathComponent("observations.json"))
        return
    }
    if CommandLine.arguments.last == "--toolbar-motion" {
        if #available(macOS 26, *) {
            try await recordToolbarMotion(directory: directory, center: center, bounds: bounds,
                filter: filter, config: config, send: send, displacement: displacement)
            return
        }
        throw Failure("Toolbar motion recording requires macOS 26 or later")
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
    // Compare the released face at the same hover position as rest.
    try await send(.mouseMoved, center)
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
        "previous_center": [previousBounds.midX-bounds.minX, previousBounds.midY-bounds.minY],
        "blank_titlebar_translation_pt": [after.x-before.x, after.y-before.y],
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": ProcessInfo.processInfo.environment["STUDY_THEME"] ?? "",
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast]
    try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("observations.json"))
}

@available(macOS 26, *)
@MainActor private func recordToolbarMotion(directory: URL, center: CGPoint, bounds: CGRect,
    filter: SCContentFilter, config: SCStreamConfiguration,
    send: (CGEventType, CGPoint) async throws -> Void, displacement: () throws -> CGPoint) async throws {
    struct Step: Decodable {
        let phase, event: String
        let x, y, hold: Int
    }
    let recipe = URL(fileURLWithPath: "reference/interaction/toolbar-motion.json")
    let steps = try JSONDecoder().decode([Step].self, from: Data(contentsOf: recipe))
    let kinds: [String: CGEventType] = ["move": .mouseMoved, "down": .leftMouseDown,
        "drag": .leftMouseDragged, "up": .leftMouseUp]
    let scale = CGFloat(filter.pointPixelScale)
    guard scale == 2 else { throw Failure("Expected a 2× Mac toolbar") }
    let width = 112, height = 96
    let x = Int(((center.x - bounds.minX) * scale).rounded()) - width / 2
    let y = Int(((center.y - bounds.minY) * scale).rounded()) - height / 2
    let frames = ControlFrames(x: x, y: y, width: width, height: height, sourceWidth: config.width)
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.colorSpaceName = CGColorSpace.sRGB
    let stream = SCStream(filter: filter, configuration: config, delegate: nil)
    func snapshot(_ name: String) async throws {
        let im = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        try NSBitmapImageRep(cgImage: im).representation(using: .png, properties: [:])!
            .write(to: directory.appendingPathComponent(name + ".png"))
    }
    try await snapshot("initial")
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    func now() -> Double { CMClockGetTime(CMClockGetHostTimeClock()).seconds * 1000 }
    var commands = [[String: Any]]()
    do {
        try await pause(200)
        for step in steps {
            guard let kind = kinds[step.event] else { throw Failure("Unknown toolbar input") }
            let at = now()
            try await send(kind, CGPoint(x: center.x + CGFloat(step.x), y: center.y + CGFloat(step.y)))
            let sent = now()
            guard sent - at < 80 else { throw Failure("Delayed toolbar input") }
            commands.append(["phase": step.phase, "ms": sent])
            try await Task.sleep(for: .milliseconds(step.hold))
            guard try displacement() == .zero else { throw Failure("Toolbar input moved its window") }
        }
    } catch {
        try? await stream.stopCapture()
        throw error
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["commands": commands, "frames_ms": frames.times.map { $0 * 1000 },
        "width": width, "height": height, "scale": scale, "crop": [x,y], "size": [config.width, config.height],
        "os": ProcessInfo.processInfo.operatingSystemVersionString, "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast, "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "appearance": ProcessInfo.processInfo.environment["STUDY_THEME"] ?? ""]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("timeline.json"))
    try await snapshot("returned")
    let observations = ["states": [["state": "initial"], ["state": "returned"]]]
    try JSONSerialization.data(withJSONObject: observations, options: [.sortedKeys])
        .write(to: directory.appendingPathComponent("observations.json"))
}
