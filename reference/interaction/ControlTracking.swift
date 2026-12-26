import AppKit
import ScreenCaptureKit

// Link this shorter pointer study in place of each fixture's full AX replay.
// Read the model only after mouse-up. AppKit can run a modal tracking loop.
private typealias ReadControl = @MainActor (Int32) -> Int32
#if TRACKING_REFERENCE
let buttonToggleStudy = ProcessInfo.processInfo.environment["GLASS_CHECKBOX_BUTTON"] == "1"
#endif

private enum SpecimenKind: String {
    case checkbox, toggle, picker, stepper, toggleSwitch, slider
    case glass = "Glass", prominent = "Prominent", plain = "Plain", bordered = "Bordered"

    static var centeredControl: Self {
        if let name = ProcessInfo.processInfo.environment["GLASS_TRACK_ACTION"],
           let style = Self(rawValue: name) {
            return style
        }
        return buttonToggleStudy ? .toggle : .checkbox
    }

    var start: CGPoint {
        switch self {
        case .slider: return CGPoint(x: 205, y: 170)
        case .picker: return CGPoint(x: 127, y: 170)
        case .stepper: return CGPoint(x: 180, y: 164)
        case .toggleSwitch: return CGPoint(x: 172, y: 170)
        default: return CGPoint(x: 180, y: 170)
        }
    }
    var destination: CGPoint {
        switch self {
        case .slider: return CGPoint(x: 333, y: 170)
        case .picker: return CGPoint(x: 233, y: 170)
        case .toggleSwitch: return CGPoint(x: 188, y: 170)
        default: return start
        }
    }

    // The stepper commits on mouse-down. A checkbox or glass toggle
    // changes two bindings, the switch and segmented picker change one.
    var afterExit: [Int32] {
        switch self {
        case .stepper: return [12, 1]
        case .slider: return [6000, 0]
        default: return [0, 0]
        }
    }
    var afterReturn: [Int32] {
        switch self {
        case .checkbox, .toggle: return [3, 2]
        case .glass, .prominent, .plain, .bordered: return [0, 1]
        case .picker: return [2, 1]
        case .toggleSwitch: return [1, 1]
        case .stepper: return [20, 5]
        case .slider: return [10000, 1]
        }
    }
}

// NSSlider checks Quartz's current button state. A standalone posted
// NSEvent also produced no held stepper frames on the macOS 26 runner.
// Check ownership in common modes, including inside AppKit's tracking loop.
@available(macOS 26, *)
private func pointerPoint(_ recording: ControlRecording, _ p: CGPoint) async throws -> CGPoint {
    let point: CGPoint? = await withCheckedContinuation { result in
        let loop = CFRunLoopGetMain()
        CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
            MainActor.assumeIsolated {
                guard NSApp.isActive, let window = NSApp.keyWindow,
                      window.windowNumber == recording.windowID,
                      let screen = NSScreen.screens.first else {
                    result.resume(returning: nil)
                    return
                }
                let local = CGPoint(x: p.x, y: recording.height - p.y)
                let at = window.convertPoint(toScreen: local)
                let target = NSWindow.windowNumber(at: at, belowWindowWithWindowNumber: 0)
                result.resume(returning: target == window.windowNumber
                    ? CGPoint(x: at.x, y: screen.frame.maxY - at.y) : nil)
            }
        }
        CFRunLoopWakeUp(loop)
    }
    guard let point else { throw ReplayError(message: "Control window is covered") }
    return point
}

