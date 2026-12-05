import AppKit
import ApplicationServices
import ScreenCaptureKit

private struct ReplayError: LocalizedError {
    var message: String
    var errorDescription: String? { message }
}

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
    guard let source = try await SCShareableContent.currentProcess.windows.first(where: { $0.windowID == CGWindowID(windowID) }) else {
        throw ReplayError(message: "Cannot find the button window")
    }
    let filter = SCContentFilter(desktopIndependentWindow: source)
    let config = SCStreamConfiguration()
    config.width = Int(source.frame.width * scale)
    config.height = Int(source.frame.height * scale)
    config.showsCursor = false
    config.ignoreShadowsSingleWindow = true
    var counts: [String: Int32] = [:]
    var accessibility: [String: Any] = [:]

    // Common run-loop modes also receive input inside AppKit's modal button tracking loop.
    func post(_ event: NSEvent) {
        let loop = CFRunLoopGetMain()
        CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
            MainActor.assumeIsolated { NSApp.postEvent(event, atStart: false) }
        }
        CFRunLoopWakeUp(loop)
    }
    func mouse(_ type: NSEvent.EventType, _ x: CGFloat, _ y: CGFloat) {
        post(NSEvent.mouseEvent(with: type, location: CGPoint(x: x, y: 340-y), modifierFlags: [],
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            eventNumber: 0, clickCount: 1, pressure: type == .leftMouseUp ? 0 : 1)!)
    }
    func key(_ down: Bool, _ character: String, _ code: UInt16, repeatEvent: Bool = false, modifiers: NSEvent.ModifierFlags = []) {
        post(NSEvent.keyEvent(with: down ? .keyDown : .keyUp, location: .zero, modifierFlags: modifiers,
            timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: windowID, context: nil,
            characters: character, charactersIgnoringModifiers: character, isARepeat: repeatEvent, keyCode: code)!)
    }
    func frame(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(220))
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
        try png.write(to: directory.appendingPathComponent(name + ".png"))
        counts[name] = await command(0)
    }
    try await frame("rest")
    mouse(.leftMouseDown, 180, 90)
    try await frame("held")
    mouse(.leftMouseDragged, 198, 90)
    try await frame("drag-inside")
    mouse(.leftMouseDragged, 280, 45)
    try await frame("drag-out")
    mouse(.leftMouseDragged, 180, 90)
    try await frame("reentered")
    mouse(.leftMouseUp, 180, 90)
    try await frame("released")
    mouse(.leftMouseDown, 180, 90)
    mouse(.leftMouseDragged, 280, 45)
    mouse(.leftMouseUp, 280, 45)
    try await frame("cancelled")

    _ = await command(1) // focus the ordinary button, without making it a default action
    key(true, "\t", 48, modifiers: .option)
    key(false, "\t", 48, modifiers: .option)
    try await Task.sleep(for: .milliseconds(120))
    accessibility["keyboardFocused"] = try inspectButton("focus")
    try await frame("focused")
    key(true, " ", 49)
    try await frame("space-down")
    key(true, " ", 49, repeatEvent: true)
    try await frame("space-repeat")
    key(false, " ", 49)
    try await frame("space-up")
    key(true, "\r", 36)
    key(false, "\r", 36)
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
    mouse(.leftMouseDown, 180, 90)
    mouse(.leftMouseUp, 180, 90)
    try await frame("disabled-pointer")
    key(true, " ", 49)
    key(false, " ", 49)
    try await frame("disabled-input")
    _ = await command(3) // enable and switch to the held-out backdrop
    try await frame("alternate-rest")
    mouse(.leftMouseDown, 180, 90)
    try await frame("alternate-held")
    mouse(.leftMouseUp, 180, 90)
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
