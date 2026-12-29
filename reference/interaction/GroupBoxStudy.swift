import AppKit
import SwiftUI

private struct Boxes: View {
    let width: CGFloat
    let rtl: Bool
    let edit: Bool
    let hit: (String) -> Void
    @State private var name = ""
    @State private var town = ""

    private func tile(_ index: Int, _ width: CGFloat, _ height: CGFloat) -> some View {
        let rgb = [(229, 68, 65),(32, 161, 96),(46, 110, 224),(171, 64, 187)][index]
        return Color(.sRGB, red: Double(rgb.0)/255, green: Double(rgb.1)/255, blue: Double(rgb.2)/255)
            .frame(width: width, height: height)
            .onTapGesture { hit("tile-\(index)") }
    }
    var body: some View {
        VStack(alignment:.leading, spacing: 16) {
            if edit {
                GroupBox("Destination") {
                    TextField("Name", text: $name).textFieldStyle(.roundedBorder)
                }
                GroupBox {
                    TextField("City", text: $town).textFieldStyle(.roundedBorder)
                }.accessibilityLabel("Location")
            } else {
                GroupBox {
                    GroupBox {
                        tile(2, 60, 44).frame(maxWidth:.infinity, alignment:.leading)
                    } label: { tile(1, 48, 12) }
                } label: { tile(0, 76, 14) }
                GroupBox {
                    tile(3, 60, 44).frame(maxWidth:.infinity, alignment:.trailing)
                }.accessibilityLabel("Location")
            }
            ControlGroup {
                Button("Save") { hit("Save") }
                Button("Edit") { hit("Edit") }.disabled(true)
                Button("Send") { hit("Send") }
            }.accessibilityLabel("Actions")
        }
        .frame(width: width, alignment: .leading)
        .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
        .padding(24)
    }
}

private final class StudyWindow: NSWindow { override var canBecomeKey: Bool { true } }

@available(macOS 27, *)
@main private enum Study {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let mode = CommandLine.arguments[1]
        let edit = mode == "fields"
        let window = StudyWindow(contentRect: CGRect(x:0, y:0, width:420, height:288),
            styleMask:[.borderless], backing:.buffered, defer:false)
        window.appearance = NSAppearance(named:mode == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let out = URL(fileURLWithPath: CommandLine.arguments[2])
        func content(_ state: String) -> some View {
            Boxes(width:state == "wide" || state == "restored" ? 372 : 214,
                rtl:state == "rtl", edit:edit, hit:{ action in
                    hits.append(action)
                    if edit {
                        try! JSONEncoder().encode(hits).write(to:out.appendingPathComponent("actions.json"))
                    }
                })
                .frame(width:420,height:288,alignment:.topLeading)
                .background(Color(.sRGB, white:mode == "dark" ? 32/255 : 246/255, opacity:1))
        }
        let host = NSHostingView(rootView:content("wide"))
        window.contentView = host
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps:true)
        if !edit {
            Task { @MainActor in
                do {
                    try await Task.sleep(for:.milliseconds(450))
                    let recorder = try await ControlRecording(windowID:window.windowNumber,scale:window.backingScaleFactor)
                    for state in ["wide","compact","rtl","restored"] {
                        host.rootView = content(state)
                        try await Task.sleep(for:.milliseconds(420))
                        guard app.isActive && window.isKeyWindow else { throw ReplayError(message:"Inactive boxes") }
                        try await recorder.capture(to:out.appendingPathComponent("\(mode)-\(state).png"))
                        let small = state == "rtl" || state == "compact"
                        let right: CGFloat = small ? 203 : 361
                        for (x,y): (CGFloat,CGFloat) in [(state == "rtl" ? right : 64,88),
                                                         (state == "rtl" ? 64 : right,163)] {
                            recorder.mouse(.leftMouseDown,x,y)
                            try await Task.sleep(for:.milliseconds(60))
                            recorder.mouse(.leftMouseUp,x,y)
                            try await Task.sleep(for:.milliseconds(85))
                        }
                    }
                    for x: CGFloat in [50,101,153] {
                        let tracking = Task.detached {
                            defer { recorder.mouse(.leftMouseUp,x,218) }
                            try await Task.sleep(for:.milliseconds(280))
                            try await recorder.capture(to:out.appendingPathComponent("\(mode)-hold-\(Int(x)).png"))
                        }
                        recorder.mouse(.leftMouseDown,x,218)
                        try await tracking.value
                        try await Task.sleep(for:.milliseconds(260))
                    }
                    try await recorder.capture(to:out.appendingPathComponent("\(mode)-released.png"))
                    let ws = NSWorkspace.shared
                    let data: [String:Any] = ["os":ProcessInfo.processInfo.operatingSystemVersionString,
                        "appearance":window.effectiveAppearance.name.rawValue, "scale":window.backingScaleFactor,
                        "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                        "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                        "reduceMotion":ws.accessibilityDisplayShouldReduceMotion, "keyWindow":window.isKeyWindow,
                        "hits":hits]
                    try JSONSerialization.data(withJSONObject:data,options:[.prettyPrinted,.sortedKeys])
                        .write(to:out.appendingPathComponent("\(mode).json"))
                    exit(0)
                } catch { fputs("\(error)\n",stderr); exit(1) }
            }
        }
        app.run()
    }
}
