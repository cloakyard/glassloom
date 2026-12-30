import AppKit
import ScreenCaptureKit

typealias MenuCommand = @MainActor (Int32) -> Int32

@available(macOS 26, *)
private func recordMenu(windowID: Int, scale: CGFloat, directory: URL, command: @escaping MenuCommand) async throws {
    let recording = try await ControlRecording(windowID: windowID, scale: scale)
    var events = [[String: Any]]()
    let tree = ProcessInfo.processInfo.environment["GLASS_MENU_SUBMENUS"] == "1"
    let motion = ProcessInfo.processInfo.environment["GLASS_MENU_MOTION"] == "1"
    var backdropRetries = [String: Int]()
    var frameRetries = [String: Int]()
    func snap(_ name: String, backdrop: Int32? = nil, after previous: String? = nil) async throws {
        try await Task.sleep(for: .milliseconds(tree ? 600 : 340))
        // A branch highlights first and previews its child on a later frame.
        // Cross a complete GPUI frame before taking the still. Never extend
        // the timed motion trace or choose a sample by its panel geometry.
        if previous != nil && !motion {
            let deadline = ContinuousClock.now + .seconds(5)
            while true {
                let ready = await command(-2)
                if ready == 1 { break }
                guard ready == 0 && ContinuousClock.now < deadline else {
                    throw ReplayError(message: "Missing frame before \(name)")
                }
                try await Task.sleep(for: .milliseconds(10))
            }
        }
        if !motion && (tree || previous != nil) {
            // On macOS 27 an AppKit menu adds child windows to this filter.
            // ScreenCaptureKit otherwise scales the whole window group into
            // the host's bounds, shrinking each nested level differently.
            // Color and texture sweeps also need the unscaled edge pixels,
            // even when no previous-frame comparison was requested.
            // With no child, the independent window uses local coordinates.
            if #available(macOS 27, *) {
                let popup = await MainActor.run {
                    NSApp.windows.contains { $0.isVisible && $0.level == .popUpMenu }
                }
                recording.config.sourceRect = popup ? recording.filter.contentRect : .zero
            }
        }
        let destination = directory.appendingPathComponent(name+".png")
        try await recording.capture(to: destination)
        if let previous {
            // Each keyboard transition in the nested menu changes the picture.
            // A hosted Mac can return the preceding PNG after the key event.
            // Keep duplicates for diagnosis. Never send the key twice or
            // choose which highlight to accept here.
            let prior = try Data(contentsOf: directory.appendingPathComponent(previous+".png"))
            for attempt in 1...2 {
                let frame = try Data(contentsOf: destination)
                if frame != prior { break }
                try frame.write(to: directory.appendingPathComponent("\(name)-unchanged-\(attempt).png"))
                frameRetries[name] = attempt
                try await Task.sleep(for: .milliseconds(180))
                try await recording.capture(to: destination)
            }
            if try Data(contentsOf: destination) == prior {
                throw ReplayError(message: "No visible change from \(previous) to \(name)")
            }
        }
        if let backdrop {
            // A closed-window capture can still show the previous background
            // after the state update. Only inspect the bare host, never the
            // menu under test. Record retries and fail on persistent lag.
            func ready() throws -> Bool {
                let data = try Data(contentsOf: destination)
                guard let bitmap = NSBitmapImageRep(data: data),
                      let color = bitmap.colorAt(x: bitmap.pixelsWide * 3 / 4, y: bitmap.pixelsHigh / 2),
                      color.colorSpace.colorSpaceModel == .rgb else {
                    throw ReplayError(message: "Cannot read menu backdrop")
                }
                // The palette is specified in sRGB. ScreenCaptureKit can
                // store Display P3 samples even when colorAt returns a
                // generic RGB wrapper. Compare in the bitmap's own space.
                let channel = { (shift: Int) in CGFloat((backdrop >> shift) & 255) / 255 }
                let swatch = NSColor(srgbRed: channel(16), green: channel(8), blue: channel(0), alpha: 1)
                guard let expected = swatch.usingColorSpace(bitmap.colorSpace) else {
                    throw ReplayError(message: "Cannot convert menu backdrop")
                }
                let actual = [color.redComponent, color.greenComponent, color.blueComponent]
                let target = [expected.redComponent, expected.greenComponent, expected.blueComponent]
                return zip(actual, target).allSatisfy { a, b in
                    abs(Int((a * 255).rounded()) - Int((b * 255).rounded())) <= 1
                }
            }
            for attempt in 1...3 {
                if try ready() { break }
                backdropRetries[name] = attempt
                _ = await command(0x01000000 | backdrop)
                try await Task.sleep(for: .milliseconds(350))
                try await recording.capture(to: destination)
            }
            guard try ready() else { throw ReplayError(message: "Stale backdrop for \(name)") }
        }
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
    // Preserve the Quartz event backing for multi-character search. A
    // standalone NSEvent.keyEvent can make AppKit restart the prefix on
    // each letter. Delivery is still local, like the navigation keys.
    func typeKey(_ code: UInt16) throws {
        for down in [true, false] {
            guard let cg = CGEvent(keyboardEventSource: nil, virtualKey: code, keyDown: down),
                  let event = NSEvent(cgEvent: cg) else {
                throw ReplayError(message: "Cannot construct local keyboard event")
            }
            recording.post(event)
        }
    }
    _ = await command(1)
    try await snap("rest")
    let tones = tree && ProcessInfo.processInfo.environment["GLASS_MENU_TONES"] == "1"
    let textures = tree && ProcessInfo.processInfo.environment["GLASS_MENU_TEXTURES"] == "1"
    if tree && ProcessInfo.processInfo.environment["GLASS_MENU_EARLY_HOVER"] == "1" {
        // Post exactly one move from Style to Weight. The cursor must
        // still be there when the labels appear, without a second move.
        for (name, delay) in [("early", 75), ("edge", 150), ("settled", 470),
                              ("leave", 75), ("key", 75), ("down", 75)] {
            await pointer(.mouseMoved, 50, 300)
            try await click(142, 90)
            try await Task.sleep(for: .milliseconds(460))
            await pointer(.mouseMoved, 173, 170)
            try await Task.sleep(for: .milliseconds(delay))
            if name == "down" {
                await pointer(.leftMouseDown, 289, 194)
                try await Task.sleep(for: .milliseconds(460))
                await pointer(.leftMouseUp, 289, 194)
            } else {
                await pointer(.mouseMoved, 289, 229)
                if name == "leave" {
                    await pointer(.mouseMoved, 530, 305)
                } else if name == "key" {
                    key("\u{f702}", 123)
                }
            }
            try await Task.sleep(for: .milliseconds(460))
            try await snap(name)
            try await click(50, 300)
            try await Task.sleep(for: .milliseconds(360))
        }
        try await snap("closed")
    } else if tree && motion {
        // The stills are checkpoints. Measure the reveal and dismissal
        // from the stream clock, never from the sleeps between inputs.
        _ = await command(0x02000000)
        try await snap("background")
        let trace = ControlTrace(recording, scale: scale, menu: true)
        try await trace.start()
        try await Task.sleep(for: .milliseconds(300))
        trace.mark("down")
        await pointer(.leftMouseDown, 142, 90)
        try await Task.sleep(for: .milliseconds(70))
        trace.mark("up")
        await pointer(.leftMouseUp, 142, 90)
        try await snap("opened", after: "background")
        trace.mark("first")
        key("\u{f701}", 125)
        try await snap("first", after: "opened")
        trace.mark("style")
        key("\u{f701}", 125)
        try await snap("style", after: "first")
        trace.mark("child")
        key("\u{f703}", 124)
        try await snap("child", after: "style")
        trace.mark("back")
        key("\u{f702}", 123)
        try await snap("back", after: "child")
        trace.mark("escape")
        key("\u{1b}", 53)
        try await snap("cancel", after: "back")
        try await trace.finish(directory)
    } else if textures {
        let scenes = ["stripes", "shift", "coffee", "text", "return"]
        for (index, name) in scenes.enumerated() {
            _ = await command(0x02000000 + Int32(index % 4))
            try await snap("closed-" + name)
            try await click(142, 90)
            try await snap("open-" + name)
            key("\u{1b}", 53)
            try await snap("dismiss-" + name)
        }
    } else if tones {
        // Use one window for the sweep, changing the background while the
        // menu is closed. Repeat the first swatch to catch stale updates.
        let palette: [Int32] = [
            0x000000, 0x202020, 0x606060, 0xa0a0a0, 0xe0e0e0, 0xffffff,
            0xff0000, 0x00ff00, 0x0000ff,
            0x252830, 0xeee7d6, 0xa3617a, 0xd59f36, 0x4261c7, 0x388fa3,
            0x000000
        ]
        for (index, rgb) in palette.enumerated() {
            let id = String(format: "%02d-%06x", index, rgb)
            _ = await command(0x01000000 | rgb)
            try await snap("closed-" + id, backdrop: rgb)
            try await click(142, 90)
            try await snap("open-" + id)
            key("\u{1b}", 53)
            try await Task.sleep(for: .milliseconds(600))
        }
        try await snap("finish")
    } else if tree && ProcessInfo.processInfo.environment["GLASS_MENU_TYPING"] == "1" {
        // Use a fresh menu for each string. Both constructors deliver events
        // solely to this NSApplication through the fixture's local queue.
        let codes: [Character: UInt16] = ["s": 1, "o": 31, "d": 2, "r": 15]
        for source in ["appkit", "quartz"] {
            for query in ["s", "o", "d", "r", "ss", "so"] {
                try await click(142, 90)
                try await Task.sleep(for: .milliseconds(600))
                for letter in query {
                    let code = codes[letter]!
                    if source == "appkit" {
                        key(String(letter), code)
                    } else {
                        try typeKey(code)
                    }
                    try await Task.sleep(for: .milliseconds(70))
                }
                try await snap("\(source)-\(query)")
                key("\u{1b}", 53)
                try await Task.sleep(for: .milliseconds(650))
            }
        }
        try await snap("closed")
    } else if tree {
        // The trigger is centered at x=142 in the wider window. Use keyboard
        // input after each opening so menu widths can differ.
        try await click(142, 90)
        try await snap("opened", after: "rest")
        key("\u{f701}", 125)
        try await snap("first", after: "opened")
        key("\u{f701}", 125)
        try await snap("style", after: "first")
        key("\u{f703}", 124)
        try await snap("child", after: "style")
        key("\u{f701}", 125)
        try await snap("weight", after: "child")
        key("\u{f703}", 124)
        try await snap("grandchild", after: "weight")
        key("\u{f702}", 123)
        try await snap("back", after: "grandchild")
        key("\u{f703}", 124)
        try await snap("again", after: "back")
        key("\u{f701}", 125)
        try await snap("skip", after: "again")
        key("\r", 36)
        // AppKit dispatches the command after the closing animation. The
        // original 340 ms sample can still see a fading menu on a hosted Mac.
        try await Task.sleep(for: .milliseconds(650))
        try await snap("chosen", after: "skip")
        try await click(142, 90)
        try await snap("reopen", after: "chosen")
        try typeKey(1)  // S on the US keyboard layout
        try await Task.sleep(for: .milliseconds(70))
        try typeKey(31) // O
        try await snap("prefix", after: "reopen")
        key("\u{1b}", 53)
        try await snap("cancel", after: "prefix")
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
    let navigation = await MainActor.run { NSApp.isFullKeyboardAccessEnabled }
    var receipt: [String: Any] = ["events": events, "keyboardNavigation": navigation, "scale": scale, "os": ProcessInfo.processInfo.operatingSystemVersionString,
        "key": await MainActor.run { NSApp.keyWindow?.windowNumber == windowID },
        "dark": await MainActor.run { NSApp.keyWindow?.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua },
        "reduceMotion": ws.accessibilityDisplayShouldReduceMotion, "increaseContrast": ws.accessibilityDisplayShouldIncreaseContrast,
        "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency]
    if textures {
        receipt["sweep"] = "menu-textures"
    } else if tones {
        receipt["sweep"] = "menu-tones"
        receipt["backdropRetries"] = backdropRetries
    } else if tree {
        receipt["frameRetries"] = frameRetries
        receipt["typing"] = ProcessInfo.processInfo.environment["GLASS_MENU_TYPING"] == "1" ? "diagnostic" : "quartz"
    }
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
