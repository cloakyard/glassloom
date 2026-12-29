import SwiftUI
import UIKit

@main
struct FullSwipeStudy: App {
    @State private var trial = 0
    private var width: CGFloat {
        #if TWO_ACTIONS
        return 360
        #else
        let offset = Int(ProcessInfo.processInfo.environment["SWIPE_OFFSET"] ?? "0") ?? 0
        if trial+offset < 26 { return 360 }
        return UIDevice.current.userInterfaceIdiom == .pad ? 540 : 300
        #endif
    }
    var body: some Scene {
        WindowGroup {
            List {
                Text("Message").frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                    .background(Tracker(index: trial) { trial += 1 })
                    .swipeActions(edge: .leading, allowsFullSwipe: true) {
                        Button("Later") { Probe.action("leading") }
                        #if TWO_ACTIONS
                        Button("Flag") { Probe.action("flag") }
                        #endif
                    }
                    .swipeActions(edge: .trailing, allowsFullSwipe: true) {
                        Button("Later") { Probe.action("trailing") }
                        #if TWO_ACTIONS
                        Button("Flag") { Probe.action("flag") }
                        #endif
                    }
            }
            .listStyle(.plain)
            .frame(width: width)
            .id(trial)
        }
    }
}

struct Tracker: UIViewRepresentable {
    var index: Int
    var reset: () -> Void
    func makeUIView(context: Context) -> Probe {
        let view = Probe()
        view.index = index
        view.reset = reset
        return view
    }
    func updateUIView(_ view: Probe, context: Context) {}
}

// Observe the List without claiming its gesture. Reset between pulls so one
// decision cannot change the starting position of the next comparison.
final class Lift: UIGestureRecognizer {
    var record: ((CGFloat) -> Void)?
    var start: CGFloat = 0
    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        start = touches.first!.location(in: view).x
    }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        record?(touches.first!.location(in: view).x - start)
        state = .failed
    }
}

final class Probe: UIView {
    private static var actions: [String] = []
    static func action(_ side: String) { actions.append(side) }
    private var link: CADisplayLink?
    private let lift = Lift(target: nil, action: nil)
    private var start: CFTimeInterval = 0
    private var samples: [[Double]] = []
    private var dx: CGFloat = 0
    var index = 0
    var reset: (() -> Void)?
    override func didMoveToWindow() {
        link?.invalidate()
        lift.view?.removeGestureRecognizer(lift)
        guard let window else { return }
        Self.actions = []
        lift.delaysTouchesEnded = false
        lift.cancelsTouchesInView = false
        lift.record = { [weak self] distance in
            guard let self else { return }
            start = CACurrentMediaTime()
            dx = distance
            samples = []
            sample()
            link?.isPaused = false
        }
        window.addGestureRecognizer(lift)
        let clock = CADisplayLink(target: self, selector: #selector(sample))
        clock.isPaused = true
        clock.add(to: .main, forMode: .common)
        link = clock
    }
    @objc private func sample() {
        guard let layer = layer.presentation(), let target = window?.layer.presentation() else { return }
        let t = (CACurrentMediaTime()-start)*1000
        let x = layer.convert(.zero as CGPoint, to: target).x
        samples.append([(t*100).rounded()/100,(x*100).rounded()/100,Double(Self.actions.count)])
        if t >= 790 {
            link?.isPaused = true
            let file = URL.documentsDirectory.appending(path: "swipe-\(index+1).json")
            let data: [String: Any] = ["dx": dx, "actions": Self.actions, "samples": samples]
            try! JSONSerialization.data(withJSONObject: data).write(to: file)
            reset?()
        }
    }
}
