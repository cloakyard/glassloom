import SwiftUI

// Inspect the actual NSToolbar that SwiftUI installs in the window. The
// content has no minimum width other than the test's smallest window.
@MainActor
private final class MenuLog {
    var entries = [[[String: Any]]]()
    func record(_ menu: NSMenu) {
        var root = menu
        while let parent = root.supermenu { root = parent }
        entries.append(root.items.map { item in
            ["label": item.title, "enabled": item.isEnabled,
             "children": item.submenu?.items.map { $0.title } ?? []] as [String: Any]
        })
    }
}

@main
struct AdaptiveToolbar: App {
    @State private var actions = [String]()
    @State private var query = ""
    @FocusState private var searching: Bool
    private let searchStudy = ProcessInfo.processInfo.environment["TOOLBAR_SEARCH"] != nil
    @State private var running = false

    init() {
        alarm(ProcessInfo.processInfo.environment["TOOLBAR_CAPTIONS"] == nil ? 55 : 100)
        NSLog("Starting SwiftUI toolbar")
        NSApplication.shared.setActivationPolicy(.regular)
        NSApp.appearance = NSAppearance(named: ProcessInfo.processInfo.environment["STUDY_THEME"] == "dark" ? .darkAqua : .aqua)
    }

    var body: some Scene {
        WindowGroup("Places", id: "tools") {
            Text(actions.last ?? "Places")
                .frame(minWidth: 100, maxWidth: .infinity, minHeight: 180, maxHeight: .infinity)
                .toolbar {
                    if searchStudy {
                        ToolbarItem(placement: .navigation) {
                            TextField("Find places", text: $query)
                                .focused($searching)
                                .frame(minWidth: 90, idealWidth: 180, maxWidth: 232)
                        }
                    }
                    ToolbarItem(placement: .primaryAction) {
                        ControlGroup {
                            Button(caption("Previous"), systemImage: "chevron.left") { actions.append("Previous") }
                            Button(caption("Next"), systemImage: "chevron.right") { actions.append("Next") }
                        } label: { Label("Navigate", systemImage: "arrow.left.arrow.right") }
                    }
                    ToolbarSpacer(.flexible, placement: .primaryAction)
                    ToolbarItem(placement: .primaryAction) {
                        ControlGroup {
                            Button(caption("Pin"), systemImage: "pin") { actions.append("Pin") }
                            Button(caption("Copy"), systemImage: "doc.on.doc") { actions.append("Copy") }.disabled(true)
                            Button(caption("Share"), systemImage: "square.and.arrow.up") { actions.append("Share") }
                        } label: { Label("Organize", systemImage: "folder") }
                    }
                    ToolbarSpacer(.fixed, placement: .primaryAction)
                    ToolbarItem(placement: .primaryAction) {
                        Button(caption("Add"), systemImage: "plus") { actions.append("Add") }
                    }
                }
                .onAppear {
                    NSLog("Toolbar appeared")
                    if running { return }
                    running = true
                    NSApp.activate(ignoringOtherApps: true)
                    Task { @MainActor in
                        do { try await run() } catch { print(error); exit(1) }
                        exit(0)
                    }
                }
        }
        .defaultSize(width: 640, height: 260)
        .restorationBehavior(.disabled)
    }

    // The trailing Escapes must drain before the next menu opens. SwiftUI
    // may deliver the command later still, especially for a submenu. Never
    // attribute a late command to the opposite arrow or replay the input.
    @MainActor
    private func waitForMenuAction(since previous: Int, delay: Duration) async throws {
        try await Task.sleep(for: delay)
        for _ in 0..<30 {
            if actions.count > previous { return }
            try await Task.sleep(for: .milliseconds(80))
        }
    }

