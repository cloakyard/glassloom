import AppKit
import SwiftUI

// Each step is a settled SwiftUI scroll offset. Positive indices align
// the start of a marker and negative indices align its end.
private let markers = [0,1,2,3,4,5,6,7,8,9,10,12,22,27,32,27,22,-7,-5,-3,-1,-3,-7,32,6,3,0]
private let ink = [0x217e92,0xd87639,0x6557a2,0xc14e75,0x328663,0x4666aa]
private func color(_ rgb: Int) -> Color {
    Color(.sRGB, red:Double(rgb >> 16)/255, green:Double(rgb >> 8 & 255)/255, blue:Double(rgb & 255)/255)
}
private final class EdgeModel: ObservableObject {
    @Published var step = 0
    var frames = [String:[CGFloat]]()
    var hits = [String]()
    var hard: Bool { step >= markers.count }
}
private struct Column: View {
    @ObservedObject var model: EdgeModel
    let index: Int
    let horizontal: Bool
    let start, end: CGFloat
    let dark: Bool

    func mark(_ name: String, _ r: CGRect) {
        model.frames[String(index)+name] = [r.minX,r.minY,r.width,r.height]
    }
    func bar(_ first: Bool) -> some View {
        let size = first ? start : end
        let name = first ? "Start" : "End"
        return Button { model.hits.append(String(index)+name) } label: {
            Image(systemName:first ? "arrow.up" : "arrow.down")
        }.buttonStyle(.glass).controlSize(.large)
            .accessibilityLabel(String(index)+name)
            .frame(width:horizontal ? size : 128, height:horizontal ? 128 : size)
            .onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark(name,$0) }
    }
    var rows: some View {
        ForEach(0..<96,id: \.self) { i in
            color(index == 0 ? (dark ? 0xdcdcdc : 0x282828) : ink[(i/5)%ink.count])
                .frame(width:horizontal ? 8 : 128, height:horizontal ? 128 : 8)
                .id(i)
        }
    }
    var body: some View {
        ScrollViewReader { reader in
            ScrollView(horizontal ? .horizontal : .vertical, showsIndicators:false) {
                Group {
                    if horizontal { HStack(spacing:0) { rows } }
                    else { VStack(spacing:0) { rows } }
                }.onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark("Content",$0) }
            }
            .scrollEdgeEffectStyle(model.hard ? .hard : .soft, for:horizontal ? .horizontal : .vertical)
            .safeAreaBar(edge:.top, spacing:0) { if !horizontal { bar(true) } }
            .safeAreaBar(edge:.bottom, spacing:0) { if !horizontal { bar(false) } }
            .safeAreaBar(edge:.leading, spacing:0) { if horizontal { bar(true) } }
            .safeAreaBar(edge:.trailing, spacing:0) { if horizontal { bar(false) } }
            .frame(width:horizontal ? 320 : 128, height:horizontal ? 128 : 320)
            .onGeometryChange(for: CGRect.self) { $0.frame(in:.global) } action: { mark("Pane",$0) }
            .onChange(of:model.step) { _, step in
                let marker = markers[step % markers.count]
                reader.scrollTo(marker < 0 ? 96 + marker : marker, anchor:marker < 0 ? .bottomTrailing : .topLeading)
            }
        }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@available(macOS 27, *)
@main private enum EdgeProfile {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let mode = CommandLine.arguments[1], dark = mode == "rtl"
        let out = URL(fileURLWithPath:CommandLine.arguments[2])
        let window = StudyWindow(contentRect:CGRect(x:0,y:0,width:704,height:320),
            styleMask:[.borderless], backing:.buffered, defer:false)
        window.appearance = NSAppearance(named:dark ? .darkAqua : .aqua)
        let model = EdgeModel()
        let view = HStack(alignment:.top,spacing:0) {
            Column(model:model,index:0,horizontal:false,start:44,end:44,dark:dark)
            Column(model:model,index:1,horizontal:false,start:56,end:72,dark:dark)
            Column(model:model,index:2,horizontal:false,start:72,end:56,dark:dark)
            Column(model:model,index:3,horizontal:true,start:44,end:44,dark:dark)
        }.background(color(dark ? 0x1e1e1e : 0xffffff))
        .environment(\.layoutDirection,dark ? .rightToLeft : .leftToRight)
        let host = NSHostingView(rootView:view)
        host.sizingOptions = []
        window.contentView = host
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps:true)
        Task { @MainActor in
            do {
                try await Task.sleep(for:.milliseconds(500))
                let recorder = try await ControlRecording(windowID:window.windowNumber, scale:window.backingScaleFactor)
                var states = [[String:Any]]()
                for i in 0..<(2*markers.count) {
                    model.step = i
                    try await Task.sleep(for:.milliseconds(i%markers.count == 0 ? 550 : 315))
                    guard window.isKeyWindow && app.isActive else { throw ReplayError(message:"Inactive window") }
                    let name="\(mode)-\(i)"
                    try await recorder.capture(to:out.appendingPathComponent(name+".png"))
                    model.hits.removeAll()
                    if [0,14,20].contains(i%markers.count) {
                        for k in 0..<4 {
                            for side in ["Start","End"] {
                                let key=String(k)+side
                                guard let r=model.frames[key] else { throw ReplayError(message:"Missing bar") }
                                let x=r[0]+r[2]/2, y=r[1]+r[3]/2
                                recorder.mouse(.leftMouseDown,x,y)
                                try await Task.sleep(for:.milliseconds(45))
                                recorder.mouse(.leftMouseUp,x,y)
                                try await Task.sleep(for:.milliseconds(55))
                            }
                        }
                    }
                    states.append(["name":name,"style":model.hard ? "hard" : "soft","hits":model.hits,"frames":model.frames])
                }
                let ws = NSWorkspace.shared
                let data:[String:Any] = ["os":ProcessInfo.processInfo.operatingSystemVersionString,
                    "appearance":window.effectiveAppearance.name.rawValue,"scale":window.backingScaleFactor,
                    "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion":ws.accessibilityDisplayShouldReduceMotion,"keyWindow":window.isKeyWindow,
                    "states":states]
                try JSONSerialization.data(withJSONObject:data,options:[.prettyPrinted,.sortedKeys])
                    .write(to:out.appendingPathComponent(mode+".json"))
                exit(0)
            } catch { fputs("\(error)\n",stderr); exit(1) }
        }
        app.run()
    }
}
