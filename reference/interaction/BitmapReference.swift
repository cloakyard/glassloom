import AppKit
import SwiftUI

private struct BitmapStudy: View {
    let state: String
    let bitmap: CGImage
    @Environment(\.colorScheme) var scheme
    var anchor: Alignment {
        state == "start" ? .topLeading : state == "end" ? .bottomTrailing : .center
    }
    func color(_ hex: Int) -> Color {
        Color(.sRGB, red: Double(hex >> 16)/255, green: Double((hex >> 8) & 255)/255,
              blue: Double(hex & 255)/255)
    }
    func image(_ scale: CGFloat = 1) -> Image { Image(decorative: bitmap, scale: scale) }
    @ViewBuilder var lens: some View {
        let face = Color.clear.frame(width: 72, height: 32)
        switch state {
        case "clear": face.glassEffect(.clear, in: .capsule)
        case "glass", "return": face.glassEffect(.regular, in: .capsule)
        case "frosted":
            face.background { Capsule().fill(.thickMaterial).opacity(0.7) }
                .glassEffect(.regular, in: .capsule)
        default: EmptyView()
        }
    }
    @ViewBuilder func slot<V: View>(_ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat,
                                    @ViewBuilder content: () -> V) -> some View {
        let tile = content().frame(width: width, height: height, alignment: anchor)
            .background(color(scheme == .dark ? 0x303847 : 0xd7dce4))
        Group {
            if state == "overflow" { tile } else { tile.clipped() }
        }.offset(x: x, y: y)
    }
    var body: some View {
        let ink = color(scheme == .dark ? 0xf0b559 : 0x8946bd)
        ZStack(alignment: .topLeading) {
            color(scheme == .dark ? 0x192336 : 0xeef1f8)
            slot(24, 28, 152, 80) { image() }
            slot(204, 28, 152, 80) { image(2) }
            slot(384, 28, 152, 80) { image().resizable() }
            slot(24, 136, 152, 72) { image().resizable().scaledToFit() }
            slot(232, 124, 96, 96) { image().resizable().scaledToFill() }
            slot(384, 136, 152, 72) { image().resizable().scaledToFill() }
            slot(24, 268, 152, 64) { image().renderingMode(.template).resizable().foregroundStyle(ink) }
            slot(204, 268, 152, 64) { image().renderingMode(.template).resizable().foregroundStyle(ink.opacity(0.5)) }
            slot(384, 268, 152, 64) {
                image().resizable().overlay {
                    lens
                }
            }
        }.frame(width: 560, height: 360)
    }
}

private struct RefractionChart: View {
    let state: String
    let bitmap: CGImage

    @ViewBuilder func lens(_ width: CGFloat, _ height: CGFloat) -> some View {
        let face = Color.clear.frame(width: width, height: height)
        switch state {
        case "mask": Capsule().fill(.white).frame(width: width, height: height)
        case "clear", "return": face.glassEffect(.clear, in: .capsule)
        case "regular": face.glassEffect(.regular, in: .capsule)
        case "frosted":
            face.background { Capsule().fill(.thickMaterial).opacity(0.7) }
                .glassEffect(.regular, in: .capsule)
        default: EmptyView()
        }
    }

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.black
            ForEach(0..<3) { row in
                let y = CGFloat(60 + 120 * row)
                if state != "mask" {
                    Image(decorative: bitmap, scale: 1).resizable()
                        .frame(width: 560, height: 120).position(x: 280, y: y)
                }
                ForEach(0..<3) { column in
                    lens([72, 104, 140][row], [32, 48, 64][row])
                        .position(x: CGFloat(96 + 184 * column), y: y)
                }
            }
        }.frame(width: 560, height: 360)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum BitmapReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 560, height: 360),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let data = try! Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[3]))
        let chart = CommandLine.arguments.contains("--clear-chart")
        let (width, height) = chart ? (140, 30) : (64, 40)
        precondition(data.count == width * height * 4)
        let bitmap = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                             bytesPerRow: width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                             bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.last.rawValue),
                             provider: CGDataProvider(data: data as CFData)!, decode: nil,
                             shouldInterpolate: true, intent: .defaultIntent)!
        @ViewBuilder func content(_ state: String) -> some View {
            if chart { RefractionChart(state: state, bitmap: bitmap) }
            else { BitmapStudy(state: state, bitmap: bitmap) }
        }
        let view = NSHostingView(rootView: content("center"))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if CommandLine.arguments.contains("--inspect-accessibility") {
            app.run()
            return
        }
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                if chart && CommandLine.arguments.contains("--first-draw") {
                    try await recordFirstClear(window, out) { state in view.rootView = content(state) }
                    exit(0)
                }
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                let states = chart ? ["bare", "mask", "clear", "regular", "frosted", "return"] : CommandLine.arguments.contains("--strength")
                    ? ["clear", "glass", "frosted", "return"]
                    : ["center", "start", "end", "overflow", "glass", "restored"]
                for name in states {
                    view.rootView = content(name)
                    try await Task.sleep(for: .milliseconds(400))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive bitmap study") }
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
