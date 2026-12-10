import SwiftUI
import AppKit

private final class StateModel: ObservableObject {
    var actions: Int32 = 0
    var reduced: Int32 = -1
    let material = ProcessInfo.processInfo.environment["GLASS_BUTTON_MATERIAL"]
    let variants = ProcessInfo.processInfo.environment["GLASS_BUTTON_VARIANTS"] == "1"
    let sizes = ProcessInfo.processInfo.environment["GLASS_BUTTON_SIZES"] == "1"
    @Published var target: Int?
    var current: Int?
    @Published var focus = false
    @Published var disabled = false
    @Published var alternate = false
    @Published var detail: Int?
    @Published var scrollOffset: CGFloat?
    let photos = ProcessInfo.processInfo.environment["GLASS_BUTTON_DETAIL"] == "1"
        ? ["coffee", "rocket", "chelsea", "astronaut", "camera", "brick", "stripes"].map { NSImage(contentsOfFile: "reference/groups/" + $0 + ".png")! } : []
    @Published var tone: Color?
    @Published var disableAll = false
    @Published var removed = false
    @Published var hiddenStops = Set<Int>()
}

// A transparent input strip between the rows of SwiftUI buttons. Its
// NSView receives the same precise wheel and drag events as GPUI's view.
private struct InputStrip: NSViewRepresentable {
    let model: StateModel
    final class Sink: NSView {
        var model: StateModel!
        private var anchor: CGFloat?
        override func mouseDown(with event: NSEvent) { anchor = event.locationInWindow.x }
        override func mouseUp(with event: NSEvent) { anchor = nil }
        override func mouseDragged(with event: NSEvent) {
            guard let anchor else { return }
            let offset = anchor - event.locationInWindow.x
            probeButtonInput(1, Int32(offset))
            model.scrollOffset = offset
        }
        override func scrollWheel(with event: NSEvent) {
            guard event.hasPreciseScrollingDeltas else { return }
            let offset = (model.scrollOffset ?? 0) + event.scrollingDeltaX
            probeButtonInput(2, Int32(offset))
            model.scrollOffset = offset
        }
    }
    func makeNSView(context: Context) -> Sink {
        let sink = Sink()
        setButtonInputView(sink)
        return sink
    }
    func updateNSView(_ view: Sink, context: Context) { view.model = model }
}

private extension View {
    @ViewBuilder func specimenStyle(_ style: GlassButtonStyle) -> some View {
        if ProcessInfo.processInfo.environment["GLASS_BUTTON_PROMINENT"] == "1" {
            self.buttonStyle(.glassProminent)
        } else {
            self.buttonStyle(style)
        }
    }
}

private struct LinkSpecimen: View {
    @ObservedObject var model: StateModel
    @Environment(\.colorScheme) var scheme
    @FocusState var focused: Bool
    var marker: some View {
        Circle().fill(Color(red: 0.95, green: 0.36, blue: 0.18)).frame(width: 14, height: 14)
    }
    var body: some View {
        ZStack {
            if scheme == .dark { Color(red: 0.12, green: 0.13, blue: 0.15) }
            else { Color(red: 0.96, green: 0.96, blue: 0.97) }
            Link("Field notes", destination: URL(string: model.alternate ? "https://example.invalid/second?view=map#top" : "https://example.invalid/notes")!)
                .focused($focused)
                .environment(\.openURL, OpenURLAction { url in
                    switch url.absoluteString {
                    case "https://example.invalid/notes": model.actions += 1
                    case "https://example.invalid/second?view=map#top": model.actions += 100
                    default: model.actions = -10000
                    }
                    return .handled
                })
                .disabled(model.disableAll).offset(y: -120)
            Label { Text("Bookmarks") } icon: { marker }
                .labelStyle(.titleAndIcon).offset(y: -50)
            Label { Text("Downloads") } icon: { marker }
                .labelStyle(.titleOnly).offset(y: 20)
            Label { Text("Favorites") } icon: { marker }
                .labelStyle(.iconOnly).offset(y: 90)
        }
        .font(.system(size: 13))
        .onChange(of: focused) { _, value in model.current = value ? 0 : nil }
        .onChange(of: model.target) { _, value in focused = value == 0 }
    }
}

