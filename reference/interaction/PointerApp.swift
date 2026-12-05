import AppKit
import ScreenCaptureKit
import SwiftUI

private class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

private struct InteractionError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

private func record(windowID: Int, scale: CGFloat, directory: URL, model: InteractionModel) async throws {
    let content = try await SCShareableContent.currentProcess
    guard let source = content.windows.first(where: { $0.windowID == CGWindowID(windowID) }) else {
        throw InteractionError(message: "Fixture window is unavailable")
    }
    let filter = SCContentFilter(desktopIndependentWindow: source)
    let config = SCStreamConfiguration()
    config.width = Int(source.frame.width * scale)
    config.height = Int(source.frame.height * scale)
    config.showsCursor = false
    config.ignoreShadowsSingleWindow = true

    func capture(_ label: String) async throws {
        let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
        let bitmap = NSBitmapImageRep(cgImage: image)
        try bitmap.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent(label + ".png"))
    }
    func event(_ type: NSEvent.EventType, at point: CGPoint) {
        // Post to the fixture's queue. Native tracking loops still receive their drag and up.
        let event = NSEvent.mouseEvent(with: type, location: CGPoint(x: point.x, y: 340 - point.y),
            modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
            windowNumber: windowID, context: nil, eventNumber: 0, clickCount: 1,
            pressure: type == .leftMouseUp ? 0 : 1)!
        let loop = CFRunLoopGetMain()
        CFRunLoopPerformBlock(loop, CFRunLoopMode.commonModes.rawValue) {
            MainActor.assumeIsolated { NSApplication.shared.postEvent(event, atStart: false) }
        }
        CFRunLoopWakeUp(loop)
    }
    for (name, y, startX, endX, endY) in [
        ("button", 90, 180, 198, 90), ("cancel", 90, 180, 280, 45),
        ("selection", 170, 128, 232, 170), ("slider", 250, 120, 242, 250)
    ] {
        let start = CGPoint(x: startX, y: y)
        let end = CGPoint(x: endX, y: endY)
        try await capture(name + "-rest")
        event(.leftMouseDown, at: start)
        try await Task.sleep(for: .milliseconds(180))
        try await capture(name + "-held")
        for step in 1...12 {
            let p = CGFloat(step) / 12
            event(.leftMouseDragged, at: CGPoint(x: start.x + p * (end.x - start.x), y: start.y + p * (end.y - start.y)))
            try await Task.sleep(for: .milliseconds(20))
            if step == 6 { try await capture(name + "-mid") }
        }
        try await Task.sleep(for: .milliseconds(160))
        try await capture(name + "-dragged")
        event(.leftMouseUp, at: end)
        try await Task.sleep(for: .milliseconds(550))
        try await capture(name + "-released")
        let correct = await MainActor.run {
            model.actions == 1 && model.selection == (["selection", "slider"].contains(name) ? 2 : 0)
                && (name == "slider" ? model.value > 0.65 : model.value == 0.25)
        }
        if !correct { throw InteractionError(message: "Unexpected control value after " + name) }
    }
}

@main
private enum PointerApp {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = InteractionModel()
        let window = FixtureWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.title = "Liquid Glass pointer fixture"
        window.appearance = NSAppearance(named: .aqua)
        window.contentView = NSHostingView(rootView: InteractionControls(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        Task { @MainActor in
            do {
                try await Task.sleep(for: .milliseconds(900))
                guard window.isKeyWindow else { throw InteractionError(message: "Fixture must be key") }
                try await record(windowID: window.windowNumber, scale: window.backingScaleFactor, directory: directory, model: model)
                let workspace = NSWorkspace.shared
                let conditions: [String: Any] = ["scale": window.backingScaleFactor, "key": window.isKeyWindow,
                    "os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "actions": model.actions, "selection": model.selection, "slider": model.value]
                try JSONSerialization.data(withJSONObject: conditions, options: [.prettyPrinted, .sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
                guard window.isKeyWindow, model.actions == 1, model.value > 0.65 else {
                    throw InteractionError(message: "Pointer replay did not reach the controls: \(conditions)")
                }
                app.terminate(nil)
            } catch {
                FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
                exit(1)
            }
        }
        app.run()
    }
}
