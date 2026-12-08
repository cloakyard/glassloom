import AppKit
import ScreenCaptureKit

@available(macOS 26, *)
@MainActor func recordActivity(_ recording: ControlRecording, window: NSWindow, directory: URL, scale: CGFloat, timed: Bool,
                               command: @escaping @MainActor (Int32) -> Int32) async throws {
    guard let client = ProcessInfo.processInfo.environment["GLASS_INDICATORS_AX_CLIENT"] else {
        throw ReplayError(message: "Missing indicator accessibility client")
    }
    let key = window.isKeyWindow
    let gpui = directory.lastPathComponent == "gpui"
    let config = recording.config
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    let frames = ControlFrames(x: 120, y: 120, width: 480, height: 180, sourceWidth: 720)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    func now() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
    var events = [[String: Any]]()
    func phase(_ name: String, _ op: Int32, _ duration: Int) async throws {
        let time = now()
        _ = command(op)
        try await Task.sleep(for: .milliseconds(duration))
        let end = now()
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        let task = Process()
        task.executableURL = URL(fileURLWithPath: client)
        task.arguments = [String(getpid()), directory.appendingPathComponent(name + ".json").path]
        try task.run()
        // Keep the render loop free while the external AX client reads a moving value.
        await Task.detached { task.waitUntilExit() }.value
        guard task.terminationStatus == 0 else {
            throw ReplayError(message: "AX client failed at \(name) with status \(task.terminationStatus)")
        }
        guard window.isKeyWindow == key else {
            throw ReplayError(message: "Activity fixture changed focus at " + name)
        }
        events.append(["name": name, "ms": time, "end": end, "readEnd": now(), "state": command(0)])
    }
    try await phase("known", 125, 550)
    if timed {
        try await phase("up", 3, 730)
        try await phase("full", 0, 2310)
        try await phase("down", 4, 730)
        try await phase("empty", 0, 2310)
        try await phase("restart", 3, 570)
        try await phase("interrupt", 150, 400)
        try await phase("idle", 0, 1650)
    } else {
        try await phase("waiting", 1, 3650)
        if gpui {
            try await phase("reduced", 2, 600)
            try await phase("still", 2, 420)
            try await phase("resume", 1, 650)
        }
        try await phase("half", 150, 650)
        try await phase("restart", 1, 850)
        try await phase("finished", 200, 600)
        try await phase("idle", 200, 500)
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["events": events, "scale": scale, "key": key,
        "frames": frames.times.map { ($0-start)*1000 },
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}
