// Only the disposable hosted runner exercises the system pointer, over Orbit’s own slider.
import AppKit
import SwiftUI

private final class PlayerWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }

    override func sendEvent(_ event: NSEvent) {
        if event.type == .leftMouseDown, let host = contentView {
            let hit = host.hitTest(event.locationInWindow)
            if let slider = hit as? NSSlider {
                let start = ProcessInfo.processInfo.systemUptime
                print("Slider press", slider.convert(event.locationInWindow, from: nil), "continuous", slider.isContinuous)
                super.sendEvent(event)
                print("Slider press handler returned after", ProcessInfo.processInfo.systemUptime - start)
                return
            }
        }
        super.sendEvent(event)
    }
}

@main enum OrbitReplay {
    static var frames: [String: CGRect] = [:]
    static var seconds: Double = 0
    static var preview: Double = 0

    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = PlayerWindow(contentRect: CGRect(x: 0, y: 0, width: 390, height: 724),
                                  styleMask: [.borderless], backing: .buffered, defer: false)
        let light = CommandLine.arguments.last == "light"
        window.appearance = NSAppearance(named: light ? .aqua : .darkAqua)
        window.acceptsMouseMovedEvents = true
        window.contentView = NSHostingView(rootView: Orbit())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        Task { @MainActor in
            do {
                try await Task.sleep(for: .seconds(1))
                let scale = window.backingScaleFactor
                let recording = try await ControlRecording(windowID: window.windowNumber, scale: scale)
                let targets = frames
                guard let slider = targets["slider"], let dock = targets["dock"],
                      let menu = targets["finish"], let sleeve = targets["sleeve"], window.isKeyWindow
                else { throw ReplayError(message: "Missing Orbit controls \(targets)") }
                // A click on the track can jump to that time and end editing
                // before a drag arrives. Catch the actual handle at rest.
                let middle = NSPoint(x: slider.midX, y: recording.height - slider.midY)
                guard let control = window.contentView?.hitTest(middle) as? NSSlider,
                      let cell = control.cell as? NSSliderCell else {
                    throw ReplayError(message: "Missing native playback slider at \(middle)")
                }
                let knob = control.convert(cell.knobRect(flipped: control.isFlipped), to: nil)
                let thumb = CGPoint(x: knob.midX, y: recording.height - knob.midY)
                guard !knob.isEmpty, slider.contains(thumb), thumb.x < slider.midX else {
                    throw ReplayError(message: "Expected the playhead at the start of \(slider), got \(thumb)")
                }
                // Do not depend on the main actor while the native slider is tracking.
                let usePointer = ProcessInfo.processInfo.environment["RUNNER_ENVIRONMENT"] == "github-hosted"
                    && CGPreflightPostEventAccess()
                let (popover, sliderError) = try await record(recording, directory, slider, thumb, dock, menu, sleeve, usePointer)
                let workspace = NSWorkspace.shared
                let data: [String: Any] = [
                    "os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "input": "AppKit mouse", "light": light,
                    "sliderInput": usePointer ? "Quartz mouse" : "process-local Quartz mouse", "scale": scale, "key": window.isKeyWindow,
                    "sliderError": sliderError ?? "",
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "previewSeconds": preview, "seekSeconds": seconds, "menu": NSStringFromRect(popover),
                    "sliderStart": NSStringFromPoint(thumb), "frames": targets.mapValues { NSStringFromRect($0) }
                ]
                try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
                guard popover.minY >= menu.maxY, popover.minY < menu.maxY + 20,
                      popover.minX < menu.midX, popover.maxX > menu.midX else {
                    throw ReplayError(message: "Finish menu \(popover) missed its trigger \(menu)")
                }
                if let sliderError { throw ReplayError(message: sliderError) }
                guard (8...13).contains(seconds), abs(preview - seconds) < 0.5 else {
                    throw ReplayError(message: "Slider \(slider) previewed \(preview) s and sought to \(seconds) s")
                }
                app.terminate(nil)
            } catch {
                FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
                exit(1)
            }
        }
        app.run()
    }

    static func record(_ r: ControlRecording, _ out: URL, _ rail: CGRect, _ thumb: CGPoint, _ dock: CGRect,
                       _ menu: CGRect, _ sleeve: CGRect, _ usePointer: Bool) async throws -> (CGRect, String?) {
        func shot(_ name: String, after ms: Int) async throws {
            try await Task.sleep(for: .milliseconds(ms))
            try await r.capture(to: out.appendingPathComponent(name + ".png"))
        }
        func click(_ x: CGFloat, _ y: CGFloat) async throws {
            r.mouse(.leftMouseDown, x, y)
            try await Task.sleep(for: .milliseconds(70))
            r.mouse(.leftMouseUp, x, y)
        }
        try await shot("rest", after: 200)
        let sliderTrace = try await MotionTrace(r, region: rail.insetBy(dx: -28, dy: -28))
        // A hosted window can obscure a pointer target. Preserve the
        // independent AppKit traces and still fail the seek assertion.
        var sliderError: String?
        do {
            try await dragSlider(r, rail, thumb, sliderTrace, out, usePointer)
        } catch {
            sliderError = error.localizedDescription
            sliderTrace.mark("cancel")
        }
        try await shot("seek", after: 450)
        try await sliderTrace.finish(out.appendingPathComponent("slider-motion"))

        let panelTrace = try await MotionTrace(r, region: CGRect(x: menu.maxX - 250, y: 0, width: 320, height: 336))
        panelTrace.mark("down")
        r.mouse(.leftMouseDown, menu.midX, menu.midY)
        try await Task.sleep(for: .milliseconds(70))
        panelTrace.mark("up")
        r.mouse(.leftMouseUp, menu.midX, menu.midY)
        try await shot("opening", after: 60)
        try await shot("menu", after: 450)
        // Dismissal and tab switching both replace global geometry with
        // intermediate animation frames. Capture the open menu now.
        guard let popover = await MainActor.run(body: { frames["menu"] }) else {
            throw ReplayError(message: "Finish menu did not open")
        }
        panelTrace.mark("outside")
        try await click(28, 132)
        try await Task.sleep(for: .milliseconds(500))
        try await panelTrace.finish(out.appendingPathComponent("menu-motion"))
        r.mouse(.leftMouseDown, sleeve.midX, sleeve.midY)
        try await Task.sleep(for: .milliseconds(80))
        r.mouse(.leftMouseDragged, sleeve.midX, sleeve.midY + 230)
        try await shot("edge", after: 300)
        r.mouse(.leftMouseUp, sleeve.midX, sleeve.midY + 230)
        try await Task.sleep(for: .milliseconds(800))
        let tabs = try await MotionTrace(r, region: dock.insetBy(dx: -16, dy: -24))
        let step = (dock.width - 8) / 3
        let start = dock.minX + 4 + step / 2
        tabs.mark("down")
        r.mouse(.leftMouseDown, start, dock.midY)
        try await shot("tab", after: 260)
        for i in 1...12 {
            tabs.mark("drag-\(i)")
            r.mouse(.leftMouseDragged, start + step * CGFloat(i)/12, dock.midY)
            if i == 6 { try await shot("lens", after: 200) }
            try await Task.sleep(for: .milliseconds(24))
        }
        tabs.mark("up")
        r.mouse(.leftMouseUp, dock.midX, dock.midY)
        try await shot("queue", after: 650)
        try await tabs.finish(out.appendingPathComponent("tab-motion"))
        return (popover, sliderError)
    }

    // AppKit can end tracking after a posted NSEvent because the button
    // is already up in Quartz. Never synthesize an edit or set the value.
    static func dragSlider(_ r: ControlRecording, _ rail: CGRect, _ thumb: CGPoint,
                           _ trace: MotionTrace, _ out: URL, _ system: Bool) async throws {
        let id = CGWindowID(r.windowID)
        let cursor = system ? CGEvent(source: nil)?.location : nil
        var held: CGPoint?
        defer {
            if let held {
                CGEvent(mouseEventSource: nil, mouseType: .leftMouseUp, mouseCursorPosition: held,
                        mouseButton: .left)?.postToPid(getpid())
            }
            if let cursor { CGWarpMouseCursorPosition(cursor) }
        }
        // WindowServer's layer list also includes non-interactive overlays.
        // Ask AppKit which window would receive the click instead. Run in
        // common modes so NSSlider's tracking loop can process each sample.
        func send(_ kind: CGEventType, _ x: CGFloat) async throws {
            let local = NSPoint(x: x.rounded(), y: r.height - thumb.y.rounded())
            let point: CGPoint? = await withCheckedContinuation { continuation in
                let loop = CFRunLoopGetMain()
                CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
                    MainActor.assumeIsolated {
                        guard let window = NSApp.window(withWindowNumber: Int(id)),
                              window.isKeyWindow, let display = NSScreen.screens.first else {
                            continuation.resume(returning: nil)
                            return
                        }
                        let screen = window.convertPoint(toScreen: local)
                        let target = NSWindow.windowNumber(at: screen, belowWindowWithWindowNumber: 0)
                        guard !system || (NSApp.isActive && target == window.windowNumber) else {
                            print("Slider target unavailable", kind.rawValue, local, target, window.windowNumber)
                            continuation.resume(returning: nil)
                            return
                        }
                        continuation.resume(returning: CGPoint(x: screen.x, y: display.frame.maxY - screen.y))
                    }
                }
                CFRunLoopWakeUp(loop)
            }
            guard let point else { throw ReplayError(message: "Orbit does not own the slider point") }
            guard let event = CGEvent(mouseEventSource: nil, mouseType: kind,
                                      mouseCursorPosition: point, mouseButton: .left) else {
                throw ReplayError(message: "Cannot create slider pointer event")
            }
            event.setIntegerValueField(.mouseEventClickState, value: 1)
            if let held { event.setIntegerValueField(.mouseEventDeltaX, value: Int64(point.x - held.x)) }
            if system {
                event.post(tap: .cghidEventTap)
            } else {
                event.postToPid(getpid())
            }
            if kind == .leftMouseDown || kind == .leftMouseDragged { held = point }
            if kind == .leftMouseUp { held = nil }
        }
        try await send(.mouseMoved, thumb.x)
        try await Task.sleep(for: .milliseconds(150))
        trace.mark("down")
        try await send(.leftMouseDown, thumb.x)
        try await Task.sleep(for: .milliseconds(240))
        try await r.capture(to: out.appendingPathComponent("press.png"))
        let travel = (rail.midX - thumb.x) / 2
        for i in 1...10 {
            trace.mark("drag-\(i)")
            try await send(.leftMouseDragged, thumb.x + travel * CGFloat(i)/10)
            try await Task.sleep(for: .milliseconds(40))
        }
        try await Task.sleep(for: .milliseconds(240))
        try await r.capture(to: out.appendingPathComponent("scrub.png"))
        trace.mark("up")
        try await send(.leftMouseUp, thumb.x + travel)
    }
}
