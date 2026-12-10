import AppKit
import ApplicationServices
import ScreenCaptureKit
import Metal

// A separate AX client makes the OS deliver its action to the target's normal event loop.
@discardableResult private func inspectButton(_ mode: String, title: String? = nil) throws -> Bool {
    guard let path = ProcessInfo.processInfo.environment["GLASS_BUTTON_AX_CLIENT"] else {
        throw ReplayError(message: "Set GLASS_BUTTON_AX_CLIENT to the built accessibility client")
    }
    let client = Process()
    client.executableURL = URL(fileURLWithPath: path)
    client.arguments = [String(getpid()), mode] + (title.map { [$0] } ?? [])
    try client.run()
    client.waitUntilExit()
    if mode == "focus" && client.terminationStatus == 3 { return false }
    if client.terminationStatus != 0 { throw ReplayError(message: "Accessibility check failed: " + mode) }
    return true
}

typealias ButtonCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
@MainActor private func captureStrokeMask(_ recording: ControlRecording, directory: URL,
                                         command: @escaping ButtonCommand) async throws {
    // Fix the stroke mask on a flat field before any photographic comparisons.
    for (op, name): (Int32, String) in [(30, "enabled"), (31, "disabled")] {
        _ = command(op)
        try await Task.sleep(for: .milliseconds(300))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
    }
}

// Both entry points evaluate their view on the main thread. Record only
// the first evaluation of each requested step, including coalesced updates.
@MainActor private enum ScrollTrace {
    static var schedule = "swiftui"
    static var drawables: DrawableTrace?
    static var start: Double?
    static var step = 0
    static var views = [[String: Double]]()
    static var receipts = [[String: Double]]()
    static weak var inputView: NSView?
}

// Each trial owns its callbacks. Late completions from a previous trial can
// never be attributed to a new wheel sequence. Zero means Metal skipped the
// drawable. An absent presented_ms means no callback arrived before sampling.
private final class DrawableTrace: @unchecked Sendable {
    private let lock = NSLock()
    private var rows = [[String: Double]]()
    private var latestStep = -1
    private var firstEncoding = 0.0
    private var acknowledged = false
    private var stops = [[String: Double]]()

    // GPUI calls this only for speculative keep-alives. The timeout
    // control withholds acknowledgments from the decision, not the trace.
    func allowRepeat(step: Int, start: Double, ignore: Bool) -> Bool {
        lock.withLock {
            guard step > 0, latestStep == step else { return true }
            if stops.last?["step"] == Double(step) { return false }
            let ms = (CMClockGetTime(CMClockGetHostTimeClock()).seconds-start)*1000
            let confirmed = acknowledged && !ignore
            guard confirmed || ms-firstEncoding >= 120 else { return true }
            stops.append(["step": Double(step), "ms": ms, "confirmed": confirmed ? 1 : 0])
            return false
        }
    }

    func decisions() -> [[String: Double]] { lock.withLock { stops } }

    func record(_ drawable: MTLDrawable, _ buffer: MTLCommandBuffer, start: Double,
                step: Int, transaction: Bool, imageX: Float) {
        let now = CMClockGetTime(CMClockGetHostTimeClock()).seconds
        let index = lock.withLock {
            if latestStep != step {
                latestStep = step
                firstEncoding = (now-start)*1000
                acknowledged = false
            }
            rows.append(["id": Double(drawable.drawableID), "step": Double(step),
                         "image_x_px": Double(imageX), "transaction": transaction ? 1 : 0,
                         "encoded_ms": (now-start)*1000])
            return rows.count-1
        }
        buffer.addCompletedHandler { [self] completed in
            lock.withLock {
                rows[index]["completed"] = completed.status == .completed ? 1 : 0
                rows[index]["gpu_end_ms"] = (completed.gpuEndTime-start)*1000
            }
        }
        drawable.addPresentedHandler { [self] shown in
            let stamp = shown.presentedTime
            lock.withLock {
                rows[index]["presented_ms"] = stamp == 0 ? 0 : (stamp-start)*1000
                rows[index]["callback_ms"] = (CMClockGetTime(CMClockGetHostTimeClock()).seconds-start)*1000
                // A late callback from an older input must not stop a newer scene.
                if stamp > 0 && step == latestStep { acknowledged = true }
            }
        }
    }

    func snapshot() -> [[String: Double]] { lock.withLock { rows } }
}

@_cdecl("probe_button_allow_repeat")
@MainActor func probeButtonAllowRepeat() -> Bool {
    guard let trace = ScrollTrace.drawables, let start = ScrollTrace.start else { return true }
    return trace.allowRepeat(step: ScrollTrace.step, start: start, ignore: ScrollTrace.schedule == "timeout")
}

@_cdecl("probe_button_drawable")
@MainActor func probeButtonDrawable(_ drawable: UnsafeMutableRawPointer, _ buffer: UnsafeMutableRawPointer,
                                     _ transaction: Bool, _ imageX: Float) {
    guard let trace = ScrollTrace.drawables, let start = ScrollTrace.start else { return }
    // GPUI lends both Metal objects only for registration. Neither handler
    // captures the originating command buffer or drawable.
    let target = Unmanaged<AnyObject>.fromOpaque(drawable).takeUnretainedValue() as! MTLDrawable
    let commands = Unmanaged<AnyObject>.fromOpaque(buffer).takeUnretainedValue() as! MTLCommandBuffer
    trace.record(target, commands, start: start, step: ScrollTrace.step, transaction: transaction, imageX: imageX)
}

@MainActor func setButtonInputView(_ view: NSView) { ScrollTrace.inputView = view }

@_cdecl("probe_button_input")
@MainActor func probeButtonInput(_ kind: Int32, _ offset: Int32) {
    guard let start = ScrollTrace.start else { return }
    let ms = (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000
    ScrollTrace.receipts.append(["step": Double(ScrollTrace.step), "kind": Double(kind),
                                 "ms": ms, "offset": Double(offset)])
}

@_cdecl("probe_button_layer_cost")
@MainActor func probeButtonLayerCost(_ micros: Double) {
    guard let last = ScrollTrace.receipts.indices.last else { return }
    ScrollTrace.receipts[last]["layer_us"] = micros
}

// Deliver locally to the fixture view. No global event posting or pointer movement.
@MainActor private func sendInput(_ type: NSEvent.EventType, offset: Int = 0, delta: Int32 = 0) throws {
    guard let view = ScrollTrace.inputView, let window = view.window, window.isKeyWindow else {
        throw ReplayError(message: "Missing button input view")
    }
    let point = NSPoint(x: 170 - CGFloat(offset), y: window.contentLayoutRect.height - 137)
    guard view.bounds.contains(view.convert(point, from: nil)) else {
        throw ReplayError(message: "Input outside strip at \(point), view \(view.bounds)")
    }
    if type == .scrollWheel {
        // Windowless pixel events retain the supplied location. Express it in
        // the receiving window's coordinates, flipping the Core Graphics y axis.
        guard let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2,
                                  wheel1: 0, wheel2: delta, wheel3: 0) else {
            throw ReplayError(message: "Cannot construct wheel event")
        }
        wheel.location = NSPoint(x: point.x, y: NSScreen.screens[0].frame.maxY - point.y)
        guard let event = NSEvent(cgEvent: wheel), event.hasPreciseScrollingDeltas,
              event.scrollingDeltaX == CGFloat(delta), event.locationInWindow == point else {
            throw ReplayError(message: "Unexpected wheel geometry")
        }
        view.scrollWheel(with: event)
        return
    }
    guard let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: [],
        timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
        context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseUp ? 0 : 1) else {
        throw ReplayError(message: "Cannot construct mouse event")
    }
    switch type {
    case .leftMouseDown: view.mouseDown(with: event)
    case .leftMouseDragged: view.mouseDragged(with: event)
    case .leftMouseUp: view.mouseUp(with: event)
    default: throw ReplayError(message: "Unknown button input")
    }
}

