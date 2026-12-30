import AppKit
import ScreenCaptureKit

// Record the exposed edge, glass, cut edge, later sibling and stationary lens
// from the same compositor buffer. Rows are indexed in 2× content pixels.
@available(macOS 26, *)
@MainActor private func recordShapeMotion(window: NSWindow, directory: URL, metalLayer: CAMetalLayer?, fractional: Bool) async throws {
    let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
    let config = recording.config
    guard window.backingScaleFactor == 2, config.width == 1040,
          [704, 768, 770].contains(config.height) else {
        throw ReplayError(message: "Expected a 520 × 352 pt shape board at 2×")
    }
    let top = config.height == 704 ? 0 : 64
    if fractional {
        // Keep the original backing pixels and color profile, discarding
        // only the GPUI title bar and any lower window border.
        let crop = CGRect(x: 0, y: top, width: 1040, height: 704)
        let steps = Array(0...8) + Array((-8...7).reversed()) + Array(-7...0)
        for index in steps.indices {
            if index > 0 {
                recording.key(true, "\u{f703}", 124)
                recording.key(false, "\u{f703}", 124)
            }
            try await Task.sleep(for: .milliseconds(400))
            try ControlRecording.checkWindow(window, control: "Metal shapes", phase: "before step \(index)")
            let shot = try await SCScreenshotManager.captureImage(contentFilter: recording.filter, configuration: config)
            try ControlRecording.checkWindow(window, control: "Metal shapes", phase: "after step \(index)")
            guard NSApp.isActive, shot.width == config.width, shot.height == config.height,
                  let image = shot.cropping(to: crop),
                  let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])
            else { throw ReplayError(message: "Invalid Metal shape capture at step \(index)") }
            try png.write(to: directory.appendingPathComponent("step-\(index).png"))
        }
        var info = shapeConditions(window, metalLayer)
        info["keyWindow"] = window.isKeyWindow
        info["input"] = "scripted right arrow"
        info["quarterSteps"] = steps
        info["axes"] = ["x", "y", "xy"]
        info["settleMs"] = 400
        try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
            .write(to: directory.appendingPathComponent("conditions.json"))
        return
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.colorSpaceName = CGColorSpace.sRGB
    config.queueDepth = 6
    let rows = [24, 65, 128, 148, 344, 576]
    let frames = ControlFrames(x: 0, y: top, width: 1040, height: 704,
        sourceWidth: config.width, sampledRows: rows.map { top + $0 })
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    var events = [[String: Any]]()
    func requireFocus() throws {
        guard window.isKeyWindow && NSApp.isActive else {
            throw ReplayError(message: "Shape motion window lost focus")
        }
    }
    func move(_ phase: String, _ step: Int, _ holdMs: Int) async throws {
        try requireFocus()
        let ms = (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000
        events.append(["phase": phase, "step": step, "ms": ms])
        let code: UInt16 = [29, 18, 19, 20, 21][step]
        recording.key(true, String(step), code)
        recording.key(false, String(step), code)
        try await Task.sleep(for: .milliseconds(holdMs))
    }
    for step in [0, 1, 2, 3, 4, 0] { try await move("anchor", step, 350) }
    for (phase, interval) in [("slow", 50), ("fast", 16)] {
        for step in [1, 2, 3, 4, 3, 2, 1, 0] {
            try await move(phase, step, interval)
        }
        try await Task.sleep(for: .milliseconds(350))
    }
    try requireFocus()
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }
    var info = shapeConditions(window, metalLayer)
    info.merge([
        "commands": events, "rows": rows, "width": config.width, "window_height": config.height,
        "frames_ms": frames.times.map { ($0 - start) * 1000 }
    ]) { current, _ in current }
    try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("timeline.json"))
    try await recording.capture(to: directory.appendingPathComponent("restored.png"))
}

@MainActor private func shapeConditions(_ window: NSWindow, _ metalLayer: CAMetalLayer?) -> [String: Any] {
    let ws = NSWorkspace.shared
    var info: [String: Any] = [
        "scale": window.backingScaleFactor,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "appearance": window.effectiveAppearance.name.rawValue, "key": window.isKeyWindow,
        "active": NSApp.isActive, "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency
    ]
    if let metalLayer { info["drawable_limit"] = metalLayer.maximumDrawableCount }
    return info
}

@available(macOS 26, *)
@MainActor func startShapeMotion(window: NSWindow, directory: URL, metalLayer: CAMetalLayer? = nil, fractional: Bool = false) {
    Task { @MainActor in
        do {
            NSApp.setActivationPolicy(.regular)
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
            if fractional {
                try await ControlRecording.prepareWindow(window, control: "Metal shapes")
            } else {
                try await Task.sleep(for: .milliseconds(800))
            }
            try await recordShapeMotion(window: window, directory: directory, metalLayer: metalLayer, fractional: fractional)
            exit(0)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_shape_motion")
public func startGPUIShapeMotion(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>, _ fractional: Bool) {
    guard #available(macOS 26, *) else { fatalError("Shape motion requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    guard let layer = host.layer as? CAMetalLayer else { fatalError("Expected a Metal window") }
    startShapeMotion(window: host.window!, directory: URL(fileURLWithPath: String(cString: path)),
                     metalLayer: layer, fractional: fractional)
}
