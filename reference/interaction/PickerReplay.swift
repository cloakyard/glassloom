import AppKit
import ApplicationServices

typealias PickerCommand = @MainActor (Int32) -> Int32

// The AX client runs outside the fixture's event loop and writes what the OS reported.
private func inspect(_ mode: String, in directory: URL) throws {
    guard let binary = ProcessInfo.processInfo.environment["GLASS_PICKER_AX_CLIENT"] else {
        throw ReplayError(message: "Missing picker accessibility client")
    }
    let task = Process()
    task.executableURL = URL(fileURLWithPath: binary)
    task.arguments = [String(getpid()), mode, directory.path]
    try task.run()
    task.waitUntilExit()
    guard task.terminationStatus == 0 else { throw ReplayError(message: "AX probe failed at " + mode) }
}

@available(macOS 26, *)
private func recordPicker(windowID: Int, scale: CGFloat, directory: URL, command: @escaping PickerCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    var phases: [String: [String: Int32]] = [:]
    func frame(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(260))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        phases[name] = ["selection": await command(0), "changes": await command(5)]
    }
    func stroke(_ key: UInt16, _ character: String) {
        recording.key(true, character, key)
        recording.key(false, character, key)
    }

    if ProcessInfo.processInfo.environment["GLASS_PICKER_INTERRUPTION"] == "1" {
        try await frame("initial")
        _ = await command(10)
        try await frame("unavailable")
        try inspect("blocked-mid", in: directory)
        try await frame("blocked-access")
        recording.mouse(.leftMouseDown, 180, 170)
        recording.mouse(.leftMouseUp, 180, 170)
        try await frame("blocked-click")
        recording.mouse(.leftMouseDown, 127, 170)
        recording.mouse(.leftMouseDragged, 180, 170)
        try await frame("over-disabled")
        recording.mouse(.leftMouseDragged, 233, 170)
        try await frame("across")
        recording.mouse(.leftMouseUp, 233, 170)
        try await frame("commit")
        // A binding change can reconfigure all the mounted segments.
        _ = await command(10)
        try await frame("guarded")
        recording.mouse(.leftMouseDown, 233, 170)
        recording.mouse(.leftMouseDragged, 180, 170)
        recording.mouse(.leftMouseUp, 180, 170)
        try await frame("blocked-release")
        _ = await command(1)
        try await frame("focus-far")
        stroke(123, "\u{f702}")
        try await frame("skip")
        stroke(49, " ")
        try await frame("keyboard")
        _ = await command(11)
        try await frame("enabled")
        recording.mouse(.leftMouseDown, 127, 170)
        recording.mouse(.leftMouseDragged, 233, 170)
        try await frame("tracking")
        stroke(53, "\u{1b}")
        try await frame("escape")
        recording.mouse(.leftMouseDragged, 180, 170)
        recording.mouse(.leftMouseUp, 180, 170)
        try await frame("late-release")
        recording.mouse(.leftMouseDown, 233, 170)
        recording.mouse(.leftMouseUp, 233, 170)
        try await frame("recovery")
    } else {
        try await frame("rest")
        try inspect("rest", in: directory)
        recording.mouse(.leftMouseDown, 127, 170)
        try await frame("held")
        recording.mouse(.leftMouseDragged, 180, 170)
        try await frame("middle")
        recording.mouse(.leftMouseDragged, 233, 170)
        try await frame("far")
        recording.mouse(.leftMouseDragged, 180, 170)
        try await frame("reversed")
        recording.mouse(.leftMouseUp, 180, 170)
        try await frame("released")
        recording.mouse(.leftMouseDown, 233, 170)
        try await frame("unselected-down")
        recording.mouse(.leftMouseDragged, 233, 118)
        try await frame("outside")
        recording.mouse(.leftMouseUp, 233, 118)
        try await frame("cancelled")
        recording.mouse(.leftMouseDown, 233, 170)
        recording.mouse(.leftMouseUp, 233, 170)
        try await frame("clicked")
        recording.mouse(.leftMouseDown, 233, 170)
        recording.mouse(.leftMouseUp, 233, 170)
        try await frame("reselected")
        _ = await command(1)
        try await frame("focused")
        stroke(123, "\u{f702}") // Left
        try await frame("left")
        stroke(49, " ")
        try await frame("space")
        stroke(124, "\u{f703}") // Right
        try await frame("right")
        stroke(124, "\u{f703}")
        try await frame("past-end")
        stroke(49, " ")
        try await frame("space-end")
        try inspect("press-mid", in: directory)
        try await frame("accessibility")
        _ = await command(2)
        try await frame("disabled")
        try inspect("disabled", in: directory)
        recording.mouse(.leftMouseDown, 233, 170)
        recording.mouse(.leftMouseUp, 233, 170)
        stroke(124, "\u{f703}")
        try await frame("disabled-input")

        _ = await command(3)
        try await frame("alternate-rest")
        recording.mouse(.leftMouseDown, 233, 170)
        try await frame("alternate-held")
        recording.mouse(.leftMouseUp, 233, 170)
        try await frame("alternate-released")
    }

    let ws = NSWorkspace.shared
    let receipt: [String: Any] = ["phases": phases, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast]
    try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted,.sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}

@available(macOS 26, *)
@MainActor func startPickerReplay(window: NSWindow, directory: URL, command: @escaping PickerCommand) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Picker window must be key") }
            try await recordPicker(windowID: window.windowNumber, scale: window.backingScaleFactor,
                                   directory: directory, command: command)
            guard window.isKeyWindow else { throw ReplayError(message: "Picker window lost focus") }
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_picker_replay")
public func startGPUIPickerReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Picker comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startPickerReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) {
        command(context, $0)
    }
}
