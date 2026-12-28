import AppKit
import ScreenCaptureKit

typealias SliderCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
private func recordSlider(windowID: Int, scale: CGFloat, directory: URL, stepped: Bool, drawableLimit: Int?, command: @escaping SliderCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    let config = recording.config
    guard scale == 2, config.width == 720, [680, 682].contains(config.height) else {
        throw ReplayError(message: "Expected a 360 × 340 pt slider window at 2×")
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    let frames = ControlFrames(x: 160, y: config.height - 380, width: 400, height: 80, sourceWidth: 720)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    func elapsed() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
    let regrip = ProcessInfo.processInfo.environment["GLASS_SLIDER_REGRIP"] == "1"
    let strokes = ProcessInfo.processInfo.environment["GLASS_SLIDER_STROKES"] == "1"
    var values = [Int32]()
    var events = [[String: Any]]()
    var x: CGFloat = stepped ? 205 : 180
    func phase(_ name: String, _ type: NSEvent.EventType?, _ to: CGFloat,
               steps: Int = 1, interval: Int = 0, hold: Int = 400) async throws {
        let from = x
        var times = [Double]()
        for step in 1...steps {
            x = from + (to - from) * CGFloat(step) / CGFloat(steps)
            times.append(elapsed())
            if let type { recording.mouse(type, x, 170) }
            if step < steps { try await Task.sleep(for: .milliseconds(interval)) }
        }
        try await Task.sleep(for: .milliseconds(hold))
        events.append(["name": name, "from": from, "to": to, "times": times, "end": elapsed()])
        if regrip || strokes { values.append(await command(0)) }
    }
    if strokes {
        guard !stepped && !regrip else { throw ReplayError(message: "Strokes require a continuous slider") }
        // Compare 60 pt at three cadences with identical 5 pt increments,
        // then isolate travel distance at 10 pt per 20 ms. Keep the thumb
        // held until the previous stroke's recoil has ended.
        let paths = [(60, 12, 40), (30, 3, 20), (60, 4, 20), (60, 12, 20),
                     (80, 8, 20), (60, 12, 10), (60, 6, 20)]
        try await phase("rest", nil, 180)
        try await phase("lift", .leftMouseDown, 180)
        for (leg, (points, count, interval)) in paths.enumerated() {
            try await phase("out-\(leg)", .leftMouseDragged, 180 + CGFloat(points),
                            steps: count, interval: interval, hold: 420)
            try await phase("back-\(leg)", .leftMouseDragged, 180,
                            steps: count, interval: interval, hold: 420)
        }
        try await phase("release", .leftMouseUp, 180)
    } else if regrip {
        // Catch the returning lens at the same stop. Each 58 pt stroke
        // spans exactly a quarter of the continuous thumb's 232 pt path.
        guard !stepped else { throw ReplayError(message: "Re-grip requires a continuous slider") }
        try await phase("rest", nil, 180)
        let holds = [(18, 44), (50, 80), (105, 110), (160, 80), (230, 44), (420, 110)]
        for (leg, (pause, gap)) in holds.enumerated() {
            let target: CGFloat = leg.isMultiple(of: 2) ? 238 : 180
            try await phase("press-\(leg)", .leftMouseDown, x, hold: 240)
            try await phase("drag-\(leg)", .leftMouseDragged, target, steps: 4, interval: 18, hold: pause)
            try await phase("drop-\(leg)", .leftMouseUp, target, hold: gap)
            try await phase("catch-\(leg)", .leftMouseDown, target, hold: 260)
            try await phase("release-\(leg)", .leftMouseUp, target, hold: 260)
        }
    } else if stepped {
        try await phase("rest", nil, 205)
        try await phase("lift", .leftMouseDown, 205)
        for leg in 0..<8 {
            try await phase("drag-\(leg)", .leftMouseDragged, leg.isMultiple(of: 2) ? 105 : 205,
                            steps: 10, interval: 16, hold: 500)
        }
        try await phase("release", .leftMouseUp, 205, hold: 500)
    } else {
        try await phase("rest", nil, 180)
        try await phase("lift", .leftMouseDown, 180)
        try await phase("slow", .leftMouseDragged, 240, steps: 12, interval: 40)
        try await phase("fast", .leftMouseDragged, 120, steps: 12, interval: 16)
        try await phase("out", .leftMouseDragged, 216, steps: 8, interval: 16, hold: 16)
        try await phase("back", .leftMouseDragged, 144, steps: 6, interval: 16)
        try await phase("release", .leftMouseUp, 144, hold: 500)
        try await phase("relift", .leftMouseDown, 144)
        try await phase("return", .leftMouseDragged, 180, steps: 6, interval: 20, hold: 20)
        try await phase("drop", .leftMouseUp, 180, hold: 600)
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }
    let ws = NSWorkspace.shared
    var receipt: [String: Any] = ["events": events, "windowHeightPx": config.height, "final": await command(0),
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "key": await MainActor.run { NSApp.keyWindow?.windowNumber == windowID }, "frames_ms": frames.times.map { ($0-start)*1000 },
        "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scale,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast]
    if regrip || strokes { receipt["phaseValues"] = values }
    if stepped {
        let count = await command(5)
        var values = [Int32]()
        for i in 0..<count { values.append(await command(100 + i)) }
        receipt["edits"] = values
    }
    if let mode = ProcessInfo.processInfo.environment["GLASS_SLIDER_SCHEDULE"] {
        receipt["schedule"] = mode
        if mode != "swiftui" {
            if let drawableLimit { receipt["drawable_limit"] = drawableLimit }
            receipt["changes"] = await command(5)
            receipt["declined"] = await command(6)
        }
        // A stale stream alone cannot tell whether the window also stayed stale.
        try await recording.capture(to: directory.appendingPathComponent("settled.png"))
    }
    try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted,.sortedKeys])
        .write(to: directory.appendingPathComponent("timeline.json"))
}
@available(macOS 26, *)
@MainActor func startSliderReplay(window: NSWindow, directory: URL, stepped: Bool = false,
                                  metalLayer: CAMetalLayer? = nil, command: @escaping SliderCommand) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Slider window must be key") }
            if let client = ProcessInfo.processInfo.environment["GLASS_SLIDER_FOCUS_CLIENT"] {
                let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                try await checkFocus(recording, client: client, directory: directory, command: command)
            } else if ProcessInfo.processInfo.environment["GLASS_SLIDER_GEOMETRY"] == "1" {
                let scale = window.backingScaleFactor
                let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
                guard scale == 2, recording.config.width == 1816, [944, 946].contains(recording.config.height) else {
                    throw ReplayError(message: "Expected 908 × 472 pt at 2×")
                }
                try await recording.capture(to: directory.appendingPathComponent("rails.png"))
                let conditions: [String: Any] = [
                    "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scale,
                    "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua,
                    "increaseContrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
                ]
                try JSONSerialization.data(withJSONObject: conditions, options: [.prettyPrinted, .sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
            } else {
                try await recordSlider(windowID: window.windowNumber, scale: window.backingScaleFactor,
                                       directory: directory, stepped: stepped,
                                       drawableLimit: metalLayer?.maximumDrawableCount, command: command)
            }
            guard window.isKeyWindow else { throw ReplayError(message: "Slider window lost focus") }
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_slider_replay")
public func startGPUISliderReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Slider comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    let stepped = ProcessInfo.processInfo.environment["GLASS_SLIDER_STEPPED"] == "1"
    startSliderReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path)),
                      stepped: stepped, metalLayer: host.layer as? CAMetalLayer) {
        command(context, $0)
    }
}

