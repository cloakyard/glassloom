// Measure two strips inside the packaged Glass strength control. The display
// filter includes only the uniquely titled Playwright test window.
import AppKit
import ScreenCaptureKit

private enum Failure: Error {
    case permission, window, position, noFrames, argument
}

private func locate(_ title: String) async throws -> SCWindow {
    let windows = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false)
        .windows.filter { $0.title?.contains(title) == true && $0.windowLayer == 0 }
    guard windows.count == 1, let window = windows.first,
          (720...726).contains(window.frame.width), (480...625).contains(window.frame.height)
    else { throw Failure.window }
    return window
}

// WebKit sometimes opens the new test window below the display edge.
private func place(_ window: SCWindow, title: String) throws {
    guard AXIsProcessTrusted(), let process = window.owningApplication else { throw Failure.position }
    let application = AXUIElementCreateApplication(process.processID)
    var value: CFTypeRef?
    guard AXUIElementCopyAttributeValue(application, kAXWindowsAttribute as CFString, &value) == .success,
          let windows = value as? [AXUIElement] else { throw Failure.position }
    for candidate in windows {
        var text: CFTypeRef?
        guard AXUIElementCopyAttributeValue(candidate, kAXTitleAttribute as CFString, &text) == .success,
              let name = text as? String, name.contains(title) else { continue }
        var point = CGPoint(x: 64, y: 80)
        guard let position = AXValueCreate(.cgPoint, &point),
              AXUIElementSetAttributeValue(candidate, kAXPositionAttribute as CFString, position) == .success
        else { throw Failure.position }
        return
    }
    throw Failure.position
}

private func send(_ line: String) {
    FileHandle.standardOutput.write(Data((line + "\n").utf8))
}

@main
struct WebFaderDisplay {
    static func main() async {
        do { try await sample() }
        catch {
            FileHandle.standardError.write(Data("Fader display capture failed: \(error)\n".utf8))
            exit(1)
        }
    }

    static func sample() async throws {
        guard CommandLine.arguments.count == 2, let title = CommandLine.arguments.last,
              title.hasPrefix("GlassloomFader-"), UUID(uuidString: String(title.dropFirst("GlassloomFader-".count))) != nil
        else { throw Failure.argument }
        guard CGPreflightScreenCaptureAccess() else { throw Failure.permission }
        let displayID = CGMainDisplayID()
        let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
        guard let display = content.displays.first(where: { $0.displayID == displayID }) else { throw Failure.window }
        var window = try await locate(title)
        if !display.frame.contains(window.frame) {
            try place(window, title: title)
            try await Task.sleep(for: .milliseconds(350))
            window = try await locate(title)
        }
        guard display.frame.contains(window.frame) else { throw Failure.position }
        let filter = SCContentFilter(display: display, including: [window])
        filter.includeMenuBar = false
        guard filter.pointPixelScale == 2 else { throw Failure.position }
        // 720 x 480 CSS viewport, centred horizontally with a possible
        // one-point bottom border. Sample away from text and thumb stops.
        let config = SCStreamConfiguration()
        config.sourceRect = CGRect(x: window.frame.midX - display.frame.minX - 110,
                                   y: window.frame.maxY - display.frame.minY - 230, width: 100, height: 16)
        config.width = 200
        config.height = 32
        config.showsCursor = false
        config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        let frames = ControlFrames(x: 0, y: 0, width: 200, height: 32, sourceWidth: 200, sampledRows: [16])
        let stream = SCStream(filter: filter, configuration: config, delegate: nil)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        send("ready")
        while let command = readLine(), command == "clock" {
            send(String(CMClockGetTime(CMClockGetHostTimeClock()).seconds * 1000))
        }
        try await stream.stopCapture()
        guard try await locate(title).frame == window.frame else { throw Failure.position }
        try frames.queue.sync {
            guard !frames.times.isEmpty else { throw Failure.noFrames }
            let rows = frames.times.indices.map { i -> [Double] in
                // Red falls on the filled portion of the native track and
                // rises over the blue backdrop as frosting increases.
                func red(_ xs: Range<Int>) -> Double {
                    let total = xs.reduce(0) { $0 + Int(frames.pixels[(i * 200 + $1) * 4 + 2]) }
                    return Double(total) / Double(xs.count)
                }
                return [frames.times[i] * 1000, red(157..<161), red(24..<80)]
            }
            let data = try JSONSerialization.data(withJSONObject: rows)
            send(String(decoding: data, as: UTF8.self))
        }
    }
}
