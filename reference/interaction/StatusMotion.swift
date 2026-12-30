import AppKit
import ApplicationServices
import ScreenCaptureKit

// Time the actual system status item. The filter includes only the fixture
// process, even when the other test application keeps keyboard activation.
@main enum StatusMotion {
    @MainActor static func main() async {
        do { try await capture() }
        catch { print("Status capture failed:", error); exit(1) }
    }

    @MainActor static func capture() async throws {
        _ = NSApplication.shared
        let argv = CommandLine.arguments
        guard argv.count == 5, AXIsProcessTrusted(), CGPreflightPostEventAccess(),
              CGPreflightScreenCaptureAccess() else { throw Failure("Arguments or access") }
        let path = URL(fileURLWithPath: argv[3])
        try FileManager.default.createDirectory(at: path, withIntermediateDirectories: false)
        let kind = argv[4], native = kind.hasPrefix("swiftui"), menu = kind.hasSuffix("menu")
        let peer = try Host(argv[1], ["peer"], path, "peer")
        defer { peer.stop() }
        let host = try Host(native ? argv[1] : argv[2], native ? [menu ? "menu" : "panel"] : [], path, kind)
        defer { host.stop() }
        for _ in 0..<80 {
            wait(0.1)
            if host.item != nil && (native || !host.windows.isEmpty) { break }
        }
        wait(0.5)
        if !native && !menu {
            try host.bringForward()
            try host.key(9, direct: false)
            wait(0.4)
        }
        try peer.bringForward()
        wait(0.45)
        guard let item = host.item, peer.front else { throw Failure("Missing item or peer") }
        let box = frame(item)
        let bounds = CGRect(x: floor(box.minX) - 24, y: floor(box.maxY) + 1, width: 336, height: 200)
        try host.click(host.item)
        wait(0.55)
        let content = try await SCShareableContent.excludingDesktopWindows(true, onScreenWindowsOnly: false)
        try host.key(53, direct: true)
        wait(0.5)
        guard let owner = content.applications.first(where: { $0.processID == host.pid }),
              let screen = content.displays.first(where: { $0.frame.contains(bounds) })
        else { throw Failure("Status item unavailable or near the display edge") }
        let filter = SCContentFilter(display: screen, including: [owner], exceptingWindows: [])
        let config = SCStreamConfiguration()
        config.sourceRect = bounds.offsetBy(dx: -screen.frame.minX, dy: -screen.frame.minY)
        config.width = Int(bounds.width)
        config.height = Int(bounds.height)
        config.showsCursor = false
        config.minimumFrameInterval = CMTime(value: 1, timescale: 120)
        config.pixelFormat = kCVPixelFormatType_32BGRA
        config.queueDepth = 6
        let stream = SCStream(filter: filter, configuration: config, delegate: nil)
        let frames = ControlFrames(x: 0, y: 0, width: config.width, height: config.height,
                                   sourceWidth: config.width)
        try stream.addStreamOutput(frames, type: .screen, sampleHandlerQueue: frames.queue)
        try await stream.startCapture()
        func now() -> Double { CMClockGetTime(CMClockGetHostTimeClock()).seconds }
        let start = now()
        var events = [[String: Any]]()
        func mark(_ action: String, _ state: [String: Any] = [:]) {
            var event = state
            event["ms"] = (now() - start) * 1000
            event["action"] = action
            events.append(event)
        }
        func nodes() -> [AXUIElement] { host.extras + host.windows.flatMap(tree) }
        func sample(_ action: String) throws {
            let all = nodes()
            guard peer.front, host.process.isRunning else { throw Failure("Lost peer activation") }
            let commands = all.filter { role($0) == "AXMenuItem" && !frame($0).isEmpty }
            let target = all.first { role($0) == "AXMenu" && !frame($0).isEmpty }
            let done = all.first { role($0) == "AXButton" && name($0) == "Done" }
            let visible = menu ? target != nil : done != nil
            mark(action, ["visible": visible, "commands": commands.map(name),
                          "selected": commands.filter { attr($0, "AXSelected") as? Bool == true }.map(name)])
        }
        func post(_ type: CGEventType, _ point: CGPoint) {
            let mouse = CGEvent(mouseEventSource: nil, mouseType: type, mouseCursorPosition: point,
                                mouseButton: .left)!
            mouse.flags = []
            mouse.setIntegerValueField(.mouseEventClickState, value: 1)
            mouse.post(tap: .cghidEventTap)
        }
        do {
            wait(0.38)
            try sample("rest")
            let p = try host.checkedPoint(host.item)
            mark("down")
            post(.leftMouseDown, p)
            do {
                wait(0.32)
                try sample("held")
            } catch {
                post(.leftMouseUp, p)
                throw error
            }
            mark("up")
            post(.leftMouseUp, p)
            wait(0.55)
            try sample("open")
            if menu {
                mark("next")
                try host.key(125, direct: true)
                wait(0.35)
                try sample("skip")
            }
            mark("escape")
            try host.key(53, direct: true)
            wait(0.45)
            try sample("closed")
            let again = try host.checkedPoint(host.item)
            mark("again")
            post(.leftMouseDown, again)
            wait(0.048)
            mark("release")
            post(.leftMouseUp, again)
            wait(0.45)
            try sample("reopened")
            mark("dismiss")
            try host.key(53, direct: true)
            wait(0.45)
            try sample("finished")
            if menu {
                let source = try host.checkedPoint(host.item)
                mark("press")
                post(.leftMouseDown, source)
                var release = source
                do {
                    wait(0.40)
                    guard let scan = nodes().first(where: { role($0) == "AXMenuItem" && name($0) == "Scan Document" })
                    else { throw Failure("Missing enabled row") }
                    let destination = try host.checkedPoint(scan)
                    for index in 1...12 {
                        let t = CGFloat(index) / 12
                        release = CGPoint(x: source.x + (destination.x - source.x) * t,
                                          y: source.y + (destination.y - source.y) * t)
                        post(.leftMouseDragged, release)
                        wait(0.016)
                    }
                    try sample("dragged")
                    guard try host.checkedPoint(scan) == release else { throw Failure("Target moved") }
                } catch {
                    post(.leftMouseUp, release)
                    throw error
                }
                mark("drop")
                post(.leftMouseUp, release)
                wait(0.47)
                try sample("dropped")
                if !native {
                    // A lift on a different row without an intervening move
                    // and a replaced command must both revoke the old choice.
                    for test in ["miss", "replace"] {
                        let opener = try host.checkedPoint(host.item)
                        var point = opener
                        post(.leftMouseDown, opener)
                        do {
                            wait(0.38)
                            func row(_ title: String) throws -> CGPoint {
                                try host.checkedPoint(nodes().first {
                                    role($0) == "AXMenuItem" && name($0) == title
                                })
                            }
                            point = try row("Scan Document")
                            post(.leftMouseDragged, point)
                            wait(0.18)
                            try sample(test + "-armed")
                            if test == "miss" {
                                point = try row("Add Sketch")
                            } else {
                                for device in ["Offline", "Scanner"] {
                                    guard let item = nodes().first(where: {
                                        role($0) == "AXRadioButton" && name($0) == device
                                    }), AXUIElementPerformAction(item, kAXPressAction as CFString) == .success
                                    else { throw Failure("Cannot change the source") }
                                    wait(0.35)
                                    try sample(device)
                                }
                                point = try row("Scan Document")
                            }
                        } catch {
                            post(.leftMouseUp, point)
                            throw error
                        }
                        post(.leftMouseUp, point)
                        wait(0.35)
                        try sample(test + "-released")
                        try host.key(53, direct: true)
                        wait(0.40)
                        try sample(test + "-closed")
                    }
                }
            }
        } catch {
            try? await stream.stopCapture()
            throw error
        }
        try await stream.stopCapture()
        try frames.queue.sync { try frames.save(path) }
        let report: [String: Any] = [
            "kind": kind, "scale": filter.pointPixelScale, "events": events,
            "item": [box.width, box.height], "times": frames.times.map { ($0 - start) * 1000 },
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
        ]
        try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys])
            .write(to: path.appendingPathComponent("report.json"))
    }
}
