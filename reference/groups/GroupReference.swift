import AppKit
import SwiftUI

private final class Model: ObservableObject {
    var systemReduceMotion: Bool?
    var finish = "regular"
    @Published var gap: CGFloat = 48
    @Published var secondGap: CGFloat?
    @Published var bare = true
    @Published var stripeWidth: CGFloat = 0
    @Published var stripeOffset: CGFloat = 0
    @Published var artwork: NSImage?
    @Published var live = false
    @Published var lineBackground: String?
    var lines = [String]()
    @Published var layers = [0]
    @Published var layerGap: CGFloat = 8
    var wrapStripes = false
    @Published var varied = false

    func color(_ index: Int) -> Color {
        let palette = [0x24324b, 0xf2ede0, 0x158f81, 0xb495d9, 0x953855, 0x60c9e7, 0xf7cd5b, 0x46444a]
        if varied {
            // The wrapping pattern starts two bands before the visible lane.
            let rgb = palette[(index + palette.count - 2) % palette.count]
            return Color(red: Double(rgb >> 16) / 255, green: Double((rgb >> 8) & 255) / 255,
                         blue: Double(rgb & 255) / 255)
        }
        return index.isMultiple(of: 2) ? Color(red: 0.95, green: 0.62, blue: 0.15) :
            Color(red: 0.18, green: 0.33, blue: 0.55)
    }
    let tools: [String]
    var actions: [Int]

    init(trio: Bool) {
        tools = trio ? ["Decrease", "Reset", "Increase"] : ["Decrease", "Increase"]
        actions = Array(repeating: 0, count: tools.count)
    }
}

private struct Specimen: View {
    @ObservedObject var model: Model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let dark: Bool
    let vertical: Bool
    let mixed: Bool

