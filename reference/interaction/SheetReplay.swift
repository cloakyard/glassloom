import AppKit
import ScreenCaptureKit

typealias SheetCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
@MainActor private func recordSheet(window: NSWindow, directory: URL, command: SheetCommand) async throws {
    let scale = window.backingScaleFactor
    let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
    var events = [[String: Any]]()
    func snap(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(610))
        try await recording.capture(to: directory.appendingPathComponent(name+".png"))
        let child = window.attachedSheet
        var event: [String: Any] = ["name": name, "open": command(0) == 1, "opens": command(2),
            "applied": command(3), "cancelled": command(4), "focus": command(5),
            "key": NSApp.keyWindow == (child ?? window)]
        if let child {
            event["frame"] = [child.frame.minX-window.frame.minX, window.frame.maxY-child.frame.maxY,
                              child.frame.width, child.frame.height]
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
        let target = window.attachedSheet ?? window
        for type in [NSEvent.EventType.keyDown, .keyUp] {
            recording.post(NSEvent.keyEvent(with: type, location: .zero, modifierFlags: shift ? [.shift] : [],
                timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: target.windowNumber,
                context: nil, characters: character, charactersIgnoringModifiers: character, isARepeat: false, keyCode: code)!)
        }
    }
    _ = command(1)
    try await snap("rest")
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
