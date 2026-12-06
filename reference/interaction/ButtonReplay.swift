import AppKit
import ApplicationServices
import ScreenCaptureKit

// A separate AX client makes the OS deliver its action to the target's normal event loop.
@discardableResult private func inspectButton(_ mode: String) throws -> Bool {
    guard let path = ProcessInfo.processInfo.environment["GLASS_BUTTON_AX_CLIENT"] else {
        throw ReplayError(message: "Set GLASS_BUTTON_AX_CLIENT to the built accessibility client")
    }
    let client = Process()
    client.executableURL = URL(fileURLWithPath: path)
    client.arguments = [String(getpid()), mode]
    try client.run()
    client.waitUntilExit()
    if mode == "focus" && client.terminationStatus == 3 { return false }
    if client.terminationStatus != 0 { throw ReplayError(message: "Accessibility check failed: " + mode) }
    return true
}

typealias ButtonCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
private func replay(windowID: Int, scale: CGFloat, directory: URL, command: @escaping ButtonCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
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
    let record: [String: Any] = ["actions": counts, "accessibility": accessibility, "scale": scale,
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
        "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency]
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
    startButtonReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) {
        command(context, $0)
    }
}
