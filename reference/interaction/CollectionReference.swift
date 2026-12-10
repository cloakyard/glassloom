import AppKit
import SwiftUI

private let stages = ["initial", "center", "end", "leading", "restored"]

private final class Position: ObservableObject {
    @Published var stage = "initial"
    var hits = [String]()
}

// Every item has a distinct sRGB triplet, including the partially clipped ones.
private func swatch(_ index: Int) -> Color {
    let value = (index * 397) % 1331
    func channel(_ n: Int) -> Double { Double(24 + n % 11 * 20) / 255 }
    return Color(.sRGB, red: channel(value), green: channel(value / 11), blue: channel(value / 121))
}

private struct Strip: View {
    @ObservedObject var position: Position
    let horizontal: Bool
    let grid: Bool
    let name: String
    private var tracks: [GridItem] { Array(repeating: GridItem(.fixed(40), spacing: 8), count: 3) }
    private var cells: some View {
        ForEach(0..<1250, id: \.self) { i in
            swatch(i).frame(width: 40, height: 40)
                .onTapGesture { position.hits.append("\(name) \(i)") }
        }
    }
    var body: some View {
        ScrollViewReader { reader in
            ScrollView(horizontal ? .horizontal : .vertical, showsIndicators: false) {
                if horizontal {
                    if grid { LazyHGrid(rows: tracks, spacing: 8) { cells } }
                    else { LazyHStack(spacing: 8) { cells } }
                } else {
                    if grid { LazyVGrid(columns: tracks, spacing: 8) { cells } }
                    else { LazyVStack(spacing: 8) { cells } }
                }
            }
            .onChange(of: position.stage) { _, stage in
                switch stage {
                case "center": reader.scrollTo(61, anchor: .center)
                case "end": reader.scrollTo(1249, anchor: .bottomTrailing)
                case "leading": reader.scrollTo(12, anchor: .topLeading)
                default: reader.scrollTo(0, anchor: .topLeading)
                }
            }
        }
        .frame(width: horizontal ? 256 : (grid ? 136 : 40),
               height: horizontal ? (grid ? 136 : 40) : 256)
    }
}

private struct CollectionStudy: View {
    @ObservedObject var position: Position
    @Environment(\.colorScheme) var scheme
    var body: some View {
        ZStack(alignment: .topLeading) {
            (scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
            Strip(position: position, horizontal: false, grid: false, name: "v").offset(x: 24, y: 36)
            Strip(position: position, horizontal: false, grid: true, name: "vg").offset(x: 84, y: 36)
            Strip(position: position, horizontal: true, grid: false, name: "h").offset(x: 244, y: 36)
            Strip(position: position, horizontal: true, grid: true, name: "hg").offset(x: 244, y: 92)
            Grid(horizontalSpacing: 8, verticalSpacing: 8) {
                GridRow {
                    ForEach(1...3, id: \.self) { i in swatch(i).frame(width: 80, height: 28) }
                }
                GridRow {
                    swatch(4).frame(height: 28).gridCellColumns(2)
                    swatch(5).frame(width: 80, height: 28)
                }
            }.frame(width: 256, height: 64).offset(x: 244, y: 244)
        }.frame(width: 520, height: 352)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum CollectionReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let position = Position()
        let view = NSHostingView(rootView: CollectionStudy(position: position))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in stages {
                    position.stage = name
                    try await Task.sleep(for: .milliseconds(600))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive collection reference") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    for (x, y): (CGFloat, CGFloat) in [(44,164), (152,164), (372,56), (372,160)] {
                        recorder.mouse(.leftMouseDown, x, y)
                        try await Task.sleep(for: .milliseconds(40))
                        recorder.mouse(.leftMouseUp, x, y)
                        try await Task.sleep(for: .milliseconds(80))
                    }
                }
                // Deliver pixel events to the actual hit-tested AppKit descendants.
                for delta: Int32 in [-48, 48] {
                    for (x, y, horizontal): (CGFloat, CGFloat, Bool) in [(152,164,false), (372,160,true)] {
                        let pt = NSPoint(x: x, y: recorder.height - y)
                        guard let wheel = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 2,
                                wheel1: horizontal ? 0 : delta, wheel2: horizontal ? delta : 0, wheel3: 0),
                              let target = view.hitTest(pt) else { throw ReplayError(message: "Missing wheel target") }
                        wheel.location = NSPoint(x: pt.x, y: NSScreen.screens[0].frame.maxY - pt.y)
                        guard let event = NSEvent(cgEvent: wheel), event.hasPreciseScrollingDeltas,
                            event.locationInWindow == pt else { throw ReplayError(message: "Invalid wheel event") }
                        target.scrollWheel(with: event)
                    }
                    try await Task.sleep(for: .milliseconds(600))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive wheel reference") }
                    try await recorder.capture(to: out.appendingPathComponent(delta < 0 ? "wheel.png" : "reverse.png"))
                }
                try (position.hits.joined(separator: "\n") + "\n").write(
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
