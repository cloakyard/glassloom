import SwiftUI
#if os(macOS)
import AppKit
#else
import UIKit
#endif

// Run the same ScrollView on all three hosts. Geometry stays fixed while
// only the visibility and style modifiers change. Bit 0 pins a top bar,
// bit 1 a bottom bar. Column zero is the unmodified viewport control.
private let alternate = CommandLine.arguments.contains("--alternate")
private enum Phase: String, CaseIterable {
    case coldHidden, automatic, hidden, soft, hideSoft, hideTop, hideBottom, hard, hideHard, restored

    var style: ScrollEdgeEffectStyle? {
        switch self {
        case .soft, .hideSoft, .hideTop, .hideBottom: return .soft
        case .hard, .hideHard: return .hard
        default: return nil
        }
    }
    var hidden: Bool {
        switch self {
        case .coldHidden, .hidden, .hideSoft, .hideTop, .hideBottom, .hideHard: return true
        default: return false
        }
    }
    var edges: Edge.Set {
        switch self {
        case .hideTop: return .top
        case .hideBottom: return .bottom
        default: return .vertical
        }
    }
}

private final class Model: ObservableObject {
    @Published var phase = Phase.coldHidden
    var geometry = [String: [CGFloat]]()
    func mark(_ key: String, _ r: CGRect) {
        geometry[key] = [r.minX, r.minY, r.width, r.height]
    }
}

private struct Pane: View {
    @ObservedObject var model: Model
    let index: Int

    func bar(top: Bool) -> some View {
        Button {} label: { Image(systemName: top ? "arrow.up" : "arrow.down") }
            .buttonStyle(.glass).controlSize(.large)
            .frame(width: 88, height: (top ? 56 : 44) + (alternate ? 16 : 0))
            .onGeometryChange(for: CGRect.self) { $0.frame(in: .named("panes")) } action: {
                model.mark("\(index)" + (top ? "top" : "bottom"), $0)
            }
    }

    var body: some View {
        ScrollViewReader { reader in
            ScrollView(.vertical, showsIndicators: false) {
                VStack(spacing: 0) {
                    ForEach(0..<36, id: \.self) { i in
                        let even = (i / 4).isMultiple(of: 2)
                        let gray = alternate ? (even ? 0.8 : 0.2) : (even ? 0.25 : 0.75)
                        Color(.sRGB, red: gray, green: gray, blue: gray)
                            .frame(width: 88, height: 20)
                    }
                }
                .onGeometryChange(for: CGRect.self) { $0.frame(in: .named("panes")) } action: {
                    model.mark("\(index)content", $0)
                }
            }
            .scrollEdgeEffectStyle(model.phase.style, for: .vertical)
            .scrollEdgeEffectHidden(model.phase.hidden, for: model.phase.edges)
            .safeAreaBar(edge: .top, spacing: 0) { if index & 1 != 0 { bar(top: true) } }
            .safeAreaBar(edge: .bottom, spacing: 0) { if index & 2 != 0 { bar(top: false) } }
            .task {
                try? await Task.sleep(for: .milliseconds(200))
                reader.scrollTo(17, anchor: .center)
            }
        }.frame(width: 88, height: 320).clipped()
    }
}

private struct Study: View {
    @ObservedObject var model: Model
    var body: some View {
        HStack(spacing: 0) {
            ForEach(0..<4, id: \.self) { Pane(model: model, index: $0) }
        }
        .coordinateSpace(name: "panes")
        .onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { model.mark("bounds", $0) }
    }
}

#if os(macOS)
private class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum EdgeStudy {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let model = Model()
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 352, height: 320),
                                 styleMask: .borderless, backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let host = NSHostingView(rootView: Study(model: model))
        host.sizingOptions = []
        window.contentView = host
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let ws = NSWorkspace.shared
                let scale = window.backingScaleFactor
                for phase in Phase.allCases {
                    model.phase = phase
                    try await Task.sleep(for: .milliseconds(phase == .coldHidden ? 1300 : 850))
                    guard window.isKeyWindow && app.isActive else { throw ReplayError(message: "Inactive") }
                    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: scale)
                    try await recorder.capture(to: out.appendingPathComponent(phase.rawValue + ".png"))
                    let row: [String: Any] = ["frames": model.geometry, "scale": scale,
                        "dark": window.effectiveAppearance.bestMatch(from: [.darkAqua,.aqua]) == .darkAqua,
                        "reduced": ws.accessibilityDisplayShouldReduceTransparency,
                        "contrast": ws.accessibilityDisplayShouldIncreaseContrast,
                        "motion": ws.accessibilityDisplayShouldReduceMotion,
                        "os": ProcessInfo.processInfo.operatingSystemVersionString]
                    try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
                        .write(to: out.appendingPathComponent(phase.rawValue + ".json"), options: .atomic)
                }
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
#else
@main private struct EdgeStudy: App {
    @StateObject private var model = Model()
    var body: some Scene {
        WindowGroup {
            Study(model: model)
                .frame(maxWidth: .infinity, maxHeight: .infinity).ignoresSafeArea()
                .task {
                    do { try await record() } catch { print(error) }
                }
        }
    }

    @MainActor private func record() async throws {
        let out = URL.documentsDirectory
        for phase in Phase.allCases {
            model.phase = phase
            try await Task.sleep(for: .milliseconds(phase == .coldHidden ? 1300 : 850))
            guard let window = (UIApplication.shared.connectedScenes.first as? UIWindowScene)?.keyWindow else { return }
            let row: [String: Any] = ["frames": model.geometry, "scale": window.traitCollection.displayScale,
                "dark": window.traitCollection.userInterfaceStyle == .dark,
                "reduced": UIAccessibility.isReduceTransparencyEnabled,
                "contrast": UIAccessibility.isDarkerSystemColorsEnabled,
                "motion": UIAccessibility.isReduceMotionEnabled,
                "os": ProcessInfo.processInfo.operatingSystemVersionString]
            try JSONSerialization.data(withJSONObject: row, options: [.sortedKeys])
                .write(to: out.appendingPathComponent(phase.rawValue + ".json"), options: .atomic)
            let ack = out.appendingPathComponent(phase.rawValue + ".done")
            while !FileManager.default.fileExists(atPath: ack.path) {
                try await Task.sleep(for: .milliseconds(30))
            }
        }
    }
}
#endif
