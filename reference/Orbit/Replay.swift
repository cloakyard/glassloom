// The replay uses Orbit itself and sends events solely to its own window.
import AppKit
import SwiftUI

private final class PlayerWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }

    // The recording posts events to this window without moving the host
    // cursor. AppKit tracking may also poll the pointer between events.
    var recordedLocation: NSPoint?
    override var mouseLocationOutsideOfEventStream: NSPoint {
        recordedLocation ?? super.mouseLocationOutsideOfEventStream
    }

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
        window.appearance = NSAppearance(named: .darkAqua)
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
                let popover = try await record(recording, directory, slider, thumb, dock, menu, sleeve)
                let workspace = NSWorkspace.shared
                let data: [String: Any] = [
                    "os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "input": "AppKit mouse", "scale": scale, "key": window.isKeyWindow,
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
                       _ menu: CGRect, _ sleeve: CGRect) async throws -> CGRect {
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
        // Enter the native control before pressing. Use whole window
        // points at 1×, matching AppKit's normal mouse delivery.
        let start = thumb.x.rounded(), end = (thumb.x + (rail.midX - thumb.x) * 0.5).rounded()
        let y = thumb.y.rounded()
        var previous = start
        func point(_ type: NSEvent.EventType, _ x: CGFloat) {
            let location = NSPoint(x: x, y: r.height - y)
            let loop = CFRunLoopGetMain()
            CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
                MainActor.assumeIsolated {
                    (NSApp.window(withWindowNumber: r.windowID) as? PlayerWindow)?.recordedLocation = location
                }
            }
            defer { previous = x }
            // A mouse event made only from its location has zero relative
            // travel. Supply both forms of motion to the native slider.
            if type == .leftMouseDragged,
               let event = NSEvent.mouseEvent(with: type, location: location, modifierFlags: [],
                   timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: r.windowID, context: nil,
                   eventNumber: 0, clickCount: 1, pressure: 1),
               let raw = event.cgEvent {
                raw.setIntegerValueField(.mouseEventDeltaX, value: Int64(x - previous))
                if let drag = NSEvent(cgEvent: raw), drag.windowNumber == r.windowID {
                    print("Slider drag", drag.locationInWindow, "delta", drag.deltaX)
                    r.post(drag)
                    return
                }
            }
            r.mouse(type, x, y, clicks: type == .mouseMoved ? 0 : 1)
        }
        point(.mouseMoved, start)
        try await Task.sleep(for: .milliseconds(200))
        point(.leftMouseDown, start)
        try await shot("press", after: 240)
        for i in 1...10 {
            point(.leftMouseDragged, (start + (end-start)*CGFloat(i)/10).rounded())
            try await Task.sleep(for: .milliseconds(40))
        }
        try await shot("scrub", after: 240)
        point(.leftMouseUp, end)
        try await shot("seek", after: 450)
        await MainActor.run {
            (NSApp.window(withWindowNumber: r.windowID) as? PlayerWindow)?.recordedLocation = nil
        }
        try await click(menu.midX, menu.midY)
        try await shot("opening", after: 60)
        try await shot("menu", after: 450)
        // Dismissal and tab switching both replace global geometry with
        // intermediate animation frames. Capture the open menu now.
        guard let popover = await MainActor.run(body: { frames["menu"] }) else {
            throw ReplayError(message: "Finish menu did not open")
        }
        try await click(28, 132)
        try await Task.sleep(for: .milliseconds(500))
        r.mouse(.leftMouseDown, sleeve.midX, sleeve.midY)
        try await Task.sleep(for: .milliseconds(80))
        r.mouse(.leftMouseDragged, sleeve.midX, sleeve.midY + 230)
        try await shot("edge", after: 300)
        r.mouse(.leftMouseUp, sleeve.midX, sleeve.midY + 230)
        try await Task.sleep(for: .milliseconds(800))
        r.mouse(.leftMouseDown, dock.minX + dock.width/6, dock.midY)
        try await shot("tab", after: 240)
        r.mouse(.leftMouseDragged, dock.minX + dock.width/3, dock.midY)
        try await shot("lens", after: 200)
        r.mouse(.leftMouseDragged, dock.midX, dock.midY)
        try await Task.sleep(for: .milliseconds(80))
        r.mouse(.leftMouseUp, dock.midX, dock.midY)
        try await shot("queue", after: 650)
        return popover
    }
}
