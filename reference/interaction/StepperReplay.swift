import AppKit
import ScreenCaptureKit

private typealias StepCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
private func measureStepper(_ recording: ControlRecording, directory: URL, scale: CGFloat,
                            command: @escaping StepCommand) async throws {
    var states = [String: [String: Int32]]()
    func frame(_ phase: String, delay: Int = 180) async throws {
        try await Task.sleep(for: .milliseconds(delay))
        try await recording.capture(to: directory.appendingPathComponent(phase + ".png"))
        states[phase] = ["value": await command(0), "actions": await command(5)]
    }
    func click(_ y: CGFloat) async throws {
        recording.mouse(.leftMouseDown, 180, y)
        try await Task.sleep(for: .milliseconds(75))
        recording.mouse(.leftMouseUp, 180, y)
    }
    try await frame("rest")
    recording.mouse(.leftMouseDown, 180, 164)
    try await frame("pressed", delay: 100)
    recording.mouse(.leftMouseUp, 180, 164)
    try await frame("released")
    try await click(176)
    try await frame("down")
    _ = await command(2)
    try await frame("minimum")
    try await click(176)
    try await frame("blocked-low")
    _ = await command(3)
    try await Task.sleep(for: .milliseconds(150))
    try await click(164)
    try await frame("blocked-high")
    _ = await command(1)
    _ = await command(4)
    try await frame("disabled")
    try await click(164)
    try await frame("blocked-disabled")
    _ = await command(6)
    try await Task.sleep(for: .milliseconds(180))
    let start = ProcessInfo.processInfo.systemUptime
    recording.mouse(.leftMouseDown, 180, 164)
    var repeats = [[String: Int]]()
    var previous: Int32 = 10
    while ProcessInfo.processInfo.systemUptime - start < 1.15 {
        try await Task.sleep(for: .milliseconds(8))
        let value = await command(0)
        if value != previous {
            repeats.append(["ms": Int((ProcessInfo.processInfo.systemUptime - start)*1000), "value": Int(value)])
            previous = value
        }
    }
    recording.mouse(.leftMouseUp, 180, 164)
    try await frame("repeat-end")
    _ = await command(1)
    try await Task.sleep(for: .milliseconds(160))
    recording.mouse(.leftMouseDown, 180, 176)
    try await Task.sleep(for: .milliseconds(100))
    recording.mouse(.leftMouseDragged, 230, 176)
    try await frame("outside", delay: 720)
    recording.mouse(.leftMouseUp, 230, 176)
    try await frame("cancelled")
    _ = await command(1)
    try await frame("restored", delay: 600)
    var interruption = [String: Int]()
    if let client = ProcessInfo.processInfo.environment["GLASS_STEPPER_AX_CLIENT"] {
        func inspect(_ name: String) throws {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: client)
            process.arguments = [String(getpid()), directory.appendingPathComponent(name + ".json").path]
                + (name == "accessibility" ? [] : ["--observe"])
            try process.run()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else { throw ReplayError(message: "Stepper AX failed at " + name) }
        }
        try inspect("accessibility")
        try await frame("accessible")

        // An already pressed arrow has its own repeat timer. Disabling an
        // idle control and then clicking it cannot exercise that timer.
        let down = ProcessInfo.processInfo.systemUptime
        func mark(_ name: String) {
            interruption[name] = Int((ProcessInfo.processInfo.systemUptime - down) * 1000)
        }
        recording.mouse(.leftMouseDown, 180, 164)
        try await frame("disable-pressed", delay: 90)
        try inspect("disable-pressed")
        _ = await command(4)
        mark("disabledMs")
        try await frame("disabled-early", delay: 90)
        try inspect("disabled-early")
        mark("observedMs")
        try await frame("disabled-held", delay: 760)
        try inspect("disabled-held")
        mark("releasedMs")
        recording.mouse(.leftMouseUp, 180, 164)
        try await frame("disabled-released")
        _ = await command(6)
        try await frame("enabled-again", delay: 550)
        try inspect("enabled-again")
        try await click(176)
        try await frame("fresh-down")
        try inspect("fresh-down")
    }
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["states": states, "repeat": repeats, "interruption": interruption, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}

@available(macOS 26, *)
@MainActor func startStepperReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    Task {
        do {
            try await Task.sleep(for: .milliseconds(800))
            guard window.isKeyWindow else { throw ReplayError(message: "Missing stepper key window") }
            let scale = window.backingScaleFactor
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
            try await measureStepper(recording, directory: directory, scale: scale, command: command)
            guard window.isKeyWindow else { throw ReplayError(message: "Stepper window lost focus") }
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_stepper_replay")
public func startGPUIStepperReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer, _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Requires macOS 26") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startStepperReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
