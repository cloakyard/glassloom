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
                                 scrolling: Bool = false, settle: Bool = false, preference: (() -> Bool?)? = nil,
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
            func elapsed() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
            @MainActor func send(_ value: Int) throws {
                guard window.isKeyWindow else { throw ReplayError(message: "Toolbar lost focus") }
                events.append(["ms": elapsed(), (scrolling ? "offset" : "gap"): Double(value)])
                change(Int32(value))
            }
            var stops = [[String: Any]]()
            if settle {
                // A stream can stay idle when nothing is invalidated. Request a separate
                // still during every hold, including repeated stops at the same offset.
                let plan = try String(contentsOfFile: "reference/groups/settle.csv", encoding: .utf8)
                var position = 0
                for row in plan.split(separator: "\n").dropFirst() {
                    let fields = row.split(separator: ",")
                    let name = String(fields[0]), target = Int(fields[1])!, step = Int(fields[2])!
                    let begin = elapsed()
                    while position != target {
                        position = step == 0 ? target : position + (target > position ? 1 : -1)
                        try send(position)
                        if position != target { try await Task.sleep(for: .milliseconds(step), tolerance: .zero) }
                    }
                    let stop = elapsed()
                    try await Task.sleep(for: .milliseconds(Int(fields[3])!))
                    guard window.isKeyWindow else { throw ReplayError(message: "Toolbar lost focus") }
                    let request = elapsed()
                    try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
                    stops.append(["name": name, "start_ms": begin, "stop_ms": stop,
                                  "request_ms": request, "captured_ms": elapsed()])
                }
            } else {
                let offsets = Array(1...64) + Array((0..<64).reversed())
                let commands = scrolling ? offsets.map { ($0, 16) } : [(4, 800), (32, 800), (4, 140), (32, 800)]
                for (value, hold) in commands {
                    try send(value)
                    try await Task.sleep(for: .milliseconds(hold), tolerance: .zero)
                }
                if scrolling { try await Task.sleep(for: .milliseconds(300)) }
            }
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
            if settle { receipt["stops"] = stops }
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
                     scrolling: scrolling != 0, settle: scrolling == 2, completion: { command(context, -1) }) {
        command(context, $0)
    }
}
