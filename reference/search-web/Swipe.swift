import SwiftUI
import UIKit

@main
struct SwipeStudy: App {
    var body: some Scene {
        WindowGroup {
            List {
                Text("Message").frame(maxWidth: .infinity, minHeight: 60, alignment: .leading)
                    .background(Tracker())
                    .swipeActions(edge: .trailing, allowsFullSwipe: false) {
                        #if WIDE_ACTION
                        Button("Remind Me") {}
                        #else
                        Button("Later") {}
                        #endif
                        #if TWO_ACTIONS
                        Button("Flag") {}
                        #endif
                    }
            }.listStyle(.plain)
        }
    }
}

struct Tracker: UIViewRepresentable {
    func makeUIView(context: Context) -> Probe { Probe() }
    func updateUIView(_ view: Probe, context: Context) {}
}

// Observe the lift without delaying the native List's recognizers.
final class Lift: UIGestureRecognizer {
    var record: (() -> Void)?
    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        record?()
        state = .failed
    }
}

final class Probe: UIView {
    private var link: CADisplayLink?
    private let lift = Lift(target: nil, action: nil)
    private var start: CFTimeInterval = 0
    private var samples: [[Double]] = []
    private var count = 0
    override func didMoveToWindow() {
        link?.invalidate()
        lift.view?.removeGestureRecognizer(lift)
        guard let window else { return }
        lift.delaysTouchesEnded = false
        lift.cancelsTouchesInView = false
        lift.record = { [weak self] in
            guard let self else { return }
            start = CACurrentMediaTime()
            count += 1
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
        samples.append([(t*100).rounded()/100,(x*100).rounded()/100])
        if t >= 620 {
            link?.isPaused = true
            let file = URL.documentsDirectory.appending(path: "swipe-\(count).json")
            try! JSONEncoder().encode(samples).write(to: file)
        }
    }
}
