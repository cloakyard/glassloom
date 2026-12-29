import SwiftUI
import UIKit

// Observe the scroll view created by SwiftUI. Use its existing pan recognizer
// without installing a competing gesture or changing the delegate.
@MainActor final class Probe: NSObject, ObservableObject {
    weak var pane: UIScrollView?
    var points: [[Double]] = []
    var count = 0
    var activation: Int?
    func refresh() async {
        count += 1
        activation = points.count
        try? await Task.sleep(for: .milliseconds(180))
    }
    var ended = false
    @Published var index = 0
    func attach(_ scroll: UIScrollView) {
        guard pane !== scroll else { return }
        pane?.panGestureRecognizer.removeTarget(self, action: #selector(track(_:)))
        pane = scroll
        scroll.panGestureRecognizer.addTarget(self, action: #selector(track(_:)))
    }
    @objc func track(_ pan: UIPanGestureRecognizer) {
        guard let pane else { return }
        let dy = pan.translation(in: pane.window).y
        let offset = -pane.contentOffset.y
        points.append([dy, offset].map { (Double($0) * 100).rounded() / 100 })
        if pan.state == .ended { ended = true }
    }
    func save() async {
        guard let pane else { return }
        let data: [String:Any] = ["index":index+1,"records":[["points":points,"ended":ended,
            "count":count,"activation":activation ?? -1,"height":pane.bounds.height,"width":pane.bounds.width,
            "offset":pane.contentOffset.y, "scale":pane.traitCollection.displayScale,
            "reduceMotion":UIAccessibility.isReduceMotionEnabled,
            "reduceTransparency":UIAccessibility.isReduceTransparencyEnabled,
            "highContrast":UIAccessibility.isDarkerSystemColorsEnabled,
            "dark":pane.traitCollection.userInterfaceStyle == .dark]]]
        var request = URLRequest(url: URL(string:"http://127.0.0.1:PORT/trace")!)
        request.httpMethod = "POST"
        request.httpBody = try! JSONSerialization.data(withJSONObject: data)
        _ = try! await URLSession.shared.data(for: request)
        activation = nil
        count = 0
        points.removeAll()
        ended = false
        index += 1
    }
}

struct ScrollProbe: UIViewRepresentable {
    var probe: Probe
    func makeUIView(context: Context) -> UIView { UIView() }
    func updateUIView(_ view: UIView, context: Context) {
        DispatchQueue.main.async {
            var parent = view.superview
            while let current = parent {
                if let pane = current as? UIScrollView { probe.attach(pane); break }
                parent = current.superview
            }
        }
    }
}

@main struct Reference: App {
    @StateObject private var probe = Probe()
    var body: some Scene {
        WindowGroup {
            ZStack(alignment: .topLeading) {
                Color.clear
                Button("Record \(probe.index)") { Task { await probe.save() } }
                    .frame(width: 160, height: 48).offset(x: 24, y: 70)
                ScrollView {
                    VStack(spacing: 0) {
                        Button("Refresh") { Task { await probe.refresh() } }.frame(height: 48)
                        ForEach(1...30, id: \.self) { i in Text("Item \(i)").frame(height: 48) }
                    }
                    .frame(maxWidth: .infinity)
                    .background(ScrollProbe(probe: probe))
                }
                .refreshable { await probe.refresh() }
                .frame(width: 320, height: 360)
                .offset(x: 24, y: 130)
            }.ignoresSafeArea()
        }
    }
}
