import AppKit
import ScreenCaptureKit

// Feed both cuts the same sample buffer so vertical registration and lens timing
// cannot drift apart. Only the sampled rows and one exposed column are retained.
@available(macOS 26, *)
private final class ScrollFrames: NSObject, SCStreamOutput {
    let rows: ControlFrames
    let column: ControlFrames

    init(rows: ControlFrames, top: Int) {
        self.rows = rows
        column = ControlFrames(x: 16, y: top + 352, width: 1, height: 352, sourceWidth: 1040)
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
        rows.stream(stream, didOutputSampleBuffer: buffer, of: type)
        column.stream(stream, didOutputSampleBuffer: buffer, of: type)
    }
}

@MainActor func wheelTarget(_ window: NSWindow, x: CGFloat, y: CGFloat, dx: Int32, dy: Int32) throws -> (NSView, NSEvent) {
    let pt = NSPoint(x: x, y: 352 - y)
    let view = window.contentView!
    // NSView.hitTest expects a point in its superview’s coordinates.
    let hitPoint = view.superview?.convert(pt, from: nil) ?? pt
    guard let target = view.hitTest(hitPoint),
          let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2,
                wheel1: dy, wheel2: dx, wheel3: 0)
    else { throw ReplayError(message: "Missing wheel target") }
    wheel.location = NSPoint(x: x, y: NSScreen.screens[0].frame.maxY - pt.y)
    guard let event = NSEvent(cgEvent: wheel), event.hasPreciseScrollingDeltas, event.locationInWindow == pt,
          event.scrollingDeltaX == CGFloat(dx),
          event.scrollingDeltaY == CGFloat(dy) else {
        throw ReplayError(message: "Invalid pixel event")
    }
    return (target, event)
}

@available(macOS 26, *)
@MainActor private func recordAxes(window: NSWindow, directory: URL) async throws {
    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
    var events = [[String: Any]]()
    for (axis, y) in [("h", 88), ("v", 264)] {
        for (name, along, across, x) in [("along", -20, 0, 100), ("across", 0, -20, 260),
                ("mostly-across", -8, -32, 420), ("mostly-along", -32, -8, 260),
                ("opposed", -16, 24, 100), ("across-bare", 0, -20, 12),
                ("aligned-by-one", -20, -19, 420), ("across-by-one", -19, -20, 260),
                ("tied", -20, -20, 100), ("opposed-tie", -20, 20, 100)] {
            for (stage, main, cross) in [(name, along, across), (name + "-return", 200, 0)] {
                guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Axis window lost focus") }
                let dx = Int32(axis == "h" ? main : cross), dy = Int32(axis == "v" ? main : cross)
                let (target, event) = try wheelTarget(window, x: CGFloat(x), y: CGFloat(y), dx: dx, dy: dy)
                target.scrollWheel(with: event)
                try await Task.sleep(for: .milliseconds(320))
                try await recorder.capture(to: directory.appendingPathComponent(axis + "-" + stage + ".png"))
                events.append(["axis": axis, "stage": stage, "dx": dx, "dy": dy, "x": x, "y": y,
                    "receiver": NSStringFromClass(type(of: target))])
            }
        }
    }
    let ws = NSWorkspace.shared
    let info: [String: Any] = ["events": events, "key": window.isKeyWindow, "active": NSApp.isActive,
        "scale": window.backingScaleFactor, "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": window.effectiveAppearance.name.rawValue, "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast, "reduceMotion": ws.accessibilityDisplayShouldReduceMotion]
    try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}

@available(macOS 26, *)
@MainActor private func recordScrollGlass(window: NSWindow, directory: URL) async throws {
    let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
    let config = recording.config
    guard window.backingScaleFactor == 2, config.width == 1040, [704, 768, 770].contains(config.height) else {
        throw ReplayError(message: "Expected a 520 × 352 pt scroll board at 2×")
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.colorSpaceName = CGColorSpace.sRGB
    config.queueDepth = 6
    let top = config.height == 704 ? 0 : 64
    let rows = [24, 120, 144, 176, 208, 232, 364, 396, 430, 468, 496, 528, 560, 584, 620, 652, 680]
    let frames = ControlFrames(x: 0, y: top, width: 1040, height: 704, sourceWidth: 1040,
                               sampledRows: rows.map { top + $0 })
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    let cuts = ScrollFrames(rows: frames, top: top)
    try stream.addStreamOutput(cuts, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    var events = [[String: Any]]()
    func checkFocus() throws {
        guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Scroll board lost focus") }
    }
    func move(_ axis: String, _ phase: String, _ offset: Int, _ delta: Int, _ interval: Int) async throws {
        try checkFocus()
        let x = CGFloat(100 + 160 * (events.count % 3))
        let y = CGFloat(axis == "h" ? 88 : 264)
        let (target, event) = try wheelTarget(window, x: x, y: y,
            dx: axis == "h" ? Int32(delta) : 0, dy: axis == "v" ? Int32(delta) : 0)
        let ms = (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000
        target.scrollWheel(with: event)
        events.append(["axis": axis, "phase": phase, "offset": offset, "delta": delta, "x": x,
                       "y": y, "ms": ms, "receiver": NSStringFromClass(type(of: target))])
        try await Task.sleep(for: .milliseconds(interval))
    }
    try await Task.sleep(for: .milliseconds(300))
    for axis in ["h", "v"] {
        var previous = 0
        for (phase, offsets, hold) in [("anchor", [0,20,40,60,80,80,0,0], 225),
                                       ("slow", [20,40,60,80,60,40,20,0], 50),
                                       ("fast", [20,40,60,80,60,40,20,0], 16)] {
            for offset in offsets {
                let delta = offset == previous ? (offset == 80 ? -20 : 20) : previous - offset
                try await move(axis, phase, offset, delta, hold)
                previous = offset
            }
            try await Task.sleep(for: .milliseconds(350))
        }
        try await recording.capture(to: directory.appendingPathComponent(axis + "-restored.png"))
    }
    try checkFocus()
    try await stream.stopCapture()
    try frames.queue.sync {
        guard frames.times == cuts.column.times else { throw ReplayError(message: "Incomplete paired cuts") }
        try frames.save(directory)
        try cuts.column.pixels.write(to: directory.appendingPathComponent("column.bgra"))
    }
    let ws = NSWorkspace.shared
    let info: [String: Any] = ["commands": events, "rows": rows, "width": 1040,
        "window_height": config.height, "scale": window.backingScaleFactor, "key": window.isKeyWindow,
        "active": NSApp.isActive, "appearance": window.effectiveAppearance.name.rawValue,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "frames_ms": frames.times.map { ($0 - start) * 1000 },
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted,.sortedKeys])
        .write(to: directory.appendingPathComponent("timeline.json"))
}

@available(macOS 26, *)
@MainActor func startScrollGlass(window: NSWindow, directory: URL) {
    Task { @MainActor in
        do {
            NSApp.setActivationPolicy(.regular)
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            try await Task.sleep(for: .milliseconds(800))
            if ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_SCROLL"] == "1" {
                try await recordNestedScroll(window: window, directory: directory)
            } else if ProcessInfo.processInfo.environment["GLASSLOOM_WHEEL_AXES"] == "1" {
                try await recordAxes(window: window, directory: directory)
            } else {
                try await recordScrollGlass(window: window, directory: directory)
            }
            exit(0)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_scroll_glass")
public func startGPUIScrollGlass(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>) {
    guard #available(macOS 26, *) else { fatalError("Scroll study requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startScrollGlass(window: host.window!, directory: URL(fileURLWithPath: String(cString: path)))
}