@available(macOS 26, *)
private func record(_ kind: SpecimenKind, _ recording: ControlRecording, _ directory: URL,
                    _ scale: CGFloat, _ command: @escaping ReadControl) async throws {
    var states = [String: [Int32]]()
    var focus = [String: [String: Bool]]()
    let touch = ProcessInfo.processInfo.environment["GLASS_TRACK_CONTACT"] == "1"
    let directional = kind == .picker || kind == .toggleSwitch || kind == .slider
    let start = kind.start, end = kind.destination
    let outside = CGPoint(x: start.x, y: 110)
    let env = ProcessInfo.processInfo.environment
    let quartz = !touch && ((kind == .slider && env["GLASS_SLIDER_QUARTZ"] == "1")
        || (kind == .stepper && env["GLASS_STEPPER_QUARTZ"] == "1"))
    let cursor = quartz ? CGEvent(source: nil)?.location : nil
    var held: CGPoint?
    defer {
        if let held {
            CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: held,
                    mouseButton: .left)?.post(tap: .cghidEventTap)
        }
        if let cursor { CGWarpMouseCursorPosition(cursor) }
    }
    func mouse(_ type: NSEvent.EventType, _ p: CGPoint, mark: () -> Void = {}) async throws {
        guard quartz else {
            mark()
            recording.mouse(type, p.x, p.y)
            return
        }
        let at = try await pointerPoint(recording, p)
        let kind: CGEventType
        switch type {
        case .leftMouseDown: kind = .leftMouseDown
        case .leftMouseUp: kind = .leftMouseUp
        case .leftMouseDragged: kind = .leftMouseDragged
        case .mouseMoved: kind = .mouseMoved
        default: throw ReplayError(message: "Unsupported control input")
        }
        guard let event = CGEvent(mouseEventSource: nil, mouseType: kind,
                                  mouseCursorPosition: at, mouseButton: .left) else {
            throw ReplayError(message: "Unable to create control event")
        }
        event.setIntegerValueField(.mouseEventClickState, value: 1)
        if let held {
            event.setIntegerValueField(.mouseEventDeltaX, value: Int64(at.x - held.x))
            event.setIntegerValueField(.mouseEventDeltaY, value: Int64(at.y - held.y))
        }
        // Resolving the target can wait on the main run loop. Start the
        // response clock only once Quartz has an event ready to post.
        mark()
        event.post(tap: .cghidEventTap)
        held = type == .leftMouseUp || type == .mouseMoved ? nil : at
    }
    func frame(_ name: String, wait: Int = 300, settled: Bool = false) async throws {
        try await Task.sleep(for: .milliseconds(wait))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        if settled || touch { states[name] = [await command(0), await command(5)] }
        if touch {
            let id = recording.windowID
            focus[name] = await MainActor.run {
                ["key": NSApp.keyWindow?.windowNumber == id, "active": command(-1) == 1]
            }
        }
    }

    let trace = ControlTrace(recording, scale: scale)
    try await trace.start()
    try await frame("rest", settled: true)
    #if !TRACKING_REFERENCE
    @MainActor func contact(_ phase: String, _ p: CGPoint, finger: Int32 = 1) {
        GLControlContact(phase, p.x, p.y, finger)
    }
    // The actor hop and synchronous AppKit responder call can both span
    // captured frames. Measure them on the same host clock as the movie.
    @MainActor func press(_ entered: String, _ returned: String) {
        trace.mark(entered)
        contact("down", start)
        trace.mark(returned)
    }
    #endif
    if touch {
        #if TRACKING_REFERENCE
        throw ReplayError(message: "The AppKit contact stand-in is for GPUIView only")
        #else
        // An unclaimed vertical swipe should never be promoted to a tap.
        trace.mark("start")
        await press("pressEntered", "pressReturned")
        try await frame("held", wait: 100)
        trace.mark("exit")
        await contact("move", outside)
        try await frame("outside", wait: 140)
        trace.mark("up")
        await contact("up", outside)
        try await frame("cancelled")
        // Keep the same stream through the second lift. Restarting capture
        // here would make stream startup indistinguishable from lens startup.
        // Keep a stationary finger down beyond the long-press deadline.
        // A second contact must extinguish feedback without a tap or edit.
        let second = CGPoint(x: 75, y: 90)
        trace.mark("repeatStart")
        await press("repeatEntered", "repeatReturned")
        // Sample a second press at the same offset as the first. Keep
        // the longer hold on its original clock, excluding capture cost.
        let clock = ContinuousClock()
        let deadline = clock.now.advanced(by: .milliseconds(660))
        try await frame("repeat-press", wait: 100)
        try await clock.sleep(until: deadline)
        try await frame("steady", wait: 0)
        trace.mark("repeatExit")
        await contact("down", second, finger: 2)
        try await frame("cancel-press", wait: 430)
        await contact("up", second, finger: 2)
        // A surviving finger must not regain ownership by itself. Move
        // far enough to cross the drag threshold on every specimen.
        try await frame("one-left", wait: 120)
        let displaced = CGPoint(x: start.x + 28, y: start.y)
        await contact("move", displaced)
        try await frame("blocked-move", wait: 160)
        await contact("up", displaced)
        try await frame("after-press", wait: 180)
        try await trace.finish(directory)
        await contact("down", start)
        try await frame("ready", wait: 180)
        if directional {
            await contact("move", end)
            try await frame("preview", wait: 180)
        }
        await contact("cancel", end)
        if kind == .toggleSwitch {
            // Catch a second grip during recoil, while the thumb still
            // has velocity. Neither cancelled drag may write the binding.
            try await Task.sleep(for: .milliseconds(45))
            await contact("down", start)
            try await frame("regrip", wait: 80)
            await contact("move", end)
            try await frame("redrag", wait: 150)
            await contact("cancel", end)
        }
        try await frame("aborted")
        await contact("down", start)
        if directional {
            await contact("move", end)
            try await frame("before-second", wait: 180)
        }
        await contact("down", second, finger: 2)
        try await frame("interrupted", wait: 180)
        await contact("up", end)
        await contact("up", second, finger: 2)
        try await frame("both-up")
        if kind == .toggleSwitch {
            // The 300 ms still can catch a returning thumb. Preserve
            // that frame and check again beyond the 480 ms release.
            try await frame("after-recoil", wait: 300)
        }
        await contact("down", start)
        if directional {
            await contact("move", end)
            try await frame("forward", wait: 180)
            await contact("move", start)
            try await frame("reverse", wait: 180)
            if kind == .picker {
                await contact("move", CGPoint(x: 180, y: 170))
                try await frame("middle", wait: 180)
            }
            await contact("move", end)
        }
        try await frame("returned", wait: kind == .stepper ? 750 : 130)
        await contact("up", end)
        try await frame("released")
        #endif
    } else {
        if quartz {
            try await mouse(.mouseMoved, start)
            try await Task.sleep(for: .milliseconds(150))
        }
        try await mouse(.leftMouseDown, start) { trace.mark("start") }
        try await frame("held", wait: 100)
        if kind == .toggleSwitch || kind == .slider {
            // A still can arrive partway through lift. Pair it with a
            // stationary lens before the first drag in each direction.
            try await frame("lifted", wait: 300)
        }
        try await mouse(.leftMouseDragged, outside) { trace.mark("exit") }
        try await frame("outside", wait: 600)
        try await mouse(.leftMouseUp, outside) { trace.mark("up") }
        try await frame("cancelled", settled: true)
        try await trace.finish(directory)

        try await mouse(.leftMouseDown, start)
        try await Task.sleep(for: .milliseconds(70))
        try await mouse(.leftMouseDragged, outside)
        try await Task.sleep(for: .milliseconds(180))
        try await mouse(.leftMouseDragged, end)
        try await frame("returned", wait: 130)
        if kind == .stepper {
            try await frame("returned-hold", wait: 850)
        }
        try await mouse(.leftMouseUp, end)
        try await frame("released", settled: true)
        if directional {
            // A still at 180 ms misses the entire return after overshoot.
            // Start before the press so each direction has its own baseline.
            let followsSpring = (kind == .toggleSwitch || kind == .slider)
                && !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
            let travel = followsSpring ? ControlTrace(recording, scale: scale) : nil
            try await travel?.start()
            try await mouse(.leftMouseDown, kind == .slider ? CGPoint(x: 305, y: 170) : end)
            try await frame("selected-hold", wait: 130)
            if kind == .toggleSwitch {
                try await frame("selected-lifted", wait: 300)
            }
            if travel != nil && kind != .toggleSwitch {
                try await Task.sleep(for: .milliseconds(200))
            }
            try await mouse(.leftMouseDragged, start) { travel?.mark("reverse") }
            try await frame("reverse", wait: 180)
            if travel != nil { try await Task.sleep(for: .milliseconds(550)) }
            try await mouse(.leftMouseDragged, end) { travel?.mark("forward") }
            try await frame("forward", wait: 180)
            if travel != nil { try await Task.sleep(for: .milliseconds(550)) }
            try await mouse(.leftMouseUp, end) { travel?.mark("release") }
            try await frame("settled", settled: true)
            try await travel?.finish(directory.appendingPathComponent("travel"))
        }

        if kind == .stepper {
            _ = await command(1) // Reset to the middle before crossing the seam.
            let crossing = ControlTrace(recording, scale: scale)
            try await crossing.start()
            try await Task.sleep(for: .milliseconds(240))
            try await mouse(.leftMouseDown, start) { crossing.mark("down") }
            try await Task.sleep(for: .milliseconds(90))
            let lower = CGPoint(x: 180, y: 176)
            try await mouse(.leftMouseDragged, lower) { crossing.mark("cross") }
            // Compare the active lower arrow before repeat begins and
            // the disabled arrow after repeat stops. A still at 850 ms
            // can catch different sides of the last tick on the two hosts.
            try await frame("crossed-early", wait: 180)
            try await frame("crossed-limit", wait: 1170)
            try await mouse(.leftMouseUp, lower) { crossing.mark("release") }
            try await frame("crossed-release", settled: true)
            try await crossing.finish(directory.appendingPathComponent("crossing"))
        }
    }
    if kind == .checkbox || kind == .toggle {
        _ = await command(11)
        try await frame("mixed", settled: true)
        _ = await command(13)
        try await frame("selected", settled: true)
    } else if kind == .stepper {
        _ = await command(2)
        try await frame("minimum", settled: true)
        _ = await command(3)
        try await frame("maximum", settled: true)
        _ = await command(1)
        try await frame("middle", settled: true)
    }
    _ = await command(kind == .stepper ? 4 : 2)
    try await frame("disabled", settled: true)
    if touch {
        #if !TRACKING_REFERENCE
        await contact("down", start)
        try await frame("disabled-held", wait: 100)
        await contact("up", start)
        #endif
    } else {
        try await mouse(.leftMouseDown, start)
        try await frame("disabled-held", wait: 100)
        try await mouse(.leftMouseUp, start)
    }
    try await frame("blocked", settled: true)
    if kind == .checkbox || kind == .toggle {
        _ = await command(11)
        try await frame("disabled-mixed", settled: true)
        _ = await command(10)
        try await frame("disabled-off", settled: true)
    }
    if !touch && kind != .slider {
        // Repeat the same bound value on a second backdrop. A single
        // background cannot distinguish a flat tint from a solid fill.
        _ = await command(kind == .stepper ? 7 : 3)
        if kind == .checkbox || kind == .toggle {
            try await frame("plum-off", settled: true)
            _ = await command(13)
        }
        try await frame("plum", settled: true)
        _ = await command(kind == .stepper ? 4 : 2)
        try await frame("plum-disabled", settled: true)
        guard states["plum"] == states["disabled"], states["plum-disabled"] == states["disabled"] else {
            throw ReplayError(message: "Backdrop or availability changed a binding: \(states)")
        }
        let adaptiveGlass = kind == .toggle || kind == .glass || kind == .prominent
        if adaptiveGlass || kind == .plain || kind == .bordered {
            // The action and unselected toggle should follow the same
            // field. Check the other styles at both extremes independently.
            _ = await command(3)
            if kind == .toggle { _ = await command(10) }
            let expected = states[kind == .toggle ? "plum-off" : "plum"]
            var fields: [(String, Int32)] = [
                ("black", 0x000000), ("gray", 0x808080), ("white", 0xffffff),
                ("amber", 0xd59f36), ("blue", 0x4261c7), ("teal", 0x388fa3)
            ]
            if adaptiveGlass {
                // On the first black field we also re-enable a disabled
                // control. Repeat both extremes with availability fixed.
                fields += [("white-return", 0xffffff), ("black-return", 0x000000)]
                // Replay the original plum → black change after 1.5 s on
                // enabled plum. White → black alone also changes the source
                // color, which can affect the polarity of the button label.
                fields += [("plum-ready", 0xa3617a), ("black-ready", 0x000000)]
            }
            for (name, rgb) in fields {
                let extreme = rgb == 0 || rgb == 0xffffff
                if !adaptiveGlass && !extreme { continue }
                _ = await command(0x01000000 | rgb)
                try await frame(name, settled: true)
                // The label can still be adapting at 300 ms. Keep the
                // early observation and revisit the unchanged backdrop.
                let later = name + "-later"
                try await frame(later, wait: 1200, settled: true)
                guard states[name] == expected, states[later] == expected else {
                    throw ReplayError(message: "Changing to \(name) changed the control: \(states)")
                }
                if extreme || name == "gray" || name == "amber" {
                    // Never query a binding from inside AppKit's tracking
                    // loop. Release outside and check the action count too.
                    try await mouse(.leftMouseDown, start)
                    try await frame(name + "-press", wait: 100)
                    try await mouse(.leftMouseDragged, outside)
                    try await Task.sleep(for: .milliseconds(100))
                    try await mouse(.leftMouseUp, outside)
                    try await frame(name + "-cancel", settled: true)
                    guard states[name + "-cancel"] == expected else {
                        throw ReplayError(message: "Outside release on \(name) committed: \(states)")
                    }
                }
            }
        }
    }

    let ws = NSWorkspace.shared
    let report: [String: Any] = ["control": kind.rawValue, "scale": scale,
        "input": touch ? "simulated GPUIView contacts"
            : (quartz ? "Quartz mouse events" : "AppKit mouse events"),
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "valueAndChanges": states]
    try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted])
        .write(to: directory.appendingPathComponent("tracking.json"))
    guard states["disabled"] == states["blocked"] else {
        throw ReplayError(message: "Disabled control accepted input: \(states)")
    }
    if touch {
        try JSONSerialization.data(withJSONObject: focus, options: [.sortedKeys, .prettyPrinted])
            .write(to: directory.appendingPathComponent("focus.json"))
        let rest = states["rest"]
        let expected: [Int32] = kind == .stepper ? [12, 1] : kind.afterReturn
        guard states["held"] == rest, states["outside"] == rest, states["cancelled"] == rest,
              states["repeat-press"] == rest, states["steady"] == rest, states["cancel-press"] == rest,
              states["one-left"] == rest, states["blocked-move"] == rest,
              states["after-press"] == rest, states["ready"] == rest,
              states["disabled-held"] == states["disabled"],
              states["released"]?.first == expected.first else {
            throw ReplayError(message: "Unexpected direct contact: \(states)")
        }
        if kind == .slider {
            // Two preview/rollback pairs, then a forward/reverse/forward drag.
            guard states["preview"] == [10000, 1], states["aborted"] == [6000, 2],
                  states["before-second"] == [10000, 3], states["interrupted"] == [6000, 4],
                  states["both-up"] == [6000, 4], states["forward"] == [10000, 5],
                  states["reverse"] == [6000, 6], states["returned"] == [10000, 7],
                  states["released"] == states["returned"] else {
                throw ReplayError(message: "Unexpected slider rollback: \(states)")
            }
        } else {
            let previews = ["preview", "regrip", "redrag", "aborted", "before-second", "interrupted", "both-up", "after-recoil",
                            "forward", "reverse", "returned"]
            guard previews.allSatisfy({ states[$0] == nil || states[$0] == rest }),
                  kind != .picker || states["middle"] == rest, states["released"] == expected else {
                throw ReplayError(message: "Premature touch commit: \(states)")
            }
        }
    } else if states["cancelled"] != kind.afterExit || states["released"] != kind.afterReturn
        || (kind == .stepper && states["crossed-release"] != [0, 12]) {
        throw ReplayError(message: "Unexpected tracking for \(kind.rawValue): \(states)")
    }
}

