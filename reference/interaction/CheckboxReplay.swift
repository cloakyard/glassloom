import AppKit
import ScreenCaptureKit

let buttonToggleStudy = ProcessInfo.processInfo.environment["GLASS_CHECKBOX_BUTTON"] == "1"

@available(macOS 26, *)
private func measureCheckbox(_ recording: ControlRecording, directory: URL, scale: CGFloat,
                             command: @escaping @MainActor (Int32) -> Int32) async throws {
    let outside: CGFloat = buttonToggleStudy ? 270 : 220
    var states = [String: [String: Int32]]()
    func frame(_ name: String, op: Int32? = nil, held: Bool = false, ax: Bool = false) async throws {
        if let op, await command(op) < 0 { throw ReplayError(message: "Failed " + name) }
        try await Task.sleep(for: .milliseconds(260))
        try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
        // AppKit tracks the button in a modal loop until mouse-up.
        if !held {
            states[name] = ["mask": await command(0), "changedItems": await command(5)]
        }
        if ax {
            let client = Process()
            client.executableURL = URL(fileURLWithPath: ProcessInfo.processInfo.environment["GLASS_CHECKBOX_AX_CLIENT"]!)
            client.arguments = [String(getpid()), "check-" + name, directory.path]
            try client.run()
            client.waitUntilExit()
            guard client.terminationStatus == 0 else { throw ReplayError(message: "AX failed " + name) }
        }
    }
    func click() async throws {
        recording.mouse(.leftMouseDown, 180, 170)
        try await Task.sleep(for: .milliseconds(80))
        recording.mouse(.leftMouseUp, 180, 170)
    }
    try await frame("off", ax: true)
    recording.mouse(.leftMouseDown, 180, 170)
    try await frame("pressed", held: true)
    recording.mouse(.leftMouseDragged, outside, 170)
    try await frame("outside", held: true)
    recording.mouse(.leftMouseUp, outside, 170)
    try await frame("cancel")
    try await click()
    try await frame("on", ax: true)
    if buttonToggleStudy {
        recording.mouse(.leftMouseDown, 180, 170)
        try await frame("on-down", held: true)
        recording.mouse(.leftMouseDragged, outside, 170)
        try await frame("on-out", held: true)
        recording.mouse(.leftMouseDragged, 180, 170)
        try await frame("on-back", held: true)
        recording.mouse(.leftMouseUp, 180, 170)
    } else {
        try await click()
    }
    try await frame("off-again")
    try await frame("mixed", op: 11, ax: true)
    recording.mouse(.leftMouseDown, 180, 170)
    try await frame("mixed-down", held: true)
    recording.mouse(.leftMouseDragged, outside, 170)
    try await frame("mixed-out", held: true)
    recording.mouse(.leftMouseDragged, 180, 170)
    try await frame("mixed-back", held: true)
    recording.mouse(.leftMouseUp, 180, 170)
    try await frame("mixed-release")
    try await frame("reverse", op: 12)
    try await click()
    try await frame("reverse-release")
    try await frame("ax", op: 11, ax: true)
    try await frame("ax-release")
    try await frame("mixed-again", op: 12)
    try await frame("focus", op: 1, ax: true)
    recording.key(true, " ", 49)
    recording.key(false, " ", 49)
    try await frame("space")
    _ = await command(11)
    try await frame("disabled", op: 2, ax: true)
    try await frame("disabled-ax")
    try await click()
    try await frame("disabled-click")
    recording.key(true, " ", 49)
    recording.key(false, " ", 49)
    try await frame("blocked")
    try await frame("disabled-off", op: 10)
    try await frame("disabled-on", op: 13)
    try await frame("plum-on", op: 3)
    try await frame("plum-off", op: 10)
    try await frame("plum-mixed", op: 11)
    let ws = NSWorkspace.shared
    let data: [String: Any] = ["buttonStyle": buttonToggleStudy, "states": states, "scale": scale,
        "keyboardNavigation": await MainActor.run { NSApp.isFullKeyboardAccessEnabled },
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
        "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion]
    try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("input.json"))
}

@available(macOS 26, *)
@MainActor func startCheckboxReplay(window: NSWindow, directory: URL, command: @escaping @MainActor (Int32) -> Int32) {
    Task {
        do {
            try await Task.sleep(for: .milliseconds(800))
            guard window.isKeyWindow else { throw ReplayError(message: "Missing checkbox key window") }
            let scale = window.backingScaleFactor
            let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
            try await measureCheckbox(recording, directory: directory, scale: scale, command: command)
            guard window.isKeyWindow else { throw ReplayError(message: "Checkbox window lost focus") }
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_checkbox_replay")
public func startGPUICheckboxReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer, _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Requires macOS 26") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startCheckboxReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) { op in
        command(context, op)
    }
}
