import AppKit
import ScreenCaptureKit

struct ReplayError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

@available(macOS 26, *)
struct ControlRecording {
    // A key window can still be hidden under a floating panel. GPUI then
    // suspends its display link while ScreenCaptureKit repeats the last frame.
    @MainActor static func prepareWindow(_ window: NSWindow, control: String) async throws {
        if let area = window.screen?.visibleFrame {
            window.setFrameOrigin(NSPoint(x: area.minX, y: area.midY - window.frame.height / 2))
        }
        try await Task.sleep(for: .milliseconds(900))
        try checkWindow(window, control: control, phase: "before")
    }

    @MainActor static func checkWindow(_ window: NSWindow, control: String, phase: String) throws {
        guard window.isKeyWindow else {
            throw ReplayError(message: "\(control) window lacks focus \(phase) capture")
        }
        guard window.occlusionState.contains(.visible) else {
            throw ReplayError(message: "\(control) window is fully occluded \(phase) capture")
        }
    }

    let windowID: Int
    let height: CGFloat
    let filter: SCContentFilter
    let config: SCStreamConfiguration

    init(windowID: Int, scale: CGFloat) async throws {
        self.windowID = windowID
        guard let source = try await SCShareableContent.currentProcess.windows.first(where: { $0.windowID == CGWindowID(windowID) }) else {
            throw ReplayError(message: "Cannot find the fixture window")
        }
        filter = SCContentFilter(desktopIndependentWindow: source)
        config = SCStreamConfiguration()
        config.width = Int(source.frame.width * scale)
        config.height = Int(source.frame.height * scale)
        config.showsCursor = false
        config.ignoreShadowsSingleWindow = true
        height = source.frame.height
    }

    // Common run-loop modes also receive input inside AppKit's modal button tracking loop.
    func post(_ event: NSEvent) {
        let loop = CFRunLoopGetMain()
        CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
            MainActor.assumeIsolated { NSApp.postEvent(event, atStart: false) }
        }
        CFRunLoopWakeUp(loop)
    }
    func mouse(_ type: NSEvent.EventType, _ x: CGFloat, _ y: CGFloat, clicks: Int = 1) {
        post(NSEvent.mouseEvent(with: type, location: CGPoint(x: x, y: height-y), modifierFlags: [],
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            eventNumber: 0, clickCount: clicks, pressure: type == .leftMouseUp ? 0 : 1)!)
    }
    func key(_ down: Bool, _ character: String, _ code: UInt16, repeatEvent: Bool = false, modifiers: NSEvent.ModifierFlags = []) {
        post(NSEvent.keyEvent(with: down ? .keyDown : .keyUp, location: .zero, modifierFlags: modifiers,
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            characters: character, charactersIgnoringModifiers: character, isARepeat: repeatEvent, keyCode: code)!)
    }

    func capture(to destination: URL) async throws {
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
        try png.write(to: destination)
    }
}

// Copy only the control crop. Encode after the run so
// image compression and disk I/O never block delivery of the next frame.
@available(macOS 26, *)
final class ControlFrames: NSObject, SCStreamOutput {
    let queue = DispatchQueue(label: "control.frames")
    let width, height, x, y, sourceWidth: Int

    let rows: [Int]

    init(x: Int, y: Int, width: Int, height: Int, sourceWidth: Int, sampledRows: [Int]? = nil) {
        rows = sampledRows ?? Array(y..<(y + height))
        precondition(rows.allSatisfy { (y..<(y + height)).contains($0) })
        self.x = x
        self.y = y
        self.width = width
        self.height = height
        self.sourceWidth = sourceWidth
    }
    var times = [Double]()
    var received = [Double]()
    var pixels = Data()

    func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
        let arrival = CMClockGetTime(CMClockGetHostTimeClock()).seconds
        guard let frame = buffer.imageBuffer,
              let info = (CMSampleBufferGetSampleAttachmentsArray(buffer, createIfNecessary: false)
                          as? [[SCStreamFrameInfo: Any]])?.first,
              let status = info[.status] as? Int, status == SCFrameStatus.complete.rawValue,
              CVPixelBufferGetPixelFormatType(frame) == kCVPixelFormatType_32BGRA,
              CVPixelBufferGetWidth(frame) == sourceWidth, CVPixelBufferGetHeight(frame) >= y + height,
              CVPixelBufferLockBaseAddress(frame, .readOnly) == kCVReturnSuccess else { return }
        defer { CVPixelBufferUnlockBaseAddress(frame, .readOnly) }
        let base = CVPixelBufferGetBaseAddress(frame)!.assumingMemoryBound(to: UInt8.self)
        let stride = CVPixelBufferGetBytesPerRow(frame)
        for row in rows {
            pixels.append(base + row * stride + x * 4, count: width * 4)
        }
        times.append(buffer.presentationTimeStamp.seconds)
        received.append(arrival)
    }

    func save(_ directory: URL) throws {
        guard !times.isEmpty else { throw ReplayError(message: "No complete control frames") }
        try pixels.write(to: directory.appendingPathComponent("frames.bgra"))
    }
}

// A short, independent stream fills in the gaps between stills. The event
// time is the input submission on the host clock, not a hardware timestamp.
@available(macOS 26, *)
final class ControlTrace {
    private let frames: ControlFrames
    private let stream: SCStream
    private var marks = [String: Double]()

    init(_ recording: ControlRecording, scale: CGFloat, progress: Bool = false, menu: Bool = false) {
        let config = SCStreamConfiguration()
        config.width = recording.config.width
        config.height = recording.config.height
        config.showsCursor = false
        config.ignoreShadowsSingleWindow = true
        config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.queueDepth = 6
        let s = Int(scale)
        // Indicators are top-aligned. Action rows are bottom-aligned, even
        // when the window server adds a point above the GPUI content.
        if menu {
            // Include the trigger, the panel below it and the first submenu.
            frames = ControlFrames(x: 72*s, y: 60*s, width: 308*s, height: 224*s,
                                   sourceWidth: config.width)
        } else if progress {
            frames = ControlFrames(x: 60*s, y: 70*s, width: 240*s, height: 1, sourceWidth: config.width)
        } else {
            frames = ControlFrames(x: 30*s, y: config.height-190*s, width: 300*s, height: 40*s,
                                   sourceWidth: config.width)
        }
        stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    }

    func start() async throws {
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
    }

    func mark(_ name: String) {
        marks[name] = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    }

    func finish(_ directory: URL) async throws {
        try await stream.stopCapture()
        try frames.queue.sync {
            let folder = directory.appendingPathComponent("motion")
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try frames.save(folder)
            let data: [String: Any] = ["events": marks, "times": frames.times,
                                       "width": frames.width, "height": frames.height]
            try JSONSerialization.data(withJSONObject: data, options: [.sortedKeys])
                .write(to: folder.appendingPathComponent("clock.json"))
        }
    }
}