@_cdecl("probe_button_rendered")
@MainActor func probeButtonRendered(_ offset: Int32) {
    guard let start = ScrollTrace.start,
          ScrollTrace.views.last?["step"] != Double(ScrollTrace.step) else { return }
    let ms = (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000
    ScrollTrace.views.append(["step": Double(ScrollTrace.step), "ms": ms, "offset": Double(offset)])
}

// Pace a continuous wheel sweep from this window's actual display link.
// The requested rate is a hint. Record each target interval and callback.
@available(macOS 26, *)
@MainActor private final class StripeClock: NSObject {
    let ticks = AsyncStream<(Double, Double, Double)>.makeStream(bufferingPolicy: .bufferingNewest(1))
    @objc func tick(_ link: CADisplayLink) {
        ticks.continuation.yield((link.timestamp, link.targetTimestamp,
                                  CMClockGetTime(CMClockGetHostTimeClock()).seconds))
    }

    func sweep(_ window: NSWindow, hz: Int, start: Double, returning: Bool = false,
               gapMS: Int? = nil, singleFrom: Int? = nil, reverseImmediately: Bool = false,
               pairedFirst: Bool? = nil) async throws -> [[String: Double]] {
        let link = window.displayLink(target: self, selector: #selector(tick(_:)))
        let fps = Float(hz)
        link.preferredFrameRateRange = CAFrameRateRange(minimum: fps, maximum: fps, preferred: fps)
        link.add(to: .main, forMode: .common)
        let timeout = Task {
            try await Task.sleep(for: .seconds(30))
            ticks.continuation.finish()
        }
        defer { timeout.cancel(); link.invalidate(); ticks.continuation.finish() }
        var events = [[String: Double]]()
        // On restart deliver input on the first callback of a fresh link.
        // Do not prime the display during the idle interval.
        let base = returning || singleFrom != nil ? ScrollTrace.step : 0
        // A negative gap is the single-event control. Keep the display link
        // alive only until the last requested event in each burst.
        let count = singleFrom != nil ? 1 : (gapMS.map { $0 < 0 ? 1 : 2 } ?? (returning ? 48 : (reverseImmediately ? 432 : 384)))
        var warmup = returning || singleFrom != nil ? 0 : 12
        func dispatch(_ stamp: Double, _ target: Double, _ callback: Double) throws {
            guard window.isKeyWindow else { throw ReplayError(message: "Stripe window lost focus") }
            let index = events.count + 1
            ScrollTrace.step = base + index
            let backward = returning || (reverseImmediately && index > 384)
            let offset = singleFrom.map { $0 - 1 } ?? (backward ? 768 - ScrollTrace.step : index)
            let now = CMClockGetTime(CMClockGetHostTimeClock()).seconds
            events.append(["ms": (now-start)*1000, "offset": Double(offset),
                           "callback_ms": (callback-start)*1000, "interval_ms": (target-stamp)*1000,
                           "target_ms": (target-start)*1000])
            try sendInput(.scrollWheel, delta: backward || singleFrom != nil ? -1 : 1)
            guard ScrollTrace.receipts.count == ScrollTrace.step,
                  ScrollTrace.receipts.last?["offset"] == Double(offset) else {
                throw ReplayError(message: "Stripe wheel delivery failed at \(offset)")
            }
        }
        var skipTick = false
        for await (stamp, target, callback) in ticks.stream {
            guard window.isKeyWindow else { throw ReplayError(message: "Stripe window lost focus") }
            if warmup > 0 { warmup -= 1; continue }
            if let gapMS, let first = events.first?["ms"], (callback-start)*1000 < first + Double(gapMS) {
                continue
            }
            if skipTick { skipTick = false; continue }
            try dispatch(stamp, target, callback)
            // Each pair occupies two display ticks. For a short pair, yield
            // the main actor for 1 ms after delivery, then leave tick two
            // empty. Retain the actual dispatch times and the shared tick.
            if let pairedFirst, events.count % 2 == 1 {
                let block = ((events.count - 1) / 12) % 4
                if (block == 0 || block == 3) == pairedFirst {
                    try await Task.sleep(for: .milliseconds(1), tolerance: .zero)
                    try dispatch(stamp, target, callback)
                    skipTick = true
                }
            }
            if events.count == count { return events }
        }
        throw ReplayError(message: "Display link timed out")
    }
}

// Compare two capture APIs with a second filter. Include only this fixture
// window, and restrict the source rectangle to the measured button crop.
@available(macOS 26, *)
@MainActor private func displayCrop(_ window: NSWindow) async throws -> (SCContentFilter, SCStreamConfiguration) {
    guard CGPreflightScreenCaptureAccess() else { throw ReplayError(message: "Filtered display capture unavailable") }
    let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: true)
    guard let source = content.windows.first(where: { $0.windowID == CGWindowID(window.windowNumber) }),
          let display = content.displays.first(where: { $0.frame.contains(source.frame) }),
          window.isKeyWindow else { throw ReplayError(message: "Keep the fixture on one display") }
    let filter = SCContentFilter(display: display, including: [source])
    filter.includeMenuBar = false
    let config = SCStreamConfiguration()
    config.showsCursor = false
    config.sourceRect = CGRect(x: source.frame.minX - display.frame.minX + 214,
                               y: source.frame.minY - display.frame.minY + 212, width: 112, height: 40)
    config.width = 224
    config.height = 80
    config.pixelFormat = kCVPixelFormatType_32BGRA
    return (filter, config)
}

@available(macOS 26, *)
@MainActor private func displaySample(_ window: NSWindow, path: URL) async throws -> Bool {
    guard CGPreflightScreenCaptureAccess() else { return false }
    let (filter, config) = try await displayCrop(window)
    let frames = ControlFrames(x: 0, y: 0, width: 224, height: 80, sourceWidth: 224)
    let stream = SCStream(filter: filter, configuration: config, delegate: nil)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    try await Task.sleep(for: .milliseconds(300))
    let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
    try await stream.stopCapture()
    guard window.isKeyWindow, let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:]),
          let pixels = frames.queue.sync(execute: { frames.times.isEmpty ? nil : frames.pixels.suffix(224*80*4) })
    else { throw ReplayError(message: "Missing filtered display capture") }
    try pixels.write(to: path.appendingPathComponent("display.bgra"))
    try png.write(to: path.appendingPathComponent("display.crop.png"))
    return true
}

