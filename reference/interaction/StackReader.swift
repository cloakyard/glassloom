import AppKit
import SwiftUI

private func key(_ i: Int) -> String { "row / [\(i)] #水" }
private func extent(_ i: Int) -> CGFloat { [48, 72, 56, 80][i % 4] }

private final class Script: ObservableObject {
    @Published var stage = "first"
    var hits = [String]()
    var travel = [[Double]]()
    var start = 0.0
}

private struct Strip: View {
    @ObservedObject var script: Script
    let horizontal: Bool
    let edit: Bool
    @State private var name = ""
    @State private var city = ""
    private var cells: some View {
        ForEach(0..<16, id: \.self) { i in
            Group {
                if edit && (i == 1 || i == 2) {
                    TextField(i == 1 ? "Name" : "City", text: i == 1 ? $name : $city)
                        .textFieldStyle(.roundedBorder)
                } else {
                    Color(.sRGB, red: Double(32 + 12*i)/255, green: 120/255, blue: Double(220 - 11*i)/255)
                        .onTapGesture { script.hits.append("\(horizontal ? "h" : "v") \(i)") }
                }
            }.frame(width: horizontal ? extent(i) : 96, height: horizontal ? 96 : extent(i))
                .id(key(i))
        }
    }
    var body: some View {
        ScrollViewReader { proxy in
            ScrollView(horizontal ? .horizontal : .vertical, showsIndicators: false) {
                if horizontal {
                    LazyHStack(spacing: 8) { cells }
                } else {
                    LazyVStack(spacing: 8) { cells }
                }
            }
            .frame(width: horizontal ? 240 : 96, height: horizontal ? 96 : 240)
            .onScrollGeometryChange(for: CGFloat.self, of: { geometry in
                horizontal ? geometry.contentOffset.x : geometry.contentOffset.y
            }) { _, offset in
                let time = (ProcessInfo.processInfo.systemUptime - script.start) * 1000
                if script.stage == "animated" { script.travel.append([horizontal ? 1 : 0, time, offset]) }
            }
            .onChange(of: script.stage) { _, stage in
                switch stage {
                case "animated":
                    withAnimation(.smooth(duration: 0.35)) { proxy.scrollTo(key(5), anchor: .center) }
                case "end": proxy.scrollTo(key(15), anchor: .bottomTrailing)
                case "start": proxy.scrollTo(key(10), anchor: .topLeading)
                case "nearest": proxy.scrollTo(key(8))
                case "missing": proxy.scrollTo(key(99))
                default: proxy.scrollTo(key(0), anchor: .topLeading)
                }
            }
        }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@available(macOS 27, *)
@main private enum Study {
    @MainActor static func main() {
        let app = NSApplication.shared
        let script = Script()
        let mode = CommandLine.arguments[1]
        let edit = mode == "horizontal" || mode == "vertical"
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 344, height: 240),
            styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: mode == "dark" ? .darkAqua : .aqua)
        if edit {
            window.contentView = NSHostingView(rootView: Strip(script: script, horizontal: mode == "horizontal", edit: true)
                .frame(width: 344, height: 240, alignment: .topLeading))
        } else {
            let body = HStack(alignment: .top, spacing: 8) {
                Strip(script: script, horizontal: false, edit: false)
                Strip(script: script, horizontal: true, edit: false)
            }.background(Color(.sRGB, white: mode == "dark" ? 30/255 : 242/255, opacity: 1))
            window.contentView = NSHostingView(rootView: body)
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if !edit {
            Task { @MainActor in
                do {
                    let out = URL(fileURLWithPath: CommandLine.arguments[2])
                    try await Task.sleep(for: .milliseconds(450))
                    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                    for stage in ["first","animated","end","start","nearest","missing","restored"] {
                        script.start = ProcessInfo.processInfo.systemUptime
                        script.stage = stage
                        try await Task.sleep(for: .milliseconds(stage == "animated" ? 950 : 420))
                        guard window.isKeyWindow && app.isActive else { throw ReplayError(message:"Inactive study") }
                        try await recorder.capture(to: out.appendingPathComponent("\(mode)-\(stage).png"))
                        for (x,y): (CGFloat,CGFloat) in [(48,116),(220,48)] {
                            recorder.mouse(.leftMouseDown, x, y)
                            try await Task.sleep(for: .milliseconds(40))
                            recorder.mouse(.leftMouseUp, x, y)
                            try await Task.sleep(for: .milliseconds(80))
                        }
                    }
                    let ws = NSWorkspace.shared
                    let data: [String:Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                        "appearance": window.effectiveAppearance.name.rawValue, "scale":window.backingScaleFactor,
                        "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                        "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                        "reduceMotion":ws.accessibilityDisplayShouldReduceMotion, "keyWindow":window.isKeyWindow,
                        "hits":script.hits,"axisTimeOffset":script.travel]
                    try JSONSerialization.data(withJSONObject:data, options:[.prettyPrinted,.sortedKeys])
                        .write(to:out.appendingPathComponent("\(mode).json"))
                    exit(0)
                } catch {
                    fputs("\(error)\n", stderr)
                    exit(1)
                }
            }
        }
        app.run()
    }
}
