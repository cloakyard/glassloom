import AppKit
import SwiftUI

private final class SafeModel: ObservableObject {
    @Published var step = "first"
    var edgeStudy: Bool { ["bare","soft","hard","return"].contains(step) }
    var leading: CGFloat { ["wide","expanded","moved","center","end","grow"].contains(step) ? 76 : 44 }
    var trailing: CGFloat { ["wide","expanded","end","collapsed","grow"].contains(step) ? 68 : 44 }
    var frames = [String:[CGFloat]]()
    var hits = [String]()
}

private struct Strip: View {
    @ObservedObject var model: SafeModel
    var horizontal: Bool
    var prefix: String { horizontal ? "h" : "v" }
    func mark(_ name: String, _ r: CGRect) {
        model.frames[prefix+name] = [r.minX,r.minY,r.width,r.height]
    }
    func bar(_ first: Bool) -> some View {
        let size = first ? model.leading : model.trailing
        let key = first ? "Start" : "End"
        return Group {
            if model.edgeStudy {
                Button { model.hits.append(prefix + key) } label: {
                    Image(systemName:first ? "arrow.up" : "arrow.down")
                }.buttonStyle(.glass).controlSize(.large)
            } else {
                Button { model.hits.append(prefix + key) } label: {
                    Color(.sRGB, white: 0.42, opacity: 1).overlay {
                        Text(key).font(.system(size: 12)).foregroundStyle(.white)
                    }
                }.buttonStyle(.plain)
            }
        }.accessibilityLabel(prefix+key)
        .frame(width:horizontal ? size : 96, height:horizontal ? 96 : size)
        .onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark(key,$0) }
    }
    var rows: some View {
        ForEach(0..<24,id: \.self) { i in
            Color(.sRGB, red:Double(24+9*i)/255, green:120/255, blue:Double(220-8*i)/255)
                .frame(width:horizontal ? 48 : 96, height:horizontal ? 96 : 48)
                .onTapGesture { model.hits.append(prefix+String(i)) }
                .onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark(String(i),$0) }
                .id(i)
        }
    }
    var body: some View {
        ScrollViewReader { reader in
            ScrollView(horizontal ? .horizontal : .vertical, showsIndicators:false) {
                if horizontal { HStack(spacing:0) { rows } }
                else { VStack(spacing:0) { rows } }
            }
            .scrollEdgeEffectStyle(model.step == "hard" ? .hard : .soft, for: horizontal ? .horizontal : .vertical)
            .scrollEdgeEffectHidden(!model.edgeStudy || model.step == "bare")
            .safeAreaBar(edge:.top, spacing:0) { if !horizontal { bar(true) } }
            .safeAreaBar(edge:.bottom, spacing:0) { if !horizontal { bar(false) } }
            .safeAreaBar(edge:.leading, spacing:0) { if horizontal { bar(true) } }
            .safeAreaBar(edge:.trailing, spacing:0) { if horizontal { bar(false) } }
            .frame(width:horizontal ? 320 : 96, height:horizontal ? 96 : 320)
            .onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark("pane",$0) }
            .onChange(of:model.step) { _, step in
                switch step {
                case "middle","center": reader.scrollTo(8, anchor:.center)
                case "end","last": reader.scrollTo(23, anchor:.bottomTrailing)
                case "restored": reader.scrollTo(0, anchor:.topLeading)
                default: break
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
        app.setActivationPolicy(.regular)
        let mode = CommandLine.arguments[1]
        let out = URL(fileURLWithPath: CommandLine.arguments[2])
        let window = StudyWindow(contentRect:CGRect(x:0,y:0,width:424,height:320),
            styleMask:[.borderless], backing:.buffered, defer:false)
        window.appearance = NSAppearance(named: mode == "rtl" ? .darkAqua : .aqua)
        let model = SafeModel()
        let view = HStack(alignment:.top,spacing:8) {
            Strip(model:model,horizontal:false)
            Strip(model:model,horizontal:true)
        }
        .background(Color(.sRGB,white:0.25,opacity:1))
        .environment(\.layoutDirection,mode == "rtl" ? .rightToLeft : .leftToRight)
        let host = NSHostingView(rootView:view)
        host.sizingOptions = []
        window.contentView = host
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps:true)
        Task { @MainActor in
            do {
                try await Task.sleep(for:.milliseconds(480))
                let recorder = try await ControlRecording(windowID:window.windowNumber, scale:window.backingScaleFactor)
                var states = [[String:Any]]()
                for step in ["first","wide","normal","middle","bare","soft","hard","return","expanded","moved","center","end","collapsed","last","grow","restored"] {
                    model.step = step
                    try await Task.sleep(for:.milliseconds(model.edgeStudy ? 550 : 330))
                    guard window.isKeyWindow && app.isActive else { throw ReplayError(message:"Inactive study") }
                    try await recorder.capture(to:out.appendingPathComponent("\(mode)-\(step).png"))
                    model.hits.removeAll()
                    for name in ["vStart","hEnd","vEnd","hStart"] {
                        guard let rect=model.frames[name] else { throw ReplayError(message:"Missing bar") }
                        let x=rect[0]+rect[2]/2,y=rect[1]+rect[3]/2
                        recorder.mouse(.leftMouseDown,x,y)
                        try await Task.sleep(for:.milliseconds(30))
                        recorder.mouse(.leftMouseUp,x,y)
                        try await Task.sleep(for:.milliseconds(55))
                    }
                    let geometry = model.frames.filter { name, _ in
                        name.count > 3 || ["0","8","23"].contains(String(name.dropFirst()))
                    }
                    states.append(["step":step, "hits":model.hits, "frames":geometry])
                }
                let ws = NSWorkspace.shared
                let data:[String:Any] = ["os":ProcessInfo.processInfo.operatingSystemVersionString,
                    "appearance":window.effectiveAppearance.name.rawValue, "scale":window.backingScaleFactor,
                    "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion":ws.accessibilityDisplayShouldReduceMotion, "keyWindow":window.isKeyWindow,
                    "states":states]
                try JSONSerialization.data(withJSONObject:data,options:[.prettyPrinted,.sortedKeys])
                    .write(to:out.appendingPathComponent("\(mode).json"))
                exit(0)
            } catch {
                fputs("\(error)\n",stderr); exit(1)
            }
        }
        app.run()
    }
}
