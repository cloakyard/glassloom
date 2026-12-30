import AppKit
import ScreenCaptureKit

typealias SwitchCommand = @MainActor (Int32) -> Int32

// The AX client runs outside the fixture's event loop and writes what the OS reported.
private func inspect(_ mode: String, in directory: URL) throws {
    guard let binary = ProcessInfo.processInfo.environment["GLASS_SWITCH_AX_CLIENT"] else {
        throw ReplayError(message: "Missing switch accessibility client")
    }
    let task = Process()
    task.executableURL = URL(fileURLWithPath: binary)
    task.arguments = [String(getpid()), mode, directory.path]
    try task.run()
    task.waitUntilExit()
    guard task.terminationStatus == 0 else { throw ReplayError(message: "AX probe failed at " + mode) }
}

@available(macOS 26, *)
private func recordSwitch(windowID: Int, scale: CGFloat, directory: URL, command: @escaping SwitchCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    let config = recording.config
    config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
    config.pixelFormat = kCVPixelFormatType_32BGRA
    config.queueDepth = 6
    let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
    let frames = ControlFrames(x: config.width / 2 - 80, y: config.height / 2 - 52, width: 160, height: 104, sourceWidth: 720)
    try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
    try await stream.startCapture()
    let start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
    func elapsed() -> Double { (CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 1000 }
    var events = [[String: Any]]()
    func phase(_ name: String, _ event: NSEvent.EventType? = nil, _ x: CGFloat = 180,
               _ y: CGFloat = 170, wait: Int = 360, op: Int32? = nil) async throws {
        let time = elapsed()
        if let event { recording.mouse(event, x, y) }
        if let op, await command(op) < 0 { throw ReplayError(message: "Switch command failed") }
        if name.hasPrefix("switch-") { try inspect(name, in: directory) }
        if name == "escape" {
            recording.key(true, "\u{1b}", 53)
            recording.key(false, "\u{1b}", 53)
        }
        if name == "space" || name == "disabled-space" {
            recording.key(true, " ", 49)
            recording.key(false, " ", 49)
        }
        try await Task.sleep(for: .milliseconds(wait))
        let value = await command(0), changes = await command(5)
        events.append(["name":name, "ms":time, "end":elapsed(), "value":value, "changes":changes])
    }

    if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "settle" {
        // Measure a stable endpoint against independent clicks in each direction.
        // No main-thread query separates the short drag, turn and release.
        try await phase("off", wait: 340)
        for kind in ["click", "early", "turn", "late", "repeat"] {
            for right in [true, false] {
                let home: CGFloat = right ? 170 : 190
                let away: CGFloat = right ? 190 : 170
                let click = kind == "click" || kind == "repeat"
                let time = elapsed()
                recording.mouse(.leftMouseDown, home, 170)
                try await Task.sleep(for: .milliseconds(click ? 70 : 320))
                let drag = elapsed()
                if !click {
                    recording.mouse(.leftMouseDragged, away, 170)
                    try await Task.sleep(for: .milliseconds(kind == "early" ? 95 : 230), tolerance: .microseconds(100))
                }
                let turn = elapsed()
                if kind == "turn" {
                    recording.mouse(.leftMouseDragged, home, 170)
                    try await Task.sleep(for: .milliseconds(65), tolerance: .microseconds(100))
                }
                let release = elapsed()
                recording.mouse(.leftMouseUp, click || kind == "turn" ? home : away, 170)
                let renders = await command(14)
                try await Task.sleep(for: .milliseconds(810))
                let settled = elapsed()
                let finalRenders = await command(14)
                try await Task.sleep(for: .milliseconds(210))
                let idleRenders = await command(14)
                let value = await command(0), changes = await command(5)
                events.append(["name":kind + (right ? "-right" : "-left"), "ms":time, "drag":drag,
                               "turn":turn, "release":release, "settled":settled, "end":elapsed(),
                               "renders":renders, "finalRenders":finalRenders, "idleRenders":idleRenders,
                               "value":value, "changes":changes])
                // Cancellation keeps the starting side. Cross with a click for the mirror case.
                if kind == "turn" {
                    try await phase(right ? "reset-right" : "reset-left", .leftMouseDown, home, wait: 65)
                    try await phase(right ? "on" : "off-again", .leftMouseUp, home, wait: 790)
                }
            }
        }
    } else if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "braking" {
        // Keep main-actor state reads out of the interval between pointer posts.
        // A busy renderer can otherwise lengthen a requested 90 ms excursion.
        try await phase("off", wait: 300)
        try await phase("lift", .leftMouseDown, 172, wait: 420)
        for side in ["left", "right"] {
            let away: CGFloat = side == "left" ? 190 : 170
            let home: CGFloat = side == "left" ? 170 : 190
            if side == "right" { try await phase("across", .leftMouseDragged, home, wait: 760) }
            let holdout = ProcessInfo.processInfo.environment["GLASS_SWITCH_HOLDOUT"] == "1"
            let delays = holdout ? [120, 190, 280, 280, 190, 120] : [90, 150, 230, 230, 150, 90]
            for (i, delay) in delays.enumerated() {
                let time = elapsed()
                recording.mouse(.leftMouseDragged, away, 170)
                try await Task.sleep(for: .milliseconds(delay), tolerance: .microseconds(100))
                let turn = elapsed()
                recording.mouse(.leftMouseDragged, home, 170)
                try await Task.sleep(for: .milliseconds(740))
                let value = await command(0), changes = await command(5)
                events.append(["name":"\(side)-\(i)", "ms":time, "turn":turn, "end":elapsed(),
                               "value":value, "changes":changes])
            }
        }
        try await phase("commit", .leftMouseUp, 190, wait: 760)
    } else if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "travel" {
        // Alternate direction while held. Leave a complete settling interval
        // after each crossing, then reverse three times before the spring settles.
        try await phase("off", wait: 300)
        try await phase("lift", .leftMouseDown, 172, wait: 420)
        for i in 0..<6 {
            try await phase("out-\(i)", .leftMouseDragged, 190, wait: 760)
            try await phase("back-\(i)", .leftMouseDragged, 170, wait: 760)
        }
        for delay in [90, 150, 230] {
            try await phase("turn-\(delay)", .leftMouseDragged, 190, wait: delay)
            try await phase("return-\(delay)", .leftMouseDragged, 170, wait: 760)
        }
        try await phase("cancel", .leftMouseUp, 170, wait: 410)
        try await phase("again", .leftMouseDown, 172, wait: 360)
        try await phase("commit", .leftMouseDragged, 190, wait: 100)
        try await phase("released", .leftMouseUp, 190, wait: 760)
    } else if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "lifecycle" {
        for test in ["escape", "disabled", "restored", "replaced", "late-left", "late-right"] {
            try await phase(test + "-off", wait: 730, op: 8)
            try await phase(test + "-press", .leftMouseDown, 172, wait: 330)
            try await phase(test + "-drag", .leftMouseDragged, test == "late-right" ? 176 : 190, wait: 370)
            switch test {
            case "escape": try await phase("escape", wait: 390)
            case "disabled", "restored":
                try await phase(test + "-disable", wait: 350, op: 2)
                if test == "restored" { try await phase("enable-held", wait: 360, op: 7) }
            case "replaced":
                try await phase("remove", wait: 350, op: 4)
                try await phase("remount", wait: 360, op: 7)
            default: break
            }
            try await phase(test + "-release", .leftMouseUp, test == "late-left" ? 170 : 190, wait: 780)
            if test == "disabled" { try await phase("enable-idle", wait: 360, op: 7) }
        }
        try await phase("fresh-press", .leftMouseDown, 180, wait: 270)
        try await phase("fresh-release", .leftMouseUp, 180, wait: 780)
    } else if ProcessInfo.processInfo.environment["GLASS_SWITCH_INTERRUPTS"] == "1" {
        // Reverse before, near and after the first midpoint crossing, without releasing.
        try await phase("off", wait: 300)
        try await phase("lift", .leftMouseDown, 172, wait: 420)
        for delay in [90, 150, 230] {
            try await phase("out-\(delay)", .leftMouseDragged, 190, wait: delay)
            try await phase("back-\(delay)", .leftMouseDragged, 170, wait: 700)
        }
        try await phase("cancel", .leftMouseUp, 170, wait: 450)
        try await phase("lift-again", .leftMouseDown, 172, wait: 350)
        try await phase("start-on", .leftMouseDragged, 190, wait: 100)
        try await phase("release-on", .leftMouseUp, 190, wait: 700)
        try await phase("lift-on", .leftMouseDown, 188, wait: 350)
        try await phase("start-off", .leftMouseDragged, 170, wait: 100)
        try await phase("release-off", .leftMouseUp, 170, wait: 700)
    } else {
        try await phase("off")
        try await phase("switch-rest", wait: 60)
        try await phase("press", .leftMouseDown, 172)
        try await phase("short", .leftMouseDragged, 175)
        try await phase("before-center", .leftMouseDragged, 179)
        try await phase("middle", .leftMouseDragged, 180)
        try await phase("right", .leftMouseDragged, 188)
        try await phase("cross-back", .leftMouseDragged, 179)
        try await phase("reversed", .leftMouseDragged, 172)
        try await phase("returned", .leftMouseUp, 172)
        try await phase("press-again", .leftMouseDown, 172)
        try await phase("drag-on", .leftMouseDragged, 190)
        try await phase("on", .leftMouseUp, 190)
        try await phase("on-press", .leftMouseDown, 188)
        try await phase("on-middle", .leftMouseDragged, 180)
        try await phase("drag-off", .leftMouseDragged, 170)
        try await phase("off-again", .leftMouseUp, 170)
        try await phase("outside-press", .leftMouseDown, 172)
        try await phase("outside", .leftMouseDragged, 172, 120)
        try await phase("outside-release", .leftMouseUp, 172, 120)
        try await phase("far-press", .leftMouseDown, 172)
        try await phase("beyond", .leftMouseDragged, 225)
        try await phase("beyond-release", .leftMouseUp, 225)
        try await phase("click-down", .leftMouseDown, 180, wait: 65)
        try await phase("click", .leftMouseUp, 180)
        try await phase("focused", op: 1)
        try await phase("space")
        try await phase("switch-press")
        try await phase("disabled", op: 2)
        try await phase("disabled-down", .leftMouseDown, 180)
        try await phase("disabled-up", .leftMouseUp, 180)
        try await phase("disabled-space")
        try await phase("switch-disabled")
        try await phase("alternate", op: 3)
        try await phase("alternate-press", .leftMouseDown, 180)
        try await phase("alternate-up", .leftMouseUp, 180)
    }
    try await stream.stopCapture()
    try frames.queue.sync { try frames.save(directory) }
    let ws = NSWorkspace.shared
    let receipt: [String: Any] = ["events": events,
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "windowHeightPx": config.height,
        "key": await MainActor.run { NSApp.keyWindow?.windowNumber == windowID }, "frames_ms": frames.times.map { ($0-start)*1000 },
        "os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": scale,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast]
    try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted,.sortedKeys])
        .write(to: directory.appendingPathComponent("timeline.json"))
}

@available(macOS 26, *)
@MainActor func startSwitchReplay(window: NSWindow, directory: URL, command: @escaping SwitchCommand) {
    Task { @MainActor in
        do {
            // A floating panel can completely cover a small centered window.
            // GPUI then suspends its display link even though the window is
            // key and ScreenCaptureKit keeps returning the last frame.
            if let area = window.screen?.visibleFrame {
                window.setFrameOrigin(NSPoint(x: area.minX, y: area.midY - window.frame.height / 2))
            }
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Switch window must be key") }
            guard window.occlusionState.contains(.visible) else {
                throw ReplayError(message: "Switch window is fully occluded before capture")
            }
            try await recordSwitch(windowID: window.windowNumber, scale: window.backingScaleFactor,
                                   directory: directory, command: command)
            guard window.isKeyWindow else { throw ReplayError(message: "Switch window lost focus") }
            guard window.occlusionState.contains(.visible) else {
                throw ReplayError(message: "Switch window is fully occluded after capture")
            }
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_switch_replay")
public func startGPUISwitchReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Switch comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startSwitchReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) {
        command(context, $0)
    }
}
