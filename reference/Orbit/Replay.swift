// The replay uses Orbit itself and sends events solely to its own window.
import AppKit
import SwiftUI

private final class PlayerWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main enum OrbitReplay {
    static var frames: [String: CGRect] = [:]
    static var seconds: Double = 0

    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = PlayerWindow(contentRect: CGRect(x: 0, y: 0, width: 390, height: 724),
                                  styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .darkAqua)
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
                // Do not depend on the main actor while the native slider is tracking.
                try await record(recording, directory, slider, dock, menu, sleeve)
                let workspace = NSWorkspace.shared
                guard let popover = frames["menu"], popover.minY >= menu.maxY,
                      popover.minY < menu.maxY + 20, popover.minX < menu.midX,
                      popover.maxX > menu.midX else {
                    throw ReplayError(message: "Finish menu missed its trigger \(frames)")
                }
                let data: [String: Any] = [
                    "os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "input": "AppKit mouse", "scale": scale, "key": window.isKeyWindow,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "seekSeconds": seconds, "menu": NSStringFromRect(popover),
                    "frames": targets.mapValues { NSStringFromRect($0) }
                ]
                try JSONSerialization.data(withJSONObject: data, options: [.prettyPrinted, .sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
                guard (8...13).contains(seconds) else {
                    throw ReplayError(message: "Slider did not seek near one quarter (\(seconds) s)")
                }
                app.terminate(nil)
            } catch {
                FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
                exit(1)
            }
        }
        app.run()
    }

    static func record(_ r: ControlRecording, _ out: URL, _ rail: CGRect, _ dock: CGRect,
                       _ menu: CGRect, _ sleeve: CGRect) async throws {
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
        try await click(menu.midX, menu.midY)
        try await shot("opening", after: 60)
        try await shot("menu", after: 450)
        try await click(28, 132)
        try await Task.sleep(for: .milliseconds(500))
        let start = rail.minX + 12, end = rail.minX + rail.width * 0.25
        r.mouse(.leftMouseDown, start, rail.midY)
        try await Task.sleep(for: .milliseconds(140))
        for i in 1...10 {
            r.mouse(.leftMouseDragged, start + (end-start)*CGFloat(i)/10, rail.midY)
            try await Task.sleep(for: .milliseconds(20))
        }
        try await shot("scrub", after: 240)
        r.mouse(.leftMouseUp, end, rail.midY)
        try await shot("seek", after: 450)
        r.mouse(.leftMouseDown, sleeve.midX, sleeve.midY)
        try await Task.sleep(for: .milliseconds(80))
        r.mouse(.leftMouseDragged, sleeve.midX, sleeve.midY + 230)
        try await shot("edge", after: 300)
        r.mouse(.leftMouseUp, sleeve.midX, sleeve.midY + 230)
        try await Task.sleep(for: .milliseconds(800))
        r.mouse(.leftMouseDown, dock.minX + dock.width/6, dock.midY)
        try await Task.sleep(for: .milliseconds(100))
        r.mouse(.leftMouseDragged, dock.minX + dock.width/3, dock.midY)
        try await shot("lens", after: 200)
        r.mouse(.leftMouseDragged, dock.midX, dock.midY)
        try await Task.sleep(for: .milliseconds(80))
        r.mouse(.leftMouseUp, dock.midX, dock.midY)
        try await shot("queue", after: 650)
    }
}
