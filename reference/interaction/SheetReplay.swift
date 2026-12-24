import AppKit
import ScreenCaptureKit

typealias SheetCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
@MainActor private func recordSheet(window: NSWindow, directory: URL, command: SheetCommand) async throws {
    let scale = window.backingScaleFactor
    let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
    var events = [[String: Any]]()
    let nested = ProcessInfo.processInfo.environment["GLASS_SHEET_NESTED"] == "1"
    let recovery = ProcessInfo.processInfo.environment["GLASS_SHEET_RECOVERY"] == "1"
    func topWindow() -> NSWindow {
        var top = window
        while let next = top.attachedSheet { top = next }
        return top
    }
    func snap(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(610))
        try await recording.capture(to: directory.appendingPathComponent(name+".png"))
        let child = window.attachedSheet
        var event: [String: Any] = ["name": name, "open": command(0) == 1, "opens": command(2),
            "applied": command(3), "cancelled": command(4), "focus": command(5),
            "key": NSApp.keyWindow == topWindow()]
        if let child {
            event["frame"] = [child.frame.minX-window.frame.minX, window.frame.maxY-child.frame.maxY,
                              child.frame.width, child.frame.height]
        }
        if nested {
            event["reviewing"] = command(10) == 1
            event["reviews"] = command(11)
            event["declined"] = command(12)
            event["places"] = command(13)
            event["layers"] = command(7)
            if recovery { event["route"] = command(14) }
            if let review = child?.attachedSheet {
                event["childFrame"] = [review.frame.minX-window.frame.minX, window.frame.maxY-review.frame.maxY,
                                       review.frame.width, review.frame.height]
            }
        }
        events.append(event)
    }
    func click(_ x: CGFloat, _ y: CGFloat) async throws {
        let point = window.convertPoint(toScreen: NSPoint(x: x, y: recording.height-y))
        let child = window.attachedSheet
        let target = child.flatMap { $0.frame.contains(point) ? $0 : nil } ?? window
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            recording.post(NSEvent.mouseEvent(with: type, location: target.convertPoint(fromScreen: point),
                modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: target.windowNumber,
                context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0)!)
            try await Task.sleep(for: .milliseconds(70))
        }
    }
    func key(_ character: String, _ code: UInt16, shift: Bool = false) {
        let target = topWindow()
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            recording.post(NSEvent.keyEvent(with: type, location: .zero, modifierFlags: shift ? [.shift] : [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: target.windowNumber,
                context: nil, characters: character, charactersIgnoringModifiers: character, isARepeat: false, keyCode: code)!)
        }
    }
    _ = command(1)
    let interruptions = ProcessInfo.processInfo.environment["GLASS_SHEET_INTERRUPTS"] == "1"
    let pointer = ProcessInfo.processInfo.environment["GLASS_SHEET_POINTER"] == "1"
    if pointer || interruptions || ProcessInfo.processInfo.environment["GLASS_SHEET_MOTION"] == "1" {
        let config = recording.config
        config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.queueDepth = 6
        let s = Int(scale)
        guard (s == 2 || (pointer && s == 1)), config.width == 360*s, config.height >= 340*s else {
            throw ReplayError(message: "Sheet motion needs 2×, or 1× for the pointer study")
        }
        let stream = SCStream(filter: recording.filter, configuration: config, delegate: nil)
        let frames = ControlFrames(x: 20*s, y: config.height / 2 - 140*s, width: 320*s,
                                   height: 280*s, sourceWidth: config.width)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        let clock = CMClockGetHostTimeClock()
        let start = CMClockGetTime(clock).seconds
        func elapsed() -> Double { (CMClockGetTime(clock).seconds - start) * 1000 }
        try await Task.sleep(for: .milliseconds(450))
        guard pointer || command(5) == 1 else { throw ReplayError(message: "Enable Keyboard Navigation before recording") }
        let phases: [String]
        if pointer {
            phases = ["open", "cancel", "reopen", "apply", "glass", "escape"]
        } else if nested && interruptions {
            phases = ["parent", "review", "early", "child", "rapid", "back",
                      "early-late", "reopen", "rapid-late", "apply", "close"]
        } else if nested {
            phases = ["parent", "review", "child", "back", "reopen", "apply", "close"]
        } else if interruptions {
            phases = ["early", "open", "rapid", "close", "again", "remove", "restore", "activate"]
        } else {
            phases = ["open", "escape", "reopen", "return", "glass", "cancel"]
        }
        for name in phases {
            let time = elapsed()
            var followup: Task<Double, Never>?
            if pointer {
                // The third presentation uses an explicit glass background.
                // Keep the normal keyboard study independent of this replay.
                switch name {
                case "cancel": try await click(200, 214)
                case "apply": try await click(273, 214)
                case "escape": key("\u{1b}", 53)
                default: try await click(180, 284)
                }
            } else if ["early", "rapid", "early-late", "rapid-late"].contains(name) {
                let opening = name.hasPrefix("early")
                let delay = name.hasSuffix("-late") ? 210 : 90
                key(opening ? " " : "\u{1b}", opening ? 49 : 53)
                followup = Task.detached {
                    try? await Task.sleep(for: .milliseconds(delay))
                    let sent = CMClockGetTime(CMClockGetHostTimeClock()).seconds
                    for down in [true, false] {
                        CGEvent(keyboardEventSource: nil, virtualKey: opening ? 53 : 49,
                                keyDown: down)?.postToPid(getpid())
                    }
                    return (sent-start)*1000 - time
                }
            } else if nested {
                switch name {
                case "review": key("\t", 48)
                case "back", "close": key("\u{1b}", 53)
                case "apply": key("\r", 36)
                default: key(" ", 49)
                }
            } else if interruptions {
                switch name {
                case "open", "again":
                    if command(0) == 0 { key(" ", 49) }
                case "close", "restore":
                    if command(0) == 1 { key("\u{1b}", 53) }
                case "remove": _ = command(6)
                case "activate": key(" ", 49)
                default: break
                }
            } else {
                switch name {
                case "escape", "cancel": key("\u{1b}", 53)
                case "return": key("\r", 36)
                default: key(" ", 49)
                }
            }
            var changes = [[String: Any]]()
            var previous = -1
            while elapsed() - time < (followup == nil ? 720 : 950) {
                let focus = Int(command(5))
                let attached = window.attachedSheet != nil
                let depth = attached ? (window.attachedSheet?.attachedSheet == nil ? 1 : 2) : 0
                let reviewing = nested && interruptions && command(10) == 1
                let state = focus + 10 * depth + (window.isKeyWindow ? 100 : 0) + (reviewing ? 1000 : 0)
                if state != previous {
                    var change: [String: Any] = ["ms": elapsed()-time, "focus": focus, "attached": attached, "hostKey": window.isKeyWindow]
                    if nested { change["depth"] = depth }
                    if nested && interruptions { change["reviewing"] = reviewing }
                    changes.append(change)
                    previous = state
                }
                try await Task.sleep(for: .milliseconds(8))
            }
            var event: [String: Any] = ["name": name, "ms": time, "focus": command(5), "changes": changes,
                "open": command(0) == 1, "opens": command(2), "applied": command(3), "cancelled": command(4)]
            if nested {
                event["reviewing"] = command(10) == 1
                event["reviews"] = command(11)
                event["declined"] = command(12)
                event["key"] = NSApp.keyWindow == topWindow()
            }
            if interruptions && nested {
                event["places"] = command(13)
                event["layers"] = command(7)
            } else if interruptions {
                event["fallbackActions"] = command(7)
            }
            if let followup { event["followup_ms"] = await followup.value }
            events.append(event)
        }
        try await stream.stopCapture()
        try frames.queue.sync { try frames.save(directory) }
        let ws = NSWorkspace.shared
        let receipt: [String: Any] = ["events": events, "scale": scale,
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua,
            "reduceMotion": ws.accessibilityDisplayShouldReduceMotion, "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency, "key": window.isKeyWindow,
            "frames_ms": frames.times.map { ($0-start)*1000 }]
        try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted, .sortedKeys])
            .write(to: directory.appendingPathComponent("timeline.json"))
        return
    }
    try await snap("rest")
    if recovery {
        guard command(5) == 1 else { throw ReplayError(message: "Enable Keyboard Navigation before recording") }
        // Walk the entire original order before removing the two middle controls.
        for name in ["layers", "route", "places", "opener", "open", "remove", "fallback",
                     "activate", "next", "other", "wrap"] {
            switch name {
            case "open", "activate", "other": key(" ", 49)
            case "remove": _ = command(6)
            case "fallback": key("\u{1b}", 53)
            default: key("\t", 48)
            }
            try await snap(name)
        }
    } else if nested {
        guard command(5) == 1 else { throw ReplayError(message: "Enable Keyboard Navigation before recording") }
        for name in ["parent", "review", "child", "tab", "wrap", "outside", "back", "reopen",
                     "apply", "close", "again", "remove", "fallback", "activate", "next", "other"] {
            switch name {
            case "parent", "child", "reopen", "again", "activate", "other": key(" ", 49)
            case "review", "tab", "wrap", "next": key("\t", 48)
            case "back", "close", "fallback": key("\u{1b}", 53)
            case "outside": try await click(66, 284)
            case "apply": key("\r", 36)
            case "remove": _ = command(6)
            default: break
            }
            try await snap(name)
        }
    } else {
        try await click(180, 284)
        try await snap("open")
        key("\t", 48)
        try await snap("tab")
        key("\t", 48)
        try await snap("wrap")
        key("\u{19}", 48, shift: true)
        try await snap("back")
        try await click(180, 284)
        try await snap("outside")
        key("\u{1b}", 53)
        try await snap("escape")
        key(" ", 49)
        try await snap("reopen")
        key("\r", 36)
        try await snap("return")
        try await click(180, 284)
        try await snap("glass")
        try await click(200, 214)
        try await snap("cancel")
        try await click(180, 284)
        try await snap("again")
        try await click(273, 214)
        try await snap("reset")
        key(" ", 49)
        try await snap("space-open")
        key(" ", 49)
        try await snap("space-cancel")
        key(" ", 49)
        try await snap("space-again")
        key("\t", 48)
        try await snap("space-tab")
        key(" ", 49)
        try await snap("space-reset")
    }
    let ws = NSWorkspace.shared
    let receipt: [String: Any] = ["events": events, "scale": scale, "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion, "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("events.json"))
}

@available(macOS 26, *)
@MainActor func startSheetReplay(window: NSWindow, directory: URL, command: @escaping SheetCommand) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Sheet window must be key") }
            try await recordSheet(window: window, directory: directory, command: command)
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription+"\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_sheet_replay")
public func startGPUISheetReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Sheet comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startSheetReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) {
        command(context, $0)
    }
}