    @MainActor
    func run() async throws {
        NSLog("Preparing measurement")
        try await Task.sleep(for: .milliseconds(650))
        guard let window = NSApp.keyWindow, let bar = window.toolbar else {
            throw ReplayError(message: "Missing SwiftUI toolbar")
        }
        let folder = URL(fileURLWithPath: ProcessInfo.processInfo.environment["STUDY_DIR"]!)
        if searchStudy {
            try await measureSearch(window, bar, folder)
            return
        }
        if ProcessInfo.processInfo.environment["TOOLBAR_STEPS"] != nil {
            try await compareSteps(window, bar, folder)
            return
        }
        if ProcessInfo.processInfo.environment["TOOLBAR_EDGE"] != nil {
            // Track the installed items during AppKit's live resize loop
            // as well as after mouse-up. Do not force layout or redraw.
            let timer = Timer(timeInterval: 0.025, repeats: true) { _ in
                MainActor.assumeIsolated {
                    let labels = (bar.visibleItems ?? []).flatMap { item -> [String] in
                        if item.itemIdentifier == .space || item.itemIdentifier == .flexibleSpace { return [] }
                        if let group = item as? NSToolbarItemGroup { return group.subitems.map { $0.label } }
                        return [item.label]
                    }
                    print("edge \(Int(window.frame.width)) \(window.inLiveResize ? "held" : "idle") \(labels.joined(separator: " "))")
                    fflush(stdout)
                }
            }
            RunLoop.main.add(timer, forMode: .common)
            try await Task.sleep(for: .seconds(45))
            timer.invalidate()
            return
        }
        if ProcessInfo.processInfo.environment["TOOLBAR_CAPTIONS"] != nil {
            try await measureTitles(window, bar, folder)
            return
        }
        if ProcessInfo.processInfo.environment["TOOLBAR_SWEEP"] == "1" {
            guard NSApp.isFullKeyboardAccessEnabled else {
                throw ReplayError(message: "Keyboard Navigation is off")
            }
            try await recordFocus(window, folder)
            try await resize(window, bar, folder)
            return
        }
        let direction = ProcessInfo.processInfo.environment["TOOLBAR_DIRECTION"]
        let rtl = NSApp.userInterfaceLayoutDirection == .rightToLeft
        var inputs = [[String: Any]]()
        let menus = MenuLog()
        let token = NotificationCenter.default.addObserver(forName: NSMenu.willSendActionNotification,
            object: nil, queue: .main) { notification in
            guard let menu = notification.object as? NSMenu else { return }
            MainActor.assumeIsolated {
                menus.record(menu)
            }
        }
        defer { NotificationCenter.default.removeObserver(token) }
        var result = [[String: Any]]()
        let widths = direction == nil ? [640, 560, 540, 520, 440, 400, 360, 320, 280, 240, 200, 640]
                                      : [640, 537, 536, 529, 528, 520, 388, 387, 360, 640]
        for (step, width) in widths.enumerated() {
            NSLog("Toolbar window at %d", width)
            var rect = window.frame
            rect.size.width = CGFloat(width)
            window.setFrame(rect, display: true)
            try await Task.sleep(for: .milliseconds(420))
            let capture = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
            try await capture.capture(to: folder.appendingPathComponent("frame-\(step).png"))
            if direction != nil {
                func save(_ input: String, _ previous: Int) throws {
                    inputs.append(["input": input, "width": width, "rtl": rtl,
                                   "actions": Array(actions.dropFirst(previous))])
                    try JSONSerialization.data(withJSONObject: inputs, options: [.prettyPrinted, .sortedKeys])
                        .write(to: folder.appendingPathComponent("inputs.json"))
                }
                if width == 360 || width == 520 {
                    for key in (width == 360 ? ["left", "right"] : ["down"]) {
                        let previous = actions.count
                        let down = ("\u{f701}", 125)
                        let arrow = key == "left" ? ("\u{f702}", 123) : ("\u{f703}", 124)
                        let sequence = width == 520 ? [down, down] : [down, arrow, down]
                        // Exercise both arrows without presuming which one enters a submenu.
                        DispatchQueue.global().asyncAfter(deadline: .now() + 0.35) {
                            for (text, code) in sequence + [("\r", 36), ("\u{1b}", 53), ("\u{1b}", 53)] {
                                capture.key(true, text, UInt16(code))
                                capture.key(false, text, UInt16(code))
                                Thread.sleep(forTimeInterval: 0.16)
                            }
                        }
                        capture.mouse(.leftMouseDown, rtl ? 26 : CGFloat(width - 26), 26)
                        capture.mouse(.leftMouseUp, rtl ? 26 : CGFloat(width - 26), 26)
                        try await waitForMenuAction(since: previous, delay: .milliseconds(1800))
                        try save(key, previous)
                        guard actions.count == previous + 1 else {
                            throw ReplayError(message: "Expected one action for \(key) at \(width) pt, rtl=\(rtl)")
                        }
                    }
                } else if width == 640 && step > 0 {
                    for offset in [264, 219, 167, 122, 78, 26] {
                        let previous = actions.count
                        let x = CGFloat(rtl ? offset : width - offset)
                        capture.mouse(.leftMouseDown, x, 26)
                        capture.mouse(.leftMouseUp, x, 26)
                        try await Task.sleep(for: .milliseconds(300))
                        try save("click-\(Int(x))", previous)
                    }
                }
            } else if [520, 360].contains(width) {
                let previousCount = actions.count
                let down = ("\u{f701}", 125)
                let sequence = width == 520 ? [down, down] : [down, ("\u{f703}", 124), down]
                // Keep sending events while AppKit is in menu tracking mode.
                DispatchQueue.global().asyncAfter(deadline: .now() + 0.35) {
                    for (character, code) in sequence + [("\r", 36), ("\u{1b}", 53)] {
                        capture.key(true, character, UInt16(code))
                        capture.key(false, character, UInt16(code))
                        Thread.sleep(forTimeInterval: 0.14)
                    }
                }
                capture.mouse(.leftMouseDown, CGFloat(width - 26), 26)
                capture.mouse(.leftMouseUp, CGFloat(width - 26), 26)
                try await waitForMenuAction(since: previousCount, delay: .milliseconds(1400))
                guard actions.count == previousCount + 1 else {
                    throw ReplayError(message: "Expected one menu action at \(width) pt")
                }
            } else if width == 640 && step > 0 {
                for x: CGFloat in [376, 421, 473, 518, 562, 614] {
                    capture.mouse(.leftMouseDown, x, 26)
                    capture.mouse(.leftMouseUp, x, 26)
                    try await Task.sleep(for: .milliseconds(160))
                }
            }
            let items: [[String: Any]] = bar.items.map { item in
                var details: [String: Any] = [
                    "id": item.itemIdentifier.rawValue, "label": item.label,
                    "menu": item.menuFormRepresentation?.title ?? "",
                    "visible": bar.visibleItems?.contains(item) == true,
                    "enabled": item.isEnabled
                ]
                if let view = item.view, view.window == window {
                    let b = view.convert(view.bounds, to: nil)
                    details["frame"] = [b.minX, window.frame.height - b.maxY, b.width, b.height]
                }
                if let group = item as? NSToolbarItemGroup {
                    details["members"] = group.subitems.map { [$0.label, $0.isEnabled ? "on" : "off"] }
                }
                return details
            }
            result.append(["width": window.frame.width, "items": items, "actions": actions,
                           "active": window.isKeyWindow, "scale": window.backingScaleFactor,
                           "appearance": window.effectiveAppearance.name.rawValue,
                           "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion,
                           "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency])
            try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
                .write(to: folder.appendingPathComponent("toolbar.json"))
        }
        try JSONSerialization.data(withJSONObject: menus.entries, options: [.prettyPrinted, .sortedKeys])
            .write(to: folder.appendingPathComponent("menus.json"))

        try await recordFocus(window, folder)
    }

    // Walk through both transitions in both directions. Read the installed
    // item groups after AppKit has laid out each new window size.
    @MainActor
    func resize(_ window: NSWindow, _ bar: NSToolbar, _ folder: URL) async throws {
        var frames = [[String: Any]]()
        for shrinking in [true, false] {
            for offset in 0...202 {
                let width = shrinking ? 552 - offset : 350 + offset
                var rect = window.frame
                rect.size.width = CGFloat(width)
                window.setFrame(rect, display: true)
                try await Task.sleep(for: .milliseconds(16))
                window.contentView?.layoutSubtreeIfNeeded()
                let items = (bar.visibleItems ?? []).filter {
                    $0.itemIdentifier != .space && $0.itemIdentifier != .flexibleSpace
                }
                let labels = items.flatMap { item -> [String] in
                    if let group = item as? NSToolbarItemGroup { return group.subitems.map { $0.label } }
                    return [item.label]
                }
                frames.append(["width": window.frame.width, "inline": labels,
                               "active": window.isKeyWindow, "shrinking": shrinking])
            }
        }
        try JSONSerialization.data(withJSONObject: frames, options: [.sortedKeys])
            .write(to: folder.appendingPathComponent("resize.json"))
    }

    @MainActor
    func recordFocus(_ window: NSWindow, _ folder: URL) async throws {
        // Ask the native AX controls for focus, then observe what actually
        // survives resizing. Record the result even when AppKit refuses.
        let focus = folder.appendingPathComponent("focus")
        try FileManager.default.createDirectory(at: focus, withIntermediateDirectories: true)
        let file = focus.appendingPathComponent("tree.json")
        if FileManager.default.fileExists(atPath: file.path) { try FileManager.default.removeItem(at: file) }
        var stops = [("start", 640, "Next"), ("collapsed", 360, ""),
            ("partial", 520, ""), ("wide", 640, ""), ("share", 640, "Share"),
            ("moved", 520, ""), ("more-items", 360, ""), ("restored", 640, "")]
        let keys: [String: (String, UInt16)] = ["left": ("\u{f702}", 123), "right": ("\u{f703}", 124),
                                                "tab": ("\t", 48), "tab-again": ("\t", 48),
                                                "backtab": ("\u{19}", 48)]
        if ProcessInfo.processInfo.environment["TOOLBAR_DIRECTION"] != nil {
            stops += [("next-idle", 640, "Next"), ("idle", 640, ""),
                      ("next-left", 640, "Next"), ("left", 640, ""),
                      ("next-right", 640, "Next"), ("right", 640, ""),
                      ("next-tab", 640, "Next"), ("tab", 640, ""), ("tab-again", 640, ""),
                      ("backtab", 640, "")]
        }
        for (name, width, request) in stops {
            var rect = window.frame
            rect.size.width = CGFloat(width)
            window.setFrame(rect, display: true)
            try await Task.sleep(for: .milliseconds(280))
            if let (character, code) = keys[name] {
                let target = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                var flags: NSEvent.ModifierFlags = code == 48 ? [] : [.function, .numericPad]
                if name == "backtab" { flags.insert(.shift) }
                target.key(true, character, code, modifiers: flags)
                target.key(false, character, code, modifiers: flags)
                try await Task.sleep(for: .milliseconds(250))
            }
            let executable = ProcessInfo.processInfo.environment["TOOLBAR_AX_CLIENT"]!
            let arguments = [String(getpid()), file.path, name, request, NSApp.isFullKeyboardAccessEnabled ? "1" : "0"]
            // Keep the main actor responsive to the external AX client.
            let status = try await Task.detached {
                let client = Process()
                client.executableURL = URL(fileURLWithPath: executable)
                client.arguments = arguments
                try client.run()
                client.waitUntilExit()
                return client.terminationStatus
            }.value
            guard status == 0 else { throw ReplayError(message: "Toolbar AX client failed") }
            let capture = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
            try await capture.capture(to: focus.appendingPathComponent(name + ".png"))
        }
    }
}

extension AdaptiveToolbar {
    // Ask for focus only once. Read the live field editor as well as the binding
    // so a rebuilt view or a dropped selection cannot pass as a retained edit.
    @MainActor
    private func measureSearch(_ window: NSWindow, _ bar: NSToolbar, _ folder: URL) async throws {
        var rows = [[String: Any]]()
        var capture = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
        func record(_ name: String, width: CGFloat? = nil) async throws {
            if let width {
                var frame = window.frame
                frame.size.width = width
                window.setFrame(frame, display: true)
            }
            try await Task.sleep(for: .milliseconds(400))
            if width != nil {
                capture = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
            }
            let editor = window.firstResponder as? NSTextView
            let range = editor?.selectedRange()
            let labels = (bar.visibleItems ?? []).flatMap { item -> [String] in
                if let group = item as? NSToolbarItemGroup { return group.subitems.map { $0.label } }
                return [item.label]
            }
            rows.append(["step": name, "width": Int(window.frame.width), "items": labels,
                         "focused": searching, "query": query, "editor": editor?.string ?? "",
                         "selection": [range?.location ?? -1, range?.length ?? -1]])
            try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
                .write(to: folder.appendingPathComponent("search.json"))
            try await capture.capture(to: folder.appendingPathComponent(name + ".png"))
        }
        func key(_ text: String, _ code: UInt16, _ modifiers: NSEvent.ModifierFlags = []) async throws {
            capture.key(true, text, code, modifiers: modifiers)
            capture.key(false, text, code, modifiers: modifiers)
            try await Task.sleep(for: .milliseconds(120))
        }
        // Like a real user, click the visible editor. Assigning FocusState
        // alone does not make this navigation item the first responder.
        capture.mouse(.leftMouseDown, 155, 26)
        capture.mouse(.leftMouseUp, 155, 26)
        try await record("start")
        try await key("l", 37)
        try await key("a", 0)
        try await key("k", 40)
        try await key("e", 14)
        try await key("\u{f702}", 123, .shift)
        try await key("\u{f702}", 123, .shift)
        try await record("selected")
        try await record("middle", width: 520)
        try await record("compact", width: 360)
        try await record("narrow", width: 240)
        try await record("restored", width: 640)
        try await key("g", 5)
        try await record("replace")
        try await key("\t", 48)
        try await record("tab")
        try await key("\t", 48, .shift)
        try await record("back")
    }
}
