import AppKit
import ScreenCaptureKit

struct ReplayError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

@available(macOS 26, *)
struct ControlRecording {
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
