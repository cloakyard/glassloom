import AppKit
import SwiftUI
import ScreenCaptureKit

@MainActor private final class Model: ObservableObject {
    @Published var expanded = false
    var start = CACurrentMediaTime()
    var animated = false
    var changes: [[Double]] = []
    var ms: Double { ((CMClockGetTime(CMClockGetHostTimeClock()).seconds - start) * 10000).rounded() / 10 }
}

private struct Study: View {
    @ObservedObject var model: Model
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            DisclosureGroup(isExpanded: Binding(get:{ model.expanded }, set:{ value in
                model.changes.append([model.ms, value ? 1 : 0])
                if model.animated { withAnimation { model.expanded = value } }
                else { model.expanded = value }
            })) {
                Color(.sRGB, red: 0.15, green: 0.75, blue: 0.35).frame(width: 180, height: 96)
                    .accessibilityElement().accessibilityLabel("Folder contents")
            } label: {
                Text("Folders").frame(height: 32)
            }
            Color(.sRGB, red: 0.9, green: 0.2, blue: 0.2).frame(width: 180, height: 12)
        }
        .frame(width: 264, height: 184, alignment: .topLeading)
        .padding(20)
        .background(Color(nsColor:.windowBackgroundColor))
    }
}

private final class StudyWindow: NSWindow { override var canBecomeKey: Bool { true } }

@main private enum Capture {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let theme = CommandLine.arguments[1]
        let out = URL(fileURLWithPath: CommandLine.arguments[2])
        let window = StudyWindow(contentRect: CGRect(x:0,y:0,width:304,height:224),
                                 styleMask:[.borderless],backing:.buffered,defer:false)
        window.appearance = NSAppearance(named:theme == "dark" ? .darkAqua : .aqua)
        let model = Model()
        window.contentView = NSHostingView(rootView: Study(model:model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps:true)
        if CommandLine.arguments.contains("--access") { app.run(); return }
        Task { @MainActor in
            do {
                try await Task.sleep(for:.milliseconds(400))
                let recorder = try await ControlRecording(windowID:window.windowNumber,scale:window.backingScaleFactor)
                @MainActor func capture(_ name:String) async throws {
                    guard app.isActive && window.isKeyWindow else { throw ReplayError(message:"Inactive window") }
                    try await recorder.capture(to:out.appendingPathComponent("\(theme)-\(name).png"))
                }
                try await capture("closed")
                let config = recorder.config
                config.minimumFrameInterval = CMTime(value:1,timescale:120)
                config.pixelFormat = kCVPixelFormatType_32BGRA
                config.queueDepth = 6
                let frames = ControlFrames(x: 160, y: 0, width: 1, height: config.height, sourceWidth: config.width)
                let stream = SCStream(filter:recorder.filter,configuration:config,delegate:nil)
                try stream.addStreamOutput(frames,type:.screen,sampleHandlerQueue:frames.queue)
                model.start = CMClockGetTime(CMClockGetHostTimeClock()).seconds
                try await stream.startCapture()
                try await Task.sleep(for:.milliseconds(200))
                for (i,pause) in [640,640,640,640,75,640].enumerated() {
                    model.animated = i >= 2
                    recorder.mouse(.leftMouseDown, 26, 36)
                    try await Task.sleep(for:.milliseconds(26))
                    recorder.mouse(.leftMouseUp, 26, 36)
                    try await Task.sleep(for:.milliseconds(pause))
                    if i == 0 { try await capture("opened") }
                }
                try await stream.stopCapture()
                let samples: [[Double]] = frames.queue.sync {
                    var result: [[Double]] = []
                    for (index,time) in frames.times.enumerated() {
                        let offset = index * config.height * 4
                        for y in 0..<config.height {
                            let p = offset+y*4
                            if frames.pixels[p+2] > 190 && frames.pixels[p+1] < 95 {
                                result.append([((time-model.start)*10000).rounded()/10,Double(y)/2])
                                break
                            }
                        }
                    }
                    return result
                }
                guard model.changes.count == 6 && window.backingScaleFactor == 2 && samples.count > 6
                    else { throw ReplayError(message:"Expected six activations on a 2× display") }
                try await capture("returned")
                let ws = NSWorkspace.shared
                let data: [String:Any] = ["os":ProcessInfo.processInfo.operatingSystemVersionString,
                    "appearance":window.effectiveAppearance.name.rawValue,"scale":window.backingScaleFactor,
                    "reduceMotion":ws.accessibilityDisplayShouldReduceMotion,
                    "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast,
                    "changes":model.changes,"samples":samples]
                try JSONSerialization.data(withJSONObject:data,options:[.sortedKeys])
                    .write(to:out.appendingPathComponent(theme+".json"))
                print(model.changes)
                app.terminate(nil)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
