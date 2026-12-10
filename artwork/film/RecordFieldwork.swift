import AppKit
import ApplicationServices
import ScreenCaptureKit

struct CaptureError: Error, CustomStringConvertible {
    let description: String
    init(_ message: String) { description = message }
}

final class Recording: NSObject, SCRecordingOutputDelegate {
    private let lock = NSLock()
    private var result: Result<Void, Error>?

    var completion: Result<Void, Error>? { lock.withLock { result } }

    func recordingOutputDidFinishRecording(_ output: SCRecordingOutput) {
        lock.withLock { result = .success(()) }
    }

    func recordingOutput(_ output: SCRecordingOutput, didFailWithError error: Error) {
        lock.withLock { result = .failure(error) }
    }
}

func value(_ el: AXUIElement, _ key: String) -> CFTypeRef? {
    var result: CFTypeRef?
    return AXUIElementCopyAttributeValue(el, key as CFString, &result) == .success ? result : nil
}

func find(_ el: AXUIElement, _ name: String) -> AXUIElement? {
    if [kAXTitleAttribute, kAXDescriptionAttribute].contains(where: { value(el, $0) as? String == name }) { return el }
    for child in value(el, kAXChildrenAttribute) as? [AXUIElement] ?? [] {
        if let match = find(child, name) { return match }
    }
    return nil
}

func rect(_ root: AXUIElement, _ name: String) throws -> CGRect {
    var position = CGPoint.zero, size = CGSize.zero
    guard let el = find(root, name), let p = value(el, kAXPositionAttribute),
          let s = value(el, kAXSizeAttribute), AXValueGetValue(p as! AXValue, .cgPoint, &position),
          AXValueGetValue(s as! AXValue, .cgSize, &size) else { throw CaptureError("Missing frame for " + name) }
    return CGRect(origin: position, size: size)
}

@main struct Capture {
    @MainActor static func main() async {
        do { try await record() }
        catch { FileHandle.standardError.write(Data("\(error)\n".utf8)); exit(1) }
    }

    @MainActor static func record() async throws {
        guard CommandLine.arguments.count == 3 else { throw CaptureError("Usage: record-fieldwork EXECUTABLE NEW_DIRECTORY") }
        let out = URL(fileURLWithPath: CommandLine.arguments[2], isDirectory: true)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
        _ = NSApplication.shared
        NSApp.setActivationPolicy(.accessory)
        let app = Process()
        app.executableURL = URL(fileURLWithPath: CommandLine.arguments[1])
        try app.run()
        defer { if app.isRunning { app.terminate() } }
        let pid = app.processIdentifier
        let root = AXUIElementCreateApplication(pid)
        for _ in 0..<80 {
            if find(root, "Next photo") != nil { break }
            try await Task.sleep(for: .milliseconds(100))
        }
        guard let running = NSRunningApplication(processIdentifier: pid), AXIsProcessTrusted() else {
            throw CaptureError("Capture requires Accessibility access")
        }
        running.activate(options: [.activateAllWindows])
        try await Task.sleep(for: .milliseconds(400))
        let originalCursor = CGEvent(source: nil)?.location
        defer { if let originalCursor { CGWarpMouseCursorPosition(originalCursor) } }
        let windows = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true).windows
        guard let window = windows.first(where: { $0.owningApplication?.processID == pid && $0.title == "Fieldwork" }) else {
            throw CaptureError("Fieldwork window unavailable")
        }
        let filter = SCContentFilter(desktopIndependentWindow: window)
        let config = SCStreamConfiguration()
        config.width = Int(window.frame.width*2)
        config.height = Int(window.frame.height*2)
        config.ignoreShadowsSingleWindow = true
        config.showsCursor = false
        config.capturesAudio = false
        config.minimumFrameInterval = CMTime(value: 1, timescale: 60)
        let first = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        try NSBitmapImageRep(cgImage: first).representation(using: .png, properties: [:])!.write(to: out.appendingPathComponent("opening.png"))
        let next = try rect(root, "Next photo")
        let zoom = try rect(root, "Zoom")
        let keep = try rect(root, "Keep photo")
        let stream = SCStream(filter: filter, configuration: config, delegate: nil)
        let settings = SCRecordingOutputConfiguration()
        settings.outputURL = out.appendingPathComponent("window.mp4")
        let delegate = Recording()
        let recording = SCRecordingOutput(configuration: settings, delegate: delegate)
        try stream.addRecordingOutput(recording)
        try await stream.startCapture()
        let start = ProcessInfo.processInfo.systemUptime
        var events = [[String: Any]]()
        func send(_ point: CGPoint, _ type: CGEventType, _ name: String) throws {
            guard let event = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: point, mouseButton: .left) else { throw CaptureError("Cannot create pointer event") }
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            var hit: AXUIElement?
            var owner: pid_t = 0
            guard running.isActive, AXUIElementCopyElementAtPosition(AXUIElementCreateSystemWide(), Float(point.x), Float(point.y), &hit) == .success,
                  let hit, AXUIElementGetPid(hit, &owner) == .success, owner == pid else {
                throw CaptureError("Fieldwork pointer target is covered")
            }
            event.post(tap: .cghidEventTap)
            events.append(["event":name, "t":ProcessInfo.processInfo.systemUptime-start,
                           "x":point.x-window.frame.minX, "y":point.y-window.frame.minY])
        }
        func click(_ box: CGRect, _ name: String) async throws {
            let p = CGPoint(x: box.midX, y: box.midY)
            try send(p, .leftMouseDown, name)
            try await Task.sleep(for: .milliseconds(120))
            try send(p, .leftMouseUp, "release")
        }
        try await Task.sleep(for: .seconds(1.5))
        try await click(next, "next")
        try await Task.sleep(for: .seconds(1.4))
        let begin = zoom.minX+8, end = zoom.maxX-14
        try send(CGPoint(x: begin,y: zoom.midY), .leftMouseDown, "zoom")
        for i in 1...90 {
            let t = Double(i)/90, smooth = t*t*(3-2*t)
            try await Task.sleep(for: .milliseconds(22))
            try send(CGPoint(x: begin+(end-begin)*smooth, y: zoom.midY), .leftMouseDragged, "drag")
        }
        try send(CGPoint(x: end, y: zoom.midY), .leftMouseUp, "release")
        try await Task.sleep(for: .seconds(1.1))
        try await click(keep, "keep")
        try await Task.sleep(for: .seconds(1.8))
        guard find(root, "Kept ✓") != nil, let slider = find(root,"Zoom"),
              let finalZoom = value(slider,kAXValueAttribute) as? NSNumber, finalZoom.doubleValue > 160 else {
            throw CaptureError("The keep or zoom action did not reach its control")
        }
        try await stream.stopCapture()
        for _ in 0..<100 where delegate.completion == nil { try await Task.sleep(for: .milliseconds(50)) }
        guard let completion = delegate.completion else { throw CaptureError("Recording did not finish") }
        try completion.get()
        let info: [String: Any] = ["events":events, "width":window.frame.width,"height":window.frame.height,"zoom":finalZoom]
        try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted,.sortedKeys]).write(to: out.appendingPathComponent("events.json"))
    }
}
