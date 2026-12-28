import SwiftUI
import WebKit

// Test host only. The same HTML file goes to the offline browser suite.
@main
struct OrbitWeb: App {
    var body: some Scene {
        WindowGroup {
            if ProcessInfo.processInfo.arguments.contains("-opticsChart") {
                OpticsChart().ignoresSafeArea()
            } else if ProcessInfo.processInfo.arguments.contains("-controlChart") {
                ControlChart().ignoresSafeArea()
            } else if ProcessInfo.processInfo.arguments.contains("-nativeOrbit") {
                Orbit()
            } else if ProcessInfo.processInfo.arguments.contains("-resizeLoss") {
                RestorePlayer().ignoresSafeArea()
            } else {
                WebPlayer().ignoresSafeArea()
            }
        }
    }
}

// Neutral edges distinguish refraction from tint and video chroma subsampling.
// Leave an unfiltered band above and below each lens for registration.
private struct Stripes: View {
    var body: some View {
        Canvas { context, size in
            for x in stride(from: CGFloat.zero, to: size.width, by: 32) {
                context.fill(Path(CGRect(x: x, y: 0, width: 16, height: size.height)),
                             with: .color(.black))
            }
        }.background(.white)
    }
}

private struct OpticsChart: View {
    var body: some View {
        ZStack {
            Stripes()
            VStack(spacing: 80) {
                Color.clear.frame(width: 248, height: 64).glassEffect(.clear, in: Capsule())
                Color.clear.frame(width: 248, height: 64).glassEffect(.regular, in: Capsule())
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityIdentifier("OpticsChart")
    }
}

// Calibrate the actual header sizes separately from the 248 × 64 sheet
// reference. Keep the centres fixed through theme and control changes.
private struct ControlChart: View {
    @State private var repeating = false
    @State private var mode = 0
    @State private var position = 0.25
    @State private var dark = false

    private func row(_ material: Glass, height: CGFloat) -> some View {
        HStack(spacing: 24) {
            Color.clear.frame(width: 144, height: height).glassEffect(material, in: Capsule())
            Color.clear.frame(width: height, height: height).glassEffect(material, in: Circle())
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            ZStack {
                Stripes()
                VStack(spacing: 20) {
                    row(.clear, height: 44)
                    row(.regular, height: 44)
                    row(.clear, height: 32)
                    row(.regular, height: 32)
                }
            }.frame(height: 272)
            VStack(spacing: 18) {
                Picker("View", selection: $mode) {
                    Text("Playing").tag(0)
                    Text("Queue").tag(1)
                    Text("Favorites").tag(2)
                }.pickerStyle(.segmented)
                Slider(value: $position)
                    .accessibilityLabel("Volume")
                    .accessibilityIdentifier("ChartVolume")
                HStack {
                    Text("Repeat").accessibilityHidden(true)
                    Spacer()
                    Toggle("Repeat", isOn: $repeating).labelsHidden()
                        .accessibilityIdentifier("ChartRepeat")
                }
                HStack {
                    Button(dark ? "Light" : "Dark") { dark.toggle() }
                        .buttonStyle(.glass).accessibilityIdentifier("ChartAppearance")
                    Button("Reset") { repeating = false; position = 0.25; mode = 0 }
                        .buttonStyle(.glassProminent).accessibilityIdentifier("ChartReset")
                }.controlSize(.large)
            }
            .frame(width: 300, height: 272)
            .frame(maxWidth: .infinity)
            .background(LinearGradient(colors: [.cyan.opacity(0.36), .indigo.opacity(0.24)],
                                       startPoint: .topLeading, endPoint: .bottomTrailing))
        }
        .background(.background)
        .preferredColorScheme(dark ? .dark : .light)
    }
}

// Reproduce the observed iPhone viewport transition without spoofing the
// page's window dimensions, backing scale or resize events.
private struct RestorePlayer: View {
    @State private var expanded = false

    var body: some View {
        WebPlayer(expand: { expanded = true })
            .frame(width: 402, height: expanded ? 874 : 778)
    }
}

private struct WebPlayer: UIViewRepresentable {
    var expand: (() -> Void)?
    final class Recorder: NSObject, WKScriptMessageHandler {
        var expand: (() -> Void)?
        let readArtwork = !ProcessInfo.processInfo.arguments.contains("-skipArtworkReadback")
        let fault = ["Memory", "RejectedCopy", "LostContext"].first {
            ProcessInfo.processInfo.arguments.contains("-" + $0)
        }
        let singleScale = ProcessInfo.processInfo.arguments.contains("-singleScale")

        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            if (message.body as? [String: String])?["resize"] == "loss" {
                expand?()
                return
            }
            if let phase = (message.body as? [String: String])?["menu"],
               phase == "portrait" || phase == "landscape" {
                let name = CFNotificationName(rawValue: "org.cloakyard.glass.menu.\(phase)" as CFString)
                CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                                     name, nil, nil, true)
                return
            }
            guard let trace = message.body as? String else { return }
            do {
                let name = fault.map { $0.lowercased() + ".json" }
                    ?? (singleScale ? "single.json" : (readArtwork ? "contact.json" : "panel.json"))
                let url = URL.documentsDirectory.appendingPathComponent(name)
                try trace.write(to: url, atomically: true, encoding: .utf8)
            } catch { fatalError("Could not save WebKit trace: \(error)") }
        }
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        let url = Bundle.main.url(forResource: "observe", withExtension: "js")!
        let script = try! String(contentsOf: url, encoding: .utf8)
        let recorder = Recorder()
        recorder.expand = expand
        config.userContentController.add(recorder, name: "contact")
        if recorder.fault == "LostContext" && expand != nil {
            let url = Bundle.main.url(forResource: "restore", withExtension: "js")!
            let probe = try! String(contentsOf: url, encoding: .utf8)
            let trace = ProcessInfo.processInfo.arguments.contains("-traceRestore")
            let manual = ProcessInfo.processInfo.arguments.contains("-manualRetry")
            let start = "{ const trace = \(trace), manual = \(manual); \(probe)\n}"
            config.userContentController.addUserScript(WKUserScript(source: start,
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        if let fault = recorder.fault {
            let url = Bundle.main.url(forResource: "memory", withExtension: "js")!
            let probe = try! String(contentsOf: url, encoding: .utf8)
            let start = "{ const fault = '\(fault)'; \(probe)\n}"
            config.userContentController.addUserScript(WKUserScript(source: start,
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        } else if recorder.singleScale {
            // Only the test page sees a lower requested backing scale.
            // Keep the same file, viewport, CSS layout and screen density.
            let start = """
            window.orbitDisplayScale = window.devicePixelRatio;
            Object.defineProperty(window, "devicePixelRatio", {value: 1});
            """
            config.userContentController.addUserScript(WKUserScript(source: start,
                injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        let source = "{ const readArtwork = \(recorder.readArtwork); \(script)\n}"
        config.userContentController.addUserScript(WKUserScript(source: source,
            injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        let web = WKWebView(frame: .zero, configuration: config)
        let page = Bundle.main.url(forResource: "Orbit", withExtension: "html")!
        web.loadFileURL(page, allowingReadAccessTo: page)
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