// Run AX out of process so the main thread can answer accessibility queries.
@available(macOS 26, *)
private func checkFocus(_ recording: ControlRecording, client: String, directory: URL,
                        command: @escaping SliderCommand) async throws {
    var samples: [[String: Any]] = []
    func sample(_ name: String, _ action: String = "observe") async throws {
        try await Task.sleep(for: .milliseconds(230))
        let task = Process()
        task.executableURL = URL(fileURLWithPath: client)
        task.arguments = [String(getpid()), directory.appendingPathComponent(name + ".json").path, action]
        try task.run()
        task.waitUntilExit()
        guard task.terminationStatus == 0 else { throw ReplayError(message: "AX observation failed at " + name) }
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        samples.append(["stage": name, "value": await command(0), "changes": await command(5),
                        "key": await MainActor.run { NSApp.keyWindow?.windowNumber == recording.windowID }])
    }
    func arrow() {
        for down in [true, false] { recording.key(down, "\u{f703}", 124) }
    }
    try await sample("rest")
    try await sample("focus", "focus")
    arrow()
    try await sample("right")
    _ = await command(2)
    try await sample("disabled")
    arrow()
    try await sample("blocked")
    try await sample("blocked-ax", "increment")
    _ = await command(3)
    try await sample("restored")
    try await sample("refocus", "focus")
    arrow()
    try await sample("retry")
    try await sample("increment", "increment")
    let ws = NSWorkspace.shared
    let report: [String: Any] = [
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua },
        "scale": await MainActor.run { NSApp.keyWindow?.backingScaleFactor ?? 0 },
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast, "states": samples
    ]
    try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}
