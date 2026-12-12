import AppKit
import ScreenCaptureKit

typealias MenuCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
private func recordMenu(windowID: Int, scale: CGFloat, directory: URL, command: @escaping MenuCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    var events = [[String: Any]]()
    func snap(_ name: String) async throws {
        try await Task.sleep(for: .milliseconds(340))
        try await recording.capture(to: directory.appendingPathComponent(name+".png"))
        let value = await command(0), actions = await command(5), focused = await command(6)
        events.append(["name": name, "selection": value, "actions": actions, "focused": focused == 1])
    }
    func pointer(_ type: NSEvent.EventType, _ x: CGFloat, _ y: CGFloat) async {
        await MainActor.run {
            let host = NSApp.window(withWindowNumber: windowID)!
            let pos = host.convertPoint(toScreen: NSPoint(x: x, y: recording.height-y))
            let windows = NSApp.windows.filter { $0.isVisible && $0.level == .popUpMenu }
            let target = windows.min { $0.frame.width < $1.frame.width }.flatMap { $0.frame.contains(pos) ? $0 : nil } ?? host
            let event = NSEvent.mouseEvent(with: type, location: target.convertPoint(fromScreen: pos),
                modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: target.windowNumber,
                context: nil, eventNumber: 0, clickCount: 1, pressure: type == .leftMouseDown ? 1 : 0)!
            recording.post(event)
        }
    }
    func click(_ x: CGFloat, _ y: CGFloat) async throws {
        await pointer(.leftMouseDown, x, y)
        try await Task.sleep(for: .milliseconds(70))
        await pointer(.leftMouseUp, x, y)
    }
    func key(_ string: String, _ code: UInt16) {
        let flags: NSEvent.ModifierFlags = code >= 123 ? [.function, .numericPad] : []
        recording.key(true, string, code, modifiers: flags)
        recording.key(false, string, code, modifiers: flags)
    }
    _ = await command(1)
    try await snap("rest")
    if ProcessInfo.processInfo.environment["GLASS_MENU_SUBMENUS"] == "1" {
        // The trigger is centered at x=142 in the wider window. Use keyboard
        // input after each opening so menu widths can differ.
        try await click(142, 90)
        try await snap("opened")
        key("\u{f701}", 125)
        try await snap("first")
        key("\u{f701}", 125)
        try await snap("style")
        key("\u{f703}", 124)
        try await snap("child")
        key("\u{f701}", 125)
        try await snap("weight")
        key("\u{f703}", 124)
        try await snap("grandchild")
        key("\u{f702}", 123)
        try await snap("back")
        key("\u{f703}", 124)
        try await snap("again")
        key("\u{f701}", 125)
        try await snap("skip")
        key("\r", 36)
        try await snap("chosen")
        try await click(142, 90)
        try await snap("reopen")
        key("s", 1)
        try await Task.sleep(for: .milliseconds(70))
        key("o", 31)
        try await snap("prefix")
        key("\u{1b}", 53)
        try await snap("cancel")
    } else {
        try await click(180, 90)
        try await snap("opened")
        key("\u{f701}", 125)
        try await snap("first")
        key("\u{f701}", 125)
        try await snap("skip")
        key("\u{f701}", 125)
        try await snap("last")
        key("\u{f701}", 125)
        try await snap("boundary")
        key("\u{f700}", 126)
        try await snap("up")
        key("\r", 36)
        try await snap("return")
        try await click(180, 90)
        try await snap("reopen")
        await pointer(.mouseMoved, 180, 170)
        try await snap("hover")
        try await click(180, 170)
        try await snap("selected")
        try await click(180, 90)
        try await snap("disabled-open")
        await pointer(.mouseMoved, 180, 146)
        try await snap("disabled-hover")
        try await click(180, 146)
        try await snap("disabled-click")
        key("\u{1b}", 53)
        try await snap("cancel")
        try await click(180, 90)
        try await snap("outside-open")
        try await click(40, 200)
        try await snap("outside")
        _ = await command(1)
        try await snap("focus")
        key(" ", 49)
        try await snap("space")
        key("\u{1b}", 53)
        try await snap("escape")
        key(" ", 49)
        try await snap("again")
        key("\u{f701}", 125)
        try await snap("again-down")
        key("\r", 36)
        try await snap("again-return")
        try await click(180, 90)
        await pointer(.leftMouseDown, 180, 122)
        try await snap("hold")
        // Cross the tracking threshold before arriving on the last row.
        for y in stride(from: 125, through: 205, by: 10) {
            await pointer(.leftMouseDragged, 180, CGFloat(y))
            try await Task.sleep(for: .milliseconds(18))
        }
        try await snap("drag")
        await pointer(.leftMouseUp, 180, 205)
        try await snap("release")
        try await click(180, 90)
        await pointer(.leftMouseDown, 180, 122)
        try await snap("second-hold")
        for x in stride(from: 175, through: 75, by: -10) {
            await pointer(.leftMouseDragged, CGFloat(x), 122)
            try await Task.sleep(for: .milliseconds(18))
        }
        try await snap("leave")
        await pointer(.leftMouseUp, 75, 122)
        try await snap("drop-outside")
        key("\u{1b}", 53)
        try await snap("finish")
    }
    let ws = NSWorkspace.shared
    let receipt: [String: Any] = ["events": events, "scale": scale, "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "key": await MainActor.run { NSApp.keyWindow?.windowNumber == windowID },
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion, "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted, .sortedKeys])
        .write(to: directory.appendingPathComponent("events.json"))
}

@available(macOS 26, *)
@MainActor func startMenuReplay(window: NSWindow, directory: URL, command: @escaping MenuCommand) {
    Task { @MainActor in
        do {
            try await Task.sleep(for: .milliseconds(900))
            guard window.isKeyWindow else { throw ReplayError(message: "Menu window must be key") }
            try await recordMenu(windowID: window.windowNumber, scale: window.backingScaleFactor,
                                 directory: directory, command: command)
            _ = command(9)
            NSApp.terminate(nil)
        } catch {
            FileHandle.standardError.write(Data((error.localizedDescription+"\n").utf8))
            exit(1)
        }
    }
}

@MainActor @_cdecl("probe_start_menu_replay")
public func startGPUIMenuReplay(_ view: UnsafeRawPointer, _ path: UnsafePointer<CChar>,
        _ context: UnsafeMutableRawPointer,
        _ command: @escaping @convention(c) (UnsafeMutableRawPointer, Int32) -> Int32) {
    guard #available(macOS 26, *) else { fatalError("Menu comparison requires macOS 26 or newer") }
    let host = Unmanaged<NSView>.fromOpaque(view).takeUnretainedValue()
    startMenuReplay(window: host.window!, directory: URL(fileURLWithPath: String(cString: path))) {
        command(context, $0)
    }
}