@available(macOS 26, *)
@MainActor private func runTracking(_ kind: SpecimenKind, _ window: NSWindow, _ directory: URL,
                                    _ command: @escaping ReadControl) {
    Task {
        do {
            try await Task.sleep(for: .milliseconds(800))
            guard window.isKeyWindow else { throw ReplayError(message: "Missing key window") }
            let scale = window.backingScaleFactor
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
            try await record(kind, recording, directory, scale, command)
            guard window.isKeyWindow else { throw ReplayError(message: "Lost key window") }
            _ = command(9) // Release the Rust callback context.
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

#if TRACKING_REFERENCE
@MainActor func startSliderReplay(window: NSWindow, directory: URL, stepped: Bool,
                                  command: @escaping @MainActor (Int32) -> Int32) {
    precondition(stepped)
    runTracking(.slider, window, directory, command)
}
@MainActor func startStepperReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(.stepper, window, directory, command)
}
@MainActor func startCheckboxReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(.centeredControl, window, directory, command)
}
@MainActor func startSwitchReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(.toggleSwitch, window, directory, command)
}
@MainActor func startPickerReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(.picker, window, directory, command)
}
#else
@MainActor @_cdecl("probe_start_control_tracking")
public func startGPUITracking(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
    _ context: UnsafeMutableRawPointer, _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Control tracking requires macOS 26") }
    let kind: SpecimenKind
    switch CommandLine.arguments[1] {
    case "--capture-slider-motion": kind = .slider
    case "--capture-stepper": kind = .stepper
    case "--capture-picker": kind = .picker
    case "--capture-checkbox": kind = .centeredControl
    case "--capture-switch": kind = .toggleSwitch
    default: fatalError("Unknown control")
    }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    runTracking(kind, host.window!, URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
#endif
