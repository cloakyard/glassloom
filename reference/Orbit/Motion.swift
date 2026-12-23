// ScreenCaptureKit reports presented frames, which may be sparser than the
// requested interval. Keep the source clock and event times on one timeline.
import AppKit
import ScreenCaptureKit

final class MotionTrace {
    private let stream: SCStream
    private let frames: ControlFrames
    private let scale: CGFloat
    private var events: [[String: Any]] = []
    private let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds

    init(_ recording: ControlRecording, region: CGRect) async throws {
        let config = recording.config
        scale = CGFloat(config.height) / recording.height
        let crop = region.applying(CGAffineTransform(scaleX: scale, y: scale)).integral
            .intersection(CGRect(x: 0, y: 0, width: CGFloat(config.width), height: CGFloat(config.height)))
        guard !crop.isEmpty else { throw ReplayError(message: "Empty capture region") }
        config.minimumFrameInterval = CMTime(value: 1, timescale: 60)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.queueDepth = 5
        stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
        frames = ControlFrames(x: Int(crop.minX), y: Int(crop.minY), width: Int(crop.width),
                               height: Int(crop.height), sourceWidth: config.width)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        try await Task.sleep(for: .milliseconds(180))
    }

    func mark(_ name: String) {
        let now = CMClockGetTime(CMClockGetHostTimeClock()).seconds
        events.append(["name": name, "ms": (now - start) * 1000])
    }

    func finish(_ directory: URL) async throws {
        try await stream.stopCapture()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let ws = NSWorkspace.shared
        try frames.queue.sync {
            try frames.save(directory)
            let report: [String: Any] = [
                "events": events, "frames_ms": frames.times.map { ($0 - start) * 1000 },
                "width": frames.width, "height": frames.height, "x": frames.x, "y": frames.y,
                "scale": scale, "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
                "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
                "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast
            ]
            try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
                .write(to: directory.appendingPathComponent("timeline.json"))
            print(directory.lastPathComponent, frames.times.count, "presented frames")
            frames.pixels = Data()
        }
    }
}

#if !ORBIT_REPLAY
// Use the actual SwiftUI Menu fixture as a separate reference. Orbit's
// custom SwiftUI panel and a system menu may have different trajectories.
@MainActor func startMenuReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(700))
            guard window.isKeyWindow else { throw ReplayError(message: "Menu window inactive") }
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
            try await captureMenu(recording, directory)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }
}

private func captureMenu(_ r: ControlRecording, _ directory: URL) async throws {
    let trace = try await MotionTrace(r, region: CGRect(x: 45, y: 40, width: 330, height: 260))
    trace.mark("down")
    r.mouse(.leftMouseDown, 142, 90)
    try await Task.sleep(for: .milliseconds(70))
    trace.mark("up")
    r.mouse(.leftMouseUp, 142, 90)
    try await Task.sleep(for: .milliseconds(600))
    try await r.capture(to: directory.appendingPathComponent("opened.png"))
    trace.mark("escape")
    r.key(true, "\u{1b}", 53)
    r.key(false, "\u{1b}", 53)
    try await Task.sleep(for: .milliseconds(600))
    try await trace.finish(directory)
}
#endif
