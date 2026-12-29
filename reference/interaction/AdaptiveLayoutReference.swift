import AppKit
import SwiftUI

private struct Row: View {
    let labels: [String]
    let width: CGFloat
    let delta: CGFloat
    let outer: CGFloat
    let phase: CGFloat
    let large: Bool
    let report: ([[CGFloat]]) -> Void
    let hit: (String) -> Void

    func route(_ label: String, minimum: CGFloat) -> some View {
        Button { hit(label) } label: {
            Text(verbatim: label).font(.system(size: large ? 30 : 15))
                .frame(minWidth: minimum, minHeight: 44)
        }.buttonStyle(.plain).fixedSize()
    }

    var body: some View {
        ZStack {
            ZStack {
                GeometryReader { g in
                    let rects = [g.frame(in: .local), g.frame(in: .named("stage")), g.frame(in: .global)]
                    // Capture the geometry of this pass without invalidating the view.
                    let _ = report(rects.map { [$0.minX, $0.minY, $0.width, $0.height] })
                    ViewThatFits(in: .horizontal) {
                        HStack(spacing: 8) {
                            route(labels[0], minimum: 88)
                            route(labels[1], minimum: 180)
                        }
                        HStack(spacing: 8) {
                            route(labels[0], minimum: 88)
                            route(labels[2], minimum: 88)
                        }
                        route(labels[2], minimum: 88)
                    }.frame(width: width, height: 56)
                }.frame(width: width, height: 56)
                    .scaleEffect(1 + phase / 2)
                    .offset(x: 8 * phase - delta, y: -8 * phase - delta * 2)
            }.frame(width: 400, height: 220).coordinateSpace(name: "stage")
                .offset(x: 18 - outer, y: -outer)
        }.frame(width: 500, height: 300)
    }
}

@main private enum AdaptiveLayoutReference {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()),
            "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        let labels = [
            ("en", ["Back", "Save document", "Save"]),
            ("de", ["Zurück", "Dokument sichern", "Sichern"]),
            ("ar", ["رجوع", "حفظ المستند", "حفظ"])
        ]
        var reports = [[String: Any]]()
        var projections = [[String: Any]]()
        for (lang, text) in labels {
            for dark in [false, true] {
                let size = NSSize(width: 500, height: 300)
                let window = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                    styleMask: [.borderless], backing: .buffered, defer: false)
                window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
                var calls = [String]()
                var frames = [[CGFloat]]()
                func scene(_ width: CGFloat, _ delta: CGFloat, _ outer: CGFloat = 0, phase: CGFloat = 0, large: Bool = false) -> some View {
                    Row(labels: text, width: width, delta: delta, outer: outer, phase: phase, large: large, report: { frames = $0 }, hit: { calls.append($0) })
                        .environment(\.locale, Locale(identifier: lang))
                        .environment(\.layoutDirection, lang == "ar" ? .rightToLeft : .leftToRight)
                }
                let view = NSHostingView(rootView: scene(300, 0))
                window.contentView = view
                // Separate moves of the two ancestors from changes to the layout proposal.
                let steps: [(CGFloat, CGFloat, CGFloat)] = [
                    (300, 0, 0), (300, 2, 0), (300, 2, 4), (276, 2, 2), (274, 4, 4),
                    (184, 10, 10), (182, 16, 16), (70, 24, 24), (184, 10, 10), (300, 0, 0),
                    (276, 0, 0), (276, 0, 0), (276, 0, 0), (300, 0, 0)
                ]
                for (index, step) in steps.enumerated() {
                    let (width, delta, outer) = step
                    let large = index == 11
                    view.rootView = scene(width, delta, outer, large: large)
                    view.layoutSubtreeIfNeeded()
                    RunLoop.main.run(until: Date().addingTimeInterval(0.06))
                    precondition(!window.isVisible && !window.isKeyWindow)
                    calls.removeAll()
                    var items = [[String: Any]]()
                    for node in nodes(view) {
                        guard let role = node.accessibilityRole?(), role == .button,
                              let frame = node.accessibilityFrame?() else { continue }
                        let box = window.convertFromScreen(frame)
                        items.append(["label": node.accessibilityLabel?() ?? "", "role": role.rawValue,
                            "frame": [box.minX, size.height - box.maxY, box.width, box.height]])
                        _ = node.accessibilityPerformPress?()
                    }
                    reports.append(["large": large, "width": width, "delta": delta, "outer": outer, "frames": frames, "scale": window.backingScaleFactor,
                        "dark": dark, "lang": lang, "items": items, "calls": calls, "text": text])
                }
                // Fixed transforms sample a rise and a return independently of the display clock.
                for phase in [CGFloat(0), 0.25, 0.5, 0.75, 1, 0.5, 0] {
                    view.rootView = scene(300, 0, phase: phase)
                    view.layoutSubtreeIfNeeded()
                    RunLoop.main.run(until: Date().addingTimeInterval(0.04))
                    precondition(!window.isVisible && !window.isKeyWindow)
                    projections.append(["lang": lang, "dark": dark, "phase": phase, "frames": frames])
                }
            }
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, "states": reports, "projections": projections]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