// Keep the model fixed while sampling the original stream, a separate
// screenshot, a fresh stream, and finally an explicit view invalidation.
@available(macOS 26, *)
@MainActor private func settlingStudy(_ recording: ControlRecording, window: NSWindow, directory: URL,
                                      command: @escaping ButtonCommand, brick: Bool) async throws {
    let path = directory.appendingPathComponent(brick ? "brick" : "stripes")
    try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true)
    _ = command(brick ? 600 : 700)
    try await Task.sleep(for: .milliseconds(300))
    let clock = CMClockGetHostTimeClock()
    let start = CMClockGetTime(clock).seconds
    func now() -> Double { (CMClockGetTime(clock).seconds - start) * 1000 }
    var samples = [[String: Any]]()
    var events = [[String: Double]]()
    var frames = ControlFrames(x: 428, y: 424, width: 224, height: 80, sourceWidth: 720)
    func begin() async throws -> SCStream {
        let stream = SCStream(filter: recording.filter, configuration: recording.config, delegate: nil)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        try await Task.sleep(for: .milliseconds(220))
        return stream
    }
    func sample(_ name: String, still: Bool = true) async throws {
        guard window.isKeyWindow else { throw ReplayError(message: "Settling window lost focus") }
        let sink = frames
        let snapshot = sink.queue.sync { (sink.times.count, sink.times.last, sink.pixels.suffix(224*80*4)) }
        guard let time = snapshot.1 else { throw ReplayError(message: "Missing frame at " + name) }
        let ms = now()
        try snapshot.2.write(to: path.appendingPathComponent(name + ".bgra"))
        if still { try await recording.capture(to: path.appendingPathComponent(name + ".png")) }
        samples.append(["name": name, "ms": ms, "end_ms": now(), "count": snapshot.0,
                        "frame_ms": (time-start)*1000, "step": ScrollTrace.step,
                        "view": ScrollTrace.views.last?["offset"] ?? -1])
    }
    ScrollTrace.step = 0
    ScrollTrace.receipts = []
    ScrollTrace.views = []
    ScrollTrace.start = start
    defer { ScrollTrace.start = nil }
    let stream = try await begin()
    try await sample("initial")
    if brick {
        // Vary input spacing. Every burst returns to zero with a final 1 pt step.
        for cycle in 0..<12 {
            let interval = [8, 12, 16][cycle % 3]
            for step in 1...16 {
                ScrollTrace.step += 1
                let offset = min(step, 16-step)
                events.append(["ms": now(), "offset": Double(offset)])
                try sendInput(.scrollWheel, delta: step <= 8 ? 1 : -1)
                guard ScrollTrace.receipts.count == events.count,
                      ScrollTrace.receipts.last?["offset"] == Double(offset) else {
                    throw ReplayError(message: "Missed Brick wheel step")
                }
                if step < 16 { try await Task.sleep(for: .milliseconds(interval), tolerance: .zero) }
            }
            try await Task.sleep(for: .milliseconds(300))
            try await sample("rest-\(cycle)")
            _ = command(70)
            try await Task.sleep(for: .milliseconds(150))
            try await sample("redraw-\(cycle)", still: false)
        }
    } else {
        events = try await StripeClock().sweep(window, hz: 60, start: start)
        for delay in [80, 300, 1000] {
            let remaining = Double(delay) - (now() - events.last!["ms"]!)
            if remaining > 0 { try await Task.sleep(for: .milliseconds(remaining)) }
            try await sample("rest-\(delay)")
        }
    }
    try await stream.stopCapture()
    try await recording.capture(to: path.appendingPathComponent("stopped.png"))
    var display = false
    if !brick {
        frames = ControlFrames(x: 428, y: 424, width: 224, height: 80, sourceWidth: 720)
        let restarted = try await begin()
        try await sample("fresh")
        _ = command(70)
        try await Task.sleep(for: .milliseconds(300))
        try await sample("redraw")
        try await restarted.stopCapture()
        display = try await displaySample(window, path: path)
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = [
        "display": display, "events": events, "samples": samples, "receipts": ScrollTrace.receipts, "views": ScrollTrace.views,
        "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": window.backingScaleFactor,
        "key": window.isKeyWindow, "actions": command(0), "focus": command(6), "schedule": ScrollTrace.schedule,
        "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua,
        "keyboardNavigation": NSApp.isFullKeyboardAccessEnabled,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.sortedKeys])
        .write(to: path.appendingPathComponent("timeline.json"))
}