    @ViewBuilder private func tool(_ index: Int, diameter: CGFloat) -> some View {
        let button = Button {
            model.actions[index] += 1
        } label: {
            ZStack {
                Rectangle().fill(.white).frame(width: 8, height: model.tools[index] == "Reset" ? 8 : 4)
                if model.tools[index] == "Increase" { Rectangle().fill(.white).frame(width: 4, height: 8) }
            }
            .frame(width: diameter, height: diameter).contentShape(Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(model.tools[index])
        if model.finish == "frosted" {
            // Same composition as SwiftUIGlass.swift, within each circular control.
            button.background { Circle().fill(.thickMaterial).opacity(0.7) }
                .glassEffect(.regular, in: Circle())
        } else {
            button.glassEffect(model.finish == "clear" ? .clear : .regular, in: Circle())
        }
    }

    // Each pair has its own GlassEffectContainer. Preserve layer identity across order changes.
    private func content() -> some View {
        ZStack {
            if let background = model.lineBackground {
                let slate = background == "slate"
                Color(red: slate ? 53/255 : 231/255, green: slate ? 79/255 : 199/255,
                      blue: slate ? 122/255 : 151/255)
                Rectangle().fill(Color(red: slate ? 244/255 : 39/255, green: slate ? 223/255 : 59/255,
                                       blue: slate ? 144/255 : 96/255))
                    .frame(width: model.stripeWidth)
            } else if model.live {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(model.lines, id: \.self) { line in
                        Text(verbatim: line).font(.custom("Menlo", fixedSize: 14))
                            .frame(width: 280, height: 20, alignment: .leading)
                    }
                }
                .foregroundStyle(Color(white: dark ? 0.94 : 0.11))
                .frame(width: 300, height: 200)
                .background(Color(white: dark ? 0.11 : 0.97))
                .offset(y: 72 - model.stripeOffset)
            } else if let image = model.artwork {
                // A PNG's point size can include DPI metadata. Use one source pixel per device pixel.
                let bitmap = image.representations[0]
                let w = CGFloat(bitmap.pixelsWide) / 2
                let h = CGFloat(bitmap.pixelsHigh) / 2
                Image(nsImage: image).resizable().interpolation(.none)
                    .frame(width: w, height: h)
                    .offset(x: floor(160 - w/2) + w/2 - 160,
                            y: floor(232 - h/2) + h/2 - 160 - model.stripeOffset)
            }
            ForEach(model.layers, id: \.self) { side in
                GlassEffectContainer(spacing: 32) {
                    HStack(spacing: model.layerGap) {
                        tool(0, diameter: 44)
                        tool(1, diameter: 44)
                    }
                }.offset(x: CGFloat(side * 36), y: CGFloat(40 + side * 8))
            }
            if !model.layers.contains(0) {
                Rectangle().fill(Color(red: 0.2, green: 0.8, blue: 0.6))
                    .frame(width: 4, height: 4).offset(y: 40)
            }
        }.frame(width: 320, height: 320).clipped()
    }

    var body: some View {
        return Group {
            if model.lineBackground != nil || model.live || model.artwork != nil {
                content()
            } else {
                toolbar
            }
        }
        .environment(\.colorScheme, dark ? .dark : .light)
        .onChange(of: reduceMotion, initial: true) { _, value in
            model.systemReduceMotion = value
        }
    }

    private var toolbar: some View {
        let lanes = vertical ? AnyLayout(HStackLayout(spacing: 0)) : AnyLayout(VStackLayout(spacing: 0))
        let stripes = vertical ? AnyLayout(VStackLayout(spacing: 0)) : AnyLayout(HStackLayout(spacing: 0))
        let uniform = model.secondGap == nil ? model.gap : 0
        let buttons = vertical ? AnyLayout(VStackLayout(spacing: uniform)) : AnyLayout(HStackLayout(spacing: uniform))
        return lanes {
            ForEach(0..<4) { row in
                let diameter: CGFloat = row == 3 ? 60 : 44
                let sizes: [[CGFloat]] = [[44,44,44], [36,60,44], [60,36,52], [52,40,64]]
                let spacing: CGFloat = mixed ? 32 : [0,16,32,32][row]
                ZStack {
                    // A deeper teal keeps the dark face distinguishable from its backdrop.
                    if row == 3 {
                        Color(red: 0.64, green: 0.38, blue: 0.48)
                    } else if mixed {
                        Color(red: 0.12, green: 0.35, blue: 0.42)
                    } else {
                        Color(red: 0.22, green: 0.56, blue: 0.64)
                    }
                    if model.stripeWidth > 0 {
                        let count = Int(320 / model.stripeWidth) + (model.wrapStripes ? 4 : 0)
                        stripes {
                            ForEach(0..<count, id: \.self) { i in
                                Rectangle().fill(model.color(i))
                                    .frame(width: vertical ? nil : model.stripeWidth, height: vertical ? model.stripeWidth : nil)
                            }
                        }.offset(x: vertical ? 0 : model.stripeOffset, y: vertical ? model.stripeOffset : 0)
                    }
                    if !model.bare {
                        GlassEffectContainer(spacing: spacing) {
                            buttons {
                                ForEach(model.tools.indices, id: \.self) { index in
                                    let d = mixed ? sizes[row][index] : diameter
                                    if let second = model.secondGap {
                                        tool(index, diameter: d)
                                            .padding(vertical ? .top : .leading, [0, model.gap, second][index])
                                    } else {
                                        tool(index, diameter: d)
                                    }
                                }
                            }
                        }
                    }
                }
                .frame(width: vertical ? 80 : 320, height: vertical ? 320 : 80).clipped()
            }
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum GroupReference {
    @MainActor static func main() {
        let args = CommandLine.arguments
        let directory = URL(fileURLWithPath: args[1])
        let dark = args[2] == "dark"
        let lines = args.contains("--lines")
        let sweep = args.contains("--layer-sweep")
        let field = sweep || args.contains("--field")
        let settle = args[3] == "--settle"
        let live = settle || args[3] == "--live-text"
        let layers = args.contains("--layers") || field || lines
        let page = args[3] == "--text"
        let sample = args[3] == "--sample"
        let scrolling = sample || live || page || args[3] == "--photo" || args[3] == "--scroll"
        let motion = scrolling || args[3] == "--motion"
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let texture = args.contains("--texture") || args.contains("--texture-vertical")
        let vertical = args.contains("--vertical") || args.contains("--uneven-vertical") || args.contains("--texture-vertical")
        let mixed = texture || vertical || args.contains("--mixed") || args.contains("--uneven")
        let trio = mixed || args.contains("--three")
        let model = Model(trio: trio)
        var photos = [String: NSImage]()
        if sample {
            precondition(args.count == 6 && ["clear", "regular", "frosted"].contains(args[5]))
            model.finish = args[5]
            model.artwork = NSImage(contentsOfFile: args[4])!
            let bitmap = model.artwork!.representations[0]
            precondition(bitmap.pixelsWide == 600 && bitmap.pixelsHigh == 400)
        } else if lines {
            model.lineBackground = "slate"
        } else if field || live {
            model.live = true
            model.lines = try! String(contentsOfFile: "reference/groups/live.txt", encoding: .utf8)
                .split(separator: "\n").map(String.init)
            if field {
                if sweep {
                    photos["text"] = NSImage(contentsOfFile: "reference/groups/page-" + args[2] + ".png")!
                }
                for file in ["coffee.png", "chelsea.png", "rocket.png"] {
                    photos[String(file.split(separator: ".")[0])] = NSImage(contentsOfFile: "reference/groups/" + file)!
                }
            }
        } else if layers || page || args[3] == "--photo" {
            let name = page ? "page-" + args[2] : "coffee"
            model.artwork = NSImage(contentsOfFile: "reference/groups/" + name + ".png")!
        }
        model.wrapStripes = texture || scrolling
        if motion {
            model.gap = scrolling ? 8 : 32
            model.stripeWidth = scrolling ? 16 : 0
            model.bare = false
        }
        let margin: CGFloat = trio ? 64 : 0
        let width = 320 + 2 * margin
        let window = FixtureWindow(contentRect: NSRect(x: 0, y: 0, width: width, height: 320),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Specimen(model: model, dark: dark, vertical: vertical, mixed: mixed).frame(width: width))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if motion {
            startGroupMotion(window: window, directory: directory, scrolling: scrolling, settle: settle,
                             sample: sample ? model.finish : nil, preference: { model.systemReduceMotion }) { gap in
                if scrolling {
                    model.stripeOffset = CGFloat(model.artwork == nil && !model.live ? gap % 32 : gap)
                    return
                }
                let reduced = model.systemReduceMotion == true || appReducedMotion
                withAnimation(reduced ? nil : .smooth(duration: 0.35)) { model.gap = CGFloat(gap) }
            }
            app.run()
            return
        }
        let cases = try! String(contentsOfFile: args[3], encoding: .utf8).split(separator: "\n").dropFirst()
        Task { @MainActor in
            do {
                try await Task.sleep(for: .milliseconds(700))
                let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                var clicks = [[Int]]()
                let uneven = args.contains("--uneven") || args.contains("--uneven-vertical")
                let layout = uneven ? "uneven" : mixed ? "mixed" : trio ? "trio" : "pair"
                let pointerFile = URL(fileURLWithPath: args[3]).deletingLastPathComponent().appendingPathComponent("pointers.csv")
                let pointers = try String(contentsOf: pointerFile, encoding: .utf8).split(separator: "\n").dropFirst()
                    .map { $0.split(separator: ",") }.filter { $0[0] == layout }
                for entry in cases {
                    let fields = entry.split(separator: ",")
                    let name = String(fields[0])
                    if lines {
                        model.lineBackground = String(name.split(separator: "-")[0])
                        model.stripeWidth = CGFloat(Int(fields[1])!)
                    } else if field {
                        let scene = String(name.split(separator: "-")[0])
                        if sweep { model.layerGap = CGFloat(Int(fields[2])!) }
                        model.artwork = photos[scene]
                        model.live = scene == "live"
                        model.stripeOffset = CGFloat(Int(fields[1])!)
                    } else {
                        model.gap = CGFloat(Int(fields[1])!)
                        let stripe = Int(fields[2])!
                        model.varied = texture && fields[5] == "varied"
                        model.stripeWidth = texture ? CGFloat(stripe) : (stripe == 0 ? 0 : 16)
                        model.stripeOffset = texture ? CGFloat(Int(fields[4])!) : (stripe == 2 ? 8 : 0)
                        model.secondGap = fields.count >= 4 ? CGFloat(Int(fields[3])!) : nil
                    }
                    if layers {
                        if !field && !lines { model.stripeOffset = CGFloat(Int(fields[4])!) }
                        model.layers = name.split(separator: "-").compactMap { ["left": -1, "right": 1][$0.description] }
                    }
                    model.bare = name == "backdrop"
                    try await Task.sleep(for: .milliseconds(texture || field || lines ? 180 : 360))
                    guard window.isKeyWindow else { throw ReplayError(message: "Glass group fixture lost focus") }
                    try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
                    for probe in pointers where probe[1] == name {
                        let cross = CGFloat(Int(probe[2])!)
                        let path = probe[3].split(separator: " ").map { CGFloat(Int($0)!) }
                        func send(_ event: NSEvent.EventType, _ position: CGFloat) {
                            let x = (vertical ? cross : position) + margin
                            recording.mouse(event, x, vertical ? position : cross)
                        }
                        send(.leftMouseDown, path[0])
                        for position in path.dropFirst() {
                            try await Task.sleep(for: .milliseconds(80))
                            send(.leftMouseDragged, position)
                        }
                        try await Task.sleep(for: .milliseconds(80))
                        send(.leftMouseUp, path.last!)
                        try await Task.sleep(for: .milliseconds(100))
                        clicks.append(model.actions)
                    }
                }
                let ws = NSWorkspace.shared
                let receipt: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "dark": dark, "key": window.isKeyWindow, "actions": clicks,
                    "reduceMotion":ws.accessibilityDisplayShouldReduceMotion,
                    "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast]
                try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted,.sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
                app.terminate(nil)
            } catch { FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8)); exit(1) }
        }
        app.run()
    }
}