private struct Specimen: View {
    @ObservedObject var model: StateModel
    @Environment(\.accessibilityReduceTransparency) private var reduced
    private var style: GlassButtonStyle {
        if #available(macOS 26.1, *), let material = model.material {
            return .glass(material == "clear" ? .clear : .regular)
        }
        return .glass
    }
    @FocusState var focused: Bool
    @FocusState var selected: Int?
    let sizes: [ControlSize] = [.mini, .small, .regular, .large, .extraLarge]
    var body: some View {
        let _ = model.scrollOffset.map { probeButtonRendered(Int32($0)) }
        ZStack {
            model.tone ?? (model.alternate ? Color(red: 0.64, green: 0.38, blue: 0.48) : Color(red: 0.22, green: 0.56, blue: 0.64))
            if let sample = model.detail {
                let offset = model.scrollOffset ?? CGFloat([0, 17, 43, 17, 0][sample % 5])
                ZStack(alignment: .topLeading) {
                    Color.clear
                    if sample < 20 || model.scrollOffset != nil {
                        let photo = model.photos[sample / 10]
                        Image(nsImage: photo).resizable().interpolation(.low)
                            .frame(width: CGFloat(photo.representations[0].pixelsWide), height: CGFloat(photo.representations[0].pixelsHigh))
                            .offset(x: (sample < 20 ? -80 : 0) - offset, y: sample < 20 ? -30 : 0)
                    } else {
                        ForEach(0..<21, id: \.self) { i in
                            Rectangle().fill(i % 2 == 0 ? Color.white : Color.black)
                                .frame(width: CGFloat(1 << (i % 3)), height: 340)
                                .offset(x: CGFloat(i * 21) - offset)
                        }
                    }
                }.frame(width: 360, height: 340, alignment: .topLeading).clipped()
            }
            if model.variants {
                Group {
                    Button("Browse") { model.actions += 1 }
                        .buttonStyle(.bordered).focused($selected, equals: 0).offset(y: -120)
                    Button("Details") { model.actions += 2 }
                        .buttonStyle(.plain).focused($selected, equals: 1).offset(y: -40)
                    Button("Remove", role: .destructive) { model.actions += 4 }
                        .buttonStyle(.glass).focused($selected, equals: 2).offset(y: 40)
                    Button("Save") { model.actions += 8 }
                        .buttonStyle(.glass).keyboardShortcut(.defaultAction)
                        .focused($selected, equals: 3).offset(y: 120)
                }
                .controlSize(.large)
                .disabled(model.disableAll)
            } else if model.sizes {
                ForEach(0..<10, id: \.self) { i in
                    if !model.hiddenStops.contains(i) && (i != 4 || !model.removed) {
                        Button(i % 2 == 0 ? "Route" : "Soundings") { model.actions += 1 << i }
                            .specimenStyle(.glass)
                            .controlSize(sizes[i / 2])
                            .disabled(model.disableAll || (i == 4 && model.disabled))
                            .focused($selected, equals: i)
                            .offset(x: i % 2 == 0 ? -90 : 90, y: CGFloat(i / 2 - 2) * 62)
                    }
                }
            } else if !model.removed {
                Button("Soundings") { model.actions += 1 }
                    .specimenStyle(style).controlSize(.large).focused($focused)
                    .disabled(model.disabled).offset(y: -80)
            }
        }
        .overlay {
            if ["input", "stripes"].contains(ProcessInfo.processInfo.environment["GLASS_BUTTON_SCROLL"] ?? "") {
                InputStrip(model: model).frame(width: 170, height: 14).offset(y: -33)
            }
        }
        .onChange(of: reduced, initial: true) { _, value in model.reduced = value ? 1 : 0 }
        .onChange(of: model.target) { _, value in selected = value }
        .onChange(of: selected) { _, value in model.current = value }
        .onChange(of: model.focus) { _, value in focused = value }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum ButtonReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = StateModel()
        let window = FixtureWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        if ProcessInfo.processInfo.environment["GLASS_BUTTON_LINKS"] == "1" {
            window.contentView = NSHostingView(rootView: LinkSpecimen(model: model))
        } else {
            window.contentView = NSHostingView(rootView: Specimen(model: model))
        }
        window.title = "SwiftUI glass button"
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startButtonReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 10...19: model.target = Int(op - 10)
            case 6: return Int32(model.current ?? -1)
            case 8: return model.reduced
            case 1:
                model.focus = true
                window.makeFirstResponder(window.contentView)

            case 2: model.disabled = true
            case 3: model.disabled = false; model.alternate = true
            case 4: model.removed = true
            case 5:
                model.disabled = false
                model.removed = false
                model.hiddenStops = []
            case 20: model.hiddenStops = [4, 5]
            case 21: model.hiddenStops = [8, 9, 0]
            case 22:
                model.hiddenStops = [4, 5]
                model.target = 2
            case 23: model.hiddenStops = Set(0..<10)
            case 70: model.objectWillChange.send()
            case 100...799:
                model.detail = Int(op / 100 - 1) * 10
                model.scrollOffset = CGFloat(op % 100)
                model.disableAll = true
            case 40...69:
                model.detail = Int(op - 40)
                model.disableAll = op % 10 >= 5
            case 30...37, 80...86:
                let colors = [0x388fa3, 0x252830, 0xeee7d6, 0xa3617a, 0x858585, 0xd59f36, 0x4261c7]
                let rgb = colors[op >= 80 ? Int(op - 80) : Int(op - 30) / 2]
                model.tone = Color(red: Double(rgb >> 16) / 255, green: Double(rgb >> 8 & 255) / 255,
                                   blue: Double(rgb & 255) / 255)
                model.disableAll = op < 80 && op % 2 == 1
                if op == 36 { model.alternate = true }
            default: break
            }
            return model.actions
        }
        app.run()
    }
}