// Use the same window and grid as the settled study. Capture the Large
// Soundings button plus exposed photo pixels for independent registration.
@available(macOS 26, *)
@MainActor private func replayScroll(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                                     command: @escaping ButtonCommand) async throws {
    let config = recording.config
    guard scale == 2, config.width == 720, (680...682).contains(config.height),
          !NSApp.isFullKeyboardAccessEnabled else {
        throw ReplayError(message: "Use a key 2× window with Keyboard Navigation off")
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    try await captureStrokeMask(recording, directory: directory, command: command)
    let window = NSApp.keyWindow
    let mode = ProcessInfo.processInfo.environment["GLASS_BUTTON_SCROLL"]
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_SETTLE"] == "1" {
        guard let window else { throw ReplayError(message: "Missing settling window") }
        for brick in [false, true] {
            try await settlingStudy(recording, window: window, directory: directory, command: command, brick: brick)
        }
        return
    }
    let stripes = mode == "stripes"
    let input = mode == "input" || stripes
    let validation = mode == "validation" || mode == "contrast" || input
    let photos = ["coffee", "rocket", "chelsea", "astronaut", "camera", "brick", "stripes"]
    let indices = mode == "contrast" ? 3..<5 : (validation ? 3..<4 : 0..<3)
    let env = ProcessInfo.processInfo.environment
    let presentation = env["GLASS_BUTTON_PRESENTATION"] == "1"
    let isolated = env["GLASS_BUTTON_SINGLE_RATE"] != nil
    let rates: [Int]
    if let single = env["GLASS_BUTTON_SINGLE_RATE"] {
        guard presentation && stripes, let hz = Int(single), [60, 120].contains(hz) else {
            throw ReplayError(message: "Expected a single 60 or 120 Hz presentation sweep")
        }
        rates = [hz]
    } else {
        rates = env["GLASS_REVERSE_RATES"] == "yes" ? [120, 60] : [60, 120]
    }
    let pairedFirst: Bool? = isolated && env["GLASS_BUTTON_SPACING"] == "1"
        ? env["GLASS_REVERSE_RATES"] == "yes" : nil
    let recordDisplay = env["GLASS_BUTTON_DISPLAY"] == "1"
    let compareDisplay = isolated && recordDisplay && pairedFirst == nil && env["GLASS_BUTTON_RESTART"] != "1"
    let cases: [(Int, String)]
    if compareDisplay {
        cases = Array(repeating: (6, String(rates[0])), count: 4)
    } else if presentation && !stripes {
        cases = (1...4).map { (5, "brick-\($0)") }
    } else if stripes {
        cases = rates.map { (6, String($0)) }
    } else if input {
        cases = [(4, "drag"), (4, "wheel"), (5, "brick")]
    } else {
        cases = indices.map { ($0, photos[$0]) }
    }
    for (trial, item) in cases.enumerated() {
        let (index, name) = item
        let path = compareDisplay ? directory.appendingPathComponent(String(trial))
            : (isolated ? directory : directory.appendingPathComponent(name))
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: true)
        let base = Int32(100 * (index + 1))
        _ = command(base)
        try await Task.sleep(for: .milliseconds(300))
        var display: (SCStream, ControlFrames)?
        if recordDisplay {
            guard let window else { throw ReplayError(message: "Missing display fixture") }
            if compareDisplay {
                // Match the unpaired step of the pulse study. Reset input and
                // establish the same chart position before each observation.
                try sendInput(.scrollWheel, delta: 376)
                try await Task.sleep(for: .milliseconds(250))
            }
            // ABBA at 60 Hz and BAAB at 120 Hz. Do not start or stop
            // either recording during idle or while measuring presentation.
            // Only the isolated single-step study alternates capture modes.
            if !compareDisplay || (trial == 1 || trial == 2) == (rates[0] == 60) {
                let (filter, crop) = try await displayCrop(window)
                crop.minimumFrameInterval = config.minimumFrameInterval
                crop.queueDepth = config.queueDepth
                let second = SCStream(filter: filter, configuration: crop, delegate: nil)
                let sink = ControlFrames(x: 0, y: 0, width: 224, height: 80, sourceWidth: 224)
                try second.addStreamOutput(sink, type: .screen, sampleHandlerQueue: sink.queue)
                try await second.startCapture()
                display = (second, sink)
            }
        }
        let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
        let frames = ControlFrames(x: 428, y: 424, width: 224, height: 80, sourceWidth: 720)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        let idleStart = CMClockGetTime(CMClockGetHostTimeClock()).seconds
        try await Task.sleep(for: .milliseconds(compareDisplay ? 2000 : 220))
        let clock = CMClockGetHostTimeClock()
        let start = CMClockGetTime(clock).seconds
        if validation {
            ScrollTrace.receipts = []
            ScrollTrace.views = []
            ScrollTrace.step = 0
            ScrollTrace.start = start
            if presentation && ScrollTrace.schedule != "swiftui" { ScrollTrace.drawables = DrawableTrace() }
        }
        var events = [[String: Double]]()
        var restartRequested: Double?
        var pulses = [[String: Double]]()
        if stripes {
            guard let window, let hz = Int(name) else { throw ReplayError(message: "Missing stripe window or rate") }
            let adaptive = isolated && env["GLASS_BUTTON_ADAPTIVE"] == "1"
            events = try await StripeClock().sweep(window, hz: hz, start: start,
                                                    singleFrom: compareDisplay ? 376 : nil, reverseImmediately: adaptive,
                                                    pairedFirst: pairedFirst)
            if adaptive {
                try await Task.sleep(for: .seconds(2))
                restartRequested = (CMClockGetTime(clock).seconds - start) * 1000
                events += try await StripeClock().sweep(window, hz: hz, start: start, singleFrom: 336)
            } else if isolated && env["GLASS_BUTTON_PULSES"] == "1" {
                // Mirror the order around an unpaired step. Each burst starts
                // on the first callback after two seconds without input.
                for gap in [0, 25, 50, 100, -1, 100, 50, 25, 0] {
                    try await Task.sleep(for: .seconds(2))
                    pulses.append(["minimum_gap_ms": Double(gap),
                                   "requested_ms": (CMClockGetTime(clock).seconds - start) * 1000])
                    events += try await StripeClock().sweep(window, hz: hz, start: start, returning: true, gapMS: gap)
                }
            } else if isolated && env["GLASS_BUTTON_RESTART"] == "1" {
                // Leave capture running. A screenshot or view reset in the
                // gap would change the scheduling conditions being tested.
                try await Task.sleep(for: .seconds(2))
                restartRequested = (CMClockGetTime(clock).seconds - start) * 1000
                events += try await StripeClock().sweep(window, hz: hz, start: start, returning: true)
            }
        } else {
            if name == "drag" { try sendInput(.leftMouseDown) }
            for offset in Array(1...48) + Array((0..<48).reversed()) {
                guard window?.isKeyWindow == true else { throw ReplayError(message: "Button lost focus") }
                events.append(["ms": (CMClockGetTime(clock).seconds - start) * 1000, "offset": Double(offset)])
                ScrollTrace.step = events.count
                if input {
                    if name == "drag" {
                        try sendInput(.leftMouseDragged, offset: offset)
                    } else {
                        try sendInput(.scrollWheel, delta: events.count <= 48 ? 1 : -1)
                    }
                    guard ScrollTrace.receipts.count == events.count,
                          ScrollTrace.receipts.last?["offset"] == Double(offset) else {
                        throw ReplayError(message: "Unexpected \(name) delivery at step \(events.count): \(String(describing: ScrollTrace.receipts.last))")
                    }
                } else if command(base + Int32(offset)) != 0 {
                    throw ReplayError(message: "Button action or rejected layer request")
                }
                try await Task.sleep(for: .milliseconds(offset == 48 ? 100 : 16), tolerance: .zero)
            }
            if name == "drag" { try sendInput(.leftMouseUp) }
        }
        // Observe more than the full second of repeat presentations GPUI
        // normally requests after input. Keep the original cadence and turn.
        try await Task.sleep(for: .milliseconds(presentation ? (stripes ? 2000 : 1350) : 300))
        let observationEnd = (CMClockGetTime(clock).seconds - start) * 1000
        ScrollTrace.start = nil
        try await stream.stopCapture()
        if let (second, sink) = display {
            try await second.stopCapture()
            let folder = path.appendingPathComponent("display")
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            try sink.queue.sync { try sink.save(folder) }
        }
        try frames.queue.sync { try frames.save(path) }
        try await recording.capture(to: path.appendingPathComponent("return.png"))
        let ws = NSWorkspace.shared
        var data: [String: Any] = [
            "events": events, "frames_ms": frames.times.map { ($0 - start) * 1000 },
            "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scale,
            "key": window?.isKeyWindow == true, "actions": command(0), "focus": command(6),
            "dark": window?.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua,
            "keyboardNavigation": NSApp.isFullKeyboardAccessEnabled,
            "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
        if presentation && stripes { data["observation_end_ms"] = observationEnd }
        if let pairedFirst { data["spacing_order"] = pairedFirst ? "short-first" : "even-first" }
        if let restartRequested { data["restart_requested_ms"] = restartRequested }
        if !pulses.isEmpty { data["pulses"] = pulses }
        if compareDisplay {
            data["trial"] = trial
            data["idle_ms"] = (start - idleStart) * 1000
        }
        if let (_, sink) = display {
            data["display_ms"] = sink.times.map { ($0 - start) * 1000 }
            data["display_received_ms"] = sink.received.map { ($0 - start) * 1000 }
        }
        if isolated {
            data["process_id"] = ProcessInfo.processInfo.processIdentifier
            data["start_host_ms"] = start * 1000
        }
        if let trace = ScrollTrace.drawables {
            let rows = trace.snapshot()
            guard !rows.isEmpty else { throw ReplayError(message: "Build the probe with --features presentation-trace") }
            data["drawables"] = rows
            if env["GLASS_BUTTON_ADAPTIVE"] == "1" { data["repeat_stops"] = trace.decisions() }
            ScrollTrace.drawables = nil
        }
        if validation {
            if stripes, let screen = window?.screen, let hz = Int(name) {
                data["requested_hz"] = hz
                data["rate_order"] = rates
                data["maximum_fps"] = screen.maximumFramesPerSecond
                data["minimum_interval_ms"] = screen.minimumRefreshInterval * 1000
                data["maximum_interval_ms"] = screen.maximumRefreshInterval * 1000
            }
            if input {
                data["input"] = name == "drag" ? "drag" : "wheel"
                data["photo"] = photos[index]
                data["receipts"] = ScrollTrace.receipts
            }
            if mode == "contrast" || input {
                data["schedule"] = ScrollTrace.schedule
            }
            data["views"] = ScrollTrace.views
            data["received_ms"] = frames.received.map { ($0 - start) * 1000 }
        }
        try JSONSerialization.data(withJSONObject: data, options: presentation ? [.sortedKeys] : [.prettyPrinted, .sortedKeys])
            .write(to: path.appendingPathComponent("timeline.json"))
    }
}

