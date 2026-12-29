import AppKit
import SwiftUI

struct PathStudy: View {
    let state: String
    let hit: (String) -> Void
    @Environment(\.colorScheme) var scheme
    var shifted: Bool { state == "offset" }
    var reversed: Bool { state == "reversed" }
    var inset: CGFloat { shifted ? 18 : reversed ? 24 : 8 }
    var radius: CGFloat { shifted ? 48 : reversed ? 20 : 38 }
    let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)
    let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
    let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)

    func panel(_ index: Int) -> some View {
        let outer = RoundedRectangle(cornerRadius: radius, style: .circular)
        let inner = RoundedRectangle(cornerRadius: 26, style: .circular)
        return ZStack {
            outer.fill(blue)
            if index == 0 {
                ContainerRelativeShape().fill(mint).padding(inset)
            } else if index == 1 {
                ConcentricRectangle().fill(mint).padding(inset)
            } else {
                ZStack {
                    inner.fill(mint)
                    ContainerRelativeShape().fill(coral).padding(shifted ? 14 : 6)
                }.containerShape(inner).padding(inset)
            }
        }.frame(width: 160, height: 128).containerShape(outer)
    }

    var contour: Path {
        Path { p in
            p.move(to: CGPoint(x: 12, y: 68))
            p.addCurve(to: CGPoint(x: 148, y: 68), control1: CGPoint(x: 12, y: 0), control2: CGPoint(x: 148, y: 0))
            p.addQuadCurve(to: CGPoint(x: 80, y: 120), control: CGPoint(x: 142, y: 120))
            p.addQuadCurve(to: CGPoint(x: 12, y: 68), control: CGPoint(x: 18, y: 120))
            p.closeSubpath()
            let x0: CGFloat = reversed ? 106 : 54
            let x1: CGFloat = reversed ? 54 : 106
            p.move(to: CGPoint(x: x0, y: 46))
            p.addLine(to: CGPoint(x: x1, y: 46))
            p.addLine(to: CGPoint(x: x1, y: 90))
            p.addLine(to: CGPoint(x: x0, y: 90))
            p.closeSubpath()
        }
    }

    func target(_ evenOdd: Bool) -> some View {
        let path = contour
        return path.fill(evenOdd ? mint : blue, style: FillStyle(eoFill: evenOdd))
            .frame(width: 160, height: 136)
            .contentShape(Rectangle())
            .onTapGesture { location in
                hit((evenOdd ? "even" : "winding") + (path.contains(location, eoFill: evenOdd) ? "-inside" : "-outside"))
            }
    }

    var drawing: some View {
        Canvas { ctx, _ in
            let a = Path(CGRect(x: 8, y: 14, width: 96, height: 72))
            let b = Path(CGRect(x: 50, y: 48, width: 102, height: 78))
            var layer = ctx
            layer.clip(to: Path(CGRect(x: 22, y: 22, width: 116, height: 90)))
            layer.translateBy(x: shifted ? 24 : -6, y: shifted ? -16 : 4)
            if !reversed { layer.fill(a, with: .color(blue)) }
            layer.fill(b, with: .color(mint))
            if reversed { layer.fill(a, with: .color(blue)) }
            let curve = Path { p in
                p.move(to: CGPoint(x: 6, y: 112))
                p.addCurve(to: CGPoint(x: 154, y: 26),
                           control1: CGPoint(x: 48, y: 4), control2: CGPoint(x: 102, y: 132))
            }
            ctx.stroke(curve, with: .color(coral), lineWidth: reversed ? 12 : 6)
        }.frame(width: 160, height: 136)
    }

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color(white: scheme == .dark ? 0.16 : 0.94)
            panel(0).offset(x: 24, y: 40)
            panel(1).offset(x: 200, y: 40)
            panel(2).offset(x: 376, y: 40)
            target(false).offset(x: 24, y: 192)
            target(true).offset(x: 200, y: 192)
            drawing.offset(x: 376, y: 192)
        }.frame(width: 560, height: 360)
    }
}

#if !CANVAS_OFFSCREEN
private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum PathReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 560, height: 360),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let hit: (String) -> Void = { hits.append($0) }
        let view = NSHostingView(rootView: PathStudy(state: "standard", hit: hit))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["standard", "offset", "reversed", "restored"] {
                    view.rootView = PathStudy(state: name, hit: hit)
                    try await Task.sleep(for: .milliseconds(400))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive path study") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    for x: CGFloat in [32, 56, 104, 152, 208, 232, 280, 328] {
                        recorder.mouse(.leftMouseDown, x, 260)
                        try await Task.sleep(for: .milliseconds(40))
                        recorder.mouse(.leftMouseUp, x, 260)
                        try await Task.sleep(for: .milliseconds(65))
                    }
                }
                try (hits.joined(separator: "\n") + "\n").write(
                    to: out.appendingPathComponent("hits.txt"), atomically: true, encoding: .utf8)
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
#endif
