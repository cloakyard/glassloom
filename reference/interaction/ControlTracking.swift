import AppKit
import ScreenCaptureKit

// Link this shorter pointer study in place of each fixture's full AX replay.
// Read the model only after mouse-up. AppKit can run a modal tracking loop.
private typealias ReadControl = @MainActor (Int32) -> Int32
#if TRACKING_REFERENCE
let buttonToggleStudy = ProcessInfo.processInfo.environment["GLASS_CHECKBOX_BUTTON"] == "1"
#endif

private enum SpecimenKind: String {
    case checkbox, toggle, picker, stepper, toggleSwitch

    var start: CGPoint {
        switch self {
        case .picker: return CGPoint(x: 127, y: 170)
        case .stepper: return CGPoint(x: 180, y: 164)
        case .toggleSwitch: return CGPoint(x: 172, y: 170)
        default: return CGPoint(x: 180, y: 170)
        }
    }
    var destination: CGPoint {
        switch self {
        case .picker: return CGPoint(x: 233, y: 170)
        case .toggleSwitch: return CGPoint(x: 188, y: 170)
        default: return start
        }
    }

    // The stepper commits on mouse-down. A checkbox or glass toggle
    // changes two bindings, the switch and segmented picker change one.
    var afterExit: [Int32] { self == .stepper ? [12, 1] : [0, 0] }
    var afterReturn: [Int32] {
        switch self {
        case .checkbox, .toggle: return [3, 2]
        case .picker: return [2, 1]
        case .toggleSwitch: return [1, 1]
        case .stepper: return [14, 2]
        }
    }
}

@available(macOS 26, *)
private func record(_ kind: SpecimenKind, _ recording: ControlRecording, _ directory: URL,
                    _ scale: CGFloat, _ command: @escaping ReadControl) async throws {
    var states = [String: [Int32]]()
    let start = kind.start, end = kind.destination
    let outside = CGPoint(x: start.x, y: 110)
    func mouse(_ type: NSEvent.EventType, _ p: CGPoint) {
        recording.mouse(type, p.x, p.y)
    }
    func frame(_ name: String, wait: Int = 300, settled: Bool = false) async throws {
        try await Task.sleep(for: .milliseconds(wait))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        if settled { states[name] = [await command(0), await command(5)] }
    }

    try await frame("rest", settled: true)
    mouse(.leftMouseDown, start)
    try await frame("held", wait: 100)
    mouse(.leftMouseDragged, outside)
    try await frame("outside", wait: 600)
    mouse(.leftMouseUp, outside)
    try await frame("cancelled", settled: true)

    mouse(.leftMouseDown, start)
    try await Task.sleep(for: .milliseconds(70))
    mouse(.leftMouseDragged, outside)
    try await Task.sleep(for: .milliseconds(180))
    mouse(.leftMouseDragged, end)
    try await frame("returned", wait: 130)
    if kind == .stepper {
        try await frame("returned-hold", wait: 850)
    }
    mouse(.leftMouseUp, end)
    try await frame("released", settled: true)

    if kind == .stepper {
        _ = await command(1) // Reset to the middle before crossing the seam.
        try await Task.sleep(for: .milliseconds(240))
        mouse(.leftMouseDown, start)
        try await Task.sleep(for: .milliseconds(90))
        let lower = CGPoint(x: 180, y: 176)
        mouse(.leftMouseDragged, lower)
        try await frame("crossed", wait: 850)
        mouse(.leftMouseUp, lower)
        try await frame("crossed-release", settled: true)
    }
    _ = await command(kind == .stepper ? 4 : 2)
    try await frame("disabled", settled: true)
    mouse(.leftMouseDown, start)
    try await Task.sleep(for: .milliseconds(90))
    mouse(.leftMouseUp, start)
    try await frame("blocked", settled: true)

    let ws = NSWorkspace.shared
    let report: [String: Any] = ["control": kind.rawValue, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "valueAndChanges": states]
    try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted])
        .write(to: directory.appendingPathComponent("tracking.json"))
    guard states["cancelled"] == kind.afterExit, states["released"] == kind.afterReturn,
          kind != .stepper || states["crossed-release"] == [12, 3],
          states["disabled"] == states["blocked"] else {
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
@MainActor func startStepperReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(.stepper, window, directory, command)
}
@MainActor func startCheckboxReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    runTracking(buttonToggleStudy ? .toggle : .checkbox, window, directory, command)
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
    case "--capture-stepper": kind = .stepper
    case "--capture-picker": kind = .picker
    case "--capture-checkbox": kind = buttonToggleStudy ? .toggle : .checkbox
    case "--capture-switch": kind = .toggleSwitch
    default: fatalError("Unknown control")
    }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    runTracking(kind, host.window!, URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
#endif