// The same AppKit input path drives the two five-row fixtures. Use the
// previously measured Soundings face bounds, independent of the painted rim.
@available(macOS 26, *)
private func replayEdges(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                         command: @escaping ButtonCommand) async throws {
    let config = recording.config
    guard scale == 2, config.width == 720, (680...682).contains(config.height) else {
        throw ReplayError(message: "Button edge study requires a 2× display")
    }
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    let frames = ControlFrames(x: 420, y: 40, width: 240, height: 600, sourceWidth: 720)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    func elapsed() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
    var events = [[String: Any]]()
    let widths: [CGFloat] = [62.5, 75.5, 88, 92, 100]
    let heights: [CGFloat] = [13, 20, 24, 28, 36]
    for row in 0..<5 {
        let x: CGFloat = 270, y = CGFloat(46 + 62 * row)
        let w = widths[row] / 2, h = heights[row] / 2
        func phase(_ name: String, _ type: NSEvent.EventType? = nil,
                   _ dx: CGFloat = 0, _ dy: CGFloat = 0, wait: Int = 190) async throws {
            let time = elapsed()
            if let type { recording.mouse(type, x + dx, y + dy) }
            try await Task.sleep(for: .milliseconds(wait))
            let count = await command(0)
            events.append(["row": row, "name": name, "x": x+dx, "y": y+dy,
                           "ms": time, "end": elapsed(), "actions": count])
        }
        try await phase("rest", wait: 280)
        try await phase("held", .leftMouseDown)
        try await phase("side", .leftMouseDragged, w-2, 0)
        try await phase("corner", .leftMouseDragged, w-1, 1-h)
        try await phase("out", .leftMouseDragged, w+8, 0)
        try await phase("back", .leftMouseDragged, 2-w, 0)
        try await phase("release", .leftMouseUp, 2-w, 0)
        try await phase("second", .leftMouseDown, wait: 90)
        try await phase("opposite", .leftMouseDragged, 1-w, h-1)
        try await phase("corner-up", .leftMouseUp, 1-w, h-1)
        try await phase("third", .leftMouseDown, wait: 90)
        try await phase("outside", .leftMouseDragged, 0, h+3)
        try await phase("cancel", .leftMouseUp, 0, h+3)
        try await phase("miss", .leftMouseDown, w-1, 1-h)
        try await phase("enter", .leftMouseDragged)
        try await phase("unarmed", .leftMouseUp)
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }

    // An independent down/up at each location checks admission separately
    // from the release behavior of a drag that began in the center.
    var clicks = [[String: Any]]()
    for row in 0..<5 {
        let w = widths[row] / 2, h = heights[row] / 2
        let points: [(String, CGFloat, CGFloat)] = [
            ("top-left", 1-w, 1-h), ("top-right", w-1, 1-h),
            ("bottom-left", 1-w, h-1), ("bottom-right", w-1, h-1),
            ("inset-2", w-2, 2-h), ("inset-3", w-3, 3-h), ("inset-4", w-4, 4-h),
            ("inset-5", w-5, 5-h), ("inset-6", w-6, 6-h),
            ("side", w-1, 0), ("top", 0, 1-h),
            ("beyond-side", w+1, 0), ("above", 0, -h-1)]
        for (name, dx, dy) in points {
            let x = 270 + dx, y = CGFloat(46 + 62 * row) + dy
            recording.mouse(.leftMouseDown, x, y)
            try await Task.sleep(for: .milliseconds(45))
            recording.mouse(.leftMouseUp, x, y)
            try await Task.sleep(for: .milliseconds(75))
            let count = await command(0)
            clicks.append(["row": row, "name": name, "x": x, "y": y, "actions": count])
        }
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["events": events, "clicks": clicks, "scale": scale,
        "frames_ms": frames.times.map { ($0-start)*1000 },
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("edges.json"))
}

// Keep the actual focus, visible ring and invoked action independent. The
// regular row is Route (index 4) and Soundings (5) in the five-size grid.
@available(macOS 26, *)
private func replayFocus(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                         command: @escaping ButtonCommand) async throws {
    var phases = [[String: Any]]()
    func capture(_ name: String) async throws {
        // AppKit may still be animating the first ring after a gap in traversal.
        let settling = name == "disable-tab" || name == "empty-next"
        try await Task.sleep(for: .milliseconds(settling ? 550 : 220))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        let focus = await command(6), actions = await command(0)
        phases.append(["name": name, "focus": focus, "actions": actions])
    }
    func key(_ character: String, _ code: UInt16, _ modifiers: NSEvent.ModifierFlags = []) {
        recording.key(true, character, code, modifiers: modifiers)
        recording.key(false, character, code, modifiers: modifiers)
    }
    let navigation = await MainActor.run { NSApp.isFullKeyboardAccessEnabled }
    let tones = ProcessInfo.processInfo.environment["GLASS_BUTTON_TONES"] == "1"
    let detail = ProcessInfo.processInfo.environment["GLASS_BUTTON_DETAIL"] == "1"
    if !tones && !detail { try await capture("open") }
    if detail {
        guard !navigation else { throw ReplayError(message: "Use Keyboard Navigation off for unfocused buttons") }
        try await captureStrokeMask(recording, directory: directory, command: command)
        for (index, scene) in ["coffee", "rocket", "lines"].enumerated() {
            for (state, label) in ["enabled", "disabled"].enumerated() {
                for frame in 0..<5 {
                    _ = await command(Int32(40 + index * 10 + state * 5 + frame))
                    try await capture("\(scene)-\(label)-\(frame)")
                }
            }
        }
    } else if tones {
        guard !navigation else { throw ReplayError(message: "Use Keyboard Navigation off for unfocused button tones") }
        for (index, color) in ["teal", "graphite", "ivory", "plum"].enumerated() {
            _ = await command(Int32(30 + 2 * index))
            try await capture(color + "-enabled")
            _ = await command(Int32(31 + 2 * index))
            try await capture(color + "-disabled")
        }
    } else if ProcessInfo.processInfo.environment["GLASS_BUTTON_TRAVERSAL"] == "1" {
        // Hide the focused stop and its successor in one update. In the wrap
        // case the first stop also vanishes. Host chooses a surviving stop.
        let cases: [(String, Int32, Int32)] = [
            ("pair", 4, 20), ("wrap", 8, 21), ("host", 4, 22), ("empty", 6, 23)
        ]
        for (name, start, op) in cases {
            _ = await command(10 + start)
            try await capture(name + "-start")
            _ = await command(op)
            try await capture(name)
            key(" ", 49)
            try await capture(name + "-space")
            key("\u{19}", 48, .shift)
            try await capture(name + "-back")
            key("\t", 48)
            try await capture(name + "-tab")
            _ = await command(5)
            try await capture(name + "-restore")
            key(" ", 49)
            try await capture(name + "-restore-space")
            key("\t", 48)
            try await capture(name + "-next")
            key(" ", 49)
            try await capture(name + "-next-space")
        }
    } else if ProcessInfo.processInfo.environment["GLASS_BUTTON_RECOVERY"] == "1" {
        for (name, op) in [("disable", Int32(2)), ("remove", Int32(4))] {
            // Reset the request via another enabled target. Reassigning the
            // same FocusState value would not trigger SwiftUI's onChange.
            _ = await command(15)
            try await capture(name + "-setup")
            _ = await command(14)
            try await capture(name + "-route")
            _ = await command(op)
            try await capture(name)
            key(" ", 49)
            try await capture(name + "-space")
            recording.mouse(.leftMouseDown, 90, 170)
            recording.mouse(.leftMouseUp, 90, 170)
            try await capture(name + "-click")
            key("\t", 48)
            try await capture(name + "-tab")
            key(" ", 49)
            try await capture(name + "-tab-space")
            key("\u{19}", 48, .shift)
            try await capture(name + "-back")
            _ = await command(5)
            try await capture(name + "-restore")
            key("\t", 48)
            try await capture(name + "-next")
            key(" ", 49)
            try await capture(name + "-next-space")
        }
    } else {
        key(" ", 49)
        try await capture("initial-space")
        key("\t", 48)
        try await capture("initial-tab")
        _ = await command(14)
        try await capture("request-route")
        recording.mouse(.leftMouseDown, 270, 170)
        try await capture("hold-soundings")
        recording.mouse(.leftMouseUp, 270, 170)
        try await capture("click-soundings")
        recording.key(true, " ", 49)
        try await capture("space-down")
        recording.key(false, " ", 49)
        try await capture("space-up")
        key("\t", 48)
        try await capture("tab")
        key(" ", 49)
        try await capture("tab-space")
        key("\u{19}", 48, .shift)
        try await capture("back-tab")
        recording.mouse(.leftMouseDown, 90, 170)
        try await capture("hold-route")
        recording.mouse(.leftMouseDragged, 180, 170)
        try await capture("outside")
        recording.mouse(.leftMouseUp, 180, 170)
        try await capture("cancel")
        key(" ", 49)
        try await capture("cancel-space")
        recording.mouse(.leftMouseDown, 180, 170)
        recording.mouse(.leftMouseUp, 180, 170)
        try await capture("background")
        key(" ", 49)
        try await capture("background-space")
        key("\r", 36)
        try await capture("return")
    }
    guard await MainActor.run(body: { NSApp.isFullKeyboardAccessEnabled == navigation }) else {
        throw ReplayError(message: "Keyboard Navigation changed during capture")
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["phases": phases, "scale": scale, "keyboardNavigation": navigation,
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("focus.json"))
}

@available(macOS 26, *)
private func buttonWindows(_ recording: ControlRecording) async throws -> (NSWindow, NSWindow) {
    // Use a second window in this process so the reference and probe lose key
    // status without changing the user's desktop preferences or other apps.
    return try await MainActor.run {
        guard let fixture = NSApp.window(withWindowNumber: recording.windowID) else {
            throw ReplayError(message: "Missing button window")
        }
        let other = NSWindow(contentRect: CGRect(x: fixture.frame.maxX + 8, y: fixture.frame.minY,
                                                  width: 140, height: 70),
                             styleMask: [.titled], backing: .buffered, defer: false)
        other.title = "Focus target"
        other.isReleasedWhenClosed = false
        return (fixture, other)
    }
}

@available(macOS 26, *)
private func replayInactiveFaces(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                                 command: @escaping ButtonCommand) async throws {
    let (fixture, other) = try await buttonWindows(recording)
    var phases = [String: [String: Int]]()
    func focus(_ active: Bool) async {
        await MainActor.run {
            if active {
                fixture.makeKeyAndOrderFront(nil)
                other.orderOut(nil)
            } else {
                other.makeKeyAndOrderFront(nil)
            }
        }
    }
    func frame(_ name: String, _ key: Bool, delay: Int = 230) async throws {
        try await Task.sleep(for: .milliseconds(delay))
        let valid = await MainActor.run {
            NSApp.isActive && fixture.isKeyWindow == key && other.isKeyWindow != key
        }
        guard valid else { throw ReplayError(message: "Unexpected key window at " + name) }
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        phases[name] = ["actions": Int(await command(0)), "key": key ? 1 : 0]
    }
    for (i, scene) in ["teal", "graphite", "ivory", "plum", "gray", "gold", "blue"].enumerated() {
        _ = await command(Int32(80+i))
        try await frame(scene+"-rest", true)
        await focus(false)
        try await frame(scene+"-idle", false, delay: 600)
        await focus(true)
        try await Task.sleep(for: .milliseconds(300))
        recording.mouse(.leftMouseDown, 180, 90)
        try await frame(scene+"-held", true)
        await focus(false)
        try await frame(scene+"-early", false, delay: 180)
        try await frame(scene+"-settled", false, delay: 520)
        await focus(true)
        try await Task.sleep(for: .milliseconds(240))
        recording.mouse(.leftMouseUp, 180, 90)
        try await frame(scene+"-released", true, delay: 450)
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["phases": phases, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("faces.json"))
}

@available(macOS 26, *)
private func replayInterruptions(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                                 command: @escaping ButtonCommand) async throws {
    let (fixture, other) = try await buttonWindows(recording)
    var phases = [String: [String: Int]]()
    func frame(_ name: String, key: Bool = true) async throws {
        try await Task.sleep(for: .milliseconds(180))
        let active = await MainActor.run { fixture.isKeyWindow && NSApp.isActive }
        let otherKey = await MainActor.run { other.isKeyWindow }
        guard active == key, otherKey != key else {
            throw ReplayError(message: "Unexpected key window at " + name)
        }
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        phases[name] = ["actions": Int(await command(0)), "key": active ? 1 : 0]
    }
    try await frame("rest")
    for kind in ["escape", "disabled", "removed", "reenabled", "steady", "outside", "reinserted",
                 "window", "window-steady", "window-outside"] {
        let swap = kind.hasPrefix("window")
        let outside = kind.hasSuffix("outside")
        let steady = kind.hasSuffix("steady")
        recording.mouse(.leftMouseDown, 180, 90)
        try await frame(kind + "-held")
        switch kind {
        case "escape":
            recording.key(true, "\u{1b}", 53)
            recording.key(false, "\u{1b}", 53)
        case "disabled", "reenabled", "steady", "outside": _ = await command(2)
        case "removed", "reinserted": _ = await command(4)
        default: await MainActor.run { other.makeKeyAndOrderFront(nil) }
        }
        try await frame(kind + "-interrupted", key: !swap)
        if swap {
            await MainActor.run {
                fixture.makeKeyAndOrderFront(nil)
                other.orderOut(nil)
            }
        } else if ["reenabled", "reinserted", "steady", "outside"].contains(kind) {
            _ = await command(5)
        }
        if kind != "disabled" && kind != "removed" {
            if !steady { recording.mouse(.leftMouseDragged, outside ? 270 : 195, 90) }
            try await frame(kind + "-before-up")
        }
        recording.mouse(.leftMouseUp, outside ? 270 : (steady ? 180 : 195), 90)
        try await frame(kind + "-released")
        if kind == "disabled" || kind == "removed" { _ = await command(5) }
        try await frame(kind + "-restored")
        recording.mouse(.leftMouseDown, 180, 90)
        try await frame(kind + "-fresh")
        recording.mouse(.leftMouseUp, 180, 90)
        try await frame(kind + "-done")
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["phases": phases, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("interruptions.json"))
}

@available(macOS 26, *)
private func replayLinks(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                         command: @escaping ButtonCommand) async throws {
    guard let client = ProcessInfo.processInfo.environment["GLASS_BUTTON_AX_CLIENT"] else {
        throw ReplayError(message: "Missing link accessibility client")
    }
    var phases = [[String: Any]]()
    func snap(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(225))
        try await recording.capture(to: directory.appendingPathComponent(name+".png"))
        phases.append(["name": name, "actions": await command(0), "focus": await command(6)])
    }
    func inspect(_ name: String) async throws {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: client)
        process.arguments = [String(getpid()), name, directory.appendingPathComponent(name+"-ax.json").path]
        try process.run()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else { throw ReplayError(message: "Link accessibility failed at "+name) }
        try await snap(name+"-ax")
    }
    func click(_ x: CGFloat, _ y: CGFloat) {
        recording.mouse(.leftMouseDown, x, y)
        recording.mouse(.leftMouseUp, x, y)
    }
    func key(_ character: String, _ code: UInt16) {
        recording.key(true, character, code)
        recording.key(false, character, code)
    }
    try await snap("rest")
    recording.mouse(.mouseMoved, 180, 50)
    try await snap("hover")
    recording.mouse(.leftMouseDown, 180, 50)
    try await snap("held")
    recording.mouse(.leftMouseDragged, 268, 50)
    try await snap("outside")
    recording.mouse(.leftMouseUp, 268, 50)
    try await snap("cancel")
    recording.mouse(.leftMouseDown, 180, 50)
    recording.mouse(.leftMouseDragged, 268, 50)
    recording.mouse(.leftMouseDragged, 180, 50)
    try await snap("back")
    recording.mouse(.leftMouseUp, 180, 50)
    try await snap("release")
    click(218, 50)
    try await snap("beyond")
    click(180, 120)
    click(180, 260)
    try await snap("labels")
    try await inspect("first")
    _ = await command(10)
    try await snap("focus")
    key(" ", 49)
    try await snap("space")
    key("\r", 36)
    try await snap("return")
    _ = await command(31)
    try await snap("disabled")
    try await inspect("disabled")
    click(180, 50)
    try await snap("disabled-click")
    key(" ", 49)
    try await snap("disabled-space")
    _ = await command(36)
    try await snap("changed")
    try await inspect("changed")
    click(180, 50)
    try await snap("reopened")
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["phases": phases, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("links.json"))
}

@available(macOS 26, *)
private func replayVariants(_ recording: ControlRecording, scale: CGFloat, directory: URL,
                            command: @escaping ButtonCommand) async throws {
    let names = ["Browse", "Details", "Remove", "Save"]
    let navigation = await MainActor.run { NSApp.isFullKeyboardAccessEnabled }
    var steps = [[String: Any]]()
    func snap(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(195))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        steps.append(["name": name, "actions": await command(0), "focus": await command(6)])
    }
    func enter() {
        recording.key(true, "\r", 36)
        recording.key(false, "\r", 36)
    }
    try await snap("rest")
    enter()
    try await snap("return")
    recording.key(true, "\r", 36, modifiers: .shift)
    recording.key(false, "\r", 36, modifiers: .shift)
    try await snap("shift-return")
    recording.key(true, "\r", 36)
    recording.key(true, "\r", 36, repeatEvent: true)
    recording.key(false, "\r", 36)
    try await snap("repeat-return")
    for (i, title) in names.enumerated() {
        let y = CGFloat(50 + 80*i)
        recording.mouse(.leftMouseDown, 180, y)
        try await snap(title+"-held")
        recording.mouse(.leftMouseDragged, 270, y)
        try await snap(title+"-outside")
        recording.mouse(.leftMouseUp, 270, y)
        try await snap(title+"-cancel")
        recording.mouse(.leftMouseDown, 180, y)
        recording.mouse(.leftMouseDragged, 270, y)
        recording.mouse(.leftMouseDragged, 180, y)
        try await snap(title+"-back")
        recording.mouse(.leftMouseUp, 180, y)
        try await snap(title+"-release")
        try inspectButton("enabled", title: title)
        try await snap(title+"-ax")
    }
    // Probe the unpainted area around the plain label and bordered corners.
    for (name, x, y): (String, CGFloat, CGFloat) in [
        ("plain-side", 206, 130), ("plain-top", 180, 119), ("plain-inside", 198, 130),
        ("border-corner", 146, 38), ("border-inside", 151, 42)
    ] {
        recording.mouse(.leftMouseDown, x, y)
        recording.mouse(.leftMouseUp, x, y)
        try await snap(name)
    }
    if navigation {
        for (i, title) in names.enumerated() {
            _ = await command(Int32(10+i))
            try await snap(title+"-focus")
            recording.key(true, " ", 49)
            recording.key(false, " ", 49)
            try await snap(title+"-space")
            enter()
            try await snap(title+"-return")
        }
    }
    _ = await command(31)
    try await snap("disabled")
    for (i, title) in names.enumerated() {
        try inspectButton("disabled", title: title)
        let y = CGFloat(50 + 80*i)
        recording.mouse(.leftMouseDown, 180, y)
        recording.mouse(.leftMouseUp, 180, y)
        try await snap(title+"-blocked")
    }
    enter()
    try await snap("disabled-return")
    _ = await command(36)
    try await snap("plum")
    enter()
    try await snap("restored-return")
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["phases": steps, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString, "keyboardNavigation": navigation,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("variants.json"))
}

@available(macOS 26, *)
private func replay(windowID: Int, scale: CGFloat, directory: URL, command: @escaping ButtonCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_LINKS"] == "1" {
        try await replayLinks(recording, scale: scale, directory: directory, command: command)
        return
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_VARIANTS"] == "1" {
        try await replayVariants(recording, scale: scale, directory: directory, command: command)
        return
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_INACTIVE"] == "1" {
        try await replayInactiveFaces(recording, scale: scale, directory: directory, command: command)
        return
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_INTERRUPTS"] == "1" {
        try await replayInterruptions(recording, scale: scale, directory: directory, command: command)
        return
    }
    if let mode = ProcessInfo.processInfo.environment["GLASS_BUTTON_SCROLL"], ["1", "validation", "contrast", "input", "stripes"].contains(mode) {
        try await replayScroll(recording, scale: scale, directory: directory, command: command)
        return
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_FOCUS"] == "1" {
        try await replayFocus(recording, scale: scale, directory: directory, command: command)
        return
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_EDGES"] == "1" {
        try await replayEdges(recording, scale: scale, directory: directory, command: command)
        return
    }
    var counts: [String: Int32] = [:]
    var accessibility: [String: Any] = [:]

    func frame(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(220))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        counts[name] = await command(0)
    }
    if ProcessInfo.processInfo.environment["GLASS_BUTTON_SIZES"] == "1" {
        var focus: [String: Int32] = [:]
        for i in 0..<10 {
            _ = await command(Int32(10+i))
            let name = "focus-\(i)"
            try await frame(name)
            focus[name] = await command(6)
            recording.key(true, " ", 49)
            recording.key(false, " ", 49)
            try await Task.sleep(for: .milliseconds(100))
        }
        _ = await command(3)
        try await frame("alternate")
        let ws = NSWorkspace.shared
        let data: [String: Any] = ["actions": counts, "focus": focus, "scale": scale,
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
            "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
        try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
            .write(to: directory.appendingPathComponent("sizes.json"))
        return
    }
    try await frame("rest")
    recording.mouse(.leftMouseDown, 180, 90)
    try await frame("held")
    recording.mouse(.leftMouseDragged, 198, 90)
    try await frame("drag-inside")
    recording.mouse(.leftMouseDragged, 280, 45)
    try await frame("drag-out")
    recording.mouse(.leftMouseDragged, 180, 90)
    try await frame("reentered")
    recording.mouse(.leftMouseUp, 180, 90)
    try await frame("released")
    recording.mouse(.leftMouseDown, 180, 90)
    recording.mouse(.leftMouseDragged, 280, 45)
    recording.mouse(.leftMouseUp, 280, 45)
    try await frame("cancelled")

    _ = await command(1) // focus the ordinary button, without making it a default action
    recording.key(true, "\t", 48, modifiers: .option)
    recording.key(false, "\t", 48, modifiers: .option)
    try await Task.sleep(for: .milliseconds(120))
    accessibility["keyboardFocused"] = try inspectButton("focus")
    try await frame("focused")
    recording.key(true, " ", 49)
    try await frame("space-down")
    recording.key(true, " ", 49, repeatEvent: true)
    try await frame("space-repeat")
    recording.key(false, " ", 49)
    try await frame("space-up")
    recording.key(true, "\r", 36)
    recording.key(false, "\r", 36)
    try await frame("return")
    try inspectButton("enabled")
    accessibility["role"] = kAXButtonRole
    accessibility["name"] = "Soundings"
    accessibility["action"] = kAXPressAction
    try await frame("ax-press")
    _ = await command(2)
    try await frame("disabled")
    try inspectButton("disabled")
    try await frame("disabled-ax")
    accessibility["disabledEnabledAttribute"] = false
    recording.mouse(.leftMouseDown, 180, 90)
    recording.mouse(.leftMouseUp, 180, 90)
    try await frame("disabled-pointer")
    recording.key(true, " ", 49)
    recording.key(false, " ", 49)
    try await frame("disabled-input")
    _ = await command(3) // enable and switch to the held-out backdrop
    try await frame("alternate-rest")
    recording.mouse(.leftMouseDown, 180, 90)
    try await frame("alternate-held")
    recording.mouse(.leftMouseUp, 180, 90)
    try await frame("alternate-released")
    _ = await command(4)
    try await frame("removed")
    try inspectButton("absent")
    accessibility["removed"] = true
    let workspace = NSWorkspace.shared
    var record: [String: Any] = ["actions": counts, "accessibility": accessibility, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency]
    if let material = ProcessInfo.processInfo.environment["GLASS_BUTTON_MATERIAL"] {
        record["material"] = material
        record["swiftuiReduced"] = await command(8)
    }
    if let strength = ProcessInfo.processInfo.environment["GLASS_BUTTON_OPAQUE_PERCENT"] {
        record["opaquePercent"] = Int(strength)
    }
    try JSONSerialization.data(withJSONObject: record, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}

@available(macOS 26, *)
@MainActor func startButtonReplay(window: NSWindow, directory: URL, command: @escaping ButtonCommand) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Fixture must be the key window") }
            try await replay(windowID: window.windowNumber, scale: window.backingScaleFactor, directory: directory, command: command)
            guard window.isKeyWindow else { throw ReplayError(message: "Fixture lost key status") }
            _ = command(9) // dispose any driver-owned context
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_button_replay")
public func startGPUIButtonReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("SwiftUI button comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    // Record the strategy used by the Rust probe. Timing begins before either update.
    setButtonInputView(host)
    let requestDisplay = ["input", "contrast", "stripes"].contains(ProcessInfo.processInfo.environment["GLASS_BUTTON_SCROLL"] ?? "")
        && ProcessInfo.processInfo.environment["GLASS_BUTTON_LAYER"] == "1"
    switch ProcessInfo.processInfo.environment["GLASS_BUTTON_DEFER_REPEATS"] {
    case "1": ScrollTrace.schedule = requestDisplay ? "deferred" : "deferred-direct"
    case "adaptive": ScrollTrace.schedule = "adaptive"
    case "timeout": ScrollTrace.schedule = "timeout"
    case "off": ScrollTrace.schedule = requestDisplay ? "updates" : "updates-direct"
    default:
        let queued = ProcessInfo.processInfo.environment["GLASS_BUTTON_QUEUED"] == "1"
        ScrollTrace.schedule = requestDisplay ? (queued ? "queued" : "layer") : "default"
    }
    startButtonReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
