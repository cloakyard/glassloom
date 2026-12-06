import AppKit
import CoreMedia
import CoreVideo
import ScreenCaptureKit

let appReducedMotion = ProcessInfo.processInfo.environment["GPUI_GLASS_APP_REDUCED"] == "1"

// Copy only the 44 pt pair with 32 pt container spacing. Encode after the run so
// image compression and disk I/O never block delivery of the next frame.
@available(macOS 26, *)
private final class ToolbarFrames: NSObject, SCStreamOutput {
    let queue = DispatchQueue(label: "toolbar.frames")
    let width = 320
    let height = 128
    var times = [Double]()
    var pixels = Data()

    func stream(_ stream: SCStream, didOutputSampleBuffer buffer: CMSampleBuffer, of type: SCStreamOutputType) {
        guard let frame = buffer.imageBuffer,
              let info = (CMSampleBufferGetSampleAttachmentsArray(buffer, createIfNecessary: false)
                          as? [[SCStreamFrameInfo: Any]])?.first,
              let status = info[.status] as? Int, status == SCFrameStatus.complete.rawValue,
              CVPixelBufferGetPixelFormatType(frame) == kCVPixelFormatType_32BGRA,
              CVPixelBufferGetWidth(frame) == 640, CVPixelBufferGetHeight(frame) >= 640,
              CVPixelBufferLockBaseAddress(frame, .readOnly) == kCVReturnSuccess else { return }
        defer { CVPixelBufferUnlockBaseAddress(frame, .readOnly) }
        let base = CVPixelBufferGetBaseAddress(frame)!.assumingMemoryBound(to: UInt8.self)
        let stride = CVPixelBufferGetBytesPerRow(frame)
        for y in 336..<(336 + height) {
            pixels.append(base + y * stride + 160 * 4, count: width * 4)
        }
        times.append(buffer.presentationTimeStamp.seconds)
    }

    func save(_ directory: URL) throws {
        guard !times.isEmpty else { throw ReplayError(message: "No complete toolbar frames") }
        try pixels.write(to: directory.appendingPathComponent("frames.bgra"))
    }
}

@available(macOS 26, *)
@MainActor func startGroupMotion(window: NSWindow, directory: URL,
                                 scrolling: Bool = false, preference: (() -> Bool?)? = nil,
                                 completion: @escaping () -> Void = {}, change: @escaping (Int32) -> Void) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(700))
            let scale = window.backingScaleFactor
            guard scale == 2, window.isKeyWindow else { throw ReplayError(message: "Expected a key 2× window") }
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
            let config = recording.config
            config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
            config.pixelFormat = kCVPixelFormatType_32BGRA
            config.queueDepth = 6
            let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
            let frames = ToolbarFrames()
            try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
            try await stream.startCapture()
            try await Task.sleep(for: .milliseconds(300))
            let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
            var events = [[String: Double]]()
            // Move two full periods in each direction. Record actual command times and
            // let the verifier read the presented phase from the uncovered backdrop.
            let offsets = Array(1...64) + Array((0..<64).reversed())
            let commands = scrolling ? offsets.map { ($0, 16) } : [(4, 800), (32, 800), (4, 140), (32, 800)]
            for (value, hold) in commands {
                guard window.isKeyWindow else { throw ReplayError(message: "Toolbar lost focus") }
                let time = CMClockGetTime(CMClockGetHostTimeClock()).seconds
                change(Int32(value))
                events.append(["ms": (time - start) * 1000, (scrolling ? "offset" : "gap"): Double(value)])
                try await Task.sleep(for: .milliseconds(hold), tolerance: .zero)
            }
            if scrolling { try await Task.sleep(for: .milliseconds(300)) }
            try await stream.stopCapture()
            try frames.queue.sync { try frames.save(directory) }
            let ws = NSWorkspace.shared
            var receipt: [String: Any] = [
                "appReducedMotion": appReducedMotion,
                "events": events, "frames_ms": frames.times.map { ($0 - start) * 1000 },
                "os": ProcessInfo.processInfo.operatingSystemVersionString,
                "scale": scale, "key": window.isKeyWindow,
                "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua,
                "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
                "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
                "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast
            ]
            if let preference {
                guard let value = preference(), value == ws.accessibilityDisplayShouldReduceMotion else {
                    throw ReplayError(message: "SwiftUI and AppKit motion preferences disagree")
                }
                receipt["swiftUIReduceMotion"] = value
            }
            try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted, .sortedKeys])
                .write(to: directory.appendingPathComponent("timeline.json"))
            completion()
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_group_motion")
public func startGPUIGroupMotion(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ scrolling: UInt8, _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Void) {
    guard #available(macOS 26, *) else { fatalError("Toolbar replay requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startGroupMotion(window: host.window!, directory: URL(fileURLWithPath: String(cString: path)),
                     scrolling: scrolling != 0, completion: { command(context, -1) }) {
        command(context, $0)
    }
}
