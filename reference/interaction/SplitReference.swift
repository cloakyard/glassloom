import AppKit
import SwiftUI

private struct Study: View {
    var body: some View {
        VStack(spacing: 24) {
            HSplitView {
                Color(.sRGB, red: 0.15, green: 0.46, blue: 0.78).frame(minWidth: 88)
                Color(.sRGB, red: 0.91, green: 0.39, blue: 0.25).frame(minWidth: 112)
            }.frame(width: 400, height: 88)
            VSplitView {
                Color(.sRGB, red: 0.11, green: 0.65, blue: 0.5).frame(minHeight: 48)
                Color(.sRGB, red: 0.58, green: 0.32, blue: 0.77).frame(minHeight: 64)
            }.frame(width: 400, height: 208)
        }.frame(width: 448, height: 352)
        .background(Color(nsColor: .windowBackgroundColor))
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum SplitReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 448, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Study())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(600))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                if CommandLine.arguments[3] == "--grip" {
                    // AppKit's splitter tracks in its own event loop. Keep
                    // delivering the next drag even while the first is held.
                    DispatchQueue.global().async {
                        while let line = readLine() {
                            let parts = line.split(separator: " ")
                            guard parts.count == 3,
                                  let type = ["down":NSEvent.EventType.leftMouseDown,
                                              "move":.leftMouseDragged,"up":.leftMouseUp][String(parts[0])],
                                  let x = Double(parts[1]), let y = Double(parts[2]) else { exit(3) }
                            recorder.mouse(type,x,y)
                        }
                        exit(0)
                    }
                    return
                }
                let steps = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
                for line in steps.split(separator: "\n") {
                    let args = line.split(separator: " ")
                    let name = String(args[0])
                    if args.count == 5 {
                        let p = args.dropFirst().map { CGFloat(Int($0)!) }
                        recorder.mouse(.leftMouseDown, p[0], p[1])
                        recorder.mouse(.leftMouseDragged, (p[0]+p[2])/2, (p[1]+p[3])/2)
                        recorder.mouse(.leftMouseDragged, p[2], p[3])
                        recorder.mouse(.leftMouseUp, p[2], p[3])
                    }
                    try await Task.sleep(for: .milliseconds(320))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive split reference") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
