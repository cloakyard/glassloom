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
    #if SWIPE_CONTACT
    var observe: ((UITouch) -> Void)?
    override func touchesBegan(_ touches: Set<UITouch>, with event: UIEvent) {
        if let touch = touches.first { observe?(touch) }
    }
    override func touchesMoved(_ touches: Set<UITouch>, with event: UIEvent) {
        if let touch = touches.first { observe?(touch) }
    }
    #endif
    var record: (() -> Void)?
    override func canPrevent(_ other: UIGestureRecognizer) -> Bool { false }
    override func canBePrevented(by other: UIGestureRecognizer) -> Bool { false }
    override func touchesEnded(_ touches: Set<UITouch>, with event: UIEvent) {
        #if SWIPE_CONTACT
        if let touch = touches.first { observe?(touch) }
        #endif
        record?()
        state = .failed
    }
}

final class Probe: UIView {
    private var link: CADisplayLink?
    private let lift = Lift(target: nil, action: nil)
    private var start: CFTimeInterval = 0
    private var samples: [[Double]] = []
    #if SWIPE_CONTACT
    private var events: [[Double]] = []
    private var released: Double?
    #endif
    private var count = 0
    override func didMoveToWindow() {
        link?.invalidate()
        lift.view?.removeGestureRecognizer(lift)
        guard let window else { return }
        lift.delaysTouchesEnded = false
        lift.cancelsTouchesInView = false
        #if SWIPE_CONTACT
        lift.delaysTouchesBegan = false
        lift.observe = { [weak self] touch in
            guard let self else { return }
            if touch.phase == .began {
                start = touch.timestamp
                count += 1
                events = []
                samples = []
                released = nil
                sample()
                link?.isPaused = false
            }
            let time = (touch.timestamp-start)*1000
            let delivered = (CACurrentMediaTime()-start)*1000
            events.append([time, delivered, touch.location(in: nil).x].map { ($0*100).rounded()/100 })
        }
        lift.record = { [weak self] in self?.released = self?.events.last?.first }
        #else
        lift.record = { [weak self] in
            guard let self else { return }
            start = CACurrentMediaTime()
            count += 1
            samples = []
            sample()
            link?.isPaused = false
        }
        #endif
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
        #if SWIPE_CONTACT
        // Retain the 620 ms checkpoint and observe through the same
        // 680 ms tail as WKWebView, even when delivery trails the touch.
        if let released, t >= released + 680 {
            link?.isPaused = true
            let file = URL.documentsDirectory.appending(path: "swipe-\(count).json")
            let record = ["events": events, "frames": samples]
            try! JSONEncoder().encode(record).write(to: file, options: .atomic)
        }
        #else
        if t >= 620 {
            link?.isPaused = true
            let file = URL.documentsDirectory.appending(path: "swipe-\(count).json")
            try! JSONEncoder().encode(samples).write(to: file)
        }
        #endif
    }
}
