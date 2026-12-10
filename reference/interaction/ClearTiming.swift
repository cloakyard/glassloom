import AppKit
import ScreenCaptureKit

// Record the same 4 pt strip through three lenses as the Linux window replay.
@MainActor
func recordFirstClear(_ window: NSWindow, _ folder: URL, setState: @escaping (String) -> Void) async throws {
    let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
    let config = recording.config
    guard window.backingScaleFactor == 2 && config.width == 1120 && config.height == 720 else {
        throw ReplayError(message: "Expected a 2× borderless chart window")
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.colorSpaceName = CGColorSpace.sRGB
    config.queueDepth = 6
    let frames = ControlFrames(x: 556, y: 0, width: 8, height: 720, sourceWidth: 1120)
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    func elapsed() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
    let states = ["clear", "regular", "frosted", "return", "bare", "clear"]
    var sent = [Double](), handled = [Double]()
    let monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
        guard event.windowNumber == window.windowNumber, event.characters == "c", !event.isARepeat,
              handled.count < sent.count else { return event }
        let index = handled.count
        handled.append(elapsed())
        setState(states[index])
        return nil
    }
    defer { if let monitor { NSEvent.removeMonitor(monitor) } }
    try await Task.sleep(for: .milliseconds(450))
    for state in states {
        guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive timing window") }
        sent.append(elapsed())
        recording.key(true, "c", 8)
        recording.key(false, "c", 8)
        try await Task.sleep(for: .milliseconds(1200))
        guard sent.count == handled.count else { throw ReplayError(message: "Missing key for " + state) }
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(folder) }
    let events: [[String: Any]] = states.indices.map { ["state": states[$0], "sent_ms": sent[$0], "handled_ms": handled[$0]] }
    let times = frames.times.map { ($0 - start) * 1000 }
    let workspace = NSWorkspace.shared
    let info: [String: Any] = ["scale": 2, "backend": "swiftui", "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": window.effectiveAppearance.name.rawValue, "key": window.isKeyWindow, "active": NSApp.isActive,
        "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast, "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
        "events": events, "presentation_ms": times]
    try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
        .write(to: folder.appendingPathComponent("timing.json"))
}
