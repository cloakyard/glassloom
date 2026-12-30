import AppKit
import SwiftUI

private struct ThicknessChart: View {
    let shifted: Bool
    let bare: Bool
    var barWidth = 8
    var phase = 0
    @Environment(\.colorSchemeContrast) private var contrast
    var report: (ColorSchemeContrast) -> Void = { _ in }
    private let materials: [Material] = [.ultraThin, .thin, .regular, .thick, .ultraThick]
    private let names = ["Ultra thin", "Thin", "Regular", "Thick", "Ultra thick"]

    private func pigment(_ hex: Int) -> Color {
        Color(.sRGB, red: Double(hex >> 16) / 255, green: Double((hex >> 8) & 255) / 255,
              blue: Double(hex & 255) / 255, opacity: 1)
    }

    var body: some View {
        ZStack {
            HStack(spacing: 0) {
                pigment(shifted ? 0xf3ebe0 : 0x183650).frame(width: 160)
                pigment(shifted ? 0x183650 : 0xf3ebe0).frame(width: 128)
                pigment(shifted ? 0xe85142 : 0x038566).frame(width: 112)
                pigment(shifted ? 0x038566 : 0xe85142).frame(width: 112)
                // Keep the four solid patches fixed as the stripes move underneath the plates.
                HStack(spacing: 0) {
                    ForEach(0..<((127 / barWidth) + 3), id: \.self) { i in
                        pigment((i % 2 == 0) == shifted ? 0xffffff : 0x101010)
                            .frame(width: CGFloat(barWidth))
                    }
                }.fixedSize(horizontal: true, vertical: false)
                    .offset(x: -CGFloat(phase))
                    .frame(width: 128, alignment: .leading).clipped()
            }
            if !bare {
                VStack(spacing: 16) {
                    ForEach(materials.indices, id: \.self) { i in
                        ZStack(alignment: .leading) {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(names[i]).font(.system(size: 17, weight: .semibold))
                                Text("Material").font(.system(size: 13)).foregroundStyle(.secondary)
                            }.padding(.leading, 24)
                            // Solid samples expose the two foreground styles without font smoothing.
                            VStack(spacing: 16) {
                                Rectangle().fill(.primary).frame(width: 24, height: 12)
                                Rectangle().fill(.secondary).frame(width: 24, height: 12)
                            }.padding(.leading, 188)
                        }
                        .frame(width: 608, height: 80, alignment: .leading)
                        .background(materials[i], in: RoundedRectangle(cornerRadius: 16, style: .circular))
                    }
                }
            }
        }.frame(width: 640, height: 480)
        .onChange(of: contrast, initial: true) { report($1) }
    }
}

// Match the five 144 × 64 pt plates in the Web motion fixture. The blank
// row exposes the material itself, without different text rasterizers.
private struct PhotoChart: View {
    let source: NSImage
    var report: (ColorSchemeContrast) -> Void
    @Environment(\.colorSchemeContrast) private var contrast
    private let materials: [Material] = [.ultraThin, .thin, .regular, .thick, .ultraThick]

    var body: some View {
        Image(nsImage: source).resizable().interpolation(.none).frame(width: 800, height: 80)
            .overlay {
                HStack(spacing: 16) {
                    ForEach(materials.indices, id: \.self) { i in
                        RoundedRectangle(cornerRadius: 16, style: .circular)
                            .fill(materials[i]).frame(width: 144, height: 64)
                    }
                }
            }
            .onChange(of: contrast, initial: true) { report($1) }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum MaterialReference {
    // The hardware WebGPU study uses all widths in dark appearance. Repeat
    // the standard 8 pt pattern in both directions under each appearance.
    static func phases(dark: Bool) -> [(String, Int, Int)] {
        var steps: [(String, Int, Int)] = []
        let widths = [8] + (dark ? (3...26).filter { $0 != 8 } : [])
        for width in widths {
            for i in 0...(2 * width) { steps.append(("forward", width, i)) }
            if width == 8 {
                for i in (0...16).reversed() { steps.append(("reverse", width, i)) }
            }
        }
        return steps
    }

    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let photos = CommandLine.arguments.contains("--reversal")
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: photos ? 800 : 640, height: photos ? 80 : 480),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        let view = NSHostingView(rootView: AnyView(ThicknessChart(shifted: false, bare: true)))
        if photos {
            view.rootView = AnyView(Color.black.frame(width: 800, height: 80))
            view.sizingOptions = []
        }
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(450))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                let workspace = NSWorkspace.shared
                var details = [String: [String: Any]]()
                // The replay can inject increased contrast into this SwiftUI
                // environment independently of the machine's accessibility preferences.
                let contrasts = CommandLine.arguments.contains("--contrast") ? [false, true] : [false]
                let moving = CommandLine.arguments.contains("--phases")
                guard [moving, photos, contrasts.count > 1].filter({ $0 }).count <= 1 else {
                    throw ReplayError(message: "Separate capture modes")
                }
                var effective: ColorSchemeContrast?
                for increased in contrasts {
                    for dark in [false, true] {
                        let theme = dark ? "dark" : "light"
                        window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
                        var steps = moving ? phases(dark: dark) : ["bare", "normal", "shift", "restored"].map { ($0, 8, 0) }
                        if photos {
                            // Only live states. Skip the simulated preference overrides.
                            steps = [0, 1, 3, 5, 7].flatMap { scene in
                                (0..<8).map { ("photo", (dark ? 64 : 0) + scene * 8 + $0, $0) }
                            }
                        }
                        for (state, width, phase) in steps {
                            if photos {
                                let source = out.appendingPathComponent("source-\(width).png")
                                guard let image = NSImage(contentsOf: source) else {
                                    throw ReplayError(message: "Missing source for frame \(width)")
                                }
                                view.rootView = AnyView(PhotoChart(source: image) { effective = $0 })
                            } else {
                                let content = ThicknessChart(shifted: state == "shift", bare: state == "bare",
                                                             barWidth: width, phase: phase) {
                                    effective = $0
                                }
                                view.rootView = increased
                                    ? AnyView(content.environment(\._colorSchemeContrast, .increased))
                                    : AnyView(content)
                            }
                            try await Task.sleep(for: .milliseconds((moving || photos) && phase != 0 ? 120 : 600))
                            try ControlRecording.checkWindow(window, control: theme, phase: "before")
                            guard app.isActive else { throw ReplayError(message: "Inactive chart") }
                            let suffix = moving ? "-\(width)-\(phase)" : ""
                            let name = photos ? "swiftui-\(width).png" : theme + (increased ? "-contrast-" : "-") + state + suffix + ".png"
                            try await recorder.capture(to: out.appendingPathComponent(name))
                            try ControlRecording.checkWindow(window, control: theme, phase: "after")
                            details[name] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                                "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                                "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                                "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                                "effectiveContrast": effective == .increased ? "increased" : "standard",
                                "keyWindow": window.isKeyWindow]
                        }
                    }
                }
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
